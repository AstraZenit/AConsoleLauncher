# Project notes

Last updated: Sun Dec 27 2026 (CachyOS/Arch host, Wayland KDE, AMD Radeon).

## 1. OpenCode migration (done)

- Removed `.claude/` and migrated to OpenCode:
  - `.opencode/plugins/universe.js`: post-edit formatting, idle lint check
    with tree stamp + synthetic feedback, worktree strategy
    `.opencode/worktrees/<name>`.
  - `.opencode/skills/run-ui/SKILL.md`.
  - `.opencode/commands/release.md` (uses OpenCode `question` tool).
  - `opencode.json`: `worktree.directory = ".opencode/worktrees"`.
  - Updated `AGENTS.md`, `tools/lint`, `tools/fmt`, `flake.nix`, `biome.json`,
    `.gitignore`, `tools/container`, `tools/rpm-check`.
- Product-level Claude provider code (`modules/_lib`, `modules/assistant`,
  `modules/journal`, docs/site) untouched.
- Lint fix in plugin: `touchedPaths(event)` no longer takes unused directory.

## 2. Settings › Graphics feature (implemented and tested)

### Behaviour
- New `api.display` (`ui/universe_ui/display.py`):
  - Persists `windowMode` (`windowed`, `exclusive`, `borderless`) and
    `resolution` (`WIDTHxHEIGHT`) in `ui-memory.json` globally (shared by all
    looks).
  - Labels: `Windowed`, `Exclusive fullscreen`, `Borderless fullscreen`.
  - Resolution choices: current screen size first, then common 16:9 sizes
    that fit; saved resolution always included.
  - Applies live to the QWindow:
    - windowed: no frameless, centered at resolution.
    - borderless: frameless, windowed, fills screen geometry.
    - exclusive: fullscreen, keeps resolution for returning to windowed.
  - `Api(...)` optional `display_mode=""` transient override for CLI/host.
  - `main.qml` no longer binds `visibility`; `Display` owns it after attach.
- `host.py`:
  - `parse_args` records `size_given`.
  - Saved mode read before gamescope: `exclusive` uses gamescope fullscreen
    path; `windowed`/`borderless` skip gamescope and start on desktop.
  - CLI `--windowed`/`--size` force transient windowed; `--session` forces
    exclusive; `--overlay` unchanged.
  - `size_window` only overrides when `--size` was given.
- Shared QML helper `ui/universe_ui/qml/ui/Graphics.js`:
  - `rows(display)` builds `window_mode` + `resolution` enum rows.
  - `choose(display, key, label)` maps labels to mode ids/raw resolutions.
- All looks have the section and working rows:
  Universe (`ui/Sections.js` + `pages/SettingsPage.qml`), PS3/PS5
  (`pages/Sections.js` + `SettingsPage.qml`), Steam/Switch2/WiiU inline
  sections + `SettingsPage.qml`.
  WiiU icon `qml/wiiu/assets/icons/set-graphics.svg`; Steam `Glyph.qml`
  draws `display`; Steam `SectionList` maps `graphics: display`.
- Settings search (`ui/universe_ui/screens/search.py`) indexes section
  `graphics`, plus `Resolution` (`resolution`) and `Window mode`
  (`window_mode`) rows with synonyms.
- Docs/takes:
  - `site/src/content/docs/docs/settings/index.mdx` `## Graphics`.
  - `site/media/takes.toml` fake still `settings-graphics`.
- Tests:
  - New `ui/tests/test_graphics.py` (9 tests).
  - Extended `ui/tests/test_host.py` (saved windowed/borderless skip
    gamescope).

### Files for Graphics feature
- Added: `ui/universe_ui/display.py`, `ui/universe_ui/qml/ui/Graphics.js`,
  `ui/universe_ui/qml/wiiu/assets/icons/set-graphics.svg`,
  `ui/tests/test_graphics.py`.
- Modified: `ui/universe_ui/api.py`, `ui/universe_ui/host.py`,
  `ui/universe_ui/qml/main.qml`, all six `SettingsPage.qml`,
  `ui/universe_ui/qml/ui/Sections.js`, ps3/ps5 `Sections.js`,
  `steam/ui/Glyph.qml`,
  `ui/universe_ui/screens/search.py`, `ui/tests/test_host.py`,
  `site/src/content/docs/docs/settings/index.mdx`, `site/media/takes.toml`.
- Dev tooling fixes for this host: `flake.nix` shellHook strips bad
  `NIX_LDFLAGS` rpath when checkout path has spaces; `justfile` `ui` recipe
  quotes `ui_bin`.

## 3. Local environment setup (working)

- Host CachyOS/Arch, non-root; `sudo` requires a password, so no system
  package install was used from the agent.
- User-local tools in `~/.local/bin`:
  - `just` 1.60.0.
  - `nix` is a standalone shell wrapper (NOT a symlink to nix-portable now)
    that runs `/usr/bin/bwrap` mounting `~/.nix-portable/nix` at `/nix` and
    execs `~/.nix-portable/bin/nix "$@"` with `NIX_CONF_DIR`, `NIX_REMOTE=local`,
    `SSL_CERT_FILE`. It works offline in <1 s.
  - `~/.local/bin/nix-portable` is gone (it was accidentally overwritten and
    then deleted). Do not recreate or overwrite `~/.local/bin/nix` with symlink
    or `cat >` through symlinks: that caused runaway recursive `nix-portable
    nix nix ...` CPU loops (all killed).
- Rootless Nix store under `~/.nix-portable` ~7.9 GB.
- All Rust crates are now in `~/.cargo/registry/cache`; use
  `CARGO_NET_OFFLINE=true` for Cargo/just commands. `abrir-app.sh` exports it.
- `just build` compiled Rust (~4m25s), `just develop` built `.venv` with
  `universe-core`, `just env` wrote `.dev/config/config.toml`.
- Root path has a space (`Default Project`), which caused:
  - Linker `-rpath` split error -> fixed in `flake.nix` shellHook by
    stripping the unquoted `-rpath .../outputs/out/lib` token from
    `NIX_LDFLAGS`.
  - Just `ui` recipe path split -> fixed by quoting `{{ ui_bin }}` in
    `justfile`.
  - Existing test
    `test_render.py::test_the_tab_bar_search_finds_the_settings_under_the_games`
    fails because QML returns decoded `file:///.../Default Project/...` while
    Python `Path.as_uri()` returns `%20`. Pre-existing environment/path issue,
    unrelated to Graphics.
- Wayland/EGL fix for Nix Qt on non-NixOS:
  - Nix libglvnd read host `/usr/share/glvnd/egl_vendor.d/50_mesa.json` with
    relative `libEGL_mesa.so.0` not found by Nix loader; adding `/usr/lib`
    globally broke QtNetwork (host libs shadowed Nix libs).
  - `abrir-app.sh` now generates `.dev/egl_mesa.json` with absolute
    `/usr/lib/libEGL_mesa.so.0`, builds `.dev/egl-libs` with symlinks to only
    libEGL_mesa's host dependency closure (excluding libc/libm/libdl/
    libpthread/librt/libgcc_s/libstdc++), and sets
    `__EGL_VENDOR_LIBRARY_FILENAMES`, `LIBGL_DRIVERS_PATH`,
    `VK_ICD_FILENAMES`, and appends `.dev/egl-libs` to `LD_LIBRARY_PATH`.
  - Verified visible Wayland launch with Qt OpenGL 4.6 exits 0.

## 4. How to run / test

- Open app (dev profile, first launch defaults to windowed 1920x1080 in
  `.dev/state/ui-memory.json`):
  ```sh
  ./abrir-app.sh
  # or fixture library:
  ./abrir-app.sh --fake --no-gamepad
  ```
  `abrir-app.sh` adds `~/.local/bin`, sets `NP_RUNTIME=bwrap`,
  `CARGO_NET_OFFLINE=true`, configures host Mesa EGL, defaults dev memory to
  windowed, then runs `just ui "$@"`.
- Fast manual launch: `./abrir-app.sh --fake --windowed` (note explicit
  `--windowed` overrides saved display mode for that run).
