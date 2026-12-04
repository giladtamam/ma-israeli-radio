"""
Parsers for the stations' own now-playing feeds.

Each parser turns a feed's JSON into StreamMetadata, or None when the feed has nothing to
show. They hold no state and make no requests, so tests can run them on recorded responses.
"""

from __future__ import annotations

import html
import re
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from urllib.parse import quote
from zoneinfo import ZoneInfo

from music_assistant_models.streamdetails import StreamMetadata

GLZ_BASE: Final = "https://glz.co.il"
GLZ_SCHEDULE_URL: Final = f"{GLZ_BASE}/umbraco/api/playerv2/LiveSchedule"
ECO99_PROGRAM_URL: Final = (
    "https://firestore.googleapis.com/v1/projects/eco-99-production/databases/(default)"
    "/documents/streamed_content/program"
)
FM103_CURRENT_URL: Final = (
    "https://103fm.maariv.co.il/rss/get_Current_Program_for_Live_Brodcust.aspx"
)
FM100_GUIDE_URL: Final = "https://epg-out-s3-bucket-42.s3-eu-west-1.amazonaws.com/100fm_epg.xml"
FM102_HEADER_URL: Final = "https://www.102fm.co.il/api/getHeader"
KOL_BARAMA_AJAX_URL: Final = "https://kol-barama.co.il/wp-admin/admin-ajax.php"
# Kol Chai Music's live channel (id 1) on its own site; its times are Israel time without a zone
KOL_CHAI_MUSIC_LIVE_URL: Final = "https://kcm.fm/Home/LiveJ/1"
KOL_CHAI_MUSIC_STALE: Final = timedelta(minutes=15)
ISRAEL: Final = ZoneInfo("Asia/Jerusalem")
# a song the feed lists this soon is announced early; its show is on air already
GLZ_UPCOMING_GRACE: Final = timedelta(minutes=5)
# what Imperva (glz.co.il) and Cloudflare challenge pages contain
BLOCK_PAGE_MARKERS: Final = (
    "_Incapsula_Resource",
    "Incapsula incident",
    "cf-chl",
    "Just a moment...",
)
# the 100FM guide is one short element; refuse anything that is not
MAX_XML_BYTES: Final = 16_384


def parse_glz(data: Any, station_name: str, now: datetime | None = None) -> StreamMetadata | None:
    """
    Return what a glz.co.il LiveSchedule response says is on air now.

    Galgalatz puts the song in a segment's desc as "Artist - Title" and the show in its title.
    Galei Zahal has no songs: its desc is the presenter. Answers come from a cache, so their
    own time can lag behind; the caller passes the real time.

    :param data: The JSON of the LiveSchedule endpoint.
    :param station_name: The station's name, shown as the album.
    :param now: The time to judge by; the answer's own time when not given.
    """
    if not isinstance(data, dict):
        return None
    now = now or _parse_time(data.get("serverNowUtc")) or datetime.now(UTC)
    segments: list[dict[str, Any]] = data.get("segments") or []
    segment = next((s for s in segments if _segment_covers(s, now)), None)
    if segment is None:
        # between songs the feed lags or runs ahead: show the show, never an ended song
        return _latest_show(segments, now, station_name)
    show = (segment.get("title") or "").strip()
    desc = (segment.get("desc") or "").strip()
    image_url = _glz_image_url(segment.get("image"))
    artist, sep, title = desc.partition(" - ")
    if sep and artist and title:
        return StreamMetadata(
            title=title.strip(),
            artist=artist.strip(),
            album=show or station_name,
            image_url=image_url,
        )
    if not show:
        return None
    return StreamMetadata(
        title=show,
        artist=desc or None,
        album=station_name,
        image_url=image_url,
    )


def parse_eco99(data: Any, station_name: str) -> StreamMetadata | None:
    """
    Return what the Eco99 Firestore program document says is on air now.

    :param data: The JSON of the Firestore REST document.
    :param station_name: The station's name, used when no show is named.
    """
    if not isinstance(data, dict):
        return None
    fields = {key: _firestore_value(value) for key, value in (data.get("fields") or {}).items()}
    song = fields.get("song_name")
    artist = fields.get("artist_name")
    show = fields.get("program_name")
    presenter = fields.get("broadcaster_name")
    image_url = fields.get("image_url")
    if song:
        return StreamMetadata(
            title=song,
            artist=artist,
            album=show or station_name,
            image_url=image_url,
        )
    if show:
        return StreamMetadata(
            title=show,
            artist=f"עם {presenter}" if presenter else None,
            album=station_name,
            image_url=image_url,
        )
    return None


def is_block_page(text: str) -> bool:
    """
    Return whether an answer is a site's bot-protection page instead of its feed.

    The provider never tries to get past such a page; it waits before asking again.

    :param text: The body of the answer.
    """
    head = text[:2048]
    return any(marker in head for marker in BLOCK_PAGE_MARKERS)


def parse_fm103(data: Any, station_name: str) -> StreamMetadata | None:
    """
    Return the programme on air from 103FM's current-programme feed.

    :param data: The JSON of the feed (served as text/html).
    :param station_name: The station's name, shown as the album.
    """
    if not isinstance(data, dict):
        return None
    show = _text(data.get("Program_Title"))
    if not show:
        return None
    return StreamMetadata(title=show, album=station_name, image_url=_text(data.get("Program_Pict")))


