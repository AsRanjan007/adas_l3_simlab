"""Simulation engine — the orchestrator.

Runs the full ADAS pipeline once per tick and produces a :class:`SimulationState`
snapshot. Data flow per frame:

    NPCs -> Sensors -> Perception/Fusion -> Localization -> ODD ->
    Driver monitoring -> Behaviour -> Motion -> Controllers -> Takeover/MRM ->
    Safety supervisor -> Vehicle dynamics -> Metrics -> Scenario evaluation

The engine is backend/frontend agnostic: it exposes ``step()`` and a state
snapshot, so it can be driven by the async WebSocket loop, a test, or a
headless batch runner. It is fully deterministic given a fixed seed.
"""

from __future__ import annotations

import math
import uuid
from typing import Optional

import numpy as np

from ..control.controllers import ACCController, AEBController, LaneKeepController
from ..core.config import AppConfig
from ..core.enums import (
    AutomationLevel,
    BehaviourState,
    DrivingMode,
    ObjectType,
    ODDState,
    RoadType,
    ScenarioResult,
    SensorHealth,
    Weather,
)
from ..core.schemas import (
    ControlCommand,
    SimulationState,
    VehicleState,
)
from ..driver_monitoring.driver_monitor import DriverMonitor
from ..localization.localizer import Localizer
from ..logging.event_log import EventLogger
from ..metrics.metrics import MetricsCollector
from ..odd.odd_manager import ODDManager
from ..perception.pipeline import PerceptionPipeline
from ..planning.behaviour import BehaviourPlanner
from ..planning.motion import MotionPlanner
from ..prediction.predictor import TrajectoryPredictor
from ..safety.mrm import MRMPlanner
from ..safety.supervisor import SafetySupervisor
from ..safety.takeover import TakeoverStateMachine
from ..scenarios.schema import SENSOR_NAME_MAP, Scenario
from ..sensors.sensor_suite import SensorSuite, WeatherContext
from ..core.enums import SimStatus, SafetyLevel
from .npc import BehaviourProfile, NPCController
from .road import Road
from ..vehicle.dynamics import BicycleModel


_AUTOMATION_MAP = {
    "manual": AutomationLevel.MANUAL,
    "adas": AutomationLevel.ADAS,
    "l2_supervised": AutomationLevel.L2_SUPERVISED,
    "l3_conditional": AutomationLevel.L3_CONDITIONAL,
}

_PROFILE_MAP = {
    "disciplined": BehaviourProfile.disciplined,
    "indian_mixed": BehaviourProfile.indian_mixed,
}