- Tests run and passing:
  - `~/.local/bin/nix develop --quiet --command .venv/bin/python -m pytest -q
    ui/tests/test_graphics.py -x --reruns 0` -> **9 passed**.
  - `test_host.py -k 'fullscreen_hands or saved_desktop_window_mode'` ->
    **3 passed**.
  - `test_layout.py -k 'settings:graphics'` -> **84 passed** (all looks,
    schemes/text variants, sizes).
  - `tools/docs-media check` -> 0 errors.
  - `just lint python fmt js shell` -> passes (2 pre-existing site Astro js
    warnings only).
  - Offscreen smoke `./abrir-app.sh --fake --no-gamepad --quit-after 2000` ->
    exit 0; visible Wayland smoke `--quit-after 2500` -> exit 0 with EGL.
- Test invocation caveat: use `~/.local/bin/nix develop --quiet --command
  .venv/bin/python ...` and `CARGO_NET_OFFLINE=true` for just recipes.
- Full `just test ui` was started but cancelled by a server restart; rerun
  when needed. The one known pre-existing failure is the path-space URL test
  above.

## 5. Current git state / notes

- Untracked new files: `.opencode/`, `opencode.json`, `abrir-app.sh`,
  `PROJECT_NOTES.md`, `ui/universe_ui/display.py`, `ui/universe_ui/qml/ui/
  Graphics.js`, `ui/universe_ui/qml/wiiu/assets/icons/set-graphics.svg`,
  `ui/tests/test_graphics.py`.
- Real worktree changes plus `.claude/` deletions; temporary helper scripts
  `continuar-setup.sh` and `tools/fetch-crates-once.py` were removed.
- When stopping stray dev processes: do not use `pkill -f` with patterns
  contained in the shell command itself (it killed the tool shell). Kill known
  PIDs, or use Python scanning `/proc`; earlier rogue `qmlformat` and runaway
  `nix-portable` were killed.
- No background jobs should be left running; before shutting down ensure no
  `universe-ui`, `pytest`, `qmlformat` or `nix-portable` processes remain.

## 6. Interface language selector + es-419 (implemented and tested)

### Behaviour
- `api.language` (`ui/universe_ui/language.py`) persists `language` (`en` /
  `es-419`) in `ui-memory.json`, shared by every look; default stays `en`.
- Selector offers `English` and `Español (Latinoamérica)` (BCP 47 `es-419`);
  unknown/spanglish-looking tags normalize (`es*` -> `es-419`, `en*` -> `en`,
  otherwise `en`).
- Display-time translator: `Language.tr(text, revision)` returns the
  es-419 dictionary entry when the current language is `es-419`, else the
  source text (and always falls back to source for unknown strings).
- `ui/universe_ui/translations_es.py` holds `ES_419` (1022 unique entries),
  neutral Latin American Spanish (tú, no vosotros/ordenador, gaming terms).
- QML `text:` bindings across the looks were mechanically wrapped as
  `api.language.tr((expr), api.language.revision)` so changing language
  re-evaluates them live; block `text: { ... }` bindings were skipped. A
  pre-wrap backup is at `/tmp/opencode/qml_before_language.tar`; wrapper at
  `/tmp/opencode/wrap_text.py` (idempotent).
- Settings › Language section added in all six looks, with
  `ui/universe_ui/qml/ui/Language.js` (`rows`, `choose`, `name`); `choose`
  accepts raw labels, codes or translated labels. Icons: WiiU
  `set-language.svg`; Steam `Glyph.qml` draws `language: "language"`.
- Settings search indexes `Language` (synonyms: language, idioma, español,
  spanish, english, inglés, translate, traducción, locale, region).
- Reprise `SectionList` now puts its entries in a clipped `Flickable`
  centered on the current entry, and `SettingsPage` reserves the hint bar in
  `room`, so all 17+ sections fit at the largest text size without touching
  the hint bar. `SectionList.qml` was formatted by `qmlformat`.

### Files
- Added: `ui/universe_ui/language.py`,
  `ui/universe_ui/translations_es.py`,
  `ui/universe_ui/qml/ui/Language.js`,
  `ui/universe_ui/qml/wiiu/assets/icons/set-language.svg`,
  `ui/tests/test_language.py`.
- Modified: `ui/universe_ui/api.py`,
  `ui/universe_ui/screens/search.py`,
  `ui/universe_ui/qml/ui/Sections.js`,
  `ui/universe_ui/qml/ps3/pages/Sections.js`,
  `ui/universe_ui/qml/ps5/pages/Sections.js`,
  all six `SettingsPage.qml`, Steam/Switch2/WiiU `SectionList`/`SettingsRows`/
  `Glyph` icon mappings, `ui/universe_ui/qml/ui/SectionList.qml`,
  `site/src/content/docs/docs/settings/index.mdx`, `site/media/takes.toml`
  (`settings-language`), and ~301 QML files with wrapped `text:` bindings.

### Tests / checks
- `ui/tests/test_language.py` -> **9 passed** (selector in all six looks,
  live translation and back, persistence across looks/memory, defaults and
  fallback, search).
- `ui/tests/test_graphics.py` -> **9 passed** (regression).
- `ui/tests/test_layout.py -k 'settings:language'` -> **84 passed**
  (all looks, variants, sizes).
- `ui/tests/test_docs_media.py` -> 23 passed; one unrelated environment
  failure (`tools/ui-record` needs `UNIVERSE_BIN` via just/GPU shim).
- `ruff check` + `ruff format --check` clean on touched Python;
  `tools/fmt --check qml` clean after formatting the 7 wrapped QML files.

## 7. Graphics: window mode / resolution fix

#encargado de los graficos

### Bug
- Picking Windowed after Borderless fullscreen or Exclusive fullscreen left the window at full-screen size
  (e.g. saved `windowed` + `1600x900` still filled the 1920x1080 screen on Wayland/KWin).
- Cause: changing `FramelessWindowHint` or leaving `FullScreen` recreated/reconfigured the platform window;
  the compositor's late configure landed after `setGeometry()` and restored the old full-screen size.
  Picking the already-saved resolution or mode returned early in `Display._set_resolution/_set_mode`, so
  there was no way to snap the window back without changing to another value and back.
- Everything else in Graphics (stored values, labels, picker mapping, translation) was verified unchanged.

### Fix (only related files touched)
- `ui/universe_ui/display.py`:
  - Split placement into `_place_windowed()` / `_place_borderless()`.
  - Mode changes enter a short settle window (`SETTLE_MS = 350`); if a late resize/configure (or frame
    theme change) puts the window at the wrong size during it, placement is re-applied and the timer
    re-armed. `widthChanged`/`heightChanged` drive this; `_placing` prevents recursion.
  - Window validity checked with `shiboken6.isValid()` so closing/recreating windows leaves no timer crash.
  - Selecting the current mode or resolution now re-applies the saved geometry instead of returning early
    (still without emitting `changed` when the stored value did not change).
- `ui/tests/test_graphics.py`: added
  `test_picking_the_current_mode_or_resolution_snaps_the_window_back`.

### Verification
- Nested KWin Wayland probe (`kwin_wayland --virtual 1920x1080`, `QT_QPA_PLATFORM=wayland`):
  startup windowed 1600x900 was 1600x900; borderless -> 1920x1080; back to windowed -> 1600x900;
  exclusive -> FullScreen 1920x1080; back to windowed -> 1600x900 (both transitions passed).
- `ui/tests/test_graphics.py`: 10 passed.
- `ui/tests/test_layout.py -k "settings:graphics"`: 84 passed (all looks/variants/sizes).
- `ruff check`, `ruff format --check`, `pyright` clean on `display.py` and `test_graphics.py`.

### Follow-up: Windowed 720p -> Borderless fullscreen

#encargado de los graficos

- Borderless fullscreen now uses the same Qt `FullScreen` visibility and exact screen bounds as
  Exclusive fullscreen, keeping `FramelessWindowHint` so it stays borderless. Previously it was a
  `Windowed` frameless window manually sized to `screen.geometry()`, which the compositor could
  position/constrain differently (e.g. panels/struts) and which broke when coming from 720p.
- `Display._apply` borderless branch sets `FramelessWindowHint` and `Visibility.FullScreen`; exclusive
  also guards `setVisibility(FullScreen)` so transitioning between them does not churn.
- Updated `ui/tests/test_graphics.py` to pin borderless == FullScreen with frameless flag, and its
  geometry equal to exclusive's screen bounds; windowed 1280x720 -> borderless verified in the test.
- Nested KWin Wayland probe: windowed 1280x720 -> borderless `Visibility.FullScreen flags 2049
  (0,0,1920,1080)` -> exclusive `flags 1 (0,0,1920,1080)` -> borderless back -> windowed 1280x720.
- Checks: `test_graphics.py` 10 passed; ruff/format/pyright clean.

## 8. PS5 theme sounds

