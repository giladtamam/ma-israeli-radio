"""Tests of the station list."""

from urllib.parse import unquote

from israeli_radio.stations import STATIONS


def test_no_station_uses_a_white_logo() -> None:
    """White logos vanish on Music Assistant's light background, so none is used."""
    white = [
        s.station_id
        for s in STATIONS
        if s.logo_url and any(word in unquote(s.logo_url) for word in ("white", "לבן"))
    ]

    assert white == []


def test_station_ids_are_unique() -> None:
    """Each station has its own id, which Music Assistant keeps in its library."""
    ids = [s.station_id for s in STATIONS]

    assert len(ids) == len(set(ids))


def test_regional_stations_are_found_by_their_hebrew_names() -> None:
    """The regional stations and KAN Reka are offered, and a Hebrew search finds each one."""
    queries = {
        "רדיו ירושלים": "jerusalem_101",
        "רדיו חיפה": "radio_haifa",
        "רדיו דרום": "radio_darom",
        "לב המדינה": "lev_hamedina",
        "גלי ישראל": "galei_israel",
        "קול רגע": "kol_rega",
        "אמצע הדרך": "emtza_haderech",
        "נהריה": "radio_nahariya",
        "רדיו צפון": "radio_tzafon",
        "רקע": "kan_reka",
    }

    found = {query: [s.station_id for s in STATIONS if s.matches(query)] for query in queries}

    assert found == {query: [station_id] for query, station_id in queries.items()}
