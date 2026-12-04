"""
Israeli radio for Music Assistant.

Live Israeli stations with their own logos, and the current song or show from the stations'
own feeds where they publish one. The streams carry almost no titles themselves (see
docs/phase-0-findings.md), so the now-playing details are polled while a station plays.
"""

from __future__ import annotations

import json
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from functools import partial
from http import HTTPStatus
from typing import TYPE_CHECKING, Any, Final

import aiohttp
from music_assistant_models.enums import (
    ContentType,
    ImageType,
    MediaType,
    ProviderFeature,
    StreamType,
)
from music_assistant_models.errors import MediaNotFoundError
from music_assistant_models.media_items import (
    AudioFormat,
    BrowseFolder,
    MediaItemImage,
    MediaItemType,
    ProviderMapping,
    Radio,
    SearchResults,
)
from music_assistant_models.streamdetails import StreamDetails, StreamMetadata

from music_assistant.helpers.throttle_retry import Throttler
from music_assistant.models.music_provider import MusicProvider

from .now_playing import (
    ECO99_PROGRAM_URL,
    FM100_GUIDE_URL,
    FM102_HEADER_URL,
    FM103_CURRENT_URL,
    GLZ_SCHEDULE_URL,
    KOL_BARAMA_AJAX_URL,
    KOL_CHAI_MUSIC_LIVE_URL,
    is_block_page,
    parse_eco99,
    parse_fm100,
    parse_fm102,
    parse_fm103,
    parse_glz,
    parse_kol_barama,
    parse_kol_chai_music,
)
from .stations import STATIONS, STATIONS_BY_ID, NowPlayingSource, Station

if TYPE_CHECKING:
    from music_assistant_models.config_entries import ProviderConfig
    from music_assistant_models.provider import ProviderManifest

    from music_assistant.mass import MusicAssistant
    from music_assistant.models import ProviderInstanceType

SUPPORTED_FEATURES = {
    ProviderFeature.BROWSE,
    ProviderFeature.SEARCH,
}

HTTP_TIMEOUT: Final = aiohttp.ClientTimeout(total=10)
HEADERS: Final = {"User-Agent": "MusicAssistant israeli_radio community provider"}
# how often a playing station asks its feed, in seconds: feeds with songs often, feeds with
# only the programme rarely, about as often as the stations' own players ask
NOW_PLAYING_INTERVALS: Final = {
    # glz.co.il sometimes shows bot protection to quick repeat requests
    NowPlayingSource.GLZ: 30,
    NowPlayingSource.ECO99: 15,
    NowPlayingSource.FM100: 15,
    NowPlayingSource.FM103: 60,
    NowPlayingSource.FM102: 300,
    NowPlayingSource.KOL_BARAMA: 300,
    NowPlayingSource.KOL_CHAI_MUSIC: 30,
}
# players on the same station share one answer for this long before its interval ends
NOW_PLAYING_CACHE_MARGIN: Final = 5
# a feed that refuses or shows a bot-protection page is left alone this long
FEED_PAUSE_SECONDS: Final = 300
PAUSE_STATUSES: Final = {
    HTTPStatus.FORBIDDEN,
    HTTPStatus.TOO_MANY_REQUESTS,
    HTTPStatus.SERVICE_UNAVAILABLE,
}


async def setup(
    mass: MusicAssistant, manifest: ProviderManifest, config: ProviderConfig
) -> ProviderInstanceType:
    """Initialize the provider for one settings entry."""
    return IsraeliRadioProvider(mass, manifest, config, SUPPORTED_FEATURES)