#encargado del sonido

### Objetivo
- Reproducir en el look PS5 los 45 efectos FLAC del sistema PS5 descargados en
  `/home/astra/Downloads/Sonidos e ps5/`, con nombres semánticos, sin romper los WAV
  existentes ni los overrides de usuario.
- No tocar archivos de otros encargados (display/gráficos/idioma/QML ajeno).

### Implementación
- Copiados los 45 FLAC verificados con `flac -t` a
  `ui/universe_ui/qml/ps5/assets/sounds/` (nombres como `enter.flac`, `cancel.flac`,
  `focus-move.flac`, `open-control-center.flac`, etc.). Los WAV superiores se conservan.
- `ui/universe_ui/qml/sound/SoundPool.qml`:
  - nuevo mapa `sources` (cue → archivo) y helper `urlOf()` (relativo a `dir` o URL absoluta);
  - precedencia al resolver un cue:
    `overrides[archivo] || overrides[name] || sources[archivo] || sources[name] || dir/name.wav`;
  - `lastPlayed[name]` se anota siempre antes de comprobar si la voz está Ready;
  - se mantiene el filtro de 15 ms para el mismo cue y el ciclo de voces.
- `ui/universe_ui/qml/ps5/sound/Sound.qml`:
  - `sources` con los 45 FLAC mapeados a cues semánticos;
  - `poolSizes` con voces por cue; comprobado que los 45 referenciados existen en disco
    y no hay FLAC sin mapear.
  - `tick→focus-move`, `type→text-input`, `edge→cannot-move-focus`,
    `ok`/`launch→enter`, `back→cancel`, `select→switch-on`, `open→open-dialog`,
    `panel→open-control-center`, `home→open-home`, más cues dedicados.
- `ui/universe_ui/qml/ps5/theme.qml`:
  - `play()` traduce `deselect` → `switch-off`;
  - logout usa `logout`; favoritos usan `switch-on`/`switch-off`;
  - `api.home.achievementUnlocked` reproduce `trophy` o `platinum-trophy` (grado platino).
- Diálogos/menús/modales:
  - `Dialog.qml`: apertura `open-error-dialog` si hay opción peligrosa, si no `open-dialog`;
    aceptación `no-dialog`/`yes-dialog`/`neutral-dialog` según etiqueta.
  - `Modal.qml` gana `sound` (por defecto `open`) reproducido al presentarse.
  - `FolderSheet.qml` → `open-dialog`; `Menu.qml` → `open-option-menu` / cierre
    `close-option-menu`; toggle con `switch-on`/`switch-off`; fila con `sound` propio.
  - `TextSheet.qml` → `passcode` si es secreto, si no `open-osk`; `KeyPanel.qml`
    emite `backspace`, `error-text-box` al máximo y `focus-keyboard` en navegación de teclado.
- `ControlCenter.qml`:
  - apertura/cierre `open-control-center`/`close-control-center`;
  - cambio de panel `change-panel`/`change-panel2`;
  - slider `slider`, captura `screenshot`, toggles `switch-on`/`switch-off` y mute;
  - cancelar/cerrar ya no duplica `back`.
- `Toast.qml`: `Connections` a `Base.Notices.currentChanged` reproduce
  `error-toast`, `interactive-toast` (si tiene `key` o se conserva) o `informative-toast`.
- Toggles/acciones en `HomePage`, `LibraryPage`, `PlayerPage`, `LibraryDrawer`,
  `InstallPage`, `OnboardingPage`, `SettingsPage`: favoritos, pestañas, compra/instalación,
  ajustes on/off usan `switch-on`/`switch-off` o `change-space`/`purchase` donde aplica.

### Decisiones
- Se conservan todos los WAV superiores porque los tests existentes del generador y de
  temas recorren `*.wav` y el fallback debe seguir funcionando.
- Los FLAC se resuelven desde `ps5/assets/sounds` vía `sources`; un override del usuario
  (por archivo o por cue) manda, igual que antes.
- Cues sin flujo real en la app (`join-party`, `leave-party`, `face-recognition`,
  `voice-recognition-*`, `undefined`, algunos de agente) quedan mapeados pero no se fuerzan
  en pantallas donde no ocurre el evento.

### Pruebas / verificación
- `ui/tests/test_themes.py`:
  - `test_the_ps5_sound_pool_maps_every_bundled_effect`: los 45 FLAC referenciados
    existen, no faltan ni sobran, y cada cue tiene pool;
  - `test_a_pool_sources_start_in_its_folder_and_an_override_wins`: precedencia
    sources/overrides/fallback a WAV;
  - tests previos de pool/carpeta/quick-second-press siguen verdes.
- `ui/tests/test_ps5.py`:
  - `test_the_ps5_home_keys_play_their_sound_cues` (favorito, cambio de pestaña,
    menú Start, trofeo/platino);
  - `test_the_ps5_control_center_keys_play_their_sound_cues` (abrir, barra, panel,
    slider, cerrar, captura).
- Verificado con `QSoundEffect` real que los FLAC cargan en `Status.Ready` con FFmpeg
  de QtMultimedia (igual que WAV).
- `test_themes.py` + `test_ps5.py`: 61 passed.
- `test_layout.py -k "ps5 ..."` afectados: sin errores tras usar el Python con
  `universe_core`; los fallos previos eran del intérprete nix sin la extensión.
- `tools/lint python`, `tools/fmt --check qml`, `tools/lint js` limpios en lo del sonido
  (los 2 warnings de sitio JS son preexistentes y ajenos).

### Ajuste de volumen (sonido audible)
#encargado del sonido
- Los FLAC originales venían muy bajos (picos de -15 a -31 dB; `focus-move.flac`
  con pico -27.3 dB y media -41 dB), así que parecían inaudibles frente a la música
  de fondo (volumen 0.28).
- Normalizados los 45 FLAC en `ui/universe_ui/qml/ps5/assets/sounds/` a pico
  -1.5 dB con `ffmpeg -af volume=...` manteniendo FLAC sin pérdida y mismas
  frecuencias/canales; `flac -t` pasa en los 45. `undefined.flac` es silencio
  intencional y sigue en -91 dB.
- Comprobado con `QSoundEffect` real que los FLAC cargan `Status.Ready` y
  `isPlaying()` pasa a `true` al llamar play.
- Tests de temas y PS5 siguen en verde tras la normalización.

### Causa real de "no se oyen los efectos"
#encargado del sonido
- `pactl list sink-inputs` mostró que los streams de `QSoundEffect` (`media.role=event`,
  `module-stream-restore.id=sink-input-by-media-role:event`) estaban **Mute: yes**
  en PipeWire/WirePlumber, mientras el stream de `HomeMusic` no tiene ese rol y sonaba.
- El estado de WirePlumber (`~/.local/state/wireplumber/stream-properties`) tenía
  `Output/Audio:media.role:Notification={"mute":true,...}`; los streams `event` de
  QSoundEffect heredaban ese mute. No era un fallo del código QML: `QSoundEffect`
  reportaba `playing=true` y el sink seguía silenciado.
- Se desmutearon los streams (`pactl set-sink-input-mute ... 0`), lo que persistió
  el estado de WirePlumber a `mute:false`; un `QSoundEffect` nuevo ya nace sin mute.
  Basta reiniciar la app para que recree sus streams y recargue los FLAC normalizados.

### Reequilibrio efectos vs música
#encargado del sonido
- La música de fondo (`Kit/HomeMusic.qml`) sigue en `volume: 0.28` sin cambios.
- Los efectos a pico -1.5 dB tapaban demasiado la música; bajados a pico **-9 dB**
  (ganancia -7.5 dB sobre los FLAC normalizados), manteniendo FLAC y `flac -t` OK.
- Reiniciar la app para recargar los FLAC.

## 9. Spanish translation completion + JSON language packs

#encargado de idioma

### Objetivo
- Completar la traducción es-419 de todo el texto visible: QML, JS de QML, pantallas Python,
  etiquetas/descripciones del core y cadenas dinámicas/compuestas.
- Dejar preparada la migración de datos de idioma a paquetes JSON por código.

### Implementación
- `ui/universe_ui/translations_es.py`:
  - `ES_419` ampliado con etiquetas de interfaces, ajustes, menús, diálogos, JS, manifests del
    core y textos de error/estado (~2400 entradas).
  - `PATTERNS`: plantillas regex para cadenas dinámicas (versiones, contadores/plurales,
    horas jugadas, fechas/meses, estados de descarga, confirmaciones, rutas, nombres de
    juegos capturados sin traducir).
