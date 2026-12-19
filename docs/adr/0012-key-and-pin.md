# 0012: where the TMDB key and the PIN are kept

**Status:** Accepted, 2026-12-19

## Context

Until now, the TMDB key came from an environment variable. The friend will type it on a phone. The optional PIN also has to be kept somewhere. Both are secrets, and the owner may send files from the Raspberry Pi for help.

## Decision

- **The key** is in its own file, `.onesheet/tmdb-token`, readable only by the account that runs the app. It is never in the database, a log, a page or an answer of the service. `ONESHEET_TMDB_TOKEN` still wins when it is set, for development.
- **The PIN** has 4 to 6 digits. The database keeps only a salted `scrypt` hash of it, from Python's standard library.
- A correct PIN opens the settings on that phone for 30 minutes after the last change or page. This is kept in memory, so a restart asks again.
- Five wrong PINs in a row block every try for one minute.
- A forgotten PIN is removed on the Raspberry Pi with `python -m onesheet --remove-pin`.

## Alternatives

- **The key in the database:** one file less, but a database sent for help would contain it.
- **Encrypting the key:** the app must read it alone at each start, so the password would be beside it. It would protect nothing.
- **HTTPS at home:** without a public name, every phone would show a security warning.

## Consequences

- The PIN keeps children and guests out of the settings. It doesn't stop someone who can read the home network's traffic, since the pages aren't encrypted ([G6](../gaps.md#g6-local-network-security)).
- Until setup is done, whoever opens the companion first configures it.
