"""Control de mpv por su socket JSON IPC (Unix socket o named pipe en Windows).

Diseño: un único hilo "bombea" la conexión (escribe la orden y lee hasta su
respuesta). En Windows el runtime de C serializa el descriptor, así que leer y
escribir desde hilos distintos puede bloquearse; con un solo dueño del canal
eso no ocurre y el comportamiento es idéntico en Linux y en Windows.
"""

from __future__ import annotations

import ctypes
import json
import logging
import os
import queue
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

log = logging.getLogger(__name__)


class PlayerError(RuntimeError):
    """Fallo al comunicarse con mpv."""


# ------------------------------------------------------------------- limpieza
if os.name == "nt":
    class _IO_COUNTERS(ctypes.Structure):
        _fields_ = [
            ("ReadOperationCount", ctypes.c_ulonglong),
            ("WriteOperationCount", ctypes.c_ulonglong),
            ("OtherOperationCount", ctypes.c_ulonglong),
            ("ReadTransferCount", ctypes.c_ulonglong),
            ("WriteTransferCount", ctypes.c_ulonglong),
            ("OtherTransferCount", ctypes.c_ulonglong),
        ]

    class _BASIC_LIMITS(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong),
            ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", ctypes.c_ulong),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", ctypes.c_ulong),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", ctypes.c_ulong),
            ("SchedulingClass", ctypes.c_ulong),
        ]

    class _EXTENDED_LIMITS(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", _BASIC_LIMITS),
            ("IoInfo", _IO_COUNTERS),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x2000
    JobObjectExtendedLimitInformation = 9


def _die_with_parent() -> None:  # POSIX: se ejecuta en el hijo antes del exec
    try:
        ctypes.CDLL("libc.so.6", use_errno=True).prctl(1, 15)  # PR_SET_PDEATHSIG, SIGTERM
    except Exception:  # noqa: BLE001
        pass


# --------------------------------------------------------------------- transporte
class _UnixConn:
    def __init__(self, sock: socket.socket) -> None:
        self._sock = sock
        self._reader = sock.makefile("rb")

    def send(self, data: bytes) -> None:
        self._sock.sendall(data)

    def readline(self) -> bytes:
        return self._reader.readline()

    def close(self) -> None:
        for obj in (self._reader, self._sock):
            try:
                obj.close()
            except OSError:
                pass


class _PipeConn:
    """Named pipe de Windows: se comporta como un archivo binario."""

    def __init__(self, handle) -> None:
        self._handle = handle

    def send(self, data: bytes) -> None:
        view = memoryview(data)
        while view:
            written = self._handle.write(view)
            if not written:
                raise OSError("escritura incompleta en el pipe")
            view = view[written:]

    def readline(self) -> bytes:
        return self._handle.readline()

    def close(self) -> None:
        try:
            self._handle.close()
        except OSError:
            pass


def _connect(endpoint: str, timeout: float):
    if os.name == "nt":
        return _PipeConn(open(endpoint, "r+b", buffering=0))  # noqa: SIM115
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(endpoint)
        sock.settimeout(None)
    except OSError:
        sock.close()
        raise
    return _UnixConn(sock)


def find_mpv(explicit: str | None = None) -> str:
    """Localiza el ejecutable de mpv en el sistema."""
    candidates: list[Path] = []
    if explicit:
        candidates.append(Path(explicit).expanduser())

    found = shutil.which("mpv")
    if found:
        path = Path(found)
        # En Windows, mpv.com es el envoltorio de consola; preferimos mpv.exe.
        if path.suffix.lower() == ".com":
            candidates.append(path.with_suffix(".exe"))
        candidates.append(path)

    if os.name == "nt":
        for root in (os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
            if not root:
                continue
            candidates.append(Path(root) / "MPV Player" / "mpv.exe")
            candidates.append(Path(root) / "mpv" / "mpv.exe")

    for candidate in candidates:
        if candidate.exists():
            return str(candidate)

    raise PlayerError(
        "no se encontró mpv. Instálalo con 'winget install shinchiro.mpv' "
        "o define paths.mpv_path en config.toml"
        if os.name == "nt"
        else "no se encontró mpv. Instálalo con: sudo apt install mpv"
    )


class _Job:
    __slots__ = ("payload", "request_id", "event", "holder")

    def __init__(self, payload: bytes, request_id: int) -> None:
        self.payload = payload
        self.request_id = request_id
        self.event = threading.Event()
        self.holder: dict = {}


_STOP = object()


class Player:
    _job_handles: list = []

    def __init__(
        self,
        endpoint: str,
        *,
        mpv_path: str | None = None,
        volume: int = 65,
        audio_device: str | None = None,
        ao: str | None = None,
        log_file: Path | None = None,
    ) -> None:
        self.endpoint = endpoint
        self.mpv_path = mpv_path
        self.volume = volume
        self.audio_device = audio_device
        self.ao = ao
        self.log_file = log_file

        self._proc: subprocess.Popen | None = None
        self._stderr = None
        self._job = None
        self._conn = None
        self._pump: threading.Thread | None = None
        self._queue: queue.Queue = queue.Queue()
        self._io_lock = threading.Lock()
        self._lifecycle_lock = threading.RLock()
        self._id_lock = threading.Lock()
        self._cmd_id = 0
        self._failures = 0

    # ------------------------------------------------------------- ciclo de vida
    def is_running(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def needs_restart(self) -> bool:
        return self._failures >= 3

    def start(self) -> None:
        with self._lifecycle_lock:
            if self.is_running():
                return

            executable = find_mpv(self.mpv_path)
            args = [
                executable,
                "--no-config",
                "--no-video",
                "--idle=yes",
                "--no-terminal",
                "--really-quiet",
                "--force-window=no",
                "--audio-display=no",
                "--osd-level=0",
                "--gapless-audio=yes",
                "--loop-playlist=inf",
                "--cache=no",
                f"--volume={self.volume}",
                f"--input-ipc-server={self.endpoint}",
            ]
            if self.ao:
                args.append(f"--ao={self.ao}")
            if self.audio_device:
                args.append(f"--audio-device={self.audio_device}")

            stderr = subprocess.DEVNULL
            if self.log_file is not None:
                self.log_file.parent.mkdir(parents=True, exist_ok=True)
                stderr = open(self.log_file, "ab")  # noqa: SIM115
            self._stderr = stderr if stderr is not subprocess.DEVNULL else None

            kwargs: dict = {}
            if os.name == "nt":
                kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
            else:
                kwargs["start_new_session"] = True
                kwargs["preexec_fn"] = _die_with_parent

            try:
                self._proc = subprocess.Popen(
                    args,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=stderr,
                    **kwargs,
                )
            except FileNotFoundError as exc:
                raise PlayerError(f"no se pudo ejecutar mpv: {executable}") from exc

            if os.name == "nt":
                self._protect_child(self._proc)

            self._failures = 0
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if self._proc is not None and self._proc.poll() is not None:
                    raise PlayerError(
                        "mpv terminó al arrancar; revisa el dispositivo de audio"
                    )
                try:
                    self._request("get_property", "idle-active", timeout=1)
                    log.info("mpv listo (%s)", self.endpoint)
                    return
                except PlayerError:
                    time.sleep(0.1)
            raise PlayerError("mpv no respondió en 10 s")

    @staticmethod
    def _protect_child(proc: subprocess.Popen) -> None:
        """Windows: mpv muere si la app muere (aunque sea un kill forzado)."""
        try:
            kernel32 = ctypes.windll.kernel32
            job = kernel32.CreateJobObjectW(None, None)
            if not job:
                return
            limits = _EXTENDED_LIMITS()
            limits.BasicLimitInformation.LimitFlags = JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            kernel32.SetInformationJobObject(
                job,
                JobObjectExtendedLimitInformation,
                ctypes.byref(limits),
                ctypes.sizeof(limits),
            )
            handle = kernel32.OpenProcess(0x1F0FFF, False, proc.pid)
            if handle:
                kernel32.AssignProcessToJobObject(job, handle)
                kernel32.CloseHandle(handle)
            Player._job_handles.append(job)
        except Exception:  # noqa: BLE001
            log.debug("No se pudo crear el Job Object para mpv", exc_info=True)

    def restart(self) -> None:
        log.warning("Reiniciando mpv")
        self.stop()
        time.sleep(0.5)
        self.start()

    def stop(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is not None and proc.poll() is None:
            try:
                self._request("quit", timeout=2)
            except PlayerError:
                pass
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()

        try:
            self._queue.put_nowait(_STOP)
        except queue.Full:  # pragma: no cover
            pass
        pump = self._pump
        if pump is not None:
            pump.join(timeout=2)
        self._pump = None

        conn = self._conn
        self._conn = None
        if conn is not None:
            try:
                conn.close()
            except OSError:
                pass
        if self._stderr is not None:
            try:
                self._stderr.close()
            except OSError:
                pass
            self._stderr = None

    # ------------------------------------------------------------------- IPC
    def _ensure_pump(self) -> None:
        with self._io_lock:
            if self._pump is not None and self._pump.is_alive():
                return
            self._queue = queue.Queue()
            self._pump = threading.Thread(target=self._pump_loop, name="mpv-ipc", daemon=True)
            self._pump.start()

    def _pump_loop(self) -> None:
        conn = None
        while True:
            job = self._queue.get()
            if job is _STOP:
                break
            if job.event.is_set():
                continue  # ya caducó; nadie lo espera

            try:
                if conn is None:
                    conn = _connect(self.endpoint, 3.0)
                    self._conn = conn
                conn.send(job.payload)
                while True:
                    line = conn.readline()
                    if not line:
                        raise OSError("mpv cerró la conexión")
                    try:
                        message = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if message.get("request_id") != job.request_id:
                        continue  # evento de mpv
                    job.holder["message"] = message
                    job.event.set()
                    break
            except OSError as exc:
                job.holder["error"] = f"conexión con mpv: {exc}"
                job.event.set()
                if conn is not None:
                    try:
                        conn.close()
                    except OSError:
                        pass
                    log.warning("Conexión con mpv perdida: %s", exc)
                else:
                    log.debug("mpv todavía no acepta conexiones: %s", exc)
                conn = None
                self._conn = None

    def _request(self, *args: object, timeout: float = 3.0) -> object:
        self._ensure_pump()
        with self._id_lock:
            self._cmd_id += 1
            request_id = self._cmd_id

        payload = (
            json.dumps({"command": list(args), "request_id": request_id}) + "\n"
        ).encode("utf-8")
        job = _Job(payload, request_id)
        self._queue.put(job)

        if not job.event.wait(timeout):
            self._failures += 1
            raise PlayerError(f"mpv no respondió a «{args[0]}»")

        if "error" in job.holder:
            self._failures += 1
            raise PlayerError(job.holder["error"])

        message = job.holder["message"]
        if message.get("error") != "success":
            # Respuesta válida de mpv (p. ej. propiedad no disponible): la
            # comunicación funciona, así que no cuenta como fallo de enlace.
            raise PlayerError(f"{args[0]}: {message.get('error')}")

        self._failures = 0
        return message.get("data")

    def get(self, prop: str, default: object = None, timeout: float = 1.5) -> object:
        try:
            return self._request("get_property", prop, timeout=timeout)
        except PlayerError:
            return default

    # ------------------------------------------------------------ reproducción
    def set_queue(self, paths: list[str]) -> None:
        self._request("playlist-clear")
        self._request("set_property", "pause", True)
        for path in paths:
            self._request("loadfile", path, "append")
        self._request("set_property", "loop-playlist", "inf")
        self._request("set_property", "shuffle", False)
        self._request("playlist-play-index", 0)

    def play(self) -> None:
        self._request("set_property", "pause", False)

    def pause(self) -> None:
        self._request("set_property", "pause", True)

    def next(self) -> None:
        self._request("playlist-next")

    def previous(self) -> None:
        self._request("playlist-prev")

    def play_index(self, index: int) -> None:
        self._request("playlist-play-index", int(index))

    def append_and_play(self, path: str) -> None:
        self._request("loadfile", path, "append")
        count = int(self._request("get_property", "playlist-count") or 0)
        if count > 0:
            self._request("playlist-play-index", count - 1)
        self._request("set_property", "pause", False)

    def seek(self, seconds: float) -> None:
        self._request("seek", float(seconds), "absolute")

    def set_actual_volume(self, value: int) -> None:
        self._request("set_property", "volume", max(0, min(100, int(value))))

    def set_target_volume(self, value: int) -> None:
        self.volume = max(0, min(100, int(value)))
        self.set_actual_volume(self.volume)
