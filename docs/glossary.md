# Glossary

Use these words in the docs and the code.

| Term | Meaning |
|---|---|
| **Burn-in protection** | Everything that keeps the screen from showing the same thing for too long: image shift, dimming and the dark screen. |
| **Cast** | Google's protocol for playing media on a device from another one. Reading it is one title source. |
| **Certification** | The official rating of a title in one country, as given by TMDB. |
| **Companion** | The web page opened on a phone to pick titles and change settings. |
| **Dark screen** | The display showing nothing, to protect the screen or because no idle posters are chosen. |
| **Diagnostics** | Logs and recent raw device data, kept on the Pi and downloadable from the companion. |
| **Dimming** | Lowering the brightness of the lit parts around the poster during a film or always. |
| **Display** | The full-screen page shown on the vertical screen. |
| **Installer** | `site/install.sh` and `packaging/setup.sh`: download a release, check its fingerprint, and install it in `~/.local/share/onesheet` without touching `~/.onesheet`. |
| **Kiosk** | `packaging/onesheet-kiosk`: waits for the service, shows the display in full-screen `chromium`, restarts it if it stops, and stops it with `--exit`. |
| **Release** | One tagged version: `onesheet-<version>-arm64.tar.gz`, its `release.json`, and the notes from `CHANGELOG.md`. |
| **Footer** | The band under the poster: times, rating, runtime, episode. |
| **History** | Every title that was Now Playing long enough to count, whatever its rating. |
| **Idle** | The state when no known title is playing. |
| **Idle poster** | A poster shown while idle: Previously Shown, Coming Soon or Just Released. |
| **Image shift** | Moving the whole display slowly by a few pixels, so no edge stays on the same pixels. |
| **Intermission** | The state when the playing title is paused. |
| **Manual pick** | A title chosen as playing from the companion. |
| **Marquee** | The lit band above the poster. |
| **Match** | Linking a reported title to one TMDB entry. An uncertain match is rejected. |
| **Near match** | A TMDB title close to what a player reported, offered in the companion. A person has to choose it. |
| **Now Playing** | The state when a known title is playing, and that title. |
| **One sheet** | The film industry's name for a standard theater poster. |
| **Other posters** | The extra TMDB posters of a playing title, up to five in all, shown in turn during the film. |
| **Pairing code** | The 6 digit number shown on the display until setup is done, typed on the phone before the setup questions. It is made anew at each start and kept only in memory. |
| **PIN** | The optional 4 to 6 digit code that protects settings on the companion. |
| **Play** | One time a title was Now Playing for at least 10 minutes. Several episodes in a row are one play. |
| **Player** | A device that plays media, such as a Chromecast or a TV. Not the Raspberry Pi. |
| **Poster folder** | The service's copies of the posters the display may show now, in `.onesheet/posters`; anything from TMDB is deleted after 150 days. |
| **Probe** | The test tool that records what players report. |
| **Rating level** | The common scale (G, PG, PG-13, R) that certifications are mapped to. |
| **Rating limit** | The highest rating level allowed for idle posters. |
| **Setup** | The five questions asked on the phone on first start: turning the image, TMDB key, language, rating limit and players. |
| **Simulator** | The real app running on a PC with a simulated title source, to see the display without a Pi. |
| **Theme** | The look of the display: modern lightbox or classic marquee. |
| **TMDB key** | The owner's TMDB API Read Access Token, typed on the phone and kept in `.onesheet/tmdb-token`. |
| **Title** | A movie or a TV series. An episode belongs to a title. |
| **Title source** | Anything that can report what is playing. Version 1 has Cast and manual pick. |
| **Unknown title** | Something is playing but has no accepted match. |
| **Update** | Installing a newer release beside the version in use. The new version must answer ready and stay up, or the old version and its database copy are put back. |
| **User guide** | The website at `https://joseph-passineau.github.io/OneSheet/`, made from `site/` for people who aren't developers. |
| **Version** | The release number, written once in `pyproject.toml` and shown by `--version` and `/api/health`. |
