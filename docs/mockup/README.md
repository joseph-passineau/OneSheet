# Mockups

The reference for how OneSheet looks. Open a page in a browser; no server or install is needed.

- `index.html`: the display, in its two themes, modern lightbox (default) and classic marquee
- `companion.html`: the companion, best seen on a phone or in a narrow window

# Display

Add a scenario name to the address to open it directly, such as `index.html#paused`. The names are the keys in `scenarios.js`. Add `?theme=classic` before it for the classic theme, as in `index.html?theme=classic#paused`. Add `?guide` to hide the classic theme choice and its note.

## Guide screenshots

The user guide's pictures are real captures of the mockup at 540 × 960, with `?preview` so the controls are hidden:

- `site/assets/images/display-modern.png`: `index.html?preview#movie`
- `site/assets/images/display-classic.png`: `index.html?preview&theme=classic#movie`
- `site/assets/images/display-setup.png`: `index.html?preview#setup`
- `site/assets/images/display-idle.png`: `index.html?preview#previously-shown`

The companion pictures are 430 × 932 crops of `companion.html#now-manual`, `#setup-key` and `#settings` in a 680 × 932 window. `site/assets/images/tv-frame.png` is a real wall-mounted TV photo from Pexels (photo 6020432 by Yair Elgazar, Pexels License), cropped, turned vertical and cut out for the screen. Keep made-up titles only.

## What to reuse

| File | Role |
|---|---|
| `display.css` and the `.display` part of `index.html` | The layout shared by every theme. Reproduce its sizes and behaviour. |
| `theme-modern.css`, `theme-classic.css` | One file per theme, chosen by `data-theme`. A theme changes the look only, never the content or the HTML. |
| `scenarios.js` | Examples of each state. The real display must handle all of them. |
| `companion.css` and the `.companion` part of `companion.html` | The companion. Reproduce its screens, wording and order. |
| `controls.css`, `mockup.js`, `companion.js` | Mockup tools. Don't copy them into the application. |
| `setup-qr.svg` | An example code for `http://192.0.2.10:8080/`, an address that leads nowhere. The application makes its own, in the same way: the address in capitals (`HTTP://…`) and the lowest error correction. That gives the smallest code, with the largest squares, so it can be scanned from the footer. |
| `posters/` | Made-up titles, free to use as test posters. |

## Layout at 1080 × 1920

| Part | Modern | Classic |
|---|---|---|
| Marquee | 200 px | 248 px |
| Poster, always whole | 1000 × 1500 px | 960 × 1440 px |
| Footer | 220 px | 232 px |

The poster is slightly narrower than the screen, which leaves room for the glow, the frames and the pixel shift. In classic, the marquee, poster and footer have the same width and frame, so their edges line up.

## Behaviour

- **Long marquee labels** shrink to fit the marquee. They never wrap or get cut. Measure them again when the display changes size or stops being hidden.
- **Missing facts are left out.** The others spread across the footer. With no progress, the bar or bulbs disappear.
- **Estimated end times** say "Ends around" instead of "Ends at".
- **Progress** is a thin bar in modern. In classic it is a row of bulbs that light up one by one.
- **Classic footer** is a letter board: red labels and black values on rails. Messages may take two lines.
- **Paused:** the poster darkens. The marquee turns amber in modern, and its letters turn red in classic.
- **Unknown title:** the idle posters continue. The footer asks "What are you watching?" with the QR code, instead of the facts, until a title is picked or the player stops. With no idle poster to show, a full-screen notice asks instead.
- **Notices** replace the poster with a closed curtain and instructions:
  - *Setup: scan the code*, on the first start. The code and the text both give the Pi's address.
  - *Setup: phone connected*, from the moment a phone opens the companion until setup is done.
  - Both also show the number to type on the phone, planned in [epic 08](../epics/08-security.md). *Setup: display opened on another device* is the same page without the number.
  - *Setup: no network*, only before setup is done. Later, without a network, the display keeps showing cached posters.
  - *First minute after a start*, so the code can be found again. It gives way at once if something is playing.
- **Pixel shift:** 6 px in each direction over 40 minutes, for the whole display.
- **Other posters of a playing title** fade into each other slowly. The marquee and footer don't change, and the power-on effect doesn't play.
- **Power-on:** plays when another title or marquee label appears, with two soft dips and no fast flashing. In classic, the bulbs also chase for 8 seconds, then stay lit. Both effects are skipped when the system asks for reduced motion, so turn that setting off to see them.

# Companion

- **Type the number** comes before the first setup, planned in [epic 08](../epics/08-security.md). It isn't one of the five steps.
- **Setup** is five steps, asked once: turning the image, TMDB key, language, rating limit, players. Each can be changed later in settings.
- **Display tab** shows what is on the display. Its buttons depend on the state: a detected title can only be replaced, while a manual pick can also be paused or ended, because the companion doesn't control the TV.
- **Title unknown** asks "What are you watching?" and names the app and the player.
- **Near matches** appear instead when the player gave a title that matches nothing exactly. Up to 5, with the year and type. Tapping one picks it. Search stays one tap away.
- **Search** shows the year and type, so remakes can be told apart. A title without a poster gets an empty frame. Tapping a title shows it on the display at once, with no confirmation.
- **Settings** is a menu with one page per subject. Each line shows the current choice. Changes apply right away. The PIN screen appears first when a PIN is set.
- **Layout** is one column, with one item per row, including themes. Only short pairs such as From and To share a row.
- **Theme** is a list of cards, with the preview on the left and its name and notes on the right. Each preview is the display page itself, opened with `?preview`, so it is always accurate and a new theme only needs a new card. A theme that raises the burn-in risk says so on its card.
- **History** can be undone right after removing one title. Removing everything asks first and can't be undone.
- **Diagnostics** says what the file contains before the download.
- Buttons and fields are at least 48 px high. The page is dark, for use during a film.

# Different in the application

- **Font:** the mockup uses Bahnschrift, which exists only on Windows. The application uses Barlow Semi Condensed, bundled in `src/onesheet/web/static/fonts/`.
- **TMDB logo:** the mockup only marks its place. The application uses the official one, `src/onesheet/web/static/tmdb-logo.svg`.
- **Saving:** setup and settings buttons save through the service instead of only following a link. The setup key is checked with TMDB before continuing, and when the key comes from the environment its field and button are replaced by a sentence.
- **PIN:** after the PIN screen, the page that was asked for opens. Removing the PIN switches its protection off at once.
- **Diagnostics:** the download is a ZIP file named `onesheet-YYYY-MM-DD.zip` containing the logs and `report.json`; the page shows the players known since the start.
- **Simulator:** outside the mockup, its scenario page adds the "Network lost" and "Network back" buttons, and `--setup` starts it with made-up players.