- `ui/universe_ui/language.py`:
  - `translate()` resuelve: diccionario exacto -> patrones -> formas en mayúsculas/minúsculas
    -> separación recursiva por líneas, `  ·  `, ` · `, ` | ` y frases `. ` -> meses de fecha.
  - Carga opcional de packs JSON en `ui/universe_ui/translations/<code>.json`
    (`{code, label, strings, patterns}`) y autodescubre idiomas nuevos; si no existe el JSON
    de es-419 usa la tabla Python como fallback y fusiona claves del JSON si aparece.
  - Paquetes cacheados (`_COMPILED`, `_PACK_DATA`); nada de leer JSON en cada consulta.
- Preparación de migración:
  - `ui/universe_ui/translations/README.md` documenta el formato del pack y el flujo.
  - `tools/export-translations [OUT_DIR]` exporta `ES_419` + `PATTERNS` a `es-419.json`
    (probado en `/tmp/opencode/trans-test`: 2493 strings, 421 patrones).
  - `ui/pyproject.toml`: `translations/*.json` añadido a `package-data`.
- `ui/tests/test_language.py`: nuevos tests de cadenas dinámicas/compuestas y de sustitución
  de la tabla integrada por un pack JSON temporal (11 passed).
- No se tocó lógica de Rust/core, claves internas, IDs ni valores persistidos; solo la capa
  de presentación. Se conservó el trabajo ajeno de sonido/Gráficos.

### Verificación
- `pytest ui/tests/test_language.py`: 11 passed.
- `tools/fmt --check python qml js nix` y `tools/lint python fmt js shell`: ejecutados al
  cerrar la fase; ver resultado en la conversación/commit.

## 10. Sound settings: music and effects volume bars

#encargado de idioma

### Objetivo
- Añadir en Settings › Sound dos opciones con barra arrastrable:
  - volumen de la música de fondo (HOME);
  - volumen de los efectos de sonido del lanzador.

### Implementación
- `ui/universe_ui/sound.py` (nuevo): `Sound` QObject con `musicVolume` (por defecto 28)
  y `effectsVolume` (por defecto 100), límites 0..100, `setVolume("music_volume"|"effects_volume", valor)`,
  señal `changed` y persistencia en `ui-memory.json` (`musicVolume`, `effectsVolume`).
- `ui/universe_ui/api.py`: `_sound = Sound(self._memory, self)` y propiedad `api.sound`.
- Aplicación en vivo:
  - `qml/kit/HomeMusic.qml`: `volume: api.sound.musicVolume / 100`.
  - `qml/sound/SoundPool.qml`: nueva propiedad `volume`; las voces `SoundEffect` la enlazan.
  - `qml/{sound,ps5,ps3,steam,wiiu,switch2}/sound/Sound.qml`: `volume: api.sound.effectsVolume / 100`.
  - `qml/ui/Boot.qml`: el timbre de arranque usa `effectsVolume / 100`.
- UI:
  - `qml/ui/Volumes.js` (nuevo): filas `music_volume` / `effects_volume` y ajuste por pasos de 5.
  - `qml/ui/SliderBar.qml` (nuevo): barra arrastrable con porcentaje; ratón/táctil vía `DragHandler`.
  - Settings Sound en las seis apariencias muestra las dos filas `type: "slider"` encima de las salidas.
  - Soporte de slider en `ui/SettingsRow.qml` + `SettingsCards.qml`, `ps5/ui/SettingsRows.qml`,
    `steam/ui/SettingsRows.qml`, `wiiu/ui/SettingsRows.qml`, `switch2/ui/SettingsRows.qml` y
    `ps3/ui/XRows.qml` + `XColumn.qml` (barra dibujada en XColumn).
  - Teclado/mando: Izquierda/Derecha sobre la fila enfocada baja/sube 5 %; A sobre una fila slider no abre editor.
  - Traducciones es-419 añadidas a `translations_es.py`.
- Docs/toma: `site/src/content/docs/docs/settings/index.mdx` documenta las barras y añade `Shot settings-sound`;
  `site/media/takes.toml` incluye la toma `settings-sound`.

### Verificación
- `ui/tests/test_sound.py` (nuevo): 9 passed (persistencia, arrastre táctil y teclado en las seis apariencias,
  HomeMusic sigue `musicVolume`, voces de SoundPool siguen `effectsVolume`).
- `ui/tests/test_layout.py -k settings:sound`: 84 passed.
- `ui/tests/test_themes.py`: 41 passed.
- `tools/docs-media check`: 31 takes, 0 errors.
- `tools/fmt --check python qml js nix`: OK. `tools/lint python fmt js shell`: OK (solo los 2 warnings preexistentes de `site/src/layouts/Landing.astro` y `site/src/pages/index.astro`).

## 11. Importar configuración de arranque de Steam

### Objetivo
- Al importar/actualizar juegos de Steam (scan, adopt, install, update), copiar automáticamente
  sus opciones de arranque de Steam a `game.toml` para que funcionen igual lanzados desde Universe.

### Implementación
- `sources/steam/bin/source`:
  - `localconfig_files()` / `launch_options()` leen `userdata/<cuenta>/config/localconfig.vdf`
    (cuenta firmada en `loginusers.vdf`; si no hay, el localconfig más reciente) en
    `UserLocalConfigStore/Software/Valve/Steam/apps/<appid>/LaunchOptions` y variantes,
    con `config.vdf` como respaldo antiguo.
  - `parse_launch_options()`: asignaciones `VAR=valor` al inicio -> `env`; comando antes de
    `%command%` -> `wrapper`; lo posterior -> `args`; sin `%command%`, toda la línea son `args`.
    Comillas rotas se ignoran con log, sin fallar el scan.
  - `installed_event()` emite `args`, `env`, `wrapper`, `working_dir` (también de
    `workingdir` del launch entry de appinfo) y `dll_overrides` si los hay.
- `crates/universe/src/core.rs`:
  - `import_launch()` aplica esos campos a juegos nuevos y a existentes si el valor está vacío
    o coincide con el último importado por esa fuente; un valor editado a mano se respeta.
  - Guarda la última importación en `[launch_import.<source>]` dentro de `game.toml`.
  - No cambia la regla existente de `prefix`/`proton` (solo al entrar en la biblioteca).
- `sources/test_protocol.py`: campos opcionales nuevos validados por tipo.
- Docs: `docs/api.md` (protocolo fuente) y `site/src/content/docs/docs/library/stores.mdx`.

### Tests
- `sources/steam/tests/test_steam.py`: 3 tests nuevos de parseo/lectura de LaunchOptions,
  workingdir, comillas rotas, respaldo config.vdf y cuenta activa.
- `crates/universe/src/core.rs`: test de importación en juego nuevo/existente y edición manual.
- `sources/steam/tests/test_steam.py` + `sources/test_protocol.py -k steam`: 33 passed.
- `cargo test -p universe --lib core::tests`: 38 passed; fallo preexistente ajeno en
  `a_session_with_nothing_captured_is_refused_its_entry_and_told_why`.
- `tools/lint python`: ok; `cargo fmt`: aplicado.

### Ampliación tras probar en esta máquina (Guilty Gear / FIFA 22)
- Steam 42+ escribe `appcache/appinfo/appinfo_XX.vdf` (magic `0x0756442A`) en vez de `appinfo.vdf`:
  `AppInfo` ahora indexa todos los shards (cabecera 44 B, índice, tabla de strings, datos; el VDF
  empieza 20 B tras el SHA-1 del blob).
- `shortcuts.vdf` (juegos no-Steam en Steam): `cmd_scan` y `cmd_library` emiten también sus juegos;
  id = `appid & 0xFFFFFFFF` (clave de `CompatToolMapping`), `Exe`/`StartDir` sin comillas, opciones
  de `LaunchOptions`/localconfig, runner linux si el objetivo no es Windows, prefijo en
  `compatdata/<id>`, Proton de su mapping.
- `tool_folder` busca also en `STEAM_EXTRA_COMPAT_TOOLS_PATHS` y dirs del sistema
  (`/usr/share/steam/compatibilitytools.d`, etc.): resuelve `proton-cachyos-slr`.
- El core ahora sincroniza `prefix`/`proton` de juegos existentes con la misma regla anti-pisado
  del marcador `[launch_import.<source>]` (si estaba vacío sin marcador se importa; si se limpió a
  mano después de importar, se respeta).
