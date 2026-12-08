# Changelog

All notable changes to the CM:EX Linux Player.

## [Unreleased]

### Added
- Storage housekeeping (`cmx/housekeeping.py`), at start and hourly: Chromium
  metrics files (`BrowserMetrics/*.pma`, a day and 64 MB at most) and crash
  reports (a week and 128 MB at most) in the kiosk's, the browser window's and
  Chromium's default profile, and partial downloads nobody resumed for a week,
  are deleted (`[STORAGE] removed N files (X MB) …`). A disk under 5 % or 2 GB
  free raises a `disk` fault on the heartbeat ("Storage almost full: 1.5 GB
  free (3 %)"), cleared when space is back.
- The installers cap system logs: journald at 200 MB / 14 days
  (`/etc/systemd/journald.conf.d/50-signage-player.conf`), syslog rotated at
  50 MB as well as weekly, and the apt package cache cleaned weekly.

### Changed
- Much quieter log at INFO: httpx's line per request (the heartbeat, every
  0.65 s, 92 % of all lines) shows only at `log_level: DEBUG`; NDI sources are
  logged when they change, not every 30 s; a command the CMS keeps re-sending is
  summarised every 10 min instead of every 30 s. On a player PC: 1,035 lines in
  10 min before, 15 in 5 min after.

### Fixed
- On Ubuntu the kiosk could crash at every launch and leave the screen dark:
  `/usr/bin/chromium-browser` is a script that runs the snap, which the
  player did not recognise as one, so it gave Chromium a profile under
  `~/.config` that a snap may not write. Chromium stopped with "Failed To
  Create Data Directory" and, with no screen to show it on, crashed
  (`exit code -5`). On a player PC that was 18 000 relaunches in a week and
  90 GB of crash metrics. The wrapper script is now recognised and the
  profile goes under `~/snap/chromium/common`.
- Ubuntu's own dialogs could sit over the content ("Ubuntu 26.04 LTS Upgrade
  Available", crash reports, update notices): the player closed popups once,
  at start, and only by exact process name, which never matches these Python
  scripts. Now (`cmx/popups.py`), as the desktop user and without root, it
  stops them being launched (update-notifier's autostart entry overridden,
  its systemd user units and the snap firmware notifier masked, its notices
  turned off) and closes any that still appear every 15 s, matching scripts
  by command line (`[POPUPS] closed check-new-release-gtk`).
- CMS previews and NDI output found no page when Chromium's DevTools port
  came up on `[::1]` only (it does when 127.0.0.1:9333 is still held as it
  starts, e.g. right after a restart): the client now tries both loopbacks
  and sends an IPv6 `Host` in brackets.
- The renderer page froze every 1 h 48 min and the kiosk watchdog relaunched
  Chromium (a few seconds of black screen each time): the page's reports to
  the player (2.5 a second) never read the reply, and each unread reply kept a
  shared-memory handle open until the page ran out at about 16 000. The reply
  is now cancelled.
- A template's camera tile stayed on "Waiting for signal…" when its sound
  could not be opened (a camera without a microphone, a Raspberry Pi has none
  of its own): one failed device fails the whole request. The page now asks
  for the camera's own microphone (same device group) and shows the picture
  without sound when there is none or it fails. A camera or microphone that
  never answers is given up after 10 s instead of leaving the tile blank.
- Editing a template on the CMS left the replaced or removed camera tile's
  stream open next to the new one (a second decode of every frame on a Pi).
- Camera failures reached no log: the page now reports each new reason
  (`[RENDERER] capture …: NotFoundError …`), once, not on every retry.
- `install.sh` stopped silently after "Desktop user" on Ubuntu 24.04 (GNOME
  46) when no X11 app had opened yet: Xwayland starts on demand, so the
  display lookup found no Xwayland process and `set -e` ended the install.
  It now keeps `:0`, where mutter starts Xwayland for the player.
