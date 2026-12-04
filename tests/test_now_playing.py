"""Tests of the now-playing parsers, on responses recorded from the stations' feeds."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from israeli_radio.now_playing import (
    is_block_page,
    parse_eco99,
    parse_fm100,
    parse_fm102,
    parse_fm103,
    parse_glz,
    parse_kol_barama,
    parse_kol_chai_music,
)

FIXTURES = Path(__file__).parent / "fixtures"


def _fixture(name: str) -> Any:
    """Return a recorded JSON feed response."""
    return json.loads(_text(name))


def _text(name: str) -> str:
    """Return a recorded feed response as text."""
    return (FIXTURES / name).read_text(encoding="utf-8")


def test_fm103_shows_the_programme_and_its_picture() -> None:
    """103FM's feed names the programme on air."""
    metadata = parse_fm103(_fixture("fm103_current.json"), "103FM")

    assert metadata is not None
    assert metadata.title == "חדשות 12"
    assert metadata.album == "103FM"
    assert metadata.image_url == "https://103fm.maariv.co.il/download/programs/imgNew_144.jpg"


def test_fm100_shows_the_programme_when_no_song_is_named() -> None:
    """Between songs 100FM's guide names the block, with its subtitle."""
    metadata = parse_fm100(_text("fm100_epg.xml"), "Radios 100FM")

    assert metadata is not None
    assert metadata.title == "HAPPY HOUR"
    assert metadata.artist == "בחירות שירים של המאזינים"
    assert metadata.album == "Radios 100FM"
    # the guide sends a blank image
    assert metadata.image_url is None


def test_fm100_shows_the_song_when_an_artist_is_named() -> None:
    """During a song 100FM's guide holds the song and its artist."""
    xml = _text("fm100_epg.xml").replace(
        "<name>HAPPY HOUR</name><artist />",
        "<name>Feel It Still</name><artist>Portugal. The Man</artist>",
    )

    metadata = parse_fm100(xml, "Radios 100FM")

    assert metadata is not None
    assert metadata.title == "Feel It Still"
    assert metadata.artist == "Portugal. The Man"


def test_fm100_shows_nothing_for_a_broken_guide() -> None:
    """A guide that is not XML shows nothing instead of failing playback."""
    assert parse_fm100("<track><name>", "Radios 100FM") is None


def test_fm102_shows_the_programme_and_presenter() -> None:
    """102FM's header names the show on air, with HTML entities decoded."""
    metadata = parse_fm102(_fixture("fm102_header.json"), "Tel Aviv 102FM")

    assert metadata is not None
    geresh = "\N{HEBREW PUNCTUATION GERESH}"
    assert metadata.title == f'משפחה ושות{geresh} עם עו"ד אור גל-און'
    assert metadata.artist == "אור גל-און"
    assert metadata.image_url is not None
    assert metadata.image_url.startswith("https://cms.102fm.co.il/")


def test_kol_barama_shows_the_broadcast_marked_as_now() -> None:
    """Kol Barama's list marks the broadcast on air."""
    metadata = parse_kol_barama(_fixture("kol_barama_broadcasts.json"), "Kol Barama")

    assert metadata is not None
    assert metadata.title == "המהדורה המרכזית"
    assert metadata.artist == "יעקב גרודקה"
    # this broadcaster has no picture: the feed sends false
    assert metadata.image_url is None


def test_kol_barama_shows_nothing_when_no_broadcast_is_now() -> None:
    """Without a broadcast marked as now there is nothing to show."""
    data = _fixture("kol_barama_broadcasts.json")
    for item in data:
        item["is_broadcast_now"] = False

    assert parse_kol_barama(data, "Kol Barama") is None


def test_galgalatz_shows_the_song_and_the_show() -> None:
    """Galgalatz's segment holds 'Artist - Title' and the show's name."""
    metadata = parse_glz(_fixture("glz_galgalatz.json"), "Galgalatz גלגלצ")

    assert metadata is not None
    assert metadata.artist == "נוער שוליים"
    assert metadata.title == "ענוג"
    assert metadata.album == "רואי שריקי"
    assert metadata.image_url is not None
    assert metadata.image_url.startswith("https://glz.co.il/media/")
    # the Hebrew file name is percent-encoded so players can load it
    assert "רואי" not in metadata.image_url


def test_galei_zahal_shows_the_programme_and_presenter() -> None:
    """Galei Zahal has no songs, so the programme on air is shown with its presenter."""
    metadata = parse_glz(_fixture("glz_galei_zahal.json"), "Galei Zahal גלי צה״ל")

    assert metadata is not None
    assert metadata.title.startswith("טלי ליפקין-שחק")
    assert metadata.artist == "עידית שפרן גיטלמן"
    assert metadata.album == "Galei Zahal גלי צה״ל"