- Tests: `sources/steam/tests/test_steam.py` (sharded appinfo, shortcuts, compat tool del sistema) +
  `core.rs` (`an_existing_store_game_takes_its_changed_prefix_and_proton_until_edited`).
- Verificado con el Steam real de la máquina: 1384160 -> `GGST.exe`,
  `/usr/share/steam/compatibilitytools.d/proton-cachyos-slr`; FIFA 22 -> `FIFA22.exe`, env
  `MAKO_PROFILE=2x FG`, wrapper `mako-launch`, `proton-cachyos-slr`, prefijo y working dir.

### Correcciones tras probar Guilty Gear y FIFA 22 en `.dev`
- `sources/steam/bin/source`: `launch_entry` ya no descarta entradas con `BetaKey`; las incluye
  con menor prioridad que una entrada normal (Steam marca la única entrada de GGST con
  `BetaKey: debug`). Test nuevo `test_a_launch_entry_marked_with_a_beta_key_is_used_when_it_is_the_only_one`.
  El scan real ya emite `exe: "GGST.exe"` para 1384160.
- La opción **Ajustes › Ajustes predeterminados de juegos › Importar de: Steam** ejecuta
  `core.scan("steam")`, recarga la biblioteca, refresca arte y avisa cuántos juegos entraron.
- Fallo de arranque de FIFA en este host: el unit systemd corre fuera del bwrap de nix-portable,
  que no ve `/nix/store`; `target/debug/universe` tenía intérprete `/nix/store/.../ld-linux` y el
  plan usaba `/nix/store/.../setpriv|env`. `justfile`:
  - `build` copia y `patchelf --set-interpreter /lib64/ld-linux-x86-64.so.2 --remove-rpath` a
    `target/debug/universe` cuando `/nix/store` no existe (rename atómico, no falla con el binario
    en uso por `controller watch`).
  - `ui` antepone `/usr/local/bin:/usr/bin:/bin` al `PATH` dentro de `nix develop`, para que
    `gamescope`, `setpriv`, `env`, `umu-run`, `mangohud` del host se resuelvan fuera del bwrap.
- `.dev` actualizado con `universe scan steam`: `guilty-gear-strive` ya tiene `GGST.exe` y
  `proton-cachyos-slr`; `.dev` pending launch fallida de FIFA se cerró al reconciliar.

### Persona 5 Royal: SteamAPI no inicializa en el launcher
- En Proton CachyOS/GE recientes, con `UMU_ID` y sin `UMU_USE_STEAM=1`, Proton desactiva
  `lsteamclient` y arranca por `umu.exe`; los juegos que usan SteamAPI (P5R) muestran
  "Unable to initialize SteamAPI". El hook `pre-launch` de Steam ahora añade
  `STEAM_COMPAT_CLIENT_INSTALL_PATH=<steam_root>` y, para apps con manifiesto (no shortcuts),
  `UMU_USE_STEAM=1` para que corra por el `steam.exe` de Proton. Tests de pre-launch actualizados.
- Gamescope es opcional (Settings › Game defaults › Display › Gamescope); lanzar por Universe
  conecta SteamAPI si el hook lo consigue, pero no es un `steam://rungameid` completo (sin
  sincronización previa de Steam Cloud ni unit de Steam).

## 12. Importar juegos configurados de Faugus Launcher

### Objetivo
- Importar juegos ya configurados en Faugus (`~/.local/share/faugus-launcher/games.json` y
  `~/.config/faugus-launcher/config.json`, respetando XDG) conservando ejecutable, prefijo,
  Proton/runner, argumentos de lanzamiento (env, wrappers, toggles), argumentos del juego
  (incluido `gamescope ... -- %command% ...`), MangoHud, GameMode, Wayland/SDL/WoW64,
  comandos pre/post, horas de juego, oculto, ids de tienda y arte local (cover/banner/icon).

### Implementación
- `crates/universe/src/faugus.rs` (nuevo):
  - `convert()` traduce cada entrada de `games.json` a `Game`; resuelve `Default` y
    `Proton-CachyOS (System)`/`*-Latest` contra `config.json` y los directorios de
    `compatibilitytools.d` (Steam nativo/Flatpak, UMU, sistema).
  - Variables `PROTON_*` y `WINEDLLOVERRIDES` se mueven a campos `launch.*` reutilizando
    `lutris::lift_toggles`/`parse_dll_overrides`; `Linux-Native` -> runner `linux`;
    manifiestos GOG junto/alrededor del exe -> fuente `gog`; `steam_app` -> `metadata.steam_appid`.
  - Datos propios de Faugus se guardan en `[faugus]` del `game.toml`.
  - `import(config, apply)` escribe juegos nuevos, importa arte y crea una sesión
    `import-faugus` con las horas (resta lo ya cubierto por grabaciones); no pisa juegos existentes.
  - `pending()` alimenta `discover`.
- Core/CLI/Python/desktop:
  - `Core::import_faugus(apply)`, binding PyO3 `import_faugus`, CLI
    `universe import-faugus [--apply]`.
  - `discover` añade el launcher `faugus` (`via: "faugus"`).
  - Universe UI: fila **Import from Faugus** en Agregar juego (base y `kit`; icono PS3),
    `AddGameForm.previewFaugus/importFaugus`, onboarding (`IMPORTERS` incluye `faugus`),
    `CoreClient.importFaugus`, FakeCore (`import_faugus`, pending discover).
  - Universe Desktop: fila de importación Faugus en Add Games y onboarding.
- Docs/idioma:
  - `docs/api.md` (`import_faugus`, `discover`, `import-faugus --apply`).
  - `site/src/content/docs/docs/library/add-a-game.md` menciona Faugus.
  - `ui/universe_ui/translations_es.py`: cadenas y patrones nuevos de Faugus.

### Pruebas
- `cargo test -p universe faugus::tests` -> 5 passed.
- `ui/tests/test_add.py` + `ui/tests/test_onboarding.py -k 'faugus or add_form_rows or games_found'`
  -> 5 passed.
- `cargo check -p universe-desktop` (en nix develop) OK.
- `cargo fmt --check` en archivos tocados OK; `ruff check`/`ruff format --check` Python tocado OK;
  `tools/fmt --check qml` OK; `tools/docs-media check` -> 31 takes, 0 errors.

## 13. Ajustes › Juegos: Importar de: Steam / Faugus + diagnóstico de Genshin

### Menú de importación en Game defaults › Launch
- La fila `import_from` (antes `import_steam`) ahora es un `enum` con opciones
  `Steam` y `Faugus` (display `Steam, Faugus`), en `ui/universe_ui/screens/launch.py`.
- `LaunchForm.importFrom(source)` despacha a `importSteam()` o `importFaugus()`;
  `importFaugus()` llama a `core.import_faugus(True)`, recarga la biblioteca, refresca arte
  y avisa juegos/horas importadas.
- QML actualizado en las seis apariencias: al activar la fila se abre el selector
  (`editor.edit` en Universe, `rows.edit` en PS3/PS5/Steam/Switch2/WiiU) y al elegir
  importa de la fuente elegida.
- Tests: `test_screens.py` (importFrom Steam/Faugus) y `test_render.py` (fila y selección
  en menú de Steam y Faugus). `test_layout.py -k settings:launch`: 84 passed.
