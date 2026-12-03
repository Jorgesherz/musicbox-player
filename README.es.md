# MusicBox 🎵

[English](README.md) · **Español**

Reproductor musical programado, con **ventana propia** en Windows y en Raspberry Pi
(nada de pestañas del navegador). Suena solo dentro de un horario —por defecto
**08:30 – 22:00**—, en orden aleatorio, y funciona sin internet.

```
┌───────────────────────────────────────────────────────────────┐
│  ● MusicBox                                   18:20  08:30–22:00│
│ ┌─────────────────────────────┐ ┌───────────────────────────┐ │
│ │ ▮▮▮  Nas - The Message      │ │ A CONTINUACIÓN   1116 en cola│
│ │      myc1ef9                │ │ 1  Justin Bieber …  kINFINITY│
│ │ ▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁▁        │ │ 2  Party (feat…)  Paulo …  │
│ │ 0:03                  3:54 │ │ 3  Stairway…   Led Zeppelin│ │
│ │   ◀◀   ▶   ▶▶       VOL ─○─ │ │ …                          │ │
│ │        SIGUIENTE            │ │                            │ │
│ │  Justin Bieber - Friends    │ │                            │ │
│ │ En reproducción · 22:00     │ │                            │ │
│ └─────────────────────────────┘ └───────────────────────────┘ │
│ 1116 pistas · escaneado 18:20      Reescanear  Carpeta  Ajustes│
└───────────────────────────────────────────────────────────────┘
```

## Qué hace

- Reproduce tu carpeta de música (MP3, FLAC, M4A, OGG, OPUS, WAV…).
- Muestra la **carátula** del álbum (con caché) y el ecualizador si no tiene.
- **Buscador** por título/artista/álbum; doble clic para reproducir (Ctrl+F).
- **08:30** fundido de entrada y empieza barajando; **22:00** fundido y pausa.
- **Bandeja del sistema** y **teclas multimedia** para controlarla sin abrirla.
- Ventana nativa con play/pausa, anterior/siguiente, volumen, progreso (clic para
  saltar) y cola (doble clic para reproducir una pista).
- Arranca sola con el equipo, se recupera si algo falla y mpv muere con la app.
- Los cambios de `config.toml` se aplican **en caliente**, sin reiniciar.
- Opcional: interfaz web (con **PIN**) para controlarla desde el móvil.

Todo es local: sin cuentas, sin nube, sin internet.

## Descarga

