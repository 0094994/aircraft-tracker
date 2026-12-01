import pytest
from aircraft_tracker.geo import (bearing_deg, compass_point, haversine_km, km_to_nm, nm_to_km)


def test_known_distance():
    # London (51.5074,-0.1278) to Paris (48.8566,2.3522) ~ 343.5 km
    assert haversine_km(51.5074, -0.1278, 48.8566, 2.3522) == pytest.approx(343.5, abs=1.0)


def test_zero_distance():
    assert haversine_km(10, 20, 10, 20) == 0


@pytest.mark.parametrize("lat,lon,expected", [(1, 0, 0), (0, 1, 90), (-1, 0, 180), (0, -1, 270)])
def test_bearing_cardinals(lat, lon, expected):
    assert bearing_deg(0, 0, lat, lon) == pytest.approx(expected, abs=0.01)


def test_compass():
    assert [compass_point(d) for d in (0, 45, 90, 180, 270, 359)] == ["N", "NE", "E", "S", "W", "N"]


def test_nm_round_trip():
    assert nm_to_km(km_to_nm(12.3)) == pytest.approx(12.3)


def test_antimeridian():
    d = haversine_km(0, 179.95, 0, -179.95)
    assert d == pytest.approx(11.1, abs=0.2)
    assert bearing_deg(0, 179.95, 0, -179.95) == pytest.approx(90, abs=0.01)