- Docs: `stores.mdx` ahora indica **Import from:** → **Steam**/**Faugus**.
- `translations_es.py`: cadenas nuevas del selector/descripción.

### Reimportación sobre un juego existente
- `faugus::import` ahora actualiza un juego existente si es el mismo ejecutable y es:
  una importación previa de Faugus (`[faugus]`), manual, o un shortcut no-Steam de Steam
  (`source.kind == "steam"` con `source.dir` fuera de `steamapps`).
- La actualización reemplaza `launch`/`source`/`platform`, limpia `[launch_import.steam]`,
  guarda `[faugus]` y reporta el id en `imported` y `updated`; una segunda pasada ya lo omite.
- `core::unclaimed` excluye juegos con marcador `[faugus]` para que un scan de shortcut de
  Steam con el mismo título no vuelva a reclamarlos.
- Test nuevo en `faugus::tests`: `an_existing_game_with_the_same_program_takes_the_faugus_launch_settings`
  (dry-run no escribe, apply actualiza y una segunda pasada queda en `skipped`). Total 6 passed.
- Aplicado en `.dev` con `universe import-faugus --apply`: actualizó Genshin Impact y
  Project Home (HoyoPlay ya estaba oculto/eliminado y sin cambios).

### Por qué no abrió Genshin Impact (log revisado)
- El `game.toml` lanzado no tenía la configuración de Faugus: venía reclamado por un shortcut
  no-Steam de Steam (`Exe=/usr/bin/faugus-launcher`, `--game genshin-impact`), con
  `source.kind=steam`, `store=steam`, `umu_id=umu-2564690383`, args `--game genshin-impact`,
  prefijo nuevo de Universe y sin gamescope/horas/variables de Faugus.
- El journal de `universe-game-genshin-impact-20261228-164225.service` muestra que
  ProtonFixes no aplicó el fix de Genshin (`No main stage global protonfix found for UNKNOWN`)
  por ese `STORE=steam`/id de shortcut; Genshin escribió en
  `/home/astra/Genshin/driverError.log`: `initDriver Failed: Error [4,643,0].` y salió a los 12 s.
- El log bueno de Faugus (`~/.local/share/faugus-launcher/logs/genshin-impact/proton.log`)
  sí aplicaba `UMU_USE_STEAM=1` y `WINE_DISABLE_VULKAN_OPWR=1` como non-steam game.
- Tras el `import-faugus --apply`, Genshin en `.dev` ya tiene prefijo Faugus, DW-Proton Latest
  por ruta, `gamemoderun`, `ENABLE_VKBASALT=1`, gamescope 1600x900 con backend Wayland y
  `store`/`args` de Steam limpios.

## 14. Genshin Impact no abría desde Universe: UMU_CONTAINER_NSENTER

### Diagnóstico
- Con el perfil de Faugus ya importado, ProtonFixes sí aplicaba `UMU_USE_STEAM=1` y
  `WINE_DISABLE_VULKAN_OPWR=1`, pero Genshin seguía escribiendo
  `initDriver Failed: Error [4,643,0]` en `/home/astra/Genshin/driverError.log` y salía
  con código 5.
- Comparando con el entorno de Faugus (`runner.py`): Faugus exporta
  `UMU_CONTAINER_NSENTER=1` (y `UMU_USE_STEAM=1`) para cada juego. Universe no lo hacía.
- Con `UMU_CONTAINER_NSENTER=1`, Genshin queda abierto estable con y sin gamescope
  (probado con `universe play` en primer plano: sigue vivo >20 s y no actualiza
  `driverError.log`; con gamescope también).

### Arreglo
- `faugus.rs`: todo juego Proton importado de Faugus recibe
  `launch.env.UMU_CONTAINER_NSENTER = "1"` (salvo que sus launch_arguments lo
  sobreescriban).
- Perfil `.dev`: Genshin Impact tiene `UMU_CONTAINER_NSENTER = "1"`, `ENABLE_VKBASALT = "1"`,
  `gamescope = true` (se puede desactivar y también funciona), prefijo y Proton de Faugus.
- Test de `faugus::tests` actualizado (`convert_keeps_faugus_launch_settings`).

## 15. PS5: animated world, square art, localized descriptions

- `ui/universe_ui/qml/ps5/ui/ArtBackdrop.qml`:
  - The focused game's world now drifts and zooms slowly (periods in
    `ps5/core/Theme.qml`: `durWorldZoom`, `durWorldDriftX`, `durWorldDriftY`),
    paused behind a game (`Theme.covered`) or when hidden.
  - Video branches were considered and removed; the world is image art.
- Square game art: `ps5/ui/TileArt.qml` gets `objectName: "tileArt"`; the
  existing `square` preference (else cropped `boxFront`) is pinned by a test.
- Localized game descriptions:
  - Rust `crates/universe/src/media.rs`: `steam_language(code)` maps UI codes
    (`es-419` → `latam`, `en` → `english`, …); `steam_details_url_in`;
    `SyncCache` stores `localized` details per language and `details_language`;
    `refresh_in(config, game, force, code)`;
    `refresh_language(config, game, code)` switches a game using cache/Steam.
  - Core `set_language(code, progress)` refreshes every game's description and
    store details, reloading changed games; `refresh_media_of` uses the set
    language. PyO3 exposes `set_language`; typings updated.
  - UI `CoreClient.setLanguage(code)` runs it in the background, emits
    `libraryChanged` once done; `Api` calls it at startup when the saved
    language is not `en` and on every `api.language.changed`.
  - `FakeCore.set_language` restores `metadata_translations.<id>.<code>` over
    the English fields for tests.
- Tests:
  - Rust: `media::tests::a_language_reads_steams_description_in_it_once_and_switches_back_from_cache`.
  - UI (`ui/tests/test_ps5.py`): square tile art, drifting world, description
    following interface language.
  - `test_ps5.py` 23 passed; `test_language.py` + `test_themes.py` 52 passed.
- Docs: `site/src/content/docs/docs/using/looks.mdx` PS5 section.
- Remaining / not done: no direct PSN/PS5 proprietary asset source (not
  official); SteamGridDB animated backgrounds not played; GamesDB non-Steam
  descriptions stay as fetched (Steam only localizes).

## 15. Genshin: vkBasalt, doble MangoHud, escalado y mando PS4 (corregido)

### Diagnóstico (logs de la sesión .dev del 28/12 17:18)
- **vkBasalt / escalado**: `ENABLE_VKBASALT=1` se pasaba en el entorno de
  gamescope; gamescope cargaba la capa (`gamescope[421813]: vkBasalt info…`)
  y además borra esa variable del entorno de su hijo, así que el juego nunca
  recibía la capa. En Faugus la capa sí se cargaba en el juego (CAS/Clarity/
  Colourfulness antes del escalado), por eso el 720p→1080p se veía más nítido.
- **Doble MangoHud**: con `--mangoapp` la HUD la dibuja mangoapp, pero el
  limitador de FPS carga también la capa MangoHud oculta (`no_display`). La
  conf heredaba `toggle_hud=Shift_R+F12` (y MangoHud trae binds por defecto),
  así que Shift_R+F12 ocultaba mangoapp y mostraba la capa oculta.
- **Mando PS4**: `sony_pad` pone `PROTON_SONY_HIDRAW_XINPUT=1`, que solo existe
  en GE-Proton/Proton-GE. DW-Proton (el build de Genshin) no trae esos
  switches; usar `PROTON_PREFER_SDL=1` (su opción `sdlinput`) entrega el mando
  por SDL.

### Cambios
- `crates/universe/src/launcher.rs`:
  - `ENABLE_VKBASALT`/`DISABLE_VKBASALT` (y claves `VKBASALT*`) se sacan del
    entorno de gamescope y se añaden al `env` interno del juego, junto con
    `MANGOHUD=1 MANGOHUD_CONFIGFILE=…`.
  - `layer_conf_text(None, …)` (capa solo limitadora bajo mangoapp) filtra las
    claves de interacción del usuario y escribe todas las claves de MangoHud
    vacías (`toggle_hud=`, etc.), también las que no estaban en la conf.
    `mangoapp_conf_text` conserva las del usuario.
  - `sony_pad` vuelve a ser solo `PROTON_SONY_*` (sin fallback forzado a
    `PROTON_PREFER_SDL=1`, que el juego veía como mando Xbox). Genshin en `.dev`
    vuelve a `DW-Proton Latest` con `sony_pad = "native"`, sin variables Sony:
    el juego lee el mando directo y lo identifica como PS4. El robo de CPU que
    daba tirones en PC/launcher/Genshin era un `qmlformat` huérfano al 99 %
    que dejó colgado `tools/fmt --check`; ya está matado.
  - El valor por defecto de `sony_pad` ahora es `native` (antes `auto`, que
    para juegos sin página de Steam elegía `xinput`/Xbox). `native` deja que
    todos los juegos lean el mando directo; `as an Xbox pad` / `as a DualShock 4`
    / `auto` quedan como traducción explícita en la configuración.
    Actualizados `config.rs`, `launch_keys.rs` (y fixture
    `ui/universe_ui/fixtures/launch_keys.json`), `library.rs`, `forms.rs`,
    `fake_core.py`, tests, `docs/api.md` y guías del sitio.
- Tests nuevos en `launcher::tests`:
  `vkbasalt_runs_in_the_game_not_in_gamescope`,
  `a_playstation_pad_falls_back_to_sdl_on_protons_without_the_sony_switches`,
  y `mangohud_confs_keep_the_users_layout_and_own_the_rest` actualizado.
- Docs: `docs/api.md`, `site/src/content/docs/docs/running/runners.mdx`,
  `site/src/content/docs/docs/running/troubleshooting.mdx`.
- Verificación: `cargo test -p universe launcher::tests --offline` → 28 passed.

## 16. Portada cuadrada desde el .ico del juego

### Implementación
- `crates/universe/src/icons.rs` (nuevo):
  - `game_icon(&Game)`: busca el icono más grande entre los recursos
    `RT_GROUP_ICON`/`RT_ICON` del ejecutable PE (reconstruye un ICO en memoria),
    los `.ico` en la carpeta del ejecutable/juego (un nivel abajo incluido) y,
    como respaldo, el icono PNG que guardó Faugus en `[faugus] icon`.
  - Soporta entradas ICO PNG y DIB mediante `image` con feature `ico`.
  - Si el icono es menor de 512×512 lo amplía con Lanczos3 a 512×512; si ya es
    mayor lo conserva.
- `media::set_square_from_icon`: escribe `media/picked/square.png` (limpia
  cualquier `square.*` previo); `Core::media_set_square_icon`, binding PyO3
  `media_set_square_icon`, cliente Qt `mediaSetSquareIcon`, fake core y CLI
  `universe media <nombre> icon`.
- UI:
  - `ArtworkForm.useGameIcon("square")` emite `applied` y mensaje.
  - Opción **Use the Game Icon** / **Use the game icon** en el menú de la
    ranura cuadrada: kit `ArtworkSlotPage.qml` y las seis `ArtworkPage.qml`
    (Universe/Reprise, PS3, PS5, Steam, Switch 2, Wii U). Traducción es-419.
- Docs: `docs/api.md` (tabla Media) y `site/src/content/docs/docs/library/artwork.mdx`.
- Tests:
  - `cargo test -p universe icons::tests` → 3 passed (ICO multiresolución,
    icono embebido PE y `.ico` junto al exe).
  - `media::tests::the_game_icon_becomes_the_square_pick` → ok.
  - `pytest ui/tests/test_artwork.py` → 6 passed;
    `test_render.py -k artwork` → 9 passed.
  - Probado con el ejecutable real de Genshin: generó `square.png` 512×512
    desde los recursos del PE.

## 17. GGST y P5R no abren: binario propio ausente/no ejecutable para systemd

### Diagnóstico
- Los intentos de GGST y P5R del 28/12 18:33–18:35 fallaron en TODOS los units
  con `status=203/EXEC` / `No such file or directory` sobre
  `target/debug/universe`: el unit del juego es gamescope y su hijo principal
  es `universe splash`, y además `ExecStopPost` y los units auxiliares
  (controller, awake, overlay, fill-screen, saves-backup) lanzan el CLI por
  `paths::self_exe()`.
- `.dev` usa `UNIVERSE_BIN=target/debug/universe`; en este host rootless
  nix-portable el store está dentro del bwrap de `nix develop`, no en el host.
  Cualquier `cargo build`/`cargo test` vuelve a enlazar el binario con
  intérprete `/nix/store/.../ld-linux…`; systemd (fuera del bwrap) no puede
  ejecutarlo. Además, si el binario se reemplaza mientras la UI sigue abierta,
  los units apuntaban a una ruta no ejecutable y el fallo se veía como cierre
  `exit=-1` sin aviso claro. Era general para cualquier juego.
- `paths::self_exe()` devolvía `UNIVERSE_BIN` sin comprobar si existía/era
  ejecutable; `launcher::plan` metía esa ruta en gamescope sin validar;
  `Units::start` validaba el programa principal pero no `ExecStopPost`.

### Arreglo
- `paths.rs`: `is_executable()`, `self_exe()` ignora `UNIVERSE_BIN` ausente/no
  ejecutable y cae al CLI en PATH (host embebido) o argv0/current_exe;
  `self_exe_or_err()` devuelve `Error::Unavailable` claro si no hay CLI
  ejecutable.
- `session::launch` valida antes de hooks/unidades; `session::start` valida de
  nuevo antes de crear el unit y usa la misma ruta resuelta en `ExecStopPost`;
  `launcher::plan` valida al insertar `universe splash` en gamescope;
  `host::Units::start` rechaza un `ExecStopPost` inexistente antes de D-Bus.
- `justfile`: `UNIVERSE_BIN` apunta a `target/debug/universe-run`, un wrapper
  creado por `build` que ejecuta directo si el binario es ejecutable en el host
  y si no lo invoca con `/lib64/ld-linux-x86-64.so.2`; así un `cargo build`/
  `cargo test` posterior no vuelve a romper las sesiones abiertas. Se conserva
  el `patchelf` del binario directo.

### Tests y docs
- Rust: `session::tests::a_stale_universe_bin_does_not_become_the_units_self_call`,
  `host::cgroup::a_stop_post_program_that_is_gone_is_refused_before_systemd_sees_it`.
- UI/core real: `ui/tests/test_client.py::test_a_launch_without_a_runnable_cli_is_refused_before_any_unit`.
- Docs: `docs/api.md` y `site/src/content/docs/docs/running/troubleshooting.mdx`.

### Verificación
- `just build` OK (crea `target/debug/universe-run`; binario directo con intérprete `/lib64/ld-linux-x86-64.so.2`).
- `cargo test -p universe --lib a_stale_universe_bin_does_not_become_the_units_self_call` → ok.
- `cargo test -p universe --lib a_stop_post_program_that_is_gone_is_refused_before_systemd_sees_it` → ok.
- `pytest ui/tests/test_client.py -k a_launch_without_a_runnable_cli_is_refused_before_any_unit` → 1 passed.
- `cargo fmt --check`, `ruff check` y `ruff format --check ui/tests/test_client.py` → OK.

## 18. SteamAPI/SteamStub en P5R, Under Night II y GGST

### Diagnóstico
- P5R y Under Night fallaban al inicializar SteamAPI ("Unable to initialize SteamAPI" /
  "Failure! Steam initialized."). `umu-run` 1.4.3 escribe siempre
  `STEAM_COMPAT_CLIENT_INSTALL_PATH=""` (pisa la línea del hook) y Proton-CachyOS añade
  `lsteamclient=d` con `UMU_ID`, incluso con `UMU_USE_STEAM=1`; el `steam.exe` de Proton no
  podía inicializar el registro/servicio de Steam.
- GGST: `GGST.exe` es un bootstrap de Unreal que lanza
  `RED/Binaries/Win64/GGST-Win64-Shipping.exe RED`; ese binario tiene sección `.bind`
  (SteamStub) y llama a `SteamAPI_RestartAppIfNecessary`. Sin SteamAPI conectado, Steam
  mostraba el diálogo de argumentos personalizados (`"RED…"`), el unit original terminaba y
  Steam relanzaba el juego fuera de gamescope y de la sesión de Universe.
- Under Night y GGST tenían `proton = "Proton-CachyOS Latest"` (build local
  20261015-slr), que añade `lsteamclient=d` al **final** de `WINEDLLOVERRIDES` y gana al
  override de Universe; el build del sistema `proton-cachyos-slr` (20261204-slr) lo antepone.

### Arreglo
- `sources/steam/bin/source`: para apps Steam con manifiesto escribe además
  `UNIVERSE_STEAM_CLIENT=1` (los shortcuts no-Steam no lo llevan). Sigue enlazando los
  archivos legacycompat de Steam en el prefix.
- `crates/universe/src/launcher.rs`: consume `UNIVERSE_STEAM_CLIENT` y añade
  `lsteamclient=b` al final de `WINEDLLOVERRIDES` (Wine usa la última entrada; `b` carga
  el lsteamclient builtin de Proton). Probado en Wine: la última entrada gana.
- `.dev`: `guilty-gear-strive` y `under-night-in-birth-ii-sys-celes` actualizados a
  `/usr/share/steam/compatibilitytools.d/proton-cachyos-slr` con `universe set`.

### Verificación
- Tests nuevos/actualizados:
  - `sources/steam/tests/test_steam.py` (`pre_launch`): `UNIVERSE_STEAM_CLIENT=1` en app
    Steam y ausente en shortcut.
  - `launcher::tests::a_steam_app_reenables_lsteamclient_after_the_rest_of_the_overrides`.
- Pruebas reales en gamescope `--backend headless` con perfil aislado (sin tocar la UI):
  - P5R: ventana principal `Persona 5 Royal` 640×360, sin diálogo de SteamAPI.
  - Under Night II (Proton del sistema): ventana `UNDER NIGHT IN-BIRTH II Sys:Celes`
    640×360, sin error de Steam.
  - GGST (Proton del sistema, 1280×720): ventana `Guilty Gear -Strive-` 1280×720, sin
    diálogo de Steam ni relanzamiento; unit activo con gamescope.
- Documentación: `docs/api.md`, `troubleshooting.mdx`, `stores.mdx`.

## 19. Mando: Steam Input virtual idle y fallback SDL (corregido)

### Diagnóstico
- Steam abierto con Steam Input crea un mando virtual Xbox `28de:11ff` en configuración
  de escritorio (`empty.vdf`) porque no ve la ventana del juego lanzado por Universe dentro
  de gamescope; ese mando está conectado pero no envía input.
- Wine/Proton enumera ese mando virtual y lo mete en XInput índice 0, tapando al DualShock 4
  físico (`054c:09cc`, Bluetooth). Por eso GGST/P5R parecían no detectar mando y Under Night
  solo funcionaba como Xbox según el Proton/opción.
- `PROTON_NO_STEAMINPUT=1` hace que winebus ignore el virtual. En GE-Proton el DS4 hidraw pasa
  a ser XInput índice 0 con fallback Sony automático. En Proton-CachyOS/DW-Proton no existen
  los switches `PROTON_SONY_*`; ahí `PROTON_PREFER_SDL=1` (que activa `sdlinput` y
  `PROTON_DISABLE_HIDRAW=1`) expone el mando físico por SDL y XInput lo abre en índice 0.

### Arreglo
- `crates/universe/src/launcher.rs`:
  - `plan()` recibe `under_steam` (true en el lanzamiento bajo Steam Game Mode; false en CLI/data/tests).
  - Fuera de Game Mode, todo juego `proton` recibe `PROTON_NO_STEAMINPUT=1` salvo que ya esté
    definido en el entorno.
  - `proton_has_sony_switches()` detecta si el build trae `PROTON_SONY_HIDRAW_XINPUT` en
    `proton`, `files/lib/wine/x86_64-unix/winebus.so` o `i386-unix/winebus.so`.
  - Con soporte GE se siguen poniendo `PROTON_SONY_*` según `sony_pad`; sin soporte y con
    `xinput`/`dualshock4` (o `auto` que resuelva a ellos) se pone `PROTON_PREFER_SDL=1`.
    `native` no fuerza SDL (Genshin/DW-Proton sigue leyendo el DS4 directo). Un `PROTON_SONY_*`
    puesto a mano sigue ganando y decide solo; `PROTON_NO_STEAMINPUT`/`PROTON_PREFER_SDL` a mano
    no se pisan. Bajo Steam Game Mode no se toca ni Steam Input ni SDL.
  - `session.rs` pasa `true` en la rama `under_steam()`; `data.rs` y tests pasan `false`.
- Tests:
  - `launcher::tests::a_playstation_pad_translates_through_ge_switches_or_sdl_and_steam_input_is_ignored`
    (GE vs Cachy, native/xinput/auto/dualshock4, variables a mano, Game Mode).
  - `a_playstation_pad_reaches_a_proton_game_as_its_steam_page_says_it_takes_one` usa un GE falso.
  - `plan_for_plain_wine_sets_wine_env` comprueba que Wine plano no recibe las variables Proton.
- Docs/UI: `docs/api.md`, `site/src/content/docs/docs/running/troubleshooting.mdx`,
  `launch_keys.rs`, fixture `ui/universe_ui/fixtures/launch_keys.json`.
- Verificación: `cargo test -p universe --lib launcher::tests --offline` (29 passed); prueba
  headless CLI con GGST en GE-Proton mostró unit env `PROTON_NO_STEAMINPUT=1` y log Proton con
  `XInputGetState` en índices 0-3. `just develop` recompiló la extensión Python; falta reiniciar
  Universe/la UI para que cargue el core nuevo. Nota: `cargo test -p universe --lib` deja 1 fallo
  ajeno en `core::tests::a_session_with_nothing_captured_is_refused_its_entry_and_told_why`
  (no tocado en este arreglo).

## 20. Modo Steam Input (Fase 1)

### Cambio
- `launch_keys.rs`: nuevo valor `steam_input` en `sony_pad` (`auto|native|steam_input|xinput|dualshock4`), etiqueta renombrada a "Controller mode", choice label "DualSense as DualShock 4 (DualSense = DualShock 4)".
- `launcher.rs`: cuando el modo efectivo es `steam_input`, no fuerza `PROTON_NO_STEAMINPUT=1` ni SDL ni vars `PROTON_SONY_*` (deja que Steam Input/Proton maneje el mando). El resto de modos conserva el default seguro (`PROTON_NO_STEAMINPUT=1` fuera de Game Mode). Override manual sigue ganando.
- Actualizados fixture `ui/universe_ui/fixtures/launch_keys.json`, traducciones ES, `ui/universe_ui/screens/search.py`, `docs/api.md`, `site/.../troubleshooting.mdx`.
- Test: `a_playstation_pad_translates_through_ge_switches_or_sdl_and_steam_input_is_ignored` cubre `steam_input`.

### Verificación
- `cargo test -p universe --lib launcher::tests --offline` (29 passed).
- `tools/lint rust` OK; `just build` + `just develop` recompilados.
- Usuario confirmó que GGST funciona con `PROTON_NO_STEAMINPUT=0`; el modo UI hace lo mismo sin variable manual.

### Pendiente (fases siguientes)
- Fase 2/3: renombre completo/generalización + mantener `dualshock4` etiquetado y añadir modo `dualsense` (Any controller = DualSense).
- Fase 4: implementar DualSense virtual (uinput) real para iconos/tipo DS5 (Genshin/DW-Proton etc.), diseño por subfases.
- Fase 5: copiar/pegar en campos de texto (`shell.prompt`/QML custom).

## 21. Opciones user-friendly (vkBasalt / Mako / perfil)

### Cambio
- Nuevas keys de lanzamiento (global+juego): `vkbasalt` (bool), `mako` (bool), `mako_profile` (string, selector).
- `vkbasalt=true` inyecta `ENABLE_VKBASALT=1` (sin pisar valor manual) en el env del juego; gamescope sigue recibiendo el env filtrado como antes.
- `mako=true` envuelve el launch con `mako-launch` si no hay wrapper manual; `mako_profile` pasa `MAKO_PROFILE`.
- `forms.rs` lista perfiles MAKO desde `~/.config/mako-render/conf.toml` (`name = "..."`) como choices del campo.
- Actualizados `config.rs`, `game.rs`, `library.rs`, `launch_keys.rs`, fixture `launch_keys.json`, `fake_core.py`, sinónimos de búsqueda y etiquetas ES.

### Verificación
- `launch_keys::tests` OK; `launcher::tests` 29/29 OK.
- `tools/lint rust python fmt` OK.
- `just develop` recompilando para probar en UI.

### Nota UX
- Los bool se muestran como toggle/casilla en la UI existente (A: Toggle). `mako_profile` aparece como selector con perfiles detectados en la PC.

## 22. Add Game visible (PS5/PS3) + importación selectiva (Steam/Faugus/Lutris)
- UI: PS5 Home muestra siempre "Add a Game"; PS5 Store añade icono "Add Game" en la barra superior y opción en Options; PS3 columna Juegos muestra siempre "Add a game". Switch2/Steam/WiiU sin cambios de visibilidad.
- Ajustes › Importar (`import_from`) ahora ofrece Steam/Faugus/Lutris y abre AddGamePage con `start: import:<fuente>` en todos los temas.
- AddGamePage (kit y reprise): al elegir Steam/Lutris/Faugus carga candidatos y abre menú con Import all / Import selected / selección individual, y toggles de Launch settings (Mako/vkBasalt/MangoHud adaptados a checks), Play time y Artwork.
- Rust: `lutris::lift_toggles` adapta `ENABLE_VKBASALT`/`DISABLE_VKBASALT`, `MAKO_PROFILE`, `MANGOHUD` y `mako-launch` del wrapper a campos `vkbasalt`/`mako`/`mako_profile`/`mangohud`; `import_launch` de fuentes (Steam) hace lo mismo. `lutris/faugus::import_with` acepta selección ids y opciones; nuevos candidates; `Core::source_candidates`/`source_scan_selected`.
- Python/PyO3: métodos `*_candidates`, `import_*_with`, `source_candidates`, `scan_selected`; fake_core actualizado.
- Tests: `faugus::tests` y `lutris::tests` OK; `ui/tests/test_add.py` 14 passed; lint rust/python/fmt OK; `just develop` OK.