def parse_fm100(xml: str, station_name: str) -> StreamMetadata | None:
    """
    Return what 100FM's guide says is on air.

    The guide is a single <track>: during a song its name is the song and its artist is set;
    otherwise its name is the programme and desc a subtitle. Its few flat fields are read with
    a pattern rather than an XML parser, which untrusted XML could attack.

    :param xml: The text of the guide.
    :param station_name: The station's name, shown as the album.
    """
    if len(xml) > MAX_XML_BYTES:
        return None
    name = _xml_field(xml, "name")
    if not name:
        return None
    artist = _xml_field(xml, "artist")
    desc = _xml_field(xml, "desc")
    image_url = _xml_field(xml, "image")
    if artist:
        return StreamMetadata(
            title=name, artist=artist, album=desc or station_name, image_url=image_url
        )
    return StreamMetadata(title=name, artist=desc, album=station_name, image_url=image_url)


def parse_fm102(data: Any, station_name: str) -> StreamMetadata | None:
    """
    Return the show on air from 102FM's page header data.

    :param data: The JSON of the getHeader endpoint.
    :param station_name: The station's name, shown as the album.
    """
    show = _dig(data, "data", "bottom", "current_show")
    if not isinstance(show, dict):
        return None
    presenter = _text(show.get("broadcaster_name"))
    title = _text(show.get("show_title")) or presenter
    if not title:
        return None
    return StreamMetadata(
        title=title,
        artist=presenter if presenter != title else None,
        album=station_name,
        image_url=_text(show.get("img_url")),
    )


def parse_kol_barama(data: Any, station_name: str) -> StreamMetadata | None:
    """
    Return the broadcast Kol Barama's list marks as on air.

    :param data: The JSON list of the get_list_broadcast action.
    :param station_name: The station's name, shown as the album.
    """
    if not isinstance(data, list):
        return None
    now = next((b for b in data if isinstance(b, dict) and b.get("is_broadcast_now")), None)
    if now is None:
        return None
    title = _text(now.get("title"))
    if not title:
        return None
    return StreamMetadata(
        title=title,
        artist=_text(now.get("broadcaster")),
        album=station_name,
        # the feed sends false for a broadcaster without a picture
        image_url=_text(now.get("broadcaster_images")),
    )


def parse_kol_chai_music(data: Any, station_name: str, now: datetime) -> StreamMetadata | None:
    """
    Return the song Kol Chai Music's live feed names, unless it is stale.

    The feed gives one line such as "title - artist", in no fixed order, so it is shown whole.

    :param data: The JSON of the LiveJ endpoint.
    :param station_name: The station's name, shown as the album.
    :param now: The current time, aware.
    """
    item = _dig(data, "item")
    playing = _text(_dig(item, "playing"))
    if not playing:
        return None
    try:
        started = datetime.fromisoformat(str(item.get("playing_date"))).replace(tzinfo=ISRAEL)
    except ValueError:
        return None
    if now - started > KOL_CHAI_MUSIC_STALE:
        return None
    return StreamMetadata(title=playing, album=station_name)


def _dig(data: Any, *keys: str) -> Any:
    """Return the value under nested keys, or None when any level is missing or not a dict."""
    for key in keys:
        if not isinstance(data, dict):
            return None
        data = data.get(key)
    return data


def _xml_field(xml: str, tag: str) -> str | None:
    """Return the text of a flat element such as <name>…</name>; None when empty or absent."""
    match = re.search(rf"<{tag}>(.*?)</{tag}>", xml, re.DOTALL)
    return _text(match.group(1)) if match else None


def _text(value: Any) -> str | None:
    """Return a feed value as clean text, with HTML entities decoded, or None when empty."""
    if not isinstance(value, str):
        return None
    return html.unescape(value).strip() or None


def _latest_show(
    segments: list[dict[str, Any]], now: datetime, station_name: str
) -> StreamMetadata | None:
    """
    Return the show of the segment closest to now, without its song.

    That is the one that started last, or else one about to start: its show is on air already.
    """
    timed = [(start, s) for s in segments if (start := _parse_time(s.get("startsUtc")))]
    started = [item for item in timed if item[0] <= now]
    upcoming = [item for item in timed if now < item[0] <= now + GLZ_UPCOMING_GRACE]
    if started:
        _, latest = max(started, key=lambda item: item[0])
    elif upcoming:
        _, latest = min(upcoming, key=lambda item: item[0])
    else:
        return None
    show = (latest.get("title") or "").strip()
    if not show:
        return None
    return StreamMetadata(
        title=show, album=station_name, image_url=_glz_image_url(latest.get("image"))
    )


def _segment_covers(segment: dict[str, Any], now: datetime) -> bool:
    """Return whether a segment is on air at now; an open end means it still is."""
    start = _parse_time(segment.get("startsUtc"))
    end = _parse_time(segment.get("endsUtc"))
    if start is None or start > now:
        return False
    return end is None or now < end


def _parse_time(value: Any) -> datetime | None:
    """Return a UTC datetime from an ISO 8601 string, or None."""
    if not isinstance(value, str) or not value:
        return None
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def _glz_image_url(path: Any) -> str | None:
    """Return an absolute, percent-encoded address for a glz.co.il image path."""
    if not isinstance(path, str) or not path:
        return None
    if path.startswith("http"):
        return path
    # the paths hold Hebrew file names; players need them encoded
    return GLZ_BASE + quote(path, safe="/?=&")


def _firestore_value(value: Any) -> str | None:
    """Return the text of a Firestore REST value, or None for anything else."""
    if isinstance(value, dict):
        text = value.get("stringValue")
        if isinstance(text, str) and text.strip():
            return text.strip()
    return None
