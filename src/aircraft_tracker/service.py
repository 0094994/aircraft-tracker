"""Compatibility alias: this module moved to aircraft_tracker.aircraft.service."""
import sys

from .aircraft import service as _real

sys.modules[__name__] = _real
