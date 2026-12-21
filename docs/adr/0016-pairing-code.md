# 0016: a number on the display before the first setup

**Status:** Accepted, 2026-12-21. It replaces the last consequence of [0012](0012-key-and-pin.md), "whoever opens the companion first configures it".

## Context

Until setup is done, any device on the home network can configure OneSheet: save a key, choose the settings, or finish the setup. The security audit of version 1.0.0 asked for a proof that the person can see the display.

The display is a web page too. Any device on the network can open it, so the number can't simply be a part of that page.

## Decision

- Until setup is done, the display shows **a number of 6 digits**. The phone asks for it once, before the first step.
- The number is sent **only to a browser running on the Raspberry Pi itself**. The same page opened from another device says where to look, without the number.
- It is random, made at each start of the service, and kept only in memory. It is never in the database, a log, or the diagnostics.
- The right number opens a session on that phone, with the same cookie and the same 30 minutes as the PIN. After a restart during setup, the phone asks for the new number.
- Five wrong numbers in a row block every try for one minute, as for the PIN.
- Once setup is done, the number no longer exists. A display already set up never asks for it.

## Alternatives

- **The number inside the QR code:** nothing to type. But it would stay in the address and the history of the phone, and the code to scan would have more and smaller squares.
- **A number that changes every few minutes:** it could change while someone types it. With five tries a minute, guessing 6 digits takes weeks on average.
- **Asking for a PIN during setup:** it protects what comes after, not the first person who connects.

## Consequences

- Setup takes one more screen, and the person must see the display.
- Someone on the network can block the tries on purpose, one minute at a time. They can't configure anything.
- The number crosses the home network without encryption, like the PIN ([G6](../gaps.md#g6-local-network-security)).
- Setup can't be finished from a display opened on another device. Only the Raspberry Pi's own screen is supported.
- A program running on the Raspberry Pi can read the number. It could already read the whole `~/.onesheet` folder of the same account.