def test_galgalatz_falls_back_to_the_show_when_the_song_has_ended() -> None:
    """When the feed has no segment for now yet, the latest show is shown, not an old song."""
    data = _fixture("glz_galgalatz.json")
    data["segments"][0]["endsUtc"] = "2026-12-02T17:50:00Z"

    metadata = parse_glz(data, "Galgalatz גלגלצ")

    assert metadata is not None
    assert metadata.title == "רואי שריקי"
    assert metadata.artist is None
    assert metadata.album == "Galgalatz גלגלצ"


def test_galgalatz_shows_the_show_when_its_song_has_not_started_yet() -> None:
    """A cached answer can list only a song that starts later; its show is on air already."""
    data = _fixture("glz_galgalatz.json")
    data["serverNowUtc"] = "2026-12-02T17:48:00Z"

    metadata = parse_glz(data, "Galgalatz גלגלצ")

    assert metadata is not None
    assert metadata.title == "רואי שריקי"
    assert metadata.artist is None


def test_glz_judges_now_by_the_given_clock_not_the_cached_answer() -> None:
    """The feed's own time can be stale; the caller's clock decides what is on air."""
    data = _fixture("glz_galgalatz.json")
    data["serverNowUtc"] = "2026-12-02T17:48:00Z"

    metadata = parse_glz(data, "Galgalatz גלגלצ", now=datetime(2026, 12, 2, 17, 52, tzinfo=UTC))

    assert metadata is not None
    assert metadata.title == "ענוג"


def test_glz_shows_nothing_when_no_segment_is_on_air() -> None:
    """A schedule whose segments all lie in the future has nothing on air."""
    data = _fixture("glz_galei_zahal.json")
    data["serverNowUtc"] = "2000-01-01T00:00:00Z"

    assert parse_glz(data, "Galei Zahal") is None


def test_eco99_shows_the_song_and_the_show() -> None:
    """Eco99's program document holds the song, its artist and the show."""
    metadata = parse_eco99(_fixture("eco99_program.json"), "Eco99FM אקו 99")

    assert metadata is not None
    assert metadata.title == "מרפקים"
    assert metadata.artist == "טונה"
    assert metadata.album == "מוזיקה מעולה כל היום"


def test_eco99_shows_the_show_and_presenter_between_songs() -> None:
    """Without a song the show is shown, with its presenter."""
    data = _fixture("eco99_program.json")
    del data["fields"]["song_name"]

    metadata = parse_eco99(data, "Eco99FM אקו 99")

    assert metadata is not None
    assert metadata.title == "מוזיקה מעולה כל היום"
    assert metadata.artist == "עם רוני אבן"


def test_every_parser_shows_nothing_for_an_unexpected_answer() -> None:
    """A feed that answers with something else shows nothing instead of failing playback."""
    for parse in (parse_glz, parse_eco99, parse_fm103, parse_fm102, parse_kol_barama):
        assert parse(None, "Station") is None
        assert parse("<html>maintenance</html>", "Station") is None


def test_a_bot_protection_page_is_recognised() -> None:
    """glz.co.il sometimes answers with an Imperva page instead of its JSON."""
    page = '<html>\r\n<head>\r\n<META NAME="robots" CONTENT="noindex,nofollow">\r\n<script src="/_Incapsula_Resource?SWJIYLWA=5074a744e2e3d891814e9a2dace20bd4,719d34d31c8e3a6e6fffd425f7e032f3">'

    assert is_block_page(page)
    assert not is_block_page(_text("glz_galgalatz.json"))
    assert not is_block_page(_text("fm100_epg.xml"))


def test_kol_chai_music_shows_the_song_on_air() -> None:
    """Kol Chai Music's live feed names the song it plays, as one line."""
    now = datetime(2026, 12, 4, 14, 27, tzinfo=ZoneInfo("Asia/Jerusalem"))

    metadata = parse_kol_chai_music(_fixture("kol_chai_music_live.json"), "Kol Chai Music", now)

    assert metadata is not None
    assert metadata.title == "אהבת תורה - קאבר - להקת מזמור שיר"
    assert metadata.album == "Kol Chai Music"


def test_kol_chai_music_shows_nothing_for_a_stale_song() -> None:
    """A song the feed reported long ago is no longer playing, so nothing is shown."""
    later = datetime(2026, 12, 4, 15, 0, tzinfo=ZoneInfo("Asia/Jerusalem"))

    assert (
        parse_kol_chai_music(_fixture("kol_chai_music_live.json"), "Kol Chai Music", later) is None
    )


def test_kol_chai_music_ignores_an_answer_without_a_song() -> None:
    """A failed or empty answer gives nothing rather than an error."""
    now = datetime(2026, 12, 4, 14, 27, tzinfo=ZoneInfo("Asia/Jerusalem"))

    assert parse_kol_chai_music({"status": 0}, "Kol Chai Music", now) is None
    assert parse_kol_chai_music("<html>", "Kol Chai Music", now) is None
