"""
The Israeli stations this provider offers.

Stream addresses were tested from Israel on 2 December 2026; see
docs/phase-0-findings.md. Logos are fetched from each station's own site at runtime, never
copied into this repository.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class NowPlayingSource(StrEnum):
    """Where a station's current song or show comes from."""

    # glz.co.il LiveSchedule feed (Galgalatz and Galei Zahal)
    GLZ = "glz"
    # the Eco99 site's public Firestore document
    ECO99 = "eco99"
    # 103FM's current-programme feed
    FM103 = "fm103"
    # 100FM's guide on S3, with the song during music blocks
    FM100 = "fm100"
    # 102FM's page header data
    FM102 = "fm102"
    # Kol Barama's WordPress broadcast list
    KOL_BARAMA = "kol_barama"


@dataclass(frozen=True, slots=True)
class Station:
    """One live station."""

    station_id: str
    name: str
    name_he: str
    stream_url: str
    logo_url: str | None = None
    now_playing: NowPlayingSource | None = None
    # the station's id in its now-playing feed, such as a glz.co.il rootId
    now_playing_id: str | None = None
    # True for AAC streams; the rest are MP3 (tested on 2 December 2026)
    aac: bool = False
    # extra words a search should match, such as frequencies or old names
    aliases: tuple[str, ...] = field(default_factory=tuple)

    @property
    def display_name(self) -> str:
        """Return the name shown in Music Assistant, in English and Hebrew."""
        if self.name == self.name_he:
            return self.name
        return f"{self.name} {self.name_he}"

    def matches(self, query: str) -> bool:
        """
        Return whether a search query matches this station.

        :param query: The text the user searched for.
        """
        query = query.strip().lower()
        words = (self.name, self.name_he, *self.aliases)
        return bool(query) and any(query in word.lower() for word in words)


# StreamTheWorld streams use the redirect address: a pinned server returned 503 in testing
_STW = "https://playerservices.streamtheworld.com/api/livestream-redirect/"

# KAN's coloured logos from its live page; its white ones vanish on a light background
_KAN_MEDIA = "https://www.kan.org.il/media/"

STATIONS: tuple[Station, ...] = (
    Station(
        "kan_bet",
        "KAN Bet",
        "כאן ב",
        f"{_STW}KAN_BET.mp3",
        logo_url=f"{_KAN_MEDIA}bhjbemen/1_logo_reshet-bet_full-orange.svg",
        aliases=("reshet bet", "רשת ב", "kan b"),
    ),
    Station(
        "kan_gimel",
        "KAN Gimel",
        "כאן גימל",
        f"{_STW}KAN_GIMMEL.mp3",
        logo_url=f"{_KAN_MEDIA}3q4jmzdx/live-image-selected-kan-gimel-2026.svg",
        aliases=("reshet gimel", "רשת ג"),
    ),
    Station(
        "kan_88",
        "KAN 88",
        "כאן 88",
        f"{_STW}KAN_88.mp3",
        logo_url=f"{_KAN_MEDIA}oxkml202/live-image-selected_kan88-2026.svg",
        aliases=("88fm",),
    ),
    Station(
        "kan_kol_hamusica",
        "KAN Kol HaMusica",
        "כאן קול המוזיקה",
        f"{_STW}KAN_KOL_HAMUSICA.mp3",
        # קול-המוזיקה-לוגו-צבעוני.svg
        logo_url=f"{_KAN_MEDIA}3jfpwoag/%D7%A7%D7%95%D7%9C-%D7%94%D7%9E%D7%95%D7%96%D7%99%D7%A7%D7%94"
        "-%D7%9C%D7%95%D7%92%D7%95-%D7%A6%D7%91%D7%A2%D7%95%D7%A0%D7%99.svg",
        aliases=("classical", "קלאסית"),
    ),
    Station(
        "kan_tarbut",
        "KAN Tarbut",
        "כאן תרבות",
        f"{_STW}KAN_TARBUT.mp3",
        logo_url=f"{_KAN_MEDIA}0tddmgxo/live-image-selected_tarbut-2026.svg",
    ),
    Station(
        "kan_moreshet",
        "KAN Moreshet",
        "כאן מורשת",
        f"{_STW}KAN_MORESHET.mp3",
        logo_url=f"{_KAN_MEDIA}rdzp14hg/live-image-selected_kan-moreshet-new-logo.svg",
    ),
    Station(
        "galgalatz",
        "Galgalatz",
        "גלגלצ",
        "https://glzicylv01.bynetcdn.com/glglz_mp3",
        logo_url="https://glz.co.il/favicons/glglz/android-icon-192x192.png",
        now_playing=NowPlayingSource.GLZ,
        now_playing_id="1920",
        aliases=("glglz", "glgltz", "91.8"),
    ),
    Station(
        "galei_zahal",
        "Galei Zahal",
        "גלי צה״ל",
        "https://glzwizzlv.bynetcdn.com/glz_mp3",
        logo_url="https://glz.co.il/favicons/glz/android-icon-192x192.png",
        now_playing=NowPlayingSource.GLZ,
        now_playing_id="1051",
        aliases=("glz", "galatz", "גלצ", "גלי צהל"),
    ),
    Station(
        "eco99",
        "Eco99FM",
        "אקו 99",
        "https://eco-live.mediacast.co.il/99fm_aac",
        aac=True,
        logo_url="https://eco99fm.maariv.co.il/assets/images/logo.png",
        now_playing=NowPlayingSource.ECO99,
        aliases=("99fm", "eco 99", "אקו"),
    ),
    Station(
        "radio_103",
        "103FM",
        "103FM",
        "https://cdn.cybercdn.live/103FM/Live/icecast.audio",
        logo_url="https://103fm.maariv.co.il/images/logo_m_3fm.png",
        now_playing=NowPlayingSource.FM103,
        aliases=("radio 103", "רדיו 103"),
    ),
    Station(
        "radios_100",
        "Radios 100FM",
        "רדיוס 100",
        "https://cdn.cybercdn.live/Radios_100FM/Audio/icecast.audio",
        logo_url="https://d203uamca1bsc4.cloudfront.net/app/logo/x-100fmlive.png",
        now_playing=NowPlayingSource.FM100,
        aliases=("100fm", "radios"),
    ),
    Station(
        "tel_aviv_102",
        "Tel Aviv 102FM",
        "תל אביב 102",
        "https://102.livecdn.biz/102fm_aac",
        aac=True,
        logo_url="https://cms.102fm.co.il/wp-content/uploads/2025/02/Group-37867.png",
        now_playing=NowPlayingSource.FM102,
        aliases=("102fm",),
    ),
    Station(
        "kol_chai",
        "Kol Chai",
        "קול חי",
        "https://media2.93fm.co.il/live-new",
        aliases=("93fm", "kol hai"),
    ),
    Station(
        "kol_barama",
        "Kol Barama",
        "קול ברמה",
        # the stream the station's own site plays
        "https://cdn.cybercdn.live/Kol_Barama/Live_Audio/icecast.audio",
        aac=True,
        logo_url="https://kol-barama.co.il/wp-content/themes/qs-starter/images/favicon/apple-touch-icon-180x180.png",
        now_playing=NowPlayingSource.KOL_BARAMA,
    ),
)

STATIONS_BY_ID: dict[str, Station] = {station.station_id: station for station in STATIONS}
