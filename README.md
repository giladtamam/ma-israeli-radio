# Israeli Radio for Music Assistant

A [Music Assistant](https://music-assistant.io) community provider for live Israeli radio:
KAN, Galgalatz, Galei Zahal, Eco99 and more. Each station has its English and Hebrew name and
its own logo, and shows the current song or show while it plays.

**Status: alpha.** Not listed in the community catalog yet.

## Stations

| Station | Now playing |
|---|---|
| KAN Bet, Gimel, 88, Kol HaMusica, Tarbut, Moreshet | station name only (see below) |
| Galgalatz | song, artist and show (when glz.co.il lets the request through, see below) |
| Galei Zahal | show and presenter |
| Eco99FM | song, artist and show |
| Radios 100FM | song and artist during music blocks, otherwise the programme |
| 103FM | programme |
| Tel Aviv 102FM | show and presenter |
| Kol Barama | show and presenter |
| Kol Chai | station name only, for now |

Search works in English and Hebrew ("גלגלצ", "glglz", "כאן 88").

## How it works

- **Audio** comes from each station's own public stream. The stream address stays inside the
  Music Assistant server.
- **Now playing:** Israeli streams carry almost no song titles, so while a station plays the
  provider reads that station's own website feed, the same one the station's site reads.
  - How often: every 15 to 30 seconds for feeds with songs, and every 1 to 5 minutes for feeds
    with only the programme.
  - Never more than one request every 2 seconds per feed, and players on the same station share
    one answer.
  - When a feed refuses (403, 429 or 503) or answers with a bot-protection page, the provider
    leaves it alone for 5 minutes and keeps showing what it had. It never tries to get past such
    a page. glz.co.il does this now and then, so Galgalatz's song can be missing for a while.
- **Logos** are fetched from each station's site when they are shown, never copied into this
  repository.
- **KAN** publishes now-playing data, but only to browsers, so the provider shows KAN stations
  without it, unless KAN gives access.

Nothing is recorded, downloaded or sent anywhere but the stations' own sites.

## Install

Once listed: in Music Assistant, open **Settings → Marketplace**, enable the community catalog
and install **Israeli Radio**.

## Develop

You need [uv](https://docs.astral.sh/uv/) and ffmpeg 8 or newer (macOS or Linux), or the
development container in `.devcontainer`.

```sh
uv sync
uv run pytest                 # tests, on responses recorded from the real feeds
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run codespell
scripts/run.sh                # a dev server on http://localhost:8095 that loads this provider
```

- Station list: `israeli_radio/stations.py`.
- Feed parsers: `israeli_radio/now_playing.py`.
- Research behind the choices: `docs/phase-0-findings.md`.
- The original template guide: `docs/template-readme.md`.

## Rules

This provider follows the
[community catalog rules](https://github.com/music-assistant/.github/blob/main/COMMUNITY_CATALOG_RULES.md)
and the [usage policy](https://github.com/music-assistant/.github/blob/main/USAGE_POLICY.md):
public streams only, the stations' own feeds read the way their sites read them, throttled and
cached, and no getting around any block.

## Licence

Apache-2.0. Station names and logos belong to their stations.
