"""Compatibility alias: this module moved to aircraft_tracker.aircraft.providers."""
import sys

from .aircraft import providers as _real

sys.modules[__name__] = _real
