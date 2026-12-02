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
