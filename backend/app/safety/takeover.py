"""Level 3 takeover (transition-demand) state machine.

Drives the full workflow: automation active -> takeover preparation ->
requested -> countdown -> either driver acknowledged (control transferred) or
driver not responding -> minimum-risk manoeuvre -> vehicle stopped. It emits a
:class:`TakeoverRequest` describing reason, severity, remaining time and the
multi-modal alerts (visual/audio/haptic) required by section 10.
"""

from __future__ import annotations

from ..core.config import TakeoverParams
from ..core.enums import SafetyLevel, TakeoverState
from ..core.schemas import TakeoverRequest


# Human-readable suggested actions per takeover reason.
_SUGGESTED_ACTION = {
    "Lane markings unavailable": "Take the wheel and keep your lane",
    "Heavy rain": "Take over — reduced sensor visibility",
    "Sensor blocked": "Take over — a sensor is obstructed",
    "Localization lost": "Take over — position uncertain",
    "Construction zone": "Take over — construction ahead",
    "ODD ending": "Take over — automated zone ending",
    "Unsupported intersection": "Take over — complex intersection",
    "Emergency vehicle": "Take over — emergency vehicle approaching",
    "System fault": "Take over immediately — system fault",
    "Driver not available": "Return attention to driving now",
}


class TakeoverStateMachine:
    """Manages the L3 transition demand and its countdown."""

    def __init__(self, params: TakeoverParams) -> None:
        self.p = params
        self.state = TakeoverState.AUTOMATION_ACTIVE
        self._reason: str | None = None
        self._remaining = 0.0
        self._preparing = False
        self._acknowledged = False
        self._response_time: float | None = None
        self._time_in_request = 0.0

    def reset(self) -> None:
        self.state = TakeoverState.AUTOMATION_ACTIVE
        self._reason = None
        self._remaining = 0.0
        self._preparing = False
        self._acknowledged = False
        self._response_time = None
        self._time_in_request = 0.0

    @property
    def response_time(self) -> float | None:
        return self._response_time

    @property
    def is_mrm(self) -> bool:
        return self.state in (
            TakeoverState.MINIMUM_RISK_MANOEUVRE,
            TakeoverState.VEHICLE_STOPPED,
        )

    @property
    def control_transferred(self) -> bool:
        return self.state == TakeoverState.MANUAL_CONTROL_TRANSFERRED

    def request(self, reason: str, countdown_s: float | None = None) -> None:
        """Begin a takeover request if one is not already in progress."""

        if self.state in (
            TakeoverState.AUTOMATION_ACTIVE,
            TakeoverState.AUTOMATION_READY,
            TakeoverState.DRIVER_MONITORING,
        ):
            self._reason = reason
            self._remaining = countdown_s if countdown_s is not None else self.p.countdown_s
            self.state = TakeoverState.TAKEOVER_REQUESTED
            self._time_in_request = 0.0
            self._acknowledged = False

    def acknowledge(self) -> None:
        """Driver has acknowledged; hand control back to manual."""

        if self.state in (
            TakeoverState.TAKEOVER_REQUESTED,
            TakeoverState.TAKEOVER_COUNTDOWN,
        ):
            self._acknowledged = True
            self._response_time = self._time_in_request
            self.state = TakeoverState.DRIVER_ACKNOWLEDGED

    def update(self, dt: float, driver_acknowledged: bool) -> TakeoverRequest:
        """Advance the state machine one tick.

        ``driver_acknowledged`` is the DMS signal that the driver has taken
        over. Returns the current :class:`TakeoverRequest`.
        """

        if self.state in (
            TakeoverState.TAKEOVER_REQUESTED,
            TakeoverState.TAKEOVER_COUNTDOWN,
        ):
            self._time_in_request += dt
            self._remaining = max(0.0, self._remaining - dt)
            self.state = TakeoverState.TAKEOVER_COUNTDOWN

            if driver_acknowledged and self._response_time is None:
                self._acknowledged = True
                self._response_time = self._time_in_request
                self.state = TakeoverState.DRIVER_ACKNOWLEDGED
            elif self._remaining <= 0.0:
                self.state = TakeoverState.DRIVER_NOT_RESPONDING

        elif self.state == TakeoverState.DRIVER_ACKNOWLEDGED:
            # Brief hand-over, then manual control is fully transferred.
            self.state = TakeoverState.MANUAL_CONTROL_TRANSFERRED

        elif self.state == TakeoverState.DRIVER_NOT_RESPONDING:
            self.state = TakeoverState.MINIMUM_RISK_MANOEUVRE

        return self._build_request()

    def notify_stopped(self) -> None:
        """Called by the MRM planner once the vehicle is safely stopped."""

        if self.state == TakeoverState.MINIMUM_RISK_MANOEUVRE:
            self.state = TakeoverState.VEHICLE_STOPPED

    def _severity(self) -> SafetyLevel:
        if self.state == TakeoverState.MINIMUM_RISK_MANOEUVRE:
            return SafetyLevel.CRITICAL
        if self.state == TakeoverState.TAKEOVER_COUNTDOWN:
            if self._remaining <= self.p.escalate_at_s:
                return SafetyLevel.CRITICAL
            return SafetyLevel.WARNING
        if self.state == TakeoverState.TAKEOVER_REQUESTED:
            return SafetyLevel.WARNING
        return SafetyLevel.INFO

    def _build_request(self) -> TakeoverRequest:
        active = self.state in (
            TakeoverState.TAKEOVER_REQUESTED,
            TakeoverState.TAKEOVER_COUNTDOWN,
            TakeoverState.DRIVER_NOT_RESPONDING,
            TakeoverState.MINIMUM_RISK_MANOEUVRE,
        )
        escalated = (
            self.state == TakeoverState.TAKEOVER_COUNTDOWN
            and self._remaining <= self.p.escalate_at_s
        ) or self.state in (
            TakeoverState.DRIVER_NOT_RESPONDING,
            TakeoverState.MINIMUM_RISK_MANOEUVRE,
        )
        return TakeoverRequest(
            active=active,
            state=self.state,
            reason=self._reason if active else None,
            severity=self._severity(),
            remaining_s=round(self._remaining, 1),
            total_s=self.p.countdown_s,
            visual_alert=active,
            audio_alert=active,
            haptic_alert=escalated,
            suggested_action=_SUGGESTED_ACTION.get(self._reason or "", "Take the wheel")
            if active
            else None,
            driver_acknowledged=self._acknowledged,
        )
