"""Driver monitoring system (DMS).

Simulates a driver-facing camera estimating attentiveness, drowsiness,
distraction, phone use and — most importantly for L3 — takeover readiness.
The driver has a configurable behaviour profile and can be commanded to
"respond" (acknowledge a takeover) or "ignore" it via scenario triggers.
"""

from __future__ import annotations

from ..core.enums import DriverState
from ..core.schemas import DriverStatus


class DriverMonitor:
    """Models the driver's availability and readiness to take over.

    ``responsiveness`` (0..1) governs how quickly and reliably the simulated
    driver reacts to a takeover request. ``attentive`` toggles the baseline
    state. A scenario can call :meth:`set_ignoring` to model a non-responding
    driver, or :meth:`acknowledge` to model a prompt takeover.
    """

    def __init__(self, responsiveness: float = 0.9, attentive: bool = True) -> None:
        self.responsiveness = responsiveness
        self._attentive = attentive
        self._distraction = 0.0
        self._drowsiness = 0.0
        self._phone = False
        self._ignoring = False
        self._acknowledged = False
        self._ack_delay_s = 0.0
        self._elapsed_since_request = 0.0

    def reset(self, responsiveness: float = 0.9, attentive: bool = True) -> None:
        self.__init__(responsiveness, attentive)

    def set_distracted(self, distraction: float, phone: bool = False) -> None:
        self._attentive = False
        self._distraction = max(0.0, min(1.0, distraction))
        self._phone = phone

    def set_drowsy(self, drowsiness: float) -> None:
        self._attentive = False
        self._drowsiness = max(0.0, min(1.0, drowsiness))

    def set_ignoring(self, ignoring: bool) -> None:
        """Model a driver who will not respond to takeover requests."""

        self._ignoring = ignoring
        if ignoring:
            self._attentive = False
            self._distraction = max(self._distraction, 0.8)

    def acknowledge(self) -> None:
        """Driver acknowledges the takeover request (hands/eyes back)."""

        self._acknowledged = True
        self._ignoring = False
        self._attentive = True
        self._distraction = 0.0
        self._drowsiness = 0.0
        self._phone = False

    @property
    def acknowledged(self) -> bool:
        return self._acknowledged

    def on_takeover_requested(self) -> None:
        """Called when a takeover request first becomes active."""

        self._elapsed_since_request = 0.0
        self._acknowledged = False
        if not self._ignoring:
            # An attentive driver reacts within ~0.5-2.5 s scaled by responsiveness.
            self._ack_delay_s = 2.5 * (1.0 - self.responsiveness) + 0.5

    def update(self, dt: float, takeover_active: bool) -> DriverStatus:
        """Advance the driver model and return the current status."""

        if takeover_active and not self._ignoring and not self._acknowledged:
            self._elapsed_since_request += dt
            if self._elapsed_since_request >= self._ack_delay_s:
                self.acknowledge()

        # Classify the driver state.
        if self._ignoring:
            state = DriverState.UNAVAILABLE
        elif self._drowsiness > 0.5:
            state = DriverState.DROWSY
        elif self._phone or self._distraction > 0.5:
            state = DriverState.DISTRACTED
        elif not self._attentive:
            state = DriverState.HANDS_OFF
        else:
            state = DriverState.ATTENTIVE

        eyes_on_road = state == DriverState.ATTENTIVE
        hands_on_wheel = state in (DriverState.ATTENTIVE, DriverState.HANDS_OFF) and (
            not self._ignoring
        )

        availability = 1.0
        availability -= 0.6 * self._distraction
        availability -= 0.6 * self._drowsiness
        if self._ignoring:
            availability = 0.05
        availability = max(0.0, min(1.0, availability))

        readiness_s = (1.0 - availability) * 5.0

        return DriverStatus(
            state=state,
            eyes_on_road=eyes_on_road,
            hands_on_wheel=hands_on_wheel,
            drowsiness=round(self._drowsiness, 2),
            distraction=round(self._distraction, 2),
            phone_use=self._phone,
            availability=round(availability, 2),
            takeover_readiness_s=round(readiness_s, 1),
        )
