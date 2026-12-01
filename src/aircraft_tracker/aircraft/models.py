from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class Aircraft:
    hex: str
    lat: float
    lon: float
    callsign: Optional[str] = None
    registration: Optional[str] = None
    type_code: Optional[str] = None
    altitude_ft: Optional[float] = None
    on_ground: bool = False
    ground_speed_kt: Optional[float] = None
    track: Optional[float] = None
    seen_pos: Optional[float] = None
    api_dst_nm: Optional[float] = None
    api_dir: Optional[float] = None


@dataclass
class AircraftAlert:
    aircraft: Aircraft
    distance_km: float
    bearing_deg: float
    compass: str
    radius_km: float
    map_url: str
    timestamp: str  # ISO 8601

Alert = AircraftAlert  # short alias used by the tracker and notifiers