- **Raspberry Pi 5 (ARM64)**: [AppImage (última versión)](https://github.com/Jorgesherz/musicbox-player/releases/latest).
  Requiere `mpv` y `libfuse2` (`sudo apt install mpv libfuse2`).
- **Windows 11**: instalación con Python + mpv mediante `scripts\install.ps1`.
- Código: `git clone https://github.com/Jorgesherz/musicbox-player.git`

---

## Instalación en Windows 11

**El ejecutable ya está incluido y es autónomo**: `MusicBox.exe` no necesita
Python instalado (lleva su propio runtime, Tkinter, Pillow, etc. en `_internal/`).
Solo necesita **mpv**, que el instalador pone si falta.

1. Doble clic en **`MusicBox.exe`** (o en el icono MusicBox del escritorio).
2. Si quieres dejarlo todo automatizado (mpv, regla de firewall, iconos, inicio):

```powershell
cd "C:\ruta\a\musicbox"
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
```

El instalador:

1. instala **mpv** con `winget` si falta,
2. crea `config.toml` y la carpeta `var/`,
3. abre el puerto 8080 en el firewall,
4. activa el arranque automático al iniciar sesión,
5. crea el icono **MusicBox** en el escritorio.

> No separes `MusicBox.exe` de la carpeta `_internal/`: el ejecutable los necesita.
> Python y el `.venv` solo hacen falta para desarrollar o recompilar.

A partir de ahí: doble clic en **MusicBox**. Si ya está abierto, la ventana sale
al frente en vez de abrir otra copia.

También puedes arrancarlo a mano:

```powershell
.\MusicBox.exe          # app de escritorio (sin consola)
start.bat               # con consola, para depurar
```

## Instalación en Raspberry Pi 5

```bash
scp -r musicbox pi@raspberrypi.local:~/musicbox
ssh pi@raspberrypi.local
cd ~/musicbox
bash scripts/install.sh          # dependencias + entorno + servicio
bash scripts/install-desktop.sh  # ventana nativa al iniciar sesión
```

`install.sh` deja además el modo servidor web (por si quieres controlarla desde el
móvil). Si tienes pantalla conectada a la Pi, `install-desktop.sh` desactiva ese
servicio y pone la ventana nativa al iniciar sesión.

- **Pantalla completa / kiosco**: abre la app y pulsa `F11` (o lanza
  `desktop.py --fullscreen`). `Esc` sale de pantalla completa.
- **Pi sin escritorio (Lite)**: usa el modo web y abre `http://IP:8080` desde otro
  dispositivo, o instala `scripts/kiosk.sh` con un navegador.

### Ejecutable único en Linux

```bash
bash scripts/build-linux.sh              # crea ./MusicBox
bash scripts/build-linux.sh --appimage   # crea además MusicBox-<arch>.AppImage
```

El AppImage debe generarse **en la propia Pi** (es ARM); desde Windows no se puede.
El AppImage guarda tu configuración en `~/.config/musicbox`.

---

## Tu música

Copia los archivos a la carpeta indicada en `[paths] music_dir`:

- Windows: por defecto `music/` junto a la app (cámbialo en **Ajustes**).
- Raspberry Pi: `~/musicbox/music/` o `~/Música`.

Puedes usar subcarpetas por artista o álbum. Después pulsa **Reescanear** (o
reinicia la app). El primer escaneo tarda según la biblioteca; los siguientes usan
caché y son casi instantáneos.

### Sobre el playlist de YouTube Music

La app **no descarga de YouTube**: solo reproduce archivos que tú tengas. Descargar
audio de YouTube incumple sus términos, aunque el playlist se titule “sin
copyright”. Usa el playlist como referencia y consigue los temas en Bandcamp,
Free Music Archive, Jamendo, SoundCloud (descargas del artista) o donde el autor
publique con licencia libre.

---

## Cambiar el horario de reproducción

1. Pulsa **Ajustes** en la ventana (abre `config.toml`), o edítalo a mano.
2. Cambia las horas:

```toml
[schedule]
start = "09:00"
end = "21:30"
days = [0, 1, 2, 3, 4, 5, 6]   # 0=lunes … 6=domingo
```

3. Guarda y **cierra y vuelve a abrir MusicBox** (en la Pi, reinicia sesión o
   `systemctl --user restart musicbox` si usas el modo web).

Qué hace cada cambio:

- `start` / `end`: apertura y cierre. El fundido empieza `fade_seconds` antes del cierre.
- `days`: por ejemplo `[0,1,2,3,4]` para solo de lunes a viernes.
- `restart_daily = true`: cada mañana baraja y empieza de cero. Con `false`
  continúa donde se quedó.
- `fade_seconds = 0`: sin fundidos.

## Cambiar la carpeta de música

Edita `[paths] music_dir` en `config.toml` y reinicia. Acepta rutas absolutas:

```toml
[paths]
# Windows (usa / o \\ , y escapa las barras invertidas si las usas)
music_dir = "D:/Música"

# Raspberry Pi
music_dir = "/home/pi/Música"
```

Puedes llegar al archivo con el botón **Ajustes**, y ver la carpeta actual con
**Carpeta**. Si cambias de disco, comprueba que la ruta existe antes de reiniciar;
si no, la biblioteca aparecerá vacía. Después pulsa **Reescanear**.

---

## Uso

| Acción | Cómo |
|---|---|
| Reproducir / pausar | Botón central o `espacio` |
| Siguiente / anterior | Botones o `→` / `←` |
| Volumen | Deslizador (se aplica al soltar) |
| Saltar a un punto | Clic en la barra de progreso |
| Reproducir una pista de la cola | Doble clic |
| Buscar | Ctrl+F, escribe y doble clic en un resultado |
| Pantalla completa | `F11` (`Esc` para salir) |
| Recargar biblioteca | Botón **Reescanear** |
| Bandeja del sistema | Icono junto al reloj: Mostrar / play-pausa / siguiente / anterior / Salir |
| Teclas multimedia | Play/pausa, siguiente y anterior del teclado (Windows) |

**Reglas del horario**

- Dentro de la ventana manda la app: abre con fundido y cierra a la hora exacta.
- Si pausas a mano, se queda en pausa hasta la siguiente apertura.
- Si le das a reproducir fuera de horario, suena hasta el siguiente cambio de estado.

---

## Interfaz web (opcional, con PIN)

La web **no arranca sin PIN**: es lo que evita que cualquiera en la red controle
el reproductor.

1. **Ajustes → WEB (OPCIONAL)**: escribe un PIN de 4+ caracteres y guarda.
2. Arranca el modo web:
   - Windows: `MusicBox.exe --web`
   - Raspberry sin pantalla: servicio `musicbox` (`run.py`)
3. Abre `http://IP:8080`, introduce el PIN y controla desde el móvil.
   El botón **Salir** cierra la sesión.

- La sesión es una cookie de 30 días; **cambiar el PIN invalida las sesiones**.
- Tras 5 intentos fallidos por minuto desde una IP, se bloquea un minuto.
- Sin PIN: `run.py` termina con un error claro y `--web` no sirve páginas.

## Configuración

`config.toml` (se crea solo la primera vez):

| Clave | Por defecto | Qué hace |
|---|---|---|
| `schedule.start` / `.end` | `"08:30"` / `"22:00"` | Ventana diaria |
| `schedule.days` | `[0..6]` | Días activos (0 = lunes) |
| `schedule.restart_daily` | `true` | Barajar y empezar de cero cada día |
| `player.volume` | `65` | Volumen inicial (0-100) |
| `player.fade_seconds` | `20` | Fundido de entrada/salida |
| `player.shuffle` | `true` | Orden aleatorio |
| `screen.power` | `false` | Apaga el monitor de la Pi fuera de horario |
| `desktop.autostart` | `true` | Abrir la app al iniciar sesión (también en Ajustes) |
| `server.host` / `.port` | `0.0.0.0` / `8080` | Modo web (si se usa) |
| `paths.music_dir` | `music` | Carpeta de música |
| `paths.mpv_path` | `""` | Ruta a mpv si no está en el PATH |
| `log.level` | `INFO` | `DEBUG` para diagnosticar |

---

## Audio en la Raspberry

```bash
aplay -l                        # tarjetas y salidas
mpv --audio-device=help         # nombres que entiende mpv
speaker-test -c 2 -t sine -l 1  # prueba de sonido
```

Si suena por donde no quieres, fija la salida:

```toml
[audio]
audio_device = "alsa/hdmi:CARD=vc4hdmi0,DEV=0"      # HDMI 0
# audio_device = "alsa/plughw:CARD=Headphones,DEV=0" # jack 3,5 mm
# audio_device = "alsa/plughw:CARD=Device,DEV=0"     # DAC USB
# ao = "alsa"                                        # sin PipeWire/Pulse
```

En Windows no hace falta tocar nada (usa WASAPI).

---

## Rendimiento

Diseñada para no cargar la Pi:

- **Sin frameworks**: servidor web con la librería estándar; la app usa Tkinter.
- **Un solo hilo de E/S** con mpv (socket Unix en Linux, *named pipe* en Windows).
- **Caché de estado** (0,8 s) y de la cola: no se interroga a mpv por cada refresco.
- **Caché de etiquetas**: solo se leen los archivos nuevos o modificados.
- La ventana se actualiza cada 1 s reproduciendo y cada 2 s en pausa.
- mpv arranca con `--cache=no`, sin vídeo ni OSD, y `Nice=5` en systemd.
- Si la app se cae, el lanzador la relanza (máx. 5 intentos) y mpv se cierra
  con ella: no quedan procesos huérfanos duplicando el audio.

Medido en un PC con Windows 11 reproduciendo MP3:

| Estado | App | mpv | Supervisor | Total | CPU |
|---|---|---|---|---|---|
| Reproduciendo | ~49 MB | ~54 MB | ~19 MB | **~122 MB** | ~0,2 % + ~0,8 % |
| En pausa | ~49 MB | ~54 MB | ~19 MB | **~122 MB** | ~0 % |

La RAM no baja en pausa (la ventana, la carátula y los búferes siguen ahí); lo
que baja es la CPU. Con la interfaz web activa (`--web`) se suman ~5 MB.

La versión que ejecuta desde el código (`launcher.py` + `.venv`) pesa unos 25 MB
menos (≈96 MB) porque no lleva el runtime empaquetado; el ejecutable autónomo
añade eso a cambio de no necesitar Python.

En la Pi 5 el consumo es del mismo orden; mpv es el que más usa al decodificar.
Para comparar, el modo web sin ventana usa ~27 MB.

---

## Servicio y registros

### Arranque automático

| Sistema | Cómo arranca |
|---|---|
| **Windows** | Acceso directo en la carpeta **Inicio**: `%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\MusicBox.lnk`. Se activa al iniciar sesión. |
| **Pi con pantalla** | Entrada en `~/.config/autostart/musicbox.desktop`. Se abre al entrar al escritorio (con *Desktop Autologin* también tras reiniciar). |
| **Pi sin pantalla (Lite)** | Servicio de usuario de systemd con `loginctl enable-linger`: arranca al encender, aunque nadie inicie sesión. |

**Windows (desactivar):** borra ese `.lnk` o desactívalo en *Administrador de
tareas → Aplicaciones de inicio*.

**Raspberry (modo ventana):** borra `~/.config/autostart/musicbox.desktop`.
**Raspberry (modo servidor):**

```bash
systemctl --user disable --now musicbox
```

**Windows:**

```powershell
# abrir / cerrar
.\MusicBox.exe
# logs en vivo
Get-Content var\musicbox.log -Wait
```

El arranque automático es un acceso directo en la carpeta **Inicio**
(`%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\MusicBox.lnk`).
Para desactivarlo, bórralo desde ahí o desde *Administrador de tareas → Aplicaciones de inicio*.

Logs: `var/musicbox.log`, `var/launcher.log`, `var/server.err`, `var/mpv.log`.

---

## Problemas frecuentes

**No se oye nada** — `speaker-test -c 2 -t sine -l 1`; si eso no suena, es del
sistema. Revisa `var/mpv.log` y fija `audio.audio_device`.

**“Biblioteca vacía”** — la ruta de `music_dir` no existe o no tiene archivos
válidos. Corrige la ruta, guarda y pulsa **Reescanear**.

**No aparece la ventana** — ¿hay otra instancia? Revisa `var/launcher.log`.
En la Pi, comprueba que estás en una sesión gráfica (no por SSH).

**Se corta a las 22:00 y no vuelve** — revisa `days` y que el equipo no esté
suspendido. El log muestra cada cambio de estado.

**La web no abre (modo servidor)** — usa la IP en vez de `raspberrypi.local`;
en Windows, comprueba la regla del firewall del puerto 8080.

---

## Estructura

```
musicbox/
├── MusicBox.exe            # ejecutable autónomo (Windows)
├── _internal/              # runtime empaquetado del ejecutable
├── windows_app.py          # entrada del ejecutable (supervisor + app)
├── MusicBox                # ejecutable Linux (scripts/build-linux.sh)
├── desktop.py              # app de escritorio (Tkinter)
├── run.py                  # modo servidor web
├── launcher.py             # lanzador de MusicBox.exe
├── config.toml             # tu configuración
├── musicbox.png / .ico     # iconos
├── music/                  # música (por defecto)
├── var/                    # logs, caché, bloqueo
├── musicbox/
│   ├── config.py           # config.toml
│   ├── paths.py            # carpetas de datos
│   ├── library.py          # escaneo + etiquetas + caché
│   ├── player.py           # IPC con mpv
│   ├── schedule.py         # ventana horaria
│   ├── screen.py           # apagado del monitor
│   ├── core.py             # lógica central
│   ├── ui.py               # ventana nativa
│   ├── tray.py             # bandeja + teclas multimedia
│   ├── supervisor.py       # relanzado y una sola instancia
│   ├── covers.py           # carátulas
│   ├── instance.py         # bloqueo de instancia
│   ├── paths.py            # carpetas de datos
│   ├── web.py              # servidor HTTP (opcional)
│   └── templates/index.html
└── scripts/
    ├── install.ps1         # Windows
    ├── install.sh          # Raspberry (servicio)
    ├── install-desktop.sh  # Raspberry (ventana)
    ├── build-linux.sh      # ejecutable / AppImage
    ├── kiosk.sh            # navegador a pantalla completa
    └── make_icon.py        # iconos
```

## Desinstalar

**Windows**

```powershell
# quitar el arranque automático y el acceso directo
Remove-Item "$([Environment]::GetFolderPath('Startup'))\MusicBox.lnk" -ErrorAction SilentlyContinue
Remove-Item "$([Environment]::GetFolderPath('Desktop'))\MusicBox.lnk" -ErrorAction SilentlyContinue
# cerrar la app y borrar la carpeta
Get-Process pythonw,mpv -ErrorAction SilentlyContinue | Stop-Process -Force
Remove-Item -Recurse -Force "C:\ruta\a\musicbox"
```

**Raspberry**

```bash
systemctl --user disable --now musicbox 2>/dev/null
rm -f ~/.config/systemd/user/musicbox.service \
      ~/.config/autostart/musicbox.desktop \
      ~/.local/share/applications/musicbox.desktop
rm -rf ~/musicbox ~/.config/musicbox
```

## Licencia

MIT © 2026 Jorge. Consulta [LICENSE](LICENSE).
