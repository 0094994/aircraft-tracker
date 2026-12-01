import json
from pathlib import Path

from aircraft_tracker.aircraft.providers import Provider, parse_aircraft, parse_response

FIX = Path(__file__).parent / "fixtures" / "sample_point.json"


def test_fixture_parses():
    acs = parse_response(json.loads(FIX.read_text()))
    assert acs and all(a.hex == a.hex.lower() for a in acs)
    assert all(a.callsign is None or a.callsign == a.callsign.strip() for a in acs)


def test_ground_altitude():
    a = parse_aircraft({"hex": "ABC123", "lat": 1, "lon": 2, "alt_baro": "ground"})
    assert a.on_ground and a.altitude_ft == 0 and a.hex == "abc123"


def test_missing_lat_skipped():
    assert parse_aircraft({"hex": "a", "lon": 2}) is None


def test_missing_flight_and_padding():
    assert parse_aircraft({"hex": "a", "lat": 1, "lon": 2}).callsign is None
    assert parse_aircraft({"hex": "a", "lat": 1, "lon": 2, "flight": "BAW1   "}).callsign == "BAW1"


def test_stale_skipped():
    assert parse_aircraft({"hex": "a", "lat": 1, "lon": 2, "seen_pos": 61}) is None


def test_null_ac_and_unknown_fields():
    assert parse_response({"ac": None}) == []
    assert len(parse_response({"ac": [{"hex": "a", "lat": 1, "lon": 2, "weird": {"x": 1}}]})) == 1


def test_bad_record_skips_only_that_aircraft():
    out = parse_response({"ac": [{"hex": "a", "lat": "bad", "lon": 2}, {"hex": "b", "lat": 1, "lon": 2}, 5]})
    assert [a.hex for a in out] == ["b"]


def test_radius_conversion():
    assert Provider.radius_nm(10) == 6 and Provider.radius_nm(0.1) == 1 and Provider.radius_nm(9999) == 250

def test_adsb_fi_url_and_aircraft_key():
    from aircraft_tracker.aircraft.providers import AdsbFi, make_provider
    p = make_provider("adsb.fi")
    assert isinstance(p, AdsbFi)
    assert p.url_for(54.7, -1.2, 6) == "https://opendata.adsb.fi/api/v2/lat/54.7/lon/-1.2/dist/6"
    out = parse_response({"aircraft": [{"hex": "ABC", "lat": 1, "lon": 2, "flight": "X1  "}], "resultCount": 1})
    assert [a.hex for a in out] == ["abc"] and out[0].callsign == "X1"


def test_adsb_lol_url_unchanged():
    from aircraft_tracker.aircraft.providers import AdsbLol
    assert AdsbLol().url_for(1, 2, 6) == "https://api.adsb.lol/v2/point/1/2/6"


class _FailingSession:
    """Raises the kind of error `requests` produces, which quotes the full request URL."""

    def get(self, url, **kw):
        import requests
        raise requests.exceptions.ConnectionError(
            f"HTTPSConnectionPool(host='x.example', port=443): Max retries exceeded with url: "
            f"{url} (Caused by NameResolutionError(\"Failed to resolve 'x.example'\"))")


def test_connection_errors_do_not_leak_home_coordinates():
    import pytest
    from aircraft_tracker.aircraft.providers import AdsbFi, AdsbLol, ProviderError
    for cls in (AdsbFi, AdsbLol):
        with pytest.raises(ProviderError) as exc:
            cls(session=_FailingSession()).fetch(52.123456789, -1.987654321, 10)
        msg = str(exc.value)
        assert "52.1234" not in msg and "1.9876" not in msg
        assert "<lat>" in msg and "<lon>" in msg and "ConnectionError" in msg
        assert exc.value.__suppress_context__  # no chained exception that would print the URL
