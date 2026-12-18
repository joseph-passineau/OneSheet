# 0010: one scale of rating levels

**Status:** Accepted, 2026-12-18

## Context

The rating limit has four steps: G, PG, PG-13 and R. TMDB gives the rating of a title as text, taken from Canada first, then the United States. Movies and shows use different systems, so they have to be placed on one scale.

## Decision

| Level | Movies, Canada | Shows, Canada | Movies, US | Shows, US |
|---|---|---|---|---|
| G | G | C, C8, G | G | TV-Y, TV-Y7, TV-G |
| PG | PG | PG | PG | TV-PG |
| PG-13 | 14A | 14+ | PG-13 | TV-14 |
| R | 18A, R | 18+ | R | TV-MA |
| Above R, shown only with "Any rating" | A | | NC-17 | |

Everything else counts as no rating: E and Exempt, NR, an empty text, and any text we don't know. With a limit set, a title without a rating is hidden.

The names come from TMDB's reference for [movies](https://developer.themoviedb.org/reference/certification-movie-list) and [shows](https://developer.themoviedb.org/reference/certifications-tv-list), read on 2026-12-18. Where each one is placed is our choice. The same text never means two levels, so the country isn't needed.

## Alternatives

- **TMDB's own order:** each country has its own numbers, which can't be compared with each other.
- **Guessing from the age in the text:** Quebec's ratings, such as 13+, could be read that way, but we don't know whether TMDB uses them. A wrong guess would show a poster that should be hidden.

## Consequences

- 14A and 14+ need the limit PG-13, although they ask for a slightly older viewer than the US rating.
- Documentaries marked E are hidden unless the limit is "Any rating".
- A rating that TMDB adds later is hidden until it is added to the table.
