"""Servidor HTTP con PIN (sin frameworks).

Sin PIN configurado la interfaz web no arranca. Con PIN, la primera visita pide
la clave y deja una cookie de sesión; el resto de rutas /api exigen esa cookie.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from .config import Config
from .core import MusicBox

log = logging.getLogger(__name__)

TEMPLATE = Path(__file__).with_name("templates") / "index.html"
LOGIN = Path(__file__).with_name("templates") / "login.html"
MAX_BODY = 64 * 1024
COOKIE = "mb_session"
SESSION_MAX_AGE = 30 * 24 * 3600


def _cookie_value(header: str, name: str) -> str:
    for part in header.split(";"):
        key, _, value = part.strip().partition("=")
        if key == name:
            return value
    return ""


class MusicBoxServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, box: MusicBox, html: bytes, login_html: bytes) -> None:
        self.box = box
        self.html = html
        self.login_html = login_html
        self.secret = secrets.token_bytes(32)
        self._failures: dict[str, tuple[int, float]] = {}
        super().__init__(address, _Handler)

    def token_for(self, pin: str) -> str:
        return hmac.new(self.secret, pin.encode("utf-8"), hashlib.sha256).hexdigest()

    def authorized(self, handler: BaseHTTPRequestHandler) -> bool:
        pin = self.box.cfg.pin
        if not pin:
            return False
        given = _cookie_value(handler.headers.get("Cookie", ""), COOKIE)
        return bool(given) and hmac.compare_digest(given, self.token_for(pin))

    def blocked(self, ip: str) -> bool:
        count, first = self._failures.get(ip, (0, 0.0))
        if time.monotonic() - first > 60:
            self._failures.pop(ip, None)
            return False
        return count >= 5

    def register_failure(self, ip: str) -> None:
        count, first = self._failures.get(ip, (0, time.monotonic()))
        self._failures[ip] = (count + 1, first)

    def clear_failures(self, ip: str) -> None:
        self._failures.pop(ip, None)

    def handle_error(self, request, client_address) -> None:
        log.debug("Error atendiendo a %s", client_address, exc_info=True)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "MusicBox/1.0"
    sys_version = ""
    timeout = 20

    def log_message(self, fmt: str, *args) -> None:
        log.debug("HTTP " + fmt, *args)

    def handle_one_request(self) -> None:
        try:
            super().handle_one_request()
        except (ConnectionResetError, BrokenPipeError):
            self.close_connection = True

    # ------------------------------------------------------------------ salida
    def _send(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body:
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True

    def _json(self, payload: object, status: int = 200, extra_headers: dict | None = None) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8", extra_headers)

    def _read_body(self) -> dict:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            return {}
        if length <= 0 or length > MAX_BODY:
            return {}
        try:
            return json.loads(self.rfile.read(length) or b"{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            return {}

    def _unauthorized(self) -> None:
        self._json({"error": "no autorizado"}, 401)

    # ------------------------------------------------------------------ rutas
    def do_GET(self) -> None:
        try:
            path = urlsplit(self.path).path
            authorized = self.server.authorized(self)

            if path in ("/", "/index.html"):
                if authorized:
                    self._send(200, self.server.html, "text/html; charset=utf-8")
                else:
                    self._send(200, self.server.login_html, "text/html; charset=utf-8")
            elif path == "/api/status":
                if not authorized:
                    self._unauthorized()
                    return
                self._json(self.server.box.status())
            elif path == "/api/queue":
                if not authorized:
                    self._unauthorized()
                    return
                self._json(self.server.box.queue())
            elif path == "/favicon.ico":
                self._send(204, b"", "image/x-icon")
            else:
                self._json({"error": "no encontrado"}, 404)
        except Exception as exc:  # noqa: BLE001
            log.exception("Error en GET %s", self.path)
            self._json({"error": str(exc)}, 500)

    def do_POST(self) -> None:
        try:
            path = urlsplit(self.path).path
            body = self._read_body()

            if path == "/api/login":
                self._login(body)
                return

            if not self.server.authorized(self):
                self._unauthorized()
                return

            if path == "/api/logout":
                self._json(
                    {"ok": True},
                    extra_headers={
                        "Set-Cookie": f"{COOKIE}=; HttpOnly; SameSite=Lax; Path=/; Max-Age=0"
                    },
                )
                return

            box = self.server.box
            if path == "/api/play":
                box.play()
            elif path == "/api/pause":
                box.pause()
            elif path == "/api/toggle":
                box.toggle()
            elif path == "/api/next":
                box.next_track()
            elif path == "/api/prev":
                box.prev_track()
            elif path == "/api/volume":
                try:
                    value = int(body["volume"])
                except (KeyError, TypeError, ValueError):
                    self._json({"error": "falta 'volume' (0-100)"}, 400)
                    return
                box.set_volume(value)
            elif path == "/api/seek":
                try:
                    seconds = float(body["position"])
                except (KeyError, TypeError, ValueError):
                    self._json({"error": "falta 'position' (segundos)"}, 400)
                    return
                box.seek(seconds)
            elif path == "/api/rescan":
                box.scan()
                self._json({"ok": True})
                return
            else:
                self._json({"error": "no encontrado"}, 404)
                return

            self._json(box.status())
        except Exception as exc:  # noqa: BLE001
            log.exception("Error en POST %s", self.path)
            self._json({"error": str(exc)}, 500)

    def _login(self, body: dict) -> None:
        server = self.server
        ip = self.client_address[0]
        if server.blocked(ip):
            self._json({"error": "demasiados intentos; espera un minuto"}, 429)
            return

        pin = server.box.cfg.pin
        given = str(body.get("pin", ""))
        if pin and hmac.compare_digest(given, pin):
            server.clear_failures(ip)
            self._json(
                {},
                extra_headers={
                    "Set-Cookie": (
                        f"{COOKIE}={server.token_for(pin)}; HttpOnly; "
                        f"SameSite=Lax; Path=/; Max-Age={SESSION_MAX_AGE}"
                    )
                },
            )
            return

        server.register_failure(ip)
        time.sleep(0.4)  # frena los intentos por fuerza bruta
        self._json({"error": "PIN incorrecto"}, 401)


def serve(box: MusicBox, cfg: Config) -> None:
    if not box.cfg.pin:
        log.error(
            "Interfaz web desactivada: define un PIN en Ajustes o en [server] pin"
        )
        return

    html = TEMPLATE.read_bytes()
    login_html = LOGIN.read_bytes()
    server = MusicBoxServer((cfg.host, cfg.port), box, html, login_html)
    log.info(
        "Interfaz web en http://%s:%d · %d KB de plantilla en RAM",
        cfg.host,
        cfg.port,
        len(html) // 1024,
    )
    try:
        server.serve_forever(poll_interval=0.5)
    finally:
        server.server_close()
