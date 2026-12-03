# MusicBox 🎵

[English](README.md) · **Español**

Scheduled local music player for **Raspberry Pi** and **Windows 11**, with a
native desktop window (Tkinter) and **mpv**. Plays a local library inside a
daily time window, with fade in/out, and needs no internet.

[Español](README.es.md)

![MusicBox](docs/screenshot.png)

## Features

- Local library: MP3, FLAC, M4A, OGG, OPUS, WAV (tags and embedded cover art).
- Daily schedule (default **08:30–22:00**) with configurable days and fade.
- Native window: cover art, seekable progress bar, shuffle queue, search
  (`Ctrl+F`), volume, keyboard shortcuts.
- Optional **PIN-protected web UI** to control it from a phone.
- Autostart toggle, system tray and media keys (Windows).
- Self-healing: a supervisor restarts the app if it crashes, and mpv is killed
  with the app (no orphan audio).
- Lightweight: ~124 MB RAM and under 1–2 % of one core while playing an MP3.

## Download

Grab the latest build from [Releases](https://github.com/Jorgesherz/musicbox-player/releases/latest):

| Platform | File | Notes |
|---|---|---|
| Raspberry Pi 5 (ARM64) | `MusicBox-aarch64.AppImage` | needs `mpv` and `libfuse2` |
| Linux x86_64 | `MusicBox-x86_64.AppImage` | needs `mpv` and `libfuse2` |
| Windows 11 | `MusicBox-windows-x64.zip` | portable; needs `mpv` installed |

## Raspberry Pi 5

```bash
sudo apt install -y mpv libfuse2
chmod +x MusicBox-aarch64.AppImage
./MusicBox-aarch64.AppImage
```

Configuration lives in `~/.config/musicbox/config.toml`; the default music
folder is `~/Música` (or `~/Music`). Change it from **Ajustes → Carpeta**.

To build the AppImage on the Pi:

```bash
bash scripts/build-linux.sh --appimage
```

## Windows 11

Portable: unzip `MusicBox-windows-x64.zip`, keep `MusicBox.exe` next to
`_internal/`, install [mpv](https://mpv.io/installation/) (e.g.
`winget install shinchiro.mpv`) and run the exe.

From source:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

The installer sets up the virtualenv, mpv, firewall, desktop icon and autostart.

## Usage

| Action | How |
|---|---|
| Play / pause | central button or `space` |
| Next / previous | buttons or `←` / `→` |
| Search | `Ctrl+F`, double-click a result |
| Fullscreen | `F11` (`Esc` exits) |
| Queue | double-click a track to play it |
| Tray | Show / play-pause / next / previous / quit |
| Media keys | play-pause, next, previous (Windows) |

Schedule rules: inside the window the app starts with a fade and stops at the
end time. Pausing manually keeps it paused until the next opening. Playing
outside the window is allowed as a manual override until the next change.

## Configuration

`config.toml` (created on first run, or via **Ajustes**):

| Key | Default | Meaning |
|---|---|---|
| `schedule.start` / `.end` | `"08:30"` / `"22:00"` | Daily window |
| `schedule.days` | `[0..6]` | Active days (0 = Monday) |
| `schedule.restart_daily` | `true` | Reshuffle and start fresh each day |
| `player.volume` | `65` | Initial volume (0-100) |
| `player.fade_seconds` | `20` | Fade in/out |
| `desktop.autostart` | `true` | Open at login (also in Ajustes) |
| `screen.power` | `false` | Turn the Pi monitor off outside hours |
| `server.pin` | `""` | Web PIN (empty = web disabled) |
| `paths.music_dir` | `music` | Music folder |

Changes to `config.toml` are applied live (no restart).

## Web interface

The web UI does not start without a PIN. Set one in **Ajustes → Web**, then:

```bash
MusicBox.exe --web        # Windows
python run.py             # headless / Raspberry
```

Open `http://<ip>:8080`, enter the PIN. Sessions last 30 days; changing the PIN
invalidates them. Five failed attempts per minute from one IP are blocked.

## Performance

Measured on Windows 11 with the standalone build, playing an MP3:

| Process | RAM | CPU |
|---|---|---|
| App | ~49 MB | ~0 % |
| mpv | ~56 MB | ~0.4 % |
| Supervisor | ~19 MB | ~0 % |
| **Total** | **~124 MB** | **~0.4 %** |

RAM stays the same when paused; CPU drops to ~0 %. The Linux AppImage is in the
same range.

## Build from source

- Windows: `powershell -File scripts/build-windows.ps1` → `dist\MusicBox\`.
- Linux: `bash scripts/build-linux.sh --appimage` → `MusicBox-<arch>.AppImage`.
- Raspberry Pi from a zip: `bash build-on-pi.sh`.

The code is plain Python: Tkinter UI, stdlib HTTP server, mpv over JSON IPC.

## License

MIT © 2026 Jorge. See [LICENSE](LICENSE).