- A snap Chromium (Ubuntu's only Chromium) never stayed on screen: the
  service's `NoNewPrivileges=true` stops the setuid snap-confine, so the kiosk
  exited with code 1 at every launch. `install.sh` leaves it off when
  Chromium is a snap.
- `install.sh` could also stop silently on a desktop without Xorg when no
  `--user` was given, on X11 without `xdpyinfo`/`xset`, or before any display
  server was up: lookups that find nothing, or a display check that answers
  "no", no longer end the install.
- `offline-install.sh` caught up with `install.sh`: the same detection fixes
  and snap check, the display read from the Xorg arguments (not `ps aux`,
  whose start time 10:37 became `DISPLAY=:37`) with an Xauthority the desktop
  user can open, and the service unit that starts at boot (`WantedBy=
  graphical.target`, no ordering cycle) and can see the X sockets
  (`BindPaths=-/tmp/.X11-unix`).
- The kiosk could be left as a window instead of covering the screen after
  the screen changed under it (a TV switched off and on, an HDMI replug, a new
  RDP session's virtual monitor, or a start with no screen yet): Chromium
  still reported "fullscreen" at the old size. The player now checks the
  window against the screen every 5 s over DevTools and refits it
  (`[KIOSK] window was 1050x811 on a 1600x900 screen; back to fullscreen`); a
  refit that does not stick is retried every 30 s instead.
- `install.sh` and `offline-install.sh` are executable again (lost in the
  previous fix), so `./install.sh` works as well as `bash install.sh`.

## [2.4.0] - 2026-11-24

### Added
- A/V offset for live capture (`av_offset_ms` and its DVSI aliases, ±500 ms):
  positive holds the picture back, negative delays the sound through Web
  Audio. A changed offset for the device on screen applies live, without
  reopening it; the heartbeat reports `av_offset_ms` / `av_hold_ms`.
- Port-conflict reporting: a port the player cannot bind (local API 8081,
  control API 8083, renderer 8090) names the program holding it in the
  heartbeat `error`, sends `port_conflict` / `port_conflict_cleared` edge
  events, and is retried every 30 s.
- Reset registration: Ctrl+Alt+Shift+R then Y at the screen, or
  `POST /api/reset-registration` (this machine, `X-Local-Key`). Clears the
  identity, cache and offline copy; back to the setup screen or a new code.

### Changed
- An inventory the CMS refuses for good is sent only once a day until the
  player version changes.

## [2.3.0] - 2026-11-24

### Added
- NDI output that actually sends the screen: frames from an X grab (X11) or
  a Chromium screencast (Wayland), re-sent at a steady `ndi.fps`. Switched on
  by `ndi.output` or by the CMS (`ndi_broadcast_active` / `ndi_broadcast_name`
  on the heartbeat, start/stop_ndi_broadcast), with DVSI Plus's rule: a CMS
  "off" stops only a broadcast the CMS started.

### Fixed
- `start_ndi_broadcast` created an NDI sender that never received a frame.

## [2.2.0] - 2026-11-24

### Added
- Control API on port 8083, as on DVSI Plus: interactive-wall routes for LAN
  sensors, touch panels and show controllers (`/api/trigger`, `/api/scene`,
  `/api/home`, `/api/back`, `/api/play-content`, `/api/alignment`,
  `/api/patch`, `GET /api/interaction`), and key-protected play / pause /
  restart, device, preview, capture and NDI routes for this machine. Loopback
  unless `lan_api.enabled`; `lan_api.trigger_key` protects the LAN routes.
  Access rules ported from DVSI Plus LocalApiPolicy, case for case.

### Changed
- The renderer page moved from port 8083 to 8090 (loopback) to free 8083.
- `install.sh` opens port 8083 in ufw.

## [2.1.1] - 2026-11-24

Checked against the real CM:EX server: 16 real template definitions, the
interactive walls they carry, the CMS's own render page, and the inventory a
2.1.0 player already reported.

### Added
- Native `web` elements (embedded pages) in templates, and the template
  background image (`background_image_id`).
- Ubuntu desktop / Wayland: the player waits for the desktop session, finds
  the XWayland auth file at every start (its name changes at each login),
  keeps Chromium on X11, and keeps GNOME from blanking, locking or showing
  notification banners. `install.sh --autologin` logs the desktop user in at
  boot (GDM / LightDM).
- Preview frames taken from Chromium itself (DevTools, loopback only), so
  previews work where an X screen grab is black (XWayland).
- Remote-access inventory: service state (running / stopped / absent),
  package versions, CM:EX tool ids (realvnc, wayvnc, x11vnc, tigervnc...).
- Real template definitions (scrubbed) as test fixtures.

### Fixed
- Template rendering matched to the CMS render page: canvas colour from
  `background_color`, text `verticalAlign` and padding, a "No image"
  placeholder, RSS `speedPxS`, `separator`, `backgroundOpacity`, `showImages`
  and the CMS's row and ticker styling.
- SSH key-only logins were reported with an auth value the CMS does not know.

## [2.1.0] - 2026-11-23

The rest of the DVSI Plus CMX player's feature set. What is on screen is now
drawn by a renderer page the player serves itself (port 8083, loopback) in a
Chromium kiosk; mpv stays for multicast wall streams and as the fallback when
Chromium is missing.

### Added
- Crossfades between items, with the next video preloaded; an audio-only
  Now Playing card; an optional loading spinner and a download panel.
- On-screen setup (cloud, or edge server + cloud failover) when no `cms_url`
  is configured.
- Native templates drawn from cached files, offline: text, panels, pictures,
  clips, RSS ticker/list from a cached feed, capture elements, trigger zones
  and nested templates (3 levels). Unknown element types use the CMS render.
- `template_patch` (one element changed live) and in-place merge of an
  edited template.
- Interactive walls: a port of DVSI Plus's InteractionEngine — triggers from
  the CMS or touch, scenes, attractors, layouts, retrigger policies, back
  history, idle return, scheduled home scenes; `trigger`, `set_scene`,
  `wall_play`, `alignment`; `scene_id`/`home_scene_id` in the heartbeat.
- Live capture: `show_capture`/`hide_capture` for USB/UVC devices, capture
  device list in the heartbeat.
- Edge (LAN) mode: edge-first routing with cloud failover and failback,
  edge-404 confirmation with the cloud, site check, failover telemetry.
- Proof of play and player health telemetry (edge mode).
- Machine inventory reporting (OS, remote-access tools, installed apps).
- Chromium crash and hang recovery with `renderer_crash` telemetry.
- Instant reconnect when the network changes while offline.
- Saved-page snapshot for web items that cannot load; a separate window
  for sites that refuse to be framed.

### Changed
- `install.sh` installs Chromium and DejaVu fonts.

## [2.0.0] - 2026-11-23

Brought to parity with the DVSI Plus CMX player (core tier) and restructured
into the `cmx/` package.

### Added
- Player secret: saved from the enrollment approval and sent as
  `X-Player-Secret`; `state.json` is now owner-only.
- Registration screen with a Connect:EX QR code; enrollment keeps the same
  code through 404/429/503 answers (10-minute cap per code).
- Command envelope: `command_id` commands run once and every delivery is
  acknowledged with its real result; unsupported commands are refused with a
  reason.
- SSE push channel (`/players/{id}/events`).
- New commands: `stop`, `replay`, `seek`, `refresh`, `set_volume`,
  `delete_player`, `load_wall_content` (download + crop); heartbeat desired
  state (`audio_volume`, `audio_muted`, `desired_blank`).
- Heartbeat: `playback_status`, clip-relative `position`/`duration`,
  `current_content_id`, an `error` line for real faults, device lists.
- Clip in/out (`clip_start`/`clip_end`), single-item loop in place, identical
  re-applies keep the playback position.
- Templates load `/templates/{id}/render` scaled to the screen; RSS loads
  `/rss/{id}/render`; web aliases (`webpage`, `iframe`, `link`, `embed`, `web`).
- Cache: files keyed `{content_id}{ext}`, picture/video decided by the file's
  bytes, Range resume, background retries for assets not ready yet, the last N
  playlists kept cached (`cache.keep_playlists`).
- Pushed live preview (`preview_watch` → `/players/{id}/preview-frame`).
- Telemetry queue with `boot` and `crash` events.
- Offline handling: 15 s reconnect polling, status screens, the playlist is
  refetched when the CMS comes back.
- Test suite against the real code, plus `tests/fake_cms.py`.

### Fixed
- `restart_service` did nothing: `sudo systemctl` is blocked by
  `NoNewPrivileges=true`. The player now exits after the ack and systemd
  restarts it (`RestartSec` 10 → 3).
- mpv could stay black on machines without working GL: the video output is now
  a fallback list (`gpu,x11,drm`) chosen when mpv opens it.
- Runtime mpv properties were read through python-mpv's options namespace and
  always failed, so the wall-stream death detection never fired.
- Shutdown raised "Event loop stopped before Future completed".
- `log_level` and `playback.default_image_duration` were ignored.
- `setup.py` pointed at a missing `main:main`.
- `install.sh` aborted when the optional NDI packages had no wheel; NDI moved
  to `requirements-ndi.txt` and installs best-effort.
- The offline installer and package builder missed `psutil`.
- `deploy-update.ps1` only pushed `main.py`, its `ssh` call never splatted
  its arguments, and it did not parse in Windows PowerShell 5.1.

### Removed
- Unused legacy modules (`api_client/`, `config/`, `core/`, `network/`,
  `utils/`, `dev_tools.py`) and the tests that imported a never-committed
  `cache/` package.

## [1.0.0] - 2024

Initial release.
