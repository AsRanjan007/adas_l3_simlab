"""Tests for takeover state machine, MRM, driver monitoring, safety supervisor."""

from __future__ import annotations

from app.core.config import SafetyParams, TakeoverParams
from app.core.enums import ODDState, SafetyLevel, TakeoverState
from app.core.schemas import ControlCommand, ODDStatus
from app.driver_monitoring.driver_monitor import DriverMonitor
from app.safety.mrm import MRMPlanner
from app.safety.supervisor import SafetySupervisor
from app.safety.takeover import TakeoverStateMachine
from app.simulation.road import Road


def test_takeover_request_starts_countdown():
    tk = TakeoverStateMachine(TakeoverParams(countdown_s=10.0))
    tk.request("Lane markings unavailable")
    req = tk.update(0.1, driver_acknowledged=False)
    assert req.active
    assert req.state == TakeoverState.TAKEOVER_COUNTDOWN
    assert req.reason == "Lane markings unavailable"
    assert req.remaining_s < 10.0


def test_takeover_acknowledged_transfers_control():
    tk = TakeoverStateMachine(TakeoverParams(countdown_s=10.0))
    tk.request("ODD ending")
    tk.update(0.1, driver_acknowledged=False)
    tk.update(0.1, driver_acknowledged=True)  # driver responds
    tk.update(0.1, driver_acknowledged=True)  # -> transferred
    assert tk.control_transferred
    assert tk.response_time is not None


def test_takeover_ignored_leads_to_mrm():
    tk = TakeoverStateMachine(TakeoverParams(countdown_s=1.0))
    tk.request("System fault")
    for _ in range(40):
        tk.update(0.1, driver_acknowledged=False)
    assert tk.is_mrm


def test_takeover_escalates_haptic():
    tk = TakeoverStateMachine(TakeoverParams(countdown_s=5.0, escalate_at_s=4.0))
    tk.request("Sensor blocked")
    # Advance past the escalation threshold.
    req = None
    for _ in range(20):
        req = tk.update(0.1, driver_acknowledged=False)
    assert req.haptic_alert is True
    assert req.severity == SafetyLevel.CRITICAL


def test_driver_monitor_acknowledges_when_attentive():
    dm = DriverMonitor(responsiveness=1.0, attentive=True)
    dm.on_takeover_requested()
    for _ in range(30):
        dm.update(0.1, takeover_active=True)
    assert dm.acknowledged


def test_driver_monitor_ignoring_never_acknowledges():
    dm = DriverMonitor()
    dm.set_ignoring(True)
    dm.on_takeover_requested()
    for _ in range(60):
        status = dm.update(0.1, takeover_active=True)
    assert not dm.acknowledged
    assert status.availability < 0.3


def test_mrm_selects_strategy_and_stops():
    mrm = MRMPlanner(Road(num_lanes=3))
    mrm.activate(current_lane=2, in_intersection=False)
    assert mrm.active
    assert mrm.status().strategy is not None
    # Drive the speed to zero; MRM should mark completion.
    accel, lane, hazard, status = mrm.compute(ego_speed=0.1, current_lane=0)
    assert hazard is True
    assert status.completed


def test_safety_supervisor_forces_emergency_brake_on_low_ttc():
    sup = SafetySupervisor(SafetyParams(min_ttc=1.0))
    odd = ODDStatus(state=ODDState.AVAILABLE)
    cmd, alerts = sup.arbitrate(
        command=ControlCommand(throttle=0.5, target_acceleration=2.0),
        objects=[], sensors=[], odd=odd, driver_available=True,
        min_ttc=0.5, perception_confidence=1.0, sim_time=1.0,
    )
    assert cmd.emergency_brake
    assert cmd.overridden_by_safety
    assert any(a.level == SafetyLevel.CRITICAL for a in alerts)


def test_safety_supervisor_clamps_acceleration():
    sup = SafetySupervisor(SafetyParams(max_accel_cmd=3.0, min_ttc=0.0))
    odd = ODDStatus(state=ODDState.AVAILABLE)
    cmd, _ = sup.arbitrate(
        command=ControlCommand(target_acceleration=99.0),
        objects=[], sensors=[], odd=odd, driver_available=True,
        min_ttc=None, perception_confidence=1.0, sim_time=1.0,
    )
    assert cmd.target_acceleration <= 3.0


def test_watchdog_timeout_triggers_safe_stop():
    import time as _time

    sup = SafetySupervisor(SafetyParams(module_timeout_s=0.0))
    _time.sleep(0.01)  # let the watchdog expire
    odd = ODDStatus(state=ODDState.AVAILABLE)
    cmd, alerts = sup.arbitrate(
        command=ControlCommand(target_acceleration=0.0),
        objects=[], sensors=[], odd=odd, driver_available=True,
        min_ttc=None, perception_confidence=1.0, sim_time=1.0,
    )
    assert cmd.emergency_brake
    assert any("Watchdog" in a.message for a in alerts)