class SimulationEngine:
    """Owns all modules and advances the whole simulation one tick at a time."""

    def __init__(self, config: AppConfig, event_logger: EventLogger) -> None:
        self.cfg = config
        self.logger = event_logger

        # Fixed defaults; replaced on scenario load.
        self.road = Road()
        self.rng = np.random.default_rng(config.sim.seed)

        # Modules.
        self.dynamics = BicycleModel(config.vehicle)
        self.sensors = SensorSuite(self.rng)
        self.perception = PerceptionPipeline(config.sim.dt, self.road)
        self.predictor = TrajectoryPredictor()
        self.localizer = Localizer(self.road)
        self.odd = ODDManager(config.odd)
        self.driver = DriverMonitor()
        self.behaviour = BehaviourPlanner(self.road.num_lanes)
        self.motion = MotionPlanner(self.road)
        self.acc = ACCController(config.acc)
        self.lane_keep = LaneKeepController(config.lane_keep)
        self.aeb = AEBController(config.aeb)
        self.takeover = TakeoverStateMachine(config.takeover)
        self.mrm = MRMPlanner(self.road)
        self.supervisor = SafetySupervisor(config.safety)
        self.metrics = MetricsCollector(self.road)
        self.npc_controller = NPCController(self.road, self.rng)

        # Runtime state.
        self.scenario: Optional[Scenario] = None
        self.ego = self._default_ego()
        self.npcs: list[VehicleState] = []
        self.profile = BehaviourProfile.disciplined()
        self.weather_ctx = WeatherContext()
        self.traffic_density = 0.3

        self.frame = 0
        self.sim_time = 0.0
        self.status = SimStatus.IDLE
        self.automation_level = AutomationLevel.MANUAL
        self.requested_automation = AutomationLevel.MANUAL
        self.target_speed = config.acc.default_target_speed
        self.time_gap = config.acc.default_time_gap
        self.scenario_result = ScenarioResult.RUNNING
        self._fired_triggers: set[int] = set()
        self._forced_odd: Optional[ODDState] = None
        self._lane_markings_lost = False
        self._messages: list[str] = []
        self._prev_behaviour: Optional[BehaviourState] = None
        self.run_id = ""

    # ------------------------------------------------------------------ setup
    def _default_ego(self) -> VehicleState:
        return VehicleState(
            id="ego",
            type=ObjectType.CAR,
            x=0.0,
            y=0.0,
            heading=0.0,
            velocity=25.0,
            lane=0,
            length=self.cfg.vehicle.length,
            width=self.cfg.vehicle.width,
            is_ego=True,
        )

    def load_scenario(self, scenario: Scenario) -> None:
        """Configure the engine for a scenario and reset all modules."""

        self.scenario = scenario
        self.rng = np.random.default_rng(self.cfg.sim.seed)

        self.road = Road(
            num_lanes=scenario.road.num_lanes,
            lane_width=scenario.road.lane_width,
            length=scenario.road.length,
            speed_limit=scenario.road.speed_limit,
            road_type=scenario.road.type,
            odd_boundary_x=scenario.road.odd_boundary_x,
        )
        self._base_lane_quality = scenario.road.lane_marking_quality

        # Rewire modules that depend on road / rng.
        self.sensors = SensorSuite(self.rng)
        self.perception.reset(self.road)
        self.localizer.reset(self.road)
        self.behaviour.reset(self.road.num_lanes)
        self.motion.reset(self.road)
        self.mrm.reset(self.road)
        self.metrics.reset(self.road)
        self.npc_controller = NPCController(self.road, self.rng)
        self.acc.reset()
        self.dynamics.reset()
        self.takeover.reset()
        self.supervisor.reset()

        profile_factory = _PROFILE_MAP.get(
            scenario.environment.profile, BehaviourProfile.disciplined
        )
        self.profile = profile_factory()
        self.driver.reset()
        self.weather_ctx = WeatherContext(
            weather=scenario.environment.weather,
            lighting=scenario.environment.lighting,
        )
        self.traffic_density = scenario.environment.traffic_density

        # Ego initial state.
        ego_y = self.road.lane_center_y(scenario.ego.lane)
        self.ego = VehicleState(
            id="ego",
            type=ObjectType.CAR,
            x=scenario.ego.x,
            y=ego_y,
            heading=0.0,
            velocity=scenario.ego.speed,
            lane=scenario.ego.lane,
            length=self.cfg.vehicle.length,
            width=self.cfg.vehicle.width,
            is_ego=True,
        )
        self.target_speed = scenario.ego.target_speed
        self.time_gap = scenario.ego.time_gap
        self.requested_automation = _AUTOMATION_MAP.get(
            scenario.ego.automation, AutomationLevel.MANUAL
        )
        self.automation_level = AutomationLevel.MANUAL

        # Participants.
        self.npcs = []
        for p in scenario.participants:
            y = p.y if p.y is not None else self.road.lane_center_y(p.lane)
            heading = p.heading if p.heading is not None else 0.0
            defaults = _type_defaults(p.type)
            self.npcs.append(
                VehicleState(
                    id=p.id,
                    type=p.type,
                    x=p.x,
                    y=y,
                    heading=heading,
                    velocity=p.speed,
                    lane=p.lane,
                    length=p.length or defaults[0],
                    width=p.width or defaults[1],
                )
            )
            if p.crossing:
                # Mark crossing participants to move laterally each tick.
                self._crossing_ids = getattr(self, "_crossing_ids", set())
                self._crossing_ids.add(p.id)

        self._crossing_ids = getattr(self, "_crossing_ids", set())

        # Reset runtime flags.
        self.frame = 0
        self.sim_time = 0.0
        self.scenario_result = ScenarioResult.RUNNING
        self._fired_triggers = set()
        self._forced_odd = None
        self._lane_markings_lost = False
        self._messages = []
        self._prev_behaviour = None
        self.status = SimStatus.IDLE
        self.run_id = uuid.uuid4().hex[:12]

    # --------------------------------------------------------------- controls
    def start(self) -> None:
        if self.status in (SimStatus.IDLE, SimStatus.STOPPED, SimStatus.FINISHED):
            self.logger.start_run(self.run_id, self.scenario.id if self.scenario else None)
        self.status = SimStatus.RUNNING

    def pause(self) -> None:
        if self.status == SimStatus.RUNNING:
            self.status = SimStatus.PAUSED

    def resume(self) -> None:
        if self.status == SimStatus.PAUSED:
            self.status = SimStatus.RUNNING

    def stop(self) -> None:
        self.status = SimStatus.STOPPED
        self.logger.finish_run(self.scenario_result.value)

    def reset(self) -> None:
        if self.scenario:
            self.load_scenario(self.scenario)

    def set_automation(self, level: AutomationLevel) -> None:
        self.requested_automation = level

    def request_lane_change(self, direction: str) -> None:
        self.behaviour.request_lane_change(direction)
        self._push(f"Lane change requested: {direction}")

    def acknowledge_takeover(self) -> None:
        self.driver.acknowledge()
        self.takeover.acknowledge()
        self._push("Driver acknowledged takeover")

    def inject_fault(self, sensor: str, mode: str = "blocked") -> None:
        sensor_type = SENSOR_NAME_MAP.get(sensor.lower())
        if sensor_type is not None:
            self.sensors.inject_failure(sensor_type, mode)
            self._push(f"Fault injected: {sensor} -> {mode}")
            self._log("fault", f"Sensor fault injected: {sensor} ({mode})", SafetyLevel.WARNING)

    def set_weather(self, weather: Weather) -> None:
        self.weather_ctx = WeatherContext(weather=weather, lighting=self.weather_ctx.lighting)
        self._push(f"Weather set to {weather.value}")

    def trigger_event(self, action: str, params: dict | None = None) -> None:
        """Public entry point for API-driven events (mirrors triggers)."""

        self._apply_action(action, params or {})

    # ------------------------------------------------------------------- step
    def step(self) -> SimulationState:
        """Advance the simulation by one ``dt`` and return the snapshot."""

        dt = self.cfg.sim.dt
        if self.status != SimStatus.RUNNING:
            return self.snapshot()

        self.sim_time += dt
        self.frame += 1
        self._messages = []

        self._process_triggers()
        self._advance_npcs(dt)

        # --- Perception chain ---
        raw, gnss, sensor_states = self.sensors.sense(
            self.ego, self.npcs, self.weather_ctx, self.sim_time
        )
        objects = self.perception.process(self.ego, raw)
        loc, lane_info = self.localizer.update(gnss, self.ego, dt)

        # --- Trajectory prediction: anticipate lane incursions (cut-ins) ---
        ego_lane_center = self.road.lane_center_y(self.ego.lane)
        predictions = self.predictor.predict_all(objects, ego_lane_center, self.road.lane_width)
        for pred in predictions:
            if (
                pred.conflicts_ego_lane
                and pred.time_to_ego_lane is not None
                and 0.1 < pred.time_to_ego_lane < 2.0
            ):
                obj = next((o for o in objects if o.track_id == pred.track_id), None)
                if obj is not None and obj.lane != self.ego.lane and obj.distance > 0:
                    self._push(
                        f"Predicted lane incursion by {obj.type.value} in "
                        f"{pred.time_to_ego_lane:.1f}s"
                    )

        # Perception confidence: mean detection confidence (1.0 if none seen).
        perception_conf = (
            float(np.mean([o.confidence for o in objects])) if objects else 1.0
        )

        # Lane-marking quality drops if markings are "lost" or degraded weather.
        lane_quality = self._lane_marking_quality()

        # --- ODD evaluation ---
        driver_available = self.driver.update(dt, self.takeover._build_request().active).availability > 0.3
        odd = self.odd.evaluate(
            road_type=self.road.road_type,
            weather=self.weather_ctx.weather,
            lighting=self.weather_ctx.lighting,
            ego_speed=self.ego.velocity,
            traffic_density=self.traffic_density,
            lane_marking_quality=lane_quality,
            localization_confidence=loc.confidence,
            sensors=sensor_states,
            distance_to_boundary=loc.distance_to_boundary,
            driver_available=driver_available,
            forced_state=self._forced_odd,
        )

        # --- Automation arbitration (may we be in L3?) ---
        self._arbitrate_automation(odd)

        # --- TTC / emergency across in-path objects ---
        min_ttc = self._min_relevant_ttc(objects)
        emergency = min_ttc is not None and min_ttc < self.cfg.safety.min_ttc

        # --- Takeover management ---
        self._manage_takeover(odd)
        driver_status = self.driver.update(dt, self.takeover._build_request().active)
        takeover_req = self.takeover.update(dt, self.driver.acknowledged)

        # --- Behaviour + motion planning ---
        mrm_active = self.takeover.is_mrm
        decision = self.behaviour.decide(
            current_lane=loc.lane,
            objects=objects,
            takeover_active=takeover_req.active and not self.takeover.control_transferred,
            mrm_active=mrm_active,
            emergency=emergency,
        )
        planner_state = self.motion.plan(
            ego_x=self.ego.x,
            ego_speed=self.ego.velocity,
            decision=decision,
            target_speed_setpoint=self.target_speed,
            speed_limit=self.road.speed_limit,
        )

        # --- Control ---
        command = self._compute_control(
            decision, planner_state, objects, loc, lane_info, min_ttc, mrm_active, dt
        )

        # --- Safety arbitration (independent) ---
        self.supervisor.kick("perception")
        self.supervisor.kick("planner")
        self.supervisor.kick("control")
        command, alerts = self.supervisor.arbitrate(
            command=command,
            objects=objects,
            sensors=sensor_states,
            odd=odd,
            driver_available=driver_available,
            min_ttc=min_ttc,
            perception_confidence=perception_conf,
            sim_time=self.sim_time,
        )

        # --- Apply command to ego dynamics ---
        self._apply_control(command, lane_info, dt)

        # MRM completion notification.
        mrm_status = self.mrm.status()
        if self.mrm.active and self.mrm.completed:
            self.takeover.notify_stopped()

        # --- Metrics ---
        metrics = self.metrics.update(
            sim_time=self.sim_time,
            dt=dt,
            ego=self.ego,
            npcs=self.npcs,
            objects=objects,
            lateral_offset=lane_info.lateral_offset,
            min_ttc=min_ttc,
            near_miss_distance=self.cfg.safety.near_miss_distance,
            takeover_response_time=self.takeover.response_time,
            mrm_completed=self.mrm.completed,
        )

        driving_mode = self._driving_mode(odd, takeover_req, command, emergency, sensor_states)

        # --- Behaviour-change / event logging ---
        if decision.state != self._prev_behaviour:
            self._log("behaviour", f"Behaviour -> {decision.state.value}: {decision.reason}")
            self._prev_behaviour = decision.state
        for alert in alerts:
            if alert.level in (SafetyLevel.WARNING, SafetyLevel.CRITICAL):
                self._log("safety", alert.message, alert.level)

        # --- Scenario evaluation & termination ---
        self._evaluate_scenario(metrics)

        state = SimulationState(
            frame=self.frame,
            sim_time=round(self.sim_time, 2),
            status=self.status,
            scenario_id=self.scenario.id if self.scenario else None,
            scenario_name=self.scenario.name if self.scenario else None,
            ego=self.ego,
            npcs=self.npcs,
            objects=objects,
            sensors=sensor_states,
            automation_level=self.automation_level,
            driving_mode=driving_mode,
            odd=odd,
            driver=driver_status,
            takeover=takeover_req,
            planner=planner_state,
            control=command,
            mrm=mrm_status,
            lane=lane_info,
            alerts=alerts,
            metrics=metrics,
            scenario_result=self.scenario_result,
            messages=self._messages,
        )
        self.logger.record_frame(state)
        return state

    # -------------------------------------------------------------- internals
    def _advance_npcs(self, dt: float) -> None:
        crossing = getattr(self, "_crossing_ids", set())
        updated = []
        for npc in self.npcs:
            if npc.id in crossing:
                # Crossing pedestrian/cyclist: move laterally across the road.
                vy = npc.velocity if npc.velocity > 0 else 1.5
                new_y = npc.y + vy * math.sin(npc.heading if npc.heading else math.pi / 2) * dt
                # Keep the VRU near the carriageway (stop at the far shoulder)
                # instead of walking off to infinity — keeps it in view and is
                # more realistic once it has cleared the road.
                limit = self.road.total_width() / 2.0 + 1.5
                new_y = max(-limit, min(limit, new_y))
                new = npc.model_copy(update=dict(y=new_y))
                updated.append(new)
            elif npc.type in (ObjectType.PEDESTRIAN,) and npc.velocity < 0.1:
                updated.append(npc)  # static pedestrian
            else:
                updated.append(
                    self.npc_controller.step(npc, [self.ego] + self.npcs, self.profile, dt)
                )
        self.npcs = updated

    def _lane_marking_quality(self) -> float:
        base = getattr(self, "_base_lane_quality", 1.0)
        if self._lane_markings_lost:
            base = min(base, 0.2)
        # Rain / fog degrade visible lane markings.
        if self.weather_ctx.weather == Weather.HEAVY_RAIN:
            base *= 0.5
        elif self.weather_ctx.weather in (Weather.RAIN, Weather.FOG, Weather.DUST):
            base *= 0.75
        return round(base, 3)

    def _min_relevant_ttc(self, objects) -> Optional[float]:
        """Minimum TTC over objects in the ego's current/target lane ahead."""

        ttcs: list[float] = []
        for o in objects:
            if o.ttc is None or o.distance <= 0:
                continue
            lateral = abs(o.y - self.ego.y)
            # Same lane, or laterally close enough that a crossing / cutting-in
            # object is on a collision course. Only closing objects yield a TTC,
            # so same-speed adjacent traffic never triggers this.
            if o.lane == self.ego.lane or lateral < self.road.lane_width * 1.3:
                ttcs.append(o.ttc)
        return min(ttcs) if ttcs else None

    def _arbitrate_automation(self, odd) -> None:
        """Decide the active automation level from request + ODD."""

        if self.takeover.control_transferred:
            self.automation_level = AutomationLevel.MANUAL
            return
        if self.requested_automation == AutomationLevel.L3_CONDITIONAL:
            if odd.state in (ODDState.AVAILABLE, ODDState.APPROACHING_BOUNDARY):
                self.automation_level = AutomationLevel.L3_CONDITIONAL
            elif odd.state == ODDState.DEGRADED:
                self.automation_level = AutomationLevel.L2_SUPERVISED
            else:
                self.automation_level = AutomationLevel.L2_SUPERVISED
        else:
            self.automation_level = self.requested_automation

    def _manage_takeover(self, odd) -> None:
        """Raise a takeover request when L3 can no longer be sustained."""

        if self.requested_automation != AutomationLevel.L3_CONDITIONAL:
            return
        if self.takeover.control_transferred or self.takeover.is_mrm:
            return
        # Trigger a takeover when the ODD is lost/degraded and none active yet.
        if odd.state in (ODDState.UNAVAILABLE, ODDState.EXITED, ODDState.DEGRADED):
            reason = odd.reasons[0] if odd.reasons else "ODD unavailable"
            # Map ODD reason to a canonical takeover reason.
            reason = self._map_takeover_reason(odd, reason)
            was_active = self.takeover._build_request().active
            self.takeover.request(reason, self.cfg.takeover.countdown_s)
            if not was_active and self.takeover._build_request().active:
                self.driver.on_takeover_requested()
                self._log("takeover", f"Takeover requested: {reason}", SafetyLevel.WARNING)

    @staticmethod
    def _map_takeover_reason(odd, fallback: str) -> str:
        joined = " ".join(odd.reasons).lower()
        if "lane-marking" in joined or "lane marking" in joined:
            return "Lane markings unavailable"
        if "weather" in joined or "rain" in joined:
            return "Heavy rain"
        if "sensor" in joined:
            return "Sensor blocked"
        if "localization" in joined:
            return "Localization lost"
        if "boundary" in joined or "ending" in joined:
            return "ODD ending"
        return fallback

    def _compute_control(
        self, decision, planner_state, objects, loc, lane_info, min_ttc, mrm_active, dt
    ) -> ControlCommand:
        """Longitudinal (ACC/AEB/MRM) + lateral (lane keep) control fusion."""

        # If manual, no automated actuation (driver drives — modelled as coast).
        if self.automation_level == AutomationLevel.MANUAL and not mrm_active:
            return ControlCommand(target_acceleration=0.0, steering=0.0)

        # MRM overrides longitudinal + target lane.
        if mrm_active:
            if not self.mrm.active:
                in_intersection = False  # straight road model has no intersection
                self.mrm.activate(loc.lane, in_intersection)
                self._log("mrm", f"MRM engaged: {self.mrm.status().strategy}", SafetyLevel.CRITICAL)
            accel, target_lane, hazard, _ = self.mrm.compute(self.ego.velocity, loc.lane)
            steer = self._lateral_command(target_lane, lane_info)
            return ControlCommand(
                target_acceleration=accel,
                steering=steer,
                brake=1.0 if accel < -1.0 else 0.0,
                emergency_brake=self.ego.velocity < 0.5,
            )

        # Longitudinal: ACC to the planner's target speed / lead.
        lead = decision.lead
        acc_accel = self.acc.compute(
            ego_speed=self.ego.velocity,
            target_speed=planner_state.target_speed,
            lead=lead,
            time_gap=self.time_gap,
            dt=dt,
        )
        # Blend with planner's own target accel (take the more conservative).
        target_accel = min(acc_accel, planner_state.target_acceleration)

        # AEB staged intervention.
        aeb_decel, stage = self.aeb.compute(min_ttc)
        emergency_brake = False
        if aeb_decel > 0:
            target_accel = min(target_accel, -aeb_decel)
            emergency_brake = stage == "full"
            if stage in ("partial", "full"):
                self._log("aeb", f"AEB {stage} braking (TTC {min_ttc:.2f}s)", SafetyLevel.CRITICAL)

        # Lateral: keep the (possibly changed) target lane centre.
        steer = self._lateral_command(decision.target_lane, lane_info)

        throttle = max(0.0, target_accel) / self.cfg.vehicle.max_acceleration
        brake = max(0.0, -target_accel) / self.cfg.vehicle.max_braking
        return ControlCommand(
            throttle=round(throttle, 3),
            brake=round(brake, 3),
            steering=round(steer, 4),
            target_acceleration=round(target_accel, 3),
            emergency_brake=emergency_brake,
        )

    def _lateral_command(self, target_lane: int, lane_info) -> float:
        """Steering to track the centre of ``target_lane``."""

        target_y = self.road.lane_center_y(target_lane)
        lateral_offset = self.ego.y - target_y
        return self.lane_keep.compute(
            lateral_offset=lateral_offset,
            heading_error=self.ego.heading,  # lane heading is 0 on straight road
            speed=self.ego.velocity,
        )

    def _apply_control(self, command: ControlCommand, lane_info, dt: float) -> None:
        self.ego = self.dynamics.step(
            self.ego,
            target_accel=command.target_acceleration,
            target_steer=command.steering,
            dt=dt,
        )
        # Update the ego's lane label from its lateral position.
        self.ego = self.ego.model_copy(update=dict(lane=self.road.lane_of(self.ego.y)))

    def _driving_mode(self, odd, takeover_req, command, emergency, sensor_states) -> DrivingMode:
        """Derive the HMI driving mode (colour/state) from the situation."""

        if command.emergency_brake or emergency:
            return DrivingMode.EMERGENCY_INTERVENTION
        if self.takeover.is_mrm:
            return DrivingMode.MINIMUM_RISK_MANOEUVRE
        if takeover_req.active and not self.takeover.control_transferred:
            return DrivingMode.TAKEOVER_REQUESTED
        degraded = any(
            s.health in (SensorHealth.BLOCKED, SensorHealth.FAILED, SensorHealth.DEGRADED)
            for s in sensor_states
        )
        if degraded and self.automation_level != AutomationLevel.MANUAL:
            return DrivingMode.SENSOR_DEGRADED
        if odd.state in (ODDState.UNAVAILABLE, ODDState.EXITED):
            return DrivingMode.SYSTEM_UNAVAILABLE
        mapping = {
            AutomationLevel.MANUAL: DrivingMode.MANUAL,
            AutomationLevel.ADAS: DrivingMode.ADAS_ASSIST,
            AutomationLevel.L2_SUPERVISED: DrivingMode.L2_SUPERVISED,
            AutomationLevel.L3_CONDITIONAL: DrivingMode.L3_CONDITIONAL,
        }
        return mapping[self.automation_level]

    def _evaluate_scenario(self, metrics) -> None:
        """Apply pass/fail criteria and terminate the run when appropriate."""

        if self.scenario is None:
            return
        pc = self.scenario.pass_criteria

        # Immediate fail conditions.
        if metrics.collisions > pc.max_collisions:
            self._finish(ScenarioResult.FAIL, "Collision limit exceeded")
            return
        if pc.min_ttc is not None and metrics.min_ttc is not None and metrics.min_ttc < pc.min_ttc:
            # Only a hard fail if a collision followed; otherwise informational.
            pass
        if (
            pc.max_lane_departures is not None
            and metrics.lane_departures > pc.max_lane_departures
        ):
            self._finish(ScenarioResult.FAIL, "Lane-departure limit exceeded")
            return

        # Time-based completion.
        if self.sim_time >= self.scenario.max_duration_s:
            passed = self._check_pass(metrics)
            self._finish(
                ScenarioResult.PASS if passed else ScenarioResult.FAIL,
                "Scenario duration reached",
            )

    def _check_pass(self, metrics) -> bool:
        pc = self.scenario.pass_criteria
        if metrics.collisions > pc.max_collisions:
            return False
        if pc.require_mrm and not metrics.mrm_completed:
            return False
        if pc.require_takeover_ack and metrics.takeover_response_time is None:
            return False
        if pc.max_lane_departures is not None and metrics.lane_departures > pc.max_lane_departures:
            return False
        return True

    def _finish(self, result: ScenarioResult, reason: str) -> None:
        self.scenario_result = result
        self.status = SimStatus.FINISHED
        self.logger.finish_run(result.value)
        self._log("scenario", f"Scenario {result.value}: {reason}",
                  SafetyLevel.INFO if result == ScenarioResult.PASS else SafetyLevel.WARNING)

    # ------------------------------------------------------------- triggers
    def _process_triggers(self) -> None:
        if self.scenario is None:
            return
        for idx, trig in enumerate(self.scenario.triggers):
            if idx in self._fired_triggers:
                continue
            if self.sim_time >= trig.time:
                self._fired_triggers.add(idx)
                self._apply_action(trig.action, trig.params, trig.description)

    def _apply_action(self, action: str, params: dict, description: str = "") -> None:
        """Execute a trigger/API action by name."""

        desc = description or action
        if action == "inject_fault":
            self.inject_fault(params.get("sensor", "camera"), params.get("mode", "blocked"))
        elif action == "set_weather":
            self.set_weather(Weather(params.get("weather", "rain")))
            self._log("environment", f"Weather -> {params.get('weather')}", SafetyLevel.CAUTION)
        elif action == "lose_lane_markings":
            self._lane_markings_lost = True
            self._log("environment", "Lane markings lost", SafetyLevel.WARNING)
        elif action == "odd_exit":
            self._forced_odd = ODDState.UNAVAILABLE
            self._log("odd", "ODD boundary reached", SafetyLevel.WARNING)
        elif action == "driver_ignore":
            self.driver.set_ignoring(True)
            self._log("driver", "Driver not responding", SafetyLevel.WARNING)
        elif action == "driver_ack":
            self.acknowledge_takeover()
        elif action == "driver_distracted":
            self.driver.set_distracted(params.get("level", 0.8), params.get("phone", False))
        elif action == "request_lane_change":
            self.request_lane_change(params.get("direction", "left"))
        elif action == "cut_in":
            self._spawn_cut_in(params)
        elif action == "pedestrian_cross":
            self._spawn_pedestrian(params)
        elif action == "emergency_vehicle":
            self._spawn_emergency_vehicle(params)
        elif action == "localization_failure":
            self.sensors.inject_failure(SENSOR_NAME_MAP["gnss"], "failed")
            self._log("fault", "Localization failure injected", SafetyLevel.WARNING)
        elif action == "set_target_speed":
            self.target_speed = float(params.get("value", self.target_speed))
        # --- Recovery actions (used by event-duration auto-recovery) ---
        elif action == "clear_fault":
            sensor = params.get("sensor")
            sensor_type = SENSOR_NAME_MAP.get(str(sensor).lower()) if sensor else None
            if sensor_type is None:
                self.sensors.clear_failures()
            elif sensor_type in self.sensors._by_type:
                self.sensors._by_type[sensor_type].clear_failure()
            else:  # GNSS / IMU
                self.sensors.gnss_imu.clear_failure()
            self._log("recovery", f"Sensor recovered: {sensor or 'all'}", SafetyLevel.INFO)
        elif action == "restore_lane_markings":
            self._lane_markings_lost = False
            self._log("recovery", "Lane markings restored", SafetyLevel.INFO)
        elif action == "clear_weather":
            self.set_weather(Weather.CLEAR)
            self._log("recovery", "Weather cleared", SafetyLevel.INFO)
        elif action == "driver_attentive":
            self.driver.reset()
            self._log("recovery", "Driver attentive again", SafetyLevel.INFO)
        elif action == "restore_odd":
            self._forced_odd = None
            self._log("recovery", "ODD restored", SafetyLevel.INFO)
        else:
            self._push(f"Unknown action: {action}")
        if description:
            self._push(desc)

    def _spawn_cut_in(self, params: dict) -> None:
        target_lane = self.ego.lane
        gap = params.get("gap", 12.0)
        new = VehicleState(
            id=params.get("id", f"cutin_{self.frame}"),
            type=ObjectType(params.get("type", "car")),
            x=self.ego.x + gap,
            y=self.road.lane_center_y(min(self.road.num_lanes - 1, target_lane + 1)),
            heading=-0.15,  # angled into the ego lane
            velocity=max(0.0, self.ego.velocity - params.get("delta_v", 4.0)),
            lane=target_lane,
            length=4.5,
            width=1.8,
        )
        # Steer it toward the ego lane centre over the next few frames.
        self.npcs.append(new)
        self._crossing_ids = getattr(self, "_crossing_ids", set())
        self._log("event", "Vehicle cut-in", SafetyLevel.WARNING)

    def _spawn_pedestrian(self, params: dict) -> None:
        distance = params.get("distance", 30.0)
        new = VehicleState(
            id=params.get("id", f"ped_{self.frame}"),
            type=ObjectType.PEDESTRIAN,
            x=self.ego.x + distance,
            y=self.road.right_edge_y() - 1.0,
            heading=math.pi / 2,  # crossing left
            velocity=params.get("speed", 1.5),
            lane=0,
            length=0.5,
            width=0.5,
        )
        self.npcs.append(new)
        self._crossing_ids = getattr(self, "_crossing_ids", set())
        self._crossing_ids.add(new.id)
        self._log("event", "Pedestrian crossing", SafetyLevel.WARNING)

    def _spawn_emergency_vehicle(self, params: dict) -> None:
        new = VehicleState(
            id=params.get("id", f"emv_{self.frame}"),
            type=ObjectType.EMERGENCY_VEHICLE,
            x=self.ego.x - params.get("behind", 60.0),
            y=self.road.lane_center_y(self.ego.lane),
            heading=0.0,
            velocity=self.ego.velocity + params.get("delta_v", 8.0),
            lane=self.ego.lane,
            length=5.5,
            width=2.0,
        )
        self.npcs.append(new)
        self._log("event", "Emergency vehicle approaching", SafetyLevel.WARNING)

    # --------------------------------------------------------------- helpers
    def _push(self, message: str) -> None:
        self._messages.append(message)

    def _log(self, category: str, message: str, level: SafetyLevel = SafetyLevel.INFO) -> None:
        self.logger.log(self.sim_time, self.frame, category, message, level)
        self._push(message)

    def snapshot(self) -> SimulationState:
        """Return the current state without advancing (for pause/initial)."""

        # Build a minimal, consistent snapshot using current module states.
        odd = self.odd.evaluate(
            road_type=self.road.road_type,
            weather=self.weather_ctx.weather,
            lighting=self.weather_ctx.lighting,
            ego_speed=self.ego.velocity,
            traffic_density=self.traffic_density,
            lane_marking_quality=self._lane_marking_quality(),
            localization_confidence=1.0,
            sensors=[],
            distance_to_boundary=None,
            driver_available=True,
            forced_state=self._forced_odd,
        )
        lane_info = self.localizer.update(
            self.sensors.gnss_imu.read(self.ego, self.sim_time), self.ego, self.cfg.sim.dt
        )[1] if self.status != SimStatus.IDLE else _default_lane_info(self.road, self.ego)
        return SimulationState(
            frame=self.frame,
            sim_time=round(self.sim_time, 2),
            status=self.status,
            scenario_id=self.scenario.id if self.scenario else None,
            scenario_name=self.scenario.name if self.scenario else None,
            ego=self.ego,
            npcs=self.npcs,
            objects=[],
            sensors=[],
            automation_level=self.automation_level,
            driving_mode={
                AutomationLevel.MANUAL: DrivingMode.MANUAL,
                AutomationLevel.ADAS: DrivingMode.ADAS_ASSIST,
                AutomationLevel.L2_SUPERVISED: DrivingMode.L2_SUPERVISED,
                AutomationLevel.L3_CONDITIONAL: DrivingMode.L3_CONDITIONAL,
            }.get(self.automation_level, DrivingMode.MANUAL),
            odd=odd,
            driver=self.driver.update(0.0, False),
            takeover=self.takeover._build_request(),
            planner=self.motion.plan(
                self.ego.x, self.ego.velocity,
                self.behaviour.decide(self.ego.lane, [], False, False, False),
                self.target_speed, self.road.speed_limit,
            ),
            control=ControlCommand(),
            mrm=self.mrm.status(),
            lane=_default_lane_info(self.road, self.ego),
            alerts=[],
            metrics=self.metrics.snapshot(),
            scenario_result=self.scenario_result,
            messages=[],
        )


