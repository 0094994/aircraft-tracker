"""Compatibility alias: this module moved to aircraft_tracker.aircraft.models."""
import sys

from .aircraft import models as _real

sys.modules[__name__] = _real
