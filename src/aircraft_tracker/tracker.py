"""Compatibility alias: this module moved to aircraft_tracker.aircraft.tracker."""
import sys

from .aircraft import tracker as _real

sys.modules[__name__] = _real
