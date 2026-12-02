"""Tests of the provider, loaded by a real server."""

from __future__ import annotations

from typing import TYPE_CHECKING, Self

from music_assistant_models.enums import MediaType, ProviderTier, StreamType
from music_assistant_models.media_items import Radio

from music_assistant.mass import MusicAssistant
from music_assistant.models.music_provider import MusicProvider
from tests import DOMAIN

if TYPE_CHECKING:
    import pytest


async def _provider(mass: MusicAssistant) -> MusicProvider:
    """Add the provider to the server and return it."""
    step = await mass.config.setup_provider(DOMAIN)
    assert step.result is not None
    provider = mass.get_provider(step.result["instance_id"])
    assert isinstance(provider, MusicProvider)
    return provider


async def test_provider_loads(mass: MusicAssistant) -> None:
    """The server loads the provider from this repository as a community provider."""
    assert mass.get_provider_manifest(DOMAIN).tier == ProviderTier.COMMUNITY


async def test_browse_lists_every_station_with_both_names(mass: MusicAssistant) -> None:
    """Browsing shows the stations, named in English and Hebrew."""
    provider = await _provider(mass)

    items = await provider.browse(f"{provider.instance_id}://")

    names = [item.name for item in items]
    assert "Galgalatz גלגלצ" in names
    assert "KAN 88 כאן 88" in names
    assert all(isinstance(item, Radio) for item in items)


async def test_search_finds_a_station_by_its_hebrew_name(mass: MusicAssistant) -> None:
    """A search in Hebrew finds the station."""
    provider = await _provider(mass)

    result = await provider.search("גלי צה", [MediaType.RADIO])

    assert [radio.item_id for radio in result.radio] == ["galei_zahal"]


async def test_station_logo_is_fetched_by_the_provider(mass: MusicAssistant) -> None:
    """Logos go through the provider, because some sites refuse the image proxy."""
    provider = await _provider(mass)

    radio = await provider.get_radio("eco99")

    images = list(radio.metadata.images or [])
    assert len(images) == 1
    assert images[0].remotely_accessible is False


async def test_stream_of_a_station_without_a_feed_has_no_now_playing(
    mass: MusicAssistant,
) -> None:
    """A station with no feed streams over HTTP and asks for nothing while it plays."""
    provider = await _provider(mass)

    details = await provider.get_stream_details("kan_88", MediaType.RADIO)

    assert details.stream_type == StreamType.HTTP
    assert isinstance(details.path, str)
    assert details.path.endswith("KAN_88.mp3")
    assert details.stream_metadata_update_callback is None


async def test_a_station_whose_names_match_is_named_once(mass: MusicAssistant) -> None:
    """103FM is called the same in both languages, so its name is not doubled."""
    provider = await _provider(mass)

    radio = await provider.get_radio("radio_103")

    assert radio.name == "103FM"


class _BlockingSite:
    """Stands in for the network: every request gets a bot-protection page."""

    def __init__(self) -> None:
        self.requests = 0

    def request(self, *_args: object, **_kwargs: object) -> Self:
        self.requests += 1
        return self

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_exc: object) -> None:
        return None

    status = 200

    async def text(self) -> str:
        return '<html><script src="/_Incapsula_Resource?x=1"></script></html>'


async def test_a_feed_showing_bot_protection_is_left_alone(
    mass: MusicAssistant, monkeypatch: pytest.MonkeyPatch
) -> None:
    """After a bot-protection page the provider stops asking that feed for a while."""
    provider = await _provider(mass)
    site = _BlockingSite()
    monkeypatch.setattr(type(mass), "http_session", property(lambda _self: site))

    first = await provider.get_stream_details("galgalatz", MediaType.RADIO)
    second = await provider.get_stream_details("galei_zahal", MediaType.RADIO)

    assert first.stream_metadata is None
    assert second.stream_metadata is None
    # galei_zahal uses the same paused glz.co.il feed, so it was not asked
    assert site.requests == 1