def _type_defaults(t: ObjectType) -> tuple[float, float]:
    """Return default (length, width) for an object type."""

    return {
        ObjectType.CAR: (4.5, 1.8),
        ObjectType.TRUCK: (10.0, 2.5),
        ObjectType.BUS: (12.0, 2.6),
        ObjectType.MOTORCYCLE: (2.0, 0.8),
        ObjectType.AUTO_RICKSHAW: (2.8, 1.4),
        ObjectType.BICYCLE: (1.8, 0.6),
        ObjectType.PEDESTRIAN: (0.5, 0.5),
        ObjectType.ANIMAL: (1.5, 0.6),
        ObjectType.EMERGENCY_VEHICLE: (5.5, 2.0),
        ObjectType.STATIC_OBSTACLE: (2.0, 2.0),
    }.get(t, (4.5, 1.8))


def _default_lane_info(road: Road, ego: VehicleState):
    from ..core.schemas import LaneInfo

    lane = road.lane_of(ego.y)
    return LaneInfo(
        current_lane=lane,
        num_lanes=road.num_lanes,
        lane_width=road.lane_width,
        lane_center_y=road.lane_center_y(lane),
        lateral_offset=round(road.lateral_offset(ego.y, lane), 3),
        heading_error=round(ego.heading, 4),
        speed_limit=road.speed_limit,
    )
