# Walkthrough: how the provider works

Music Assistant's AI policy asks the person who submits code to understand and explain every
change. This page goes through the provider file by file, in the order a request flows through
it. Read it next to the code.

## The flow in one paragraph

Music Assistant asks the provider for the station list (`browse`) or a search (`search`) and gets
`Radio` items with a logo. When someone presses play, it asks for `get_stream_details`. The
provider returns the station's stream address. For a station with a feed, it also returns a
callback that the server calls every few seconds while the station plays. The callback reads the
station's feed, turns it into `StreamMetadata` (title, artist, album, image) and tells the player
queue to refresh.

## `israeli_radio/stations.py`: the station list

- `Station` is one station: id, English and Hebrew names, stream address, logo address, which
  feed it uses (`now_playing`), the id inside that feed (`now_playing_id`), whether the stream is
  AAC, and extra search words (`aliases`).
- `display_name` joins the two names ("Galgalatz גלגלצ"), or shows one when they are the same
  ("103FM").
- `matches` is the search: a case-insensitive "contains" over the names and aliases. It works for
  Hebrew because Python strings are Unicode.
- KAN streams use StreamTheWorld's **redirect** address, because a fixed server address returned
  503 in testing.
- **Why a fixed list instead of RadioBrowser?** RadioBrowser lists 173 Israeli entries, many of
  them duplicates or dead. A short tested list is more reliable, and the station-specific feeds
  have to be mapped by hand anyway.

## `israeli_radio/now_playing.py`: reading the feeds

Each `parse_*` function takes the feed's answer and returns `StreamMetadata`, or `None` when
there is nothing to show. They make no network requests, which is why the tests can run them on
recorded answers. Each also returns `None` for an unexpected answer such as an HTML error page,
so a broken feed never stops playback.

| Function | Feed | Notes |
|---|---|---|
| `parse_glz` | glz.co.il LiveSchedule (Galgalatz `rootId=1920`, Galei Zahal `1051`) | The answer is a list of segments with start and end times. Galgalatz puts "Artist - Title" in `desc`; Galei Zahal puts the presenter there. The answers are cached by the site, so their own `serverNowUtc` can be stale, and the provider passes the real time as `now`. When no segment covers now, it shows the latest show, or one starting within 5 minutes, never a song that has ended. Hebrew image paths are percent-encoded. |
| `parse_eco99` | Firestore document `streamed_content/program` | The same document the eco99fm website reads, found in its JavaScript. Firestore wraps each value as `{"stringValue": …}`. |
| `parse_fm103` | 103FM current programme | JSON served with an HTML content type. |
| `parse_fm100` | 100FM guide on S3 | One `<track>` element. During a song `artist` is set; otherwise `name` is the programme. It is read with a regular expression instead of an XML parser, because Python's XML parser can be attacked with crafted XML (ruff rule S314), and the guide is tiny and flat. |
| `parse_fm102` | 102FM `getHeader` | `data.bottom.current_show`. Titles contain HTML entities (`&quot;`), which `_text` decodes. |
| `parse_kol_barama` | Kol Barama WordPress `admin-ajax.php` | A POST with `action=get_list_broadcast`, the same request the station's site makes. Uses the item marked `is_broadcast_now`. |
| `is_block_page` | any | Recognises Imperva and Cloudflare bot-protection pages. |

## `israeli_radio/__init__.py`: the provider

- **`setup`** creates the provider with two features, BROWSE and SEARCH.
- **`handle_async_init`** creates:
  - one `Throttler` per feed, at most one request every 2 seconds;
  - the now-playing cache;
  - the pause list.
- **`browse`, `search`, `get_radio`** build `Radio` items from the station list. The logo is
  added with `remotely_accessible=False`, which makes the server call `resolve_image` instead of
  fetching the logo itself. That matters because kan.org.il and radio.net refused the server's
  own image request (the 403s in your log). The CBC Listen provider does the same.
- **`get_stream_details`**:
  - It returns `StreamType.HTTP` with the stream address. That address stays inside the server,
    as the usage policy requires.
  - The server detects ICY or HLS by itself and reads in-stream titles where a stream has them
    (the 100FM themed channels).
  - For a station with a feed, it sets `stream_metadata_update_callback` and its interval, then
    calls it once so the title appears straight away (the BBC Sounds pattern).
- **`_update_now_playing`** is the callback. It writes the new metadata and calls
  `signal_update` so players refresh immediately. When the feed has nothing, it keeps what it
  already showed.
- **`_now_playing`** is the cache. Two speakers on the same station share one answer, kept for
  the feed's interval minus 5 seconds.
- **Intervals:**
  - 15 seconds for feeds with songs.
  - 30 seconds for glz.co.il, which shows bot protection to quick repeats.
  - 60 seconds for 103FM.
  - 5 minutes for the programme-only feeds (102FM and Kol Barama).
- **`_get_text` and `_pause`**: every request goes through the feed's throttler.
  - A 403, 429 or 503 answer, or a bot-protection page, pauses that feed for 5 minutes.
  - The provider never retries harder, changes its User-Agent or tries to solve a challenge. Its
    User-Agent openly says it is the Music Assistant israeli_radio provider.

## Tests

- **`tests/test_now_playing.py`** tests the parsers on answers recorded from the real feeds on
  2 December 2026, in `tests/fixtures/`. Edge cases change a recorded answer rather than invent
  a new one.
- **`tests/test_provider.py`** boots a real Music Assistant server (the `mass` fixture) that
  loads the provider. It then checks:
  - browse and Hebrew search;
  - that logos go through the provider;
  - that a station without a feed asks for nothing;
  - that a feed showing bot protection is paused. This test fakes only the network.
- The template's `tests/test_files.py` checks the manifest, texts, icon and requirements, the same
  checks the catalog runs.

## Questions a reviewer may ask, and the answers

- **Is it allowed to read these feeds?** The catalog rules allow a provider to "read a service's
  public web pages" and to work "like the service's own app does, also by reverse engineering
  it: an unofficial API". Each feed is the one the station's own website reads.
- **Why not KAN's song data?** KAN's feed is behind Cloudflare bot protection. Getting around it
  is not allowed, so KAN shows the station name until KAN grants access.
- **How much load does it put on the stations?**
  - Nothing at all until someone plays a station.
  - Then one request per feed every 15 seconds to 5 minutes, shared between speakers, and never
    more than one every 2 seconds.
- **Does it store or download audio?** No. It hands the server the stream address and nothing is
  written to disk.
- **What if a stream address changes?** Update `stations.py` and publish a release. Stream
  addresses are the part most likely to break.

## Open items

- **Kol Chai:** the kcm.fm schedule's station 2 looks like Kol Chai but nothing labels it. Confirm
  before using it.
- **KAN:** waiting on a reply to a request for access to its now-playing feed.
- **Outside Israel:** the streams are untested from abroad. If any is blocked there, the provider
  must not work around it.
