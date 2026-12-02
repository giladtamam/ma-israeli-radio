# Phase 0 findings: Israeli radio provider for Music Assistant

Researched 2 December 2026, against Music Assistant 2.10.14 running on a test server,
the dev branch on GitHub, and live station endpoints tested from Israel.

## Decisions this changes

1. **Ship as a community provider first, not upstream.** Music Assistant now has
   a community catalog (in-app Marketplace) built from
   `music-assistant/community-provider-template`. It needs no maintainer
   approval and avoids the "do you have the site owner's permission?" question
   that closed the myNoise PR (#7570). Move upstream later, once it is stable
   and the stations have said yes.
2. **Song titles cannot come from the streams.** Of 29 streams tested, only the
   100FM themed channels carry real titles. They must come from station feeds,
   through the `stream_metadata_update_callback` pattern BBC Sounds uses.
3. **KAN needs permission.** Its now-playing feed is the best one found, but it
   sits behind Cloudflare bot protection. The usage policy forbids working
   around blocks, so the only route is asking KAN.

## Station data map

| Station | Stream (tested) | Format | Song titles in stream | Now-playing source | Status |
|---|---|---|---|---|---|
| KAN Bet | `playerservices.streamtheworld.com/api/livestream-redirect/KAN_BET.mp3` | MP3 / ICY | empty | KAN feed, blocked | needs KAN |
| KAN Gimel | `…/KAN_GIMMEL.mp3` | MP3 / ICY | empty | KAN feed `channelId=9` | needs KAN |
| KAN 88 | `…/KAN_88.mp3` (also HLS on kancdn) | MP3 / ICY | empty | KAN feed `channelId=4` | needs KAN |
| KAN Kol HaMusica | `…/KAN_KOL_HAMUSICA.mp3` | MP3 / ICY | empty | KAN feed `channelId=5` | needs KAN |
| KAN Tarbut | `…/KAN_TARBUT.mp3` | MP3 / ICY | empty | KAN feed (ID not found) | needs KAN |
| KAN Moreshet | `…/KAN_MORESHET.mp3` | MP3 / ICY | empty | KAN feed (ID not found) | needs KAN |
| KAN Reka | kancdn HLS `kan_reka/live.livx/playlist.m3u8` | HLS | n/a | KAN feed (ID not found) | needs KAN |
| Galgalatz | `glzicylv01.bynetcdn.com/glglz_mp3` | MP3 / ICY | empty | `glz.co.il/umbraco/api/playerv2/LiveSchedule?rootId=1920`: song, next song, show, image, refresh hint | **works** |
| Galei Zahal | `glzwizzlv.bynetcdn.com/glz_mp3` | MP3 / ICY | empty | same feed, `rootId=1051`: show name, host, image | **works** (show level) |
| Eco99 | `eco-live.mediacast.co.il/99fm_aac` | AAC / ICY | empty | `eco99fm.maariv.co.il/api/v1/public/daytime/current` has on-demand sets with MP3 links, not the live song | live title: not found |
| 103FM | `cdn.cybercdn.live/103FM/Live/icecast.audio` | MP3 / ICY | empty | not checked yet | todo |
| Radios 100FM | `cdn.cybercdn.live/Radios_100FM/Audio/icecast.audio` | MP3 / ICY | CDN branding | not checked yet | todo |
| 100FM themed channels (80s, 90s, Oldies…) | `gb25.streamgates.net/radios-audio/<name>/icecast.audio` | AAC / ICY | **real titles** | in-stream (core parses it) | **works** |
| Tel Aviv 102FM | `102.livecdn.biz/102fm_aac` | AAC / ICY | empty | not checked yet | todo |
| Kol Chai | `media2.93fm.co.il/live-new` | MP3 / ICY | empty | not checked yet | todo |
| Kol Barama / Kol Play | `kb.cdnwz.net/kol_barama`, `cdn.cybercdn.live/Kol_Barama/Music/…` | MP3, AAC | CDN branding | not checked yet | todo |
| Kol Rega | `cdn.cybercdn.live/Kol_Rega/Live_Audio/icecast.audio` | MP3 / ICY | broken: the server itself sends `????` | n/a | report to station |
| Regional (Jerusalem 101, Haifa, Darom 97, Lev Hamedina 91, Galei Israel 94, 90FM, Nahariya), Hakatze, A-Shams | all play | MP3/AAC ICY | empty or branding | not checked | todo |

All 29 tested streams played. `KAN_BET` on a fixed StreamTheWorld server
returned 503 while the redirect URL worked, so always use the
`livestream-redirect` form, never a pinned server. RadioBrowser lists 173
Israeli stations, many of them duplicates.

## Feeds found later on 2 December (for Phase 2)

All work with plain requests and no challenge; checked about 17:50 UTC.

| Station | Endpoint | Gives | Poll |
|---|---|---|---|
| Eco99 (live) | `GET https://firestore.googleapis.com/v1/projects/eco-99-production/databases/(default)/documents/streamed_content/program`, found in the site bundle as `afs.collection("streamed_content").doc("program")` | song, artist, show, presenter, image | 15 s; **done in Phase 1** |
| 103FM | `GET https://103fm.maariv.co.il/rss/get_Current_Program_for_Live_Brodcust.aspx` (JSON despite text/html) | `Program_Title`, `Program_Pict` | 60 s |
| Radios 100FM | `GET https://epg-out-s3-bucket-42.s3-eu-west-1.amazonaws.com/100fm_epg.xml` | `track/name` + `track/artist` during music blocks; otherwise `name` is the show and `desc` the subtitle | 15 s |
| 100FM digital channels | `GET https://digital.100fm.co.il/app/`: 62 channels with `audio`, `info`, `logo` | per-channel `info` XML (sample was empty); in-stream titles already work | — |
| Tel Aviv 102FM | `GET https://www.102fm.co.il/api/getHeader` → `data.bottom.current_show` | `show_title`, `broadcaster_name`, `img_url`, `end_time` | 5 min |
| Kol Barama | `POST https://kol-barama.co.il/wp-admin/admin-ajax.php`, body `action=get_list_broadcast` | the item with `is_broadcast_now`: `title`, `broadcaster`, `broadcaster_images` | 5–10 min |
| Kol Chai | `GET https://kcm.fm/Home/ScheduleJ/2`; station 2 is inferred to be Kol Chai, so **verify** | weekly schedule (`day` 0 = Sunday, `hour` in Israel time) | cache, look up locally |
| Kol Chai Music (sister station) | `GET https://kcm.fm/Home/LiveJ/1` | `playing` ("artist - title"), stale after 15 min | 11 s |

Dead ends: 101fm.co.il is no longer the station. radiohaifa.co.il, darom97.co.il and 97fm.co.il
did not answer. No station uses Triton, Radio.co or AzuraCast now-playing, and the cybercdn and
livecdn servers have no `status-json.xsl`.

The Galgalatz feed is messy: one sample had a segment ending before it starts, and another had no
segment covering "now". The parser falls back to the latest show instead of an ended song.

## Logos

On a test library's 12 saved Israeli stations (from RadioBrowser), 5 have no logo. The rest
point at radio.net, TuneIn, favicons or kan.org.il, and kan.org.il and radio.net
answer 403 to Music Assistant's image fetch. Plan: official logo URLs per
station, fetched by the provider through `remotely_accessible=False` +
`resolve_image()` (the CBC Listen precedent). Don't store copies of trademarks
in the repo.

## How the provider will be built (from the MA source)

- Folder layout: `manifest.json` + `__init__.py` (+ `provider.py`,
  `strings.json`, `icon.svg`). Closest templates are `sverigesradio` (one file,
  BROWSE + SEARCH, `StreamType.HTTP`), `cbc_listen` (image workaround), and
  `bbc_sounds` (now-playing callback every 3 s, called once up front).
- Manifest: `"provides": ["radio", "podcast"]`, `"stage": "beta"`, our
  codeowner. Do not set `tier`.
- Declaring `StreamType.HTTP` is enough. The core detects ICY and HLS and
  parses in-stream titles itself.
- Now playing: set `stream_metadata_update_callback` and
  `stream_metadata_update_interval` on `StreamDetails`. The callback writes
  `StreamMetadata(title, artist, image_url, …)`.
- Local testing on a dockerized server: mount a folder and start with
  `--dev-providers-dir /devprov` and `PYTHONDEVMODE=1`. The bundled provider path
  is `/app/venv/lib/python3.14/site-packages/music_assistant/providers/`. This
  is unverified on the `:latest` image.
- Tests: `pytest_plugins = ["music_assistant.testing"]`, fixtures from real API
  JSON (the DR LYD precedent).

## Policy constraints

- Usage policy: no getting around regional or bot blocks, throttle and cache
  requests, keep stream URLs inside the server.
- AI policy: no autonomous agents opening PRs, and the submitter must be able to
  explain every change and answer maintainers in their own words. The maintainer submits
  and answers; Claude helps write the code.

## Open questions

1. Will KAN allow server access to `get-live-track-data` (or provide an
   official feed)? Without it, KAN shows the station and show name only.
2. Are any of these streams blocked outside Israel? Test from a non-Israeli
   network before advertising it abroad.
3. Now-playing sources for 103FM, 100FM main, 102FM, Kol Chai, Eco99 live.
4. KAN channel IDs for Bet, Tarbut, Moreshet and Reka.
5. KAN podcasts: find the RSS or API source (Phase 3).

## Next steps

1. Email KAN (digital or developer contact) asking for permission and access to
   the now-playing feed.
2. Finish the now-playing hunt for the 5 commercial stations above.
3. Start Phase 1 as a community provider: station list with official logos,
   Galgalatz and Galei Zahal now playing.
