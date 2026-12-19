# 0011: keep posters on the device

**Status:** Proposed, 2026-12-19

## Context

The display page loads its posters straight from TMDB. When the internet is down, it has nothing new to show, although the titles are known. The brief asks for cached posters.

## Decision

- The service downloads the display's posters, keeps them as files in `.onesheet/posters` and gives them to the page.
- The folder holds only what the display may show now: the posters of the playing title, and one for each allowed idle title. 500 at most.
- An idle poster is shown only once its image is stored.
- Like everything from TMDB, an image is deleted after 150 days ([0003](0003-tmdb.md)).
- The companion's small posters still come from TMDB.

## Alternatives

- **The browser's cache:** nothing to write, but the browser decides what it keeps and for how long. We couldn't respect the 6 months, nor delete the poster of a removed title.
- **Images in the database:** one file for everything, but large, and slower to check after each power cut.
- **Every poster, small ones too:** the companion would work without the internet, but searching would store many images that are never shown again.

## Consequences

- Without the internet, idle posters continue. A new title can't be recognized, because matching needs TMDB.
- The first idle poster appears a little later on the first evening, after its download.
- Removing a title from history also deletes its poster, within the hour.
- It uses space on the SD card. We don't know the usual size of a poster yet, so the limit of 500 may change.