class IsraeliRadioProvider(MusicProvider):
    """Live Israeli radio stations."""

    _throttlers: dict[NowPlayingSource, Throttler]
    _now_playing_cache: dict[str, tuple[float, StreamMetadata | None]]
    _paused_until: dict[NowPlayingSource, float]

    async def handle_async_init(self) -> None:
        """Set up the throttlers and the now-playing cache."""
        # at most one request every two seconds to each station's feed
        self._throttlers = {
            source: Throttler(rate_limit=1, period=2) for source in NowPlayingSource
        }
        self._now_playing_cache = {}
        self._paused_until = {}

    @property
    def max_concurrent_streams(self) -> None:
        """Allow any number of stations to play at once."""
        return None

    async def browse(self, path: str) -> Sequence[MediaItemType | BrowseFolder]:
        """
        Return all stations.

        :param path: The browse path; this provider has a single level.
        """
        if (subpath := path.split("://", 1)[1] if "://" in path else "") != "":
            raise KeyError(f"Invalid subpath: {subpath}")
        return [self._radio(station) for station in STATIONS]

    async def search(
        self, search_query: str, media_types: list[MediaType], limit: int = 5
    ) -> SearchResults:
        """
        Return the stations whose English or Hebrew name matches the query.

        :param search_query: The text to search for.
        :param media_types: The media types to include.
        :param limit: The maximum number of stations.
        """
        if media_types and MediaType.RADIO not in media_types:
            return SearchResults()
        radios = [self._radio(s) for s in STATIONS if s.matches(search_query)][:limit]
        return SearchResults(radio=radios)

    async def get_radio(self, prov_radio_id: str) -> Radio:
        """
        Return the station with the given id.

        :param prov_radio_id: The station id.
        """
        return self._radio(self._station(prov_radio_id))

    async def get_stream_details(self, item_id: str, media_type: MediaType) -> StreamDetails:
        """
        Return how the server plays a station, and how it learns what is on air.

        :param item_id: The station id.
        :param media_type: Always radio for this provider.
        """
        station = self._station(item_id)
        content_type = ContentType.AAC if station.aac else ContentType.MP3
        details = StreamDetails(
            provider=self.instance_id,
            item_id=item_id,
            media_type=MediaType.RADIO,
            stream_type=StreamType.HTTP,
            path=station.stream_url,
            audio_format=AudioFormat(content_type=content_type),
            can_seek=False,
            allow_seek=False,
        )
        if station.now_playing is not None:
            details.stream_metadata_update_callback = partial(self._update_now_playing, station)
            details.stream_metadata_update_interval = NOW_PLAYING_INTERVALS[station.now_playing]
            # show the current song at once instead of after the first interval
            try:
                await self._update_now_playing(station, details, 0)
            except Exception:  # never let a feed stop playback
                self.logger.warning("Now playing failed for %s", item_id, exc_info=True)
        return details

    async def resolve_image(self, path: str) -> str | bytes | None:
        """
        Fetch a station logo from the station's own site.

        Some sites refuse the image proxy's default request, so the provider asks itself.

        :param path: The logo address.
        """
        try:
            async with self.mass.http_session.get(
                path, headers=HEADERS, timeout=HTTP_TIMEOUT
            ) as response:
                if response.status >= HTTPStatus.BAD_REQUEST:
                    return None
                return await response.read()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise MediaNotFoundError(f"Could not load image {path}: {err}") from err

    async def _update_now_playing(
        self, station: Station, details: StreamDetails, _elapsed_time: int
    ) -> None:
        """
        Show what is on air now on a playing station.

        :param station: The playing station.
        :param details: The stream details of the playing station.
        :param _elapsed_time: Seconds played; live radio does not need it.
        """
        metadata = await self._now_playing(station)
        if metadata is None or metadata == details.stream_metadata:
            return
        self.logger.debug("Now playing on %s: %s", station.station_id, metadata)
        details.stream_metadata = metadata
        if details.queue_id:
            self.mass.player_queues.signal_update(details.queue_id)

    async def _now_playing(self, station: Station) -> StreamMetadata | None:
        """Return what is on air on a station, from the cache or its feed."""
        cached = self._now_playing_cache.get(station.station_id)
        if cached and station.now_playing is not None:
            max_age = NOW_PLAYING_INTERVALS[station.now_playing] - NOW_PLAYING_CACHE_MARGIN
            if time.monotonic() - cached[0] < max_age:
                return cached[1]
        metadata = await self._fetch_now_playing(station)
        self._now_playing_cache[station.station_id] = (time.monotonic(), metadata)
        return metadata

    async def _fetch_now_playing(self, station: Station) -> StreamMetadata | None:
        """Ask a station's feed what is on air; None when it has nothing or fails."""
        name = station.display_name
        source = station.now_playing
        metadata: StreamMetadata | None = None
        match source:
            case NowPlayingSource.GLZ:
                params = {"rootId": station.now_playing_id}
                data = await self._get_json(source, GLZ_SCHEDULE_URL, params=params)
                metadata = parse_glz(data, name, now=datetime.now(UTC))
            case NowPlayingSource.ECO99:
                metadata = parse_eco99(await self._get_json(source, ECO99_PROGRAM_URL), name)
            case NowPlayingSource.FM103:
                metadata = parse_fm103(await self._get_json(source, FM103_CURRENT_URL), name)
            case NowPlayingSource.FM100:
                xml = await self._get_text(source, FM100_GUIDE_URL)
                metadata = parse_fm100(xml, name) if xml else None
            case NowPlayingSource.FM102:
                metadata = parse_fm102(await self._get_json(source, FM102_HEADER_URL), name)
            case NowPlayingSource.KOL_BARAMA:
                # the same request the station's own site makes for its schedule
                form = {"action": "get_list_broadcast"}
                data = await self._get_json(source, KOL_BARAMA_AJAX_URL, form=form)
                metadata = parse_kol_barama(data, name)
            case NowPlayingSource.KOL_CHAI_MUSIC:
                data = await self._get_json(source, KOL_CHAI_MUSIC_LIVE_URL)
                metadata = parse_kol_chai_music(data, name, now=datetime.now(UTC))
        return metadata

    async def _get_json(
        self,
        source: NowPlayingSource,
        url: str,
        params: dict[str, str | None] | None = None,
        form: dict[str, str] | None = None,
    ) -> Any:
        """Return a feed's JSON, or None on any failure; some feeds label JSON as HTML."""
        text = await self._get_text(source, url, params=params, form=form)
        if text is None:
            return None
        try:
            return json.loads(text)
        except ValueError:
            self.logger.debug("%s did not answer JSON", url)
            return None

    async def _get_text(
        self,
        source: NowPlayingSource,
        url: str,
        params: dict[str, str | None] | None = None,
        form: dict[str, str] | None = None,
    ) -> str | None:
        """
        Return a feed's body through its throttler, or None on any failure.

        :param source: The feed, whose throttler limits the request.
        :param url: The feed's address.
        :param params: Query parameters.
        :param form: A form to POST instead of a GET.
        """
        if time.monotonic() < self._paused_until.get(source, 0):
            return None
        method = "POST" if form is not None else "GET"
        query = {key: value for key, value in (params or {}).items() if value is not None}
        async with self._throttlers[source]:
            try:
                async with self.mass.http_session.request(
                    method, url, params=query, data=form, headers=HEADERS, timeout=HTTP_TIMEOUT
                ) as response:
                    if response.status in PAUSE_STATUSES:
                        self._pause(source, f"answered {response.status}")
                        return None
                    if response.status != HTTPStatus.OK:
                        self.logger.debug("%s answered %s", url, response.status)
                        return None
                    text = await response.text()
            except (aiohttp.ClientError, TimeoutError, UnicodeDecodeError) as err:
                self.logger.debug("%s failed: %s", url, err)
                return None
        if is_block_page(text):
            self._pause(source, "answered with a bot-protection page")
            return None
        return text

    def _pause(self, source: NowPlayingSource, reason: str) -> None:
        """
        Stop asking a feed for a while; never try to get past a site that asks us to wait.

        :param source: The feed to leave alone.
        :param reason: What the feed answered, for the log.
        """
        self._paused_until[source] = time.monotonic() + FEED_PAUSE_SECONDS
        self.logger.info(
            "The %s feed %s; not asking it again for %s minutes",
            source,
            reason,
            FEED_PAUSE_SECONDS // 60,
        )

    def _station(self, station_id: str) -> Station:
        """Return a station by id, or raise when there is no such station."""
        if station := STATIONS_BY_ID.get(station_id):
            return station
        raise MediaNotFoundError(f"Radio station {station_id} not found")

    def _radio(self, station: Station) -> Radio:
        """Return the Music Assistant item of a station."""
        radio = Radio(
            item_id=station.station_id,
            provider=self.instance_id,
            name=station.display_name,
            provider_mappings={
                ProviderMapping(
                    item_id=station.station_id,
                    provider_domain=self.domain,
                    provider_instance=self.instance_id,
                )
            },
        )
        if station.logo_url:
            radio.metadata.add_image(
                MediaItemImage(
                    type=ImageType.THUMB,
                    path=station.logo_url,
                    provider=self.instance_id,
                    remotely_accessible=False,
                )
            )
        return radio
