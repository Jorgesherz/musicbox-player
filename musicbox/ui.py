"""Interfaz de escritorio nativa (Tkinter), sin navegador ni servidor web."""

from __future__ import annotations

import logging
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from .config import Config, ConfigError, parse_time
from .core import MusicBox
from .tray import start_media_keys, start_tray

log = logging.getLogger(__name__)

BG = "#0a0c0b"
PANEL = "#121614"
PANEL_2 = "#1a201d"
LINE = "#26302b"
TEXT = "#ecf2ec"
MUTED = "#8ba095"
ACCENT = "#f0b429"
ACCENT_2 = "#7bd88f"
DANGER = "#e5534b"

FAMILY = "Segoe UI" if sys.platform == "win32" else "DejaVu Sans"


def _fmt(seconds: float) -> str:
    if not seconds or seconds < 0:
        return "0:00"
    m, s = divmod(int(seconds), 60)
    return f"{m}:{s:02d}"


def _human(seconds: float) -> str:
    h, m = divmod(int(seconds) // 60, 60)
    if h:
        return f"{h} h {m} min"
    return f"{max(1, m)} min"


class Slider(tk.Canvas):
    """Deslizador de volumen dibujado a mano (el nativo se ve mal en oscuro)."""

    def __init__(self, parent, value: int = 65, on_change=None, width: int = 170, height: int = 22):
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=PANEL,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._value = max(0, min(100, int(value)))
        self._on_change = on_change
        self._width = width
        self.dragging = False
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<B1-Motion>", self._handle)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<Configure>", lambda _e: self._draw())
        self._draw()

    def get(self) -> int:
        return self._value

    def set(self, value: int) -> None:
        value = max(0, min(100, int(value)))
        if value == self._value:
            return
        self._value = value
        self._draw()

    def _press(self, event) -> None:
        self.dragging = True
        self._handle(event)

    def _release(self, _event=None) -> None:
        self.dragging = False

    def _handle(self, event) -> None:
        width = self.winfo_width() or self._width
        pad = 9
        ratio = min(1.0, max(0.0, (event.x - pad) / max(1, width - 2 * pad)))
        self.set(round(ratio * 100))
        if self._on_change is not None:
            self._on_change(self._value)

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width() or self._width
        height = self.winfo_height() or 22
        pad = 9
        y = height / 2
        self.create_line(pad, y, width - pad, y, fill="#2a342f", width=5, capstyle="round")
        x = pad + (width - 2 * pad) * self._value / 100
        if x > pad:
            self.create_line(pad, y, x, y, fill="#4a5c52", width=5, capstyle="round")
        self.create_oval(x - 7, y - 7, x + 7, y + 7, fill=TEXT, outline=ACCENT, width=3)


class MusicBoxApp:
    def __init__(self, root: tk.Tk, box: MusicBox, cfg: Config) -> None:
        self.root = root
        self.box = box
        self.cfg = cfg
        self._ratio = 0.0
        self._duration = 0.0
        self._last_index = -1
        self._last_count = -1
        self._last_title = ""
        self._volume_job = None
        self._icon = None
        self._cover_key: str | None = None
        self._cover_img = None
        self._cover_queue: queue.Queue = queue.Queue()
        self._refresh_job = None
        self._search_mode = False
        self._search_job = None
        self._result_paths: list[str] = []
        self._last_scanned = None
        self._show_requested = False
        self._quit_requested = False
        self._tray = None
        self._media = None

        root.title("MusicBox")
        root.configure(bg=BG)
        root.geometry("1080x700")
        root.minsize(820, 560)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<F11>", lambda _e: self._toggle_fullscreen())
        root.bind("<Escape>", lambda _e: self._set_fullscreen(False))
        root.bind("<space>", self._key_toggle)
        root.bind("<Left>", self._key_prev)
        root.bind("<Right>", self._key_next)
        root.bind("<Control-f>", self._focus_search)
        self._set_icon()

        self._build()
        self._polish_window()
        self._clock()
        self.refresh()
        self._tray = start_tray(
            Path(self.cfg.base_dir), self.box, self._request_show, self._request_quit
        )
        self._media = start_media_keys(self.box)
        if os.environ.get("MUSICBOX_OPEN_SETTINGS") == "1":
            self.root.after(600, self._open_settings)
        query = os.environ.get("MUSICBOX_SEARCH")
        if query:
            self.search_var.set(query)
            self.root.after(800, self._run_search)

    # ------------------------------------------------------------------ montaje
    def _polish_window(self) -> None:
        try:
            self.root.update_idletasks()
            self.root.eval("tk::PlaceWindow . center")
        except tk.TclError:
            pass
        self._dark_titlebar(self.root)

    @staticmethod
    def _dark_titlebar(widget) -> None:
        if sys.platform != "win32":
            return
        try:
            import ctypes

            widget.update_idletasks()
            hwnd = ctypes.windll.user32.GetAncestor(widget.winfo_id(), 2)  # GA_ROOT
            value = ctypes.c_int(1)
            for attribute in (20, 19):  # 20 = Windows 11, 19 = Windows 10
                ctypes.windll.dwmapi.DwmSetWindowAttribute(
                    hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)
                )
        except Exception:  # noqa: BLE001
            pass

    def _set_icon(self) -> None:
        candidates = [Path(self.cfg.base_dir) / "musicbox.png"]
        bundle = getattr(sys, "_MEIPASS", None)
        if bundle:
            candidates.append(Path(bundle) / "musicbox.png")
        candidates.append(Path(__file__).resolve().parent.parent / "musicbox.png")
        for png in candidates:
            if not png.exists():
                continue
            try:
                self._icon = tk.PhotoImage(file=str(png))
                self.root.iconphoto(True, self._icon)
                return
            except tk.TclError:
                continue
        if sys.platform == "win32":
            ico = Path(self.cfg.base_dir) / "musicbox.ico"
            if ico.exists():
                try:
                    self.root.iconbitmap(str(ico))
                except tk.TclError:
                    pass

    def _build(self) -> None:
        root = self.root
        root.grid_columnconfigure(0, weight=1)
        root.grid_rowconfigure(1, weight=1)

        # ------------------------------------------------------------- cabecera
        header = tk.Frame(root, bg=BG)
        header.grid(row=0, column=0, sticky="ew", padx=26, pady=(18, 10))
        header.grid_columnconfigure(1, weight=1)

        brand = tk.Frame(header, bg=BG)
        brand.grid(row=0, column=0, sticky="w")
        dot = tk.Canvas(brand, width=14, height=14, bg=BG, highlightthickness=0)
        dot.pack(side="left", padx=(0, 9))
        self._dot_canvas = dot
        self._dot = dot.create_oval(2, 2, 12, 12, fill=ACCENT, outline="")
        tk.Label(brand, text="MusicBox", bg=BG, fg=TEXT, font=(FAMILY, 13, "bold")).pack(side="left")

        right = tk.Frame(header, bg=BG)
        right.grid(row=0, column=2, sticky="e")
        self.clock_label = tk.Label(right, text="--:--", bg=BG, fg=TEXT, font=(FAMILY, 12))
        self.clock_label.pack(side="left", padx=(0, 14))
        self.sched_label = tk.Label(
            right,
            text="",
            bg=PANEL_2,
            fg=MUTED,
            font=(FAMILY, 9),
            padx=12,
            pady=5,
        )
        self.sched_label.pack(side="left")

        # --------------------------------------------------------------- cuerpo
        main = tk.Frame(root, bg=BG)
        main.grid(row=1, column=0, sticky="nsew", padx=26)
        main.grid_columnconfigure(0, weight=3, uniform="cols")
        main.grid_columnconfigure(1, weight=2, uniform="cols")
        main.grid_rowconfigure(0, weight=1)

        left = tk.Frame(main, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(4, weight=1)

        right = tk.Frame(main, bg=PANEL, highlightbackground=LINE, highlightthickness=1)
        right.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)

        self._build_player(left)
        self._build_queue(right)

        # -------------------------------------------------------------- pie
        footer = tk.Frame(root, bg=BG)
        footer.grid(row=2, column=0, sticky="ew", padx=26, pady=(10, 16))
        self.lib_label = tk.Label(footer, text="", bg=BG, fg=MUTED, font=(FAMILY, 9))
        self.lib_label.pack(side="left")

        tk.Button(
            footer,
            text="Ajustes",
            command=self._open_config,
            bg=BG,
            fg=MUTED,
            activebackground=PANEL_2,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 9),
            padx=10,
            pady=4,
        ).pack(side="right")
        tk.Button(
            footer,
            text="Carpeta",
            command=self._open_folder,
            bg=BG,
            fg=MUTED,
            activebackground=PANEL_2,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 9),
            padx=10,
            pady=4,
        ).pack(side="right")
        tk.Button(
            footer,
            text="Reescanear",
            command=self._rescan,
            bg=BG,
            fg=MUTED,
            activebackground=PANEL_2,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 9),
            padx=10,
            pady=4,
        ).pack(side="right")

    def _build_player(self, parent: tk.Frame) -> None:
        now = tk.Frame(parent, bg=PANEL)
        now.grid(row=0, column=0, sticky="ew", padx=24, pady=(24, 0))
        now.grid_columnconfigure(1, weight=1)

        self.art = tk.Canvas(now, width=150, height=150, bg=PANEL, highlightthickness=0)
        self.art.grid(row=0, column=0, padx=(0, 22), sticky="w")
        self._draw_art()

        meta = tk.Frame(now, bg=PANEL)
        meta.grid(row=0, column=1, sticky="ew")
        meta.grid_columnconfigure(0, weight=1)

        self.kicker = tk.Label(
            meta, text="SONANDO AHORA", bg=PANEL, fg=MUTED, font=(FAMILY, 8, "bold")
        )
        self.kicker.grid(row=0, column=0, sticky="w")

        self.title_label = tk.Label(
            meta,
            text="",
            bg=PANEL,
            fg=TEXT,
            font=(FAMILY, 22, "bold"),
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self.title_label.grid(row=1, column=0, sticky="ew", pady=(6, 6))

        self.artist_label = tk.Label(
            meta, text="", bg=PANEL, fg=MUTED, font=(FAMILY, 11), anchor="w"
        )
        self.artist_label.grid(row=2, column=0, sticky="ew")

        # barra de progreso
        self.progress = tk.Canvas(parent, height=12, bg=PANEL, highlightthickness=0)
        self.progress.grid(row=1, column=0, sticky="ew", padx=24, pady=(22, 0))
        self.progress.bind("<Button-1>", self._seek)
        self.progress.bind("<Configure>", lambda _e: self._draw_progress())

        times = tk.Frame(parent, bg=PANEL)
        times.grid(row=2, column=0, sticky="ew", padx=24, pady=(4, 0))
        self.pos_label = tk.Label(times, text="0:00", bg=PANEL, fg=MUTED, font=(FAMILY, 9))
        self.pos_label.pack(side="left")
        self.dur_label = tk.Label(times, text="0:00", bg=PANEL, fg=MUTED, font=(FAMILY, 9))
        self.dur_label.pack(side="right")

        # controles
        controls = tk.Frame(parent, bg=PANEL)
        controls.grid(row=3, column=0, sticky="ew", padx=24, pady=(16, 0))

        base_btn = dict(
            bg=PANEL_2,
            fg=TEXT,
            activebackground="#232b27",
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 13),
        )
        self.prev_btn = tk.Button(controls, text="◀◀", command=self._prev, **base_btn)
        self.prev_btn.pack(side="left", ipadx=12, ipady=8)
        self.play_btn = tk.Button(
            controls,
            text="▶",
            command=self._toggle,
            bg=ACCENT,
            fg="#17130b",
            activebackground="#d99a17",
            activeforeground="#17130b",
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 17, "bold"),
        )
        self.play_btn.pack(side="left", padx=12, ipadx=16, ipady=10)
        self.next_btn = tk.Button(controls, text="▶▶", command=self._next, **base_btn)
        self.next_btn.pack(side="left", ipadx=12, ipady=8)

        volume = tk.Frame(controls, bg=PANEL)
        volume.pack(side="right")
        tk.Label(volume, text="VOL", bg=PANEL, fg=MUTED, font=(FAMILY, 8)).pack(
            side="left", padx=(0, 8)
        )
        self.volume = Slider(
            volume, value=self.cfg.volume, on_change=self._apply_volume, width=170, height=24
        )
        self.volume.pack(side="left")

        # hueco flexible: próxima pista
        self.upnext = tk.Frame(parent, bg=PANEL)
        self.upnext.grid(row=4, column=0, sticky="nsew", padx=24, pady=(20, 0))
        self.upnext.grid_columnconfigure(0, weight=1)
        self.upnext.grid_rowconfigure(0, weight=1)

        block = tk.Frame(self.upnext, bg=PANEL)
        block.grid(row=0, column=0)
        tk.Label(
            block, text="SIGUIENTE", bg=PANEL, fg="#55655d", font=(FAMILY, 8, "bold")
        ).pack()
        self.next_title = tk.Label(
            block,
            text="",
            bg=PANEL,
            fg="#cfdad3",
            font=(FAMILY, 16, "bold"),
            wraplength=520,
            justify="center",
        )
        self.next_title.pack(pady=(6, 2))
        self.next_artist = tk.Label(block, text="", bg=PANEL, fg=MUTED, font=(FAMILY, 10))
        self.next_artist.pack()

        self.status_label = tk.Label(
            parent, text="", bg=PANEL, fg=MUTED, font=(FAMILY, 9), anchor="w"
        )
        self.status_label.grid(row=5, column=0, sticky="ew", padx=24, pady=(14, 18))

    def _build_queue(self, parent: tk.Frame) -> None:
        top = tk.Frame(parent, bg=PANEL)
        top.grid(row=0, column=0, columnspan=2, sticky="ew", padx=16, pady=(16, 6))

        search_row = tk.Frame(
            top, bg=PANEL_2, highlightbackground=LINE, highlightthickness=1
        )
        search_row.pack(fill="x")
        tk.Label(
            search_row, text="BUSCAR", bg=PANEL_2, fg=MUTED, font=(FAMILY, 8, "bold")
        ).pack(side="left", padx=(10, 8))
        self.search_var = tk.StringVar()
        self.search_entry = tk.Entry(
            search_row,
            textvariable=self.search_var,
            bg=PANEL_2,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=(FAMILY, 10),
        )
        self.search_entry.pack(side="left", fill="x", expand=True, ipady=6)
        tk.Button(
            search_row,
            text="✕",
            command=self._clear_search,
            bg=PANEL_2,
            fg=MUTED,
            activebackground=PANEL_2,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 9),
        ).pack(side="right", padx=(0, 4))
        self.search_entry.bind("<KeyRelease>", self._on_search_key)
        self.search_entry.bind("<Escape>", lambda _e: self._clear_search())

        head = tk.Frame(top, bg=PANEL)
        head.pack(fill="x", pady=(8, 0))
        self.qtitle = tk.Label(
            head, text="A CONTINUACIÓN", bg=PANEL, fg=MUTED, font=(FAMILY, 8, "bold")
        )
        self.qtitle.pack(side="left")
        self.count_label = tk.Label(head, text="", bg=PANEL, fg=MUTED, font=(FAMILY, 8))
        self.count_label.pack(side="right")

        style = ttk.Style(self.root)
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure(
            "MB.Treeview",
            background=PANEL,
            fieldbackground=PANEL,
            foreground=TEXT,
            borderwidth=0,
            rowheight=27,
            font=(FAMILY, 10),
        )
        style.layout("MB.Treeview", [("MB.Treeview.treearea", {"sticky": "nswe"})])
        style.configure(
            "MB.Treeview.Heading",
            background=PANEL,
            foreground=MUTED,
            borderwidth=0,
            relief="flat",
            font=(FAMILY, 8, "bold"),
        )
        style.map(
            "MB.Treeview",
            background=[("selected", "#232b27")],
            foreground=[("selected", TEXT)],
        )
        style.configure(
            "MB.Vertical.TScrollbar",
            gripcount=0,
            background="#2a342f",
            darkcolor="#2a342f",
            lightcolor="#2a342f",
            troughcolor=PANEL,
            bordercolor=PANEL,
            arrowcolor=MUTED,
            borderwidth=0,
            arrowsize=12,
        )
        style.map(
            "MB.Vertical.TScrollbar",
            background=[("active", "#3a4a42"), ("pressed", "#3a4a42")],
        )

        self.queue_tree = ttk.Treeview(
            parent,
            columns=("n", "title", "artist"),
            show="headings",
            style="MB.Treeview",
            selectmode="browse",
        )
        self.queue_tree.heading("n", text="#", anchor="w")
        self.queue_tree.heading("title", text="Título", anchor="w")
        self.queue_tree.heading("artist", text="Artista", anchor="e")
        self.queue_tree.column("n", width=30, minwidth=26, stretch=False, anchor="w")
        self.queue_tree.column("title", width=170, minwidth=110, stretch=True, anchor="w")
        self.queue_tree.column("artist", width=115, minwidth=80, stretch=False, anchor="e")
        self.queue_tree.grid(row=1, column=0, sticky="nsew", padx=(12, 0), pady=(0, 14))
        self.queue_tree.tag_configure("odd", background="#151a17")
        self.queue_tree.bind("<Double-Button-1>", self._play_selected)

        scrollbar = ttk.Scrollbar(
            parent,
            orient="vertical",
            command=self.queue_tree.yview,
            style="MB.Vertical.TScrollbar",
        )
        scrollbar.grid(row=1, column=1, sticky="ns", padx=(0, 8), pady=(0, 14))
        self.queue_tree.configure(yscrollcommand=scrollbar.set)

    # ------------------------------------------------------------------ dibujo
    def _draw_art(self) -> None:
        c = self.art
        c.delete("all")
        c.create_rectangle(0, 0, 150, 150, fill="#16231c", outline="")
        heights = [42, 66, 86, 58, 32]
        width, gap = 9, 10
        total = len(heights) * width + (len(heights) - 1) * gap
        x = (150 - total) / 2
        for i, h in enumerate(heights):
            color = ACCENT_2 if i == 2 else ACCENT
            c.create_rectangle(x, 75 - h / 2, x + width, 75 + h / 2, fill=color, outline="")
            x += width + gap

    def _request_cover(self, path: str) -> None:
        if not path:
            self._apply_cover(None)
            return

        def worker() -> None:
            try:
                from .covers import cover_path

                png = cover_path(
                    Path(path), Path(self.cfg.base_dir) / "var" / "covers", size=150
                )
            except Exception:  # noqa: BLE001
                png = None
            self._cover_queue.put((path, png))

        threading.Thread(target=worker, name="cover", daemon=True).start()

    def _apply_cover(self, png: Path | None) -> None:
        if png is None:
            self._cover_img = None
            self._draw_art()
            return
        try:
            image = tk.PhotoImage(file=str(png))
        except tk.TclError:
            self._cover_img = None
            self._draw_art()
            return
        self._cover_img = image
        self.art.delete("all")
        self.art.create_image(75, 75, image=image)
        self.art.create_rectangle(0, 0, 149, 149, outline=LINE)

    def _draw_progress(self) -> None:
        c = self.progress
        c.delete("all")
        w = max(1, c.winfo_width())
        h = 8
        y = (c.winfo_height() - h) / 2
        c.create_rectangle(0, y, w, y + h, fill="#1d2521", outline="")
        filled = max(0.0, min(1.0, self._ratio)) * w
        if filled > 0:
            c.create_rectangle(0, y, filled, y + h, fill=ACCENT, outline="")

    # ------------------------------------------------------------------ estado
    def refresh(self) -> None:
        # Una sola cadena de refresco: cada acción cancela la anterior.
        if self._quit_requested:
            self._quit_requested = False
            self.close()
            return
        if self._show_requested:
            self._show_requested = False
            try:
                self.root.deiconify()
                self.root.lift()
                self.root.focus_force()
            except tk.TclError:
                pass
        if self._refresh_job is not None:
            try:
                self.root.after_cancel(self._refresh_job)
            except tk.TclError:
                pass
            self._refresh_job = None
        try:
            status = self.box.status()
            self._render(status)
            delay = 1000 if status["player"]["playing"] else 2000
        except Exception:  # noqa: BLE001
            log.exception("Error actualizando la interfaz")
            delay = 2000
        self._refresh_job = self.root.after(delay, self.refresh)

    def _render(self, s: dict) -> None:
        p = s["player"]
        sc = s["schedule"]
        lib = s["library"]

        while True:
            try:
                path, png = self._cover_queue.get_nowait()
            except queue.Empty:
                break
            if path == self._cover_key:
                self._apply_cover(png)

        if p["path"] != self._cover_key:
            self._cover_key = p["path"]
            self._request_cover(p["path"])

        if p["title"]:
            self.kicker.configure(text="SONANDO AHORA" if p["playing"] else "EN PAUSA")
            title, artist = p["title"], " · ".join(x for x in (p["artist"], p["album"]) if x) or "—"
        elif lib["tracks"] == 0:
            self.kicker.configure(text="BIBLIOTECA VACÍA")
            title = "Añade música"
            artist = f"Copia archivos en {lib['music_dir']}"
        else:
            self.kicker.configure(text="DETENIDO")
            title, artist = "Sin reproducción", "Pulsa reproducir para empezar"

        if title != self._last_title:
            self.title_label.configure(text=title)
            self._last_title = title
        self.artist_label.configure(text=artist)
        self.play_btn.configure(text="❚❚" if p["playing"] else "▶")

        self._duration = float(p["duration"] or 0)
        self._ratio = (p["position"] / self._duration) if self._duration > 0 else 0.0
        self._draw_progress()
        self.pos_label.configure(text=_fmt(p["position"]))
        self.dur_label.configure(text=_fmt(self._duration))

        if not self.volume.dragging:
            self._sync_volume(p["volume"])

        alive = p["alive"]
        color = ACCENT if alive and sc["phase"] != "off" else (DANGER if not alive else "#4e5c55")
        self._dot_canvas.itemconfigure(self._dot, fill=color)

        self.sched_label.configure(text=f"{sc['start']} – {sc['end']}")
        self.status_label.configure(text=self._status_text(p, sc))

        count = lib["tracks"]
        when = ""
        if lib["scanned_at"]:
            try:
                stamp = datetime.fromisoformat(lib["scanned_at"])
                when = f" · escaneado {stamp:%H:%M}"
            except ValueError:
                pass
        self.lib_label.configure(
            text=("Escaneando…" if lib["scanning"] else f"{count} pistas{when}")
        )

        if lib["scanned_at"] != self._last_scanned:
            self._last_scanned = lib["scanned_at"]
            if self._search_mode and self.search_var.get().strip():
                self._run_search()

        if p["index"] != self._last_index or p["count"] != self._last_count:
            self._last_index = p["index"]
            self._last_count = p["count"]
            self._refresh_queue(s)

    def _status_text(self, p: dict, sc: dict) -> str:
        if sc["phase"] == "off":
            extra = ""
            if 0 < sc["seconds_to_end"] < 86400:
                extra = f" (en {_human(sc['seconds_to_end'])})"
            return f"Fuera de horario · vuelve a las {sc['start']}{extra}"
        if sc["phase"] == "fading":
            return f"Fundido de salida · se detiene a las {sc['end']}"
        if p["playing"]:
            return f"En reproducción · se detiene a las {sc['end']}"
        return f"En pausa · horario {sc['start']} – {sc['end']}"

    def _refresh_queue(self, s: dict) -> None:
        if self._search_mode:
            return
        q = self.box.queue()
        items = q["items"]
        self.count_label.configure(text=f"{q['count']} en cola" if q["count"] else "")
        tree = self.queue_tree
        children = tree.get_children()
        if children:
            tree.delete(*children)
        for i, item in enumerate(items):
            iid = str(i)
            artist = item["artist"] or ""
            if len(artist) > 26:
                artist = artist[:25].rstrip() + "…"
            tree.insert(
                "", "end", iid=iid, values=(f"{i + 1}", item["title"], artist)
            )
            if i % 2:
                tree.item(iid, tags=("odd",))
        if items:
            self.next_title.configure(text=items[0]["title"])
            self.next_artist.configure(text=items[0]["artist"] or "")
        else:
            self.next_title.configure(text="—")
            self.next_artist.configure(text="")

    # ------------------------------------------------------------------ acciones
    def _toggle(self) -> None:
        self.box.toggle()
        self.refresh()

    def _key_toggle(self, _event=None) -> str:
        self._toggle()
        return "break"

    def _key_prev(self, _event=None) -> str:
        self._prev()
        return "break"

    def _key_next(self, _event=None) -> str:
        self._next()
        return "break"

    def _next(self) -> None:
        self.box.next_track()
        self.refresh()

    def _prev(self) -> None:
        self.box.prev_track()
        self.refresh()

    def _seek(self, event) -> None:
        if self._duration <= 0:
            return
        width = max(1, self.progress.winfo_width())
        self.box.seek(event.x / width * self._duration)
        self.refresh()

    def _apply_volume(self, value: int) -> None:
        if self._volume_job is not None:
            self.root.after_cancel(self._volume_job)
        self._volume_job = self.root.after(120, lambda: self.box.set_volume(int(value)))

    def _sync_volume(self, value: int) -> None:
        self.volume.set(value)

    def _rescan(self) -> None:
        self.box.scan()
        self.lib_label.configure(text="Escaneando…")

    def _play_selected(self, event=None) -> None:
        if event is None:
            return
        iid = self.queue_tree.identify_row(event.y)
        if not iid:
            return
        position = int(iid)

        if self._search_mode:
            if 0 <= position < len(self._result_paths):
                self.box.play_track(self._result_paths[position])
                self._clear_search()
                self.refresh()
            return

        status = self.box.status()
        index = status["player"]["index"]
        total = status["player"]["count"]
        if total:
            self.box.play_index((index + 1 + position) % total)
            self.refresh()

    def _focus_search(self, _event=None) -> str:
        self.search_entry.focus_set()
        self.search_entry.selection_range(0, tk.END)
        return "break"

    def _on_search_key(self, _event=None) -> None:
        if self._search_job is not None:
            try:
                self.root.after_cancel(self._search_job)
            except tk.TclError:
                pass
        self._search_job = self.root.after(250, self._run_search)

    def _run_search(self) -> None:
        self._search_job = None
        query = self.search_var.get().strip()
        if not query:
            self._clear_search()
            return

        self._search_mode = True
        results = self.box.search(query)
        self.qtitle.configure(text=f"RESULTADOS · {len(results)}")
        self.count_label.configure(text="")
        self._result_paths = [item["path"] for item in results]

        tree = self.queue_tree
        children = tree.get_children()
        if children:
            tree.delete(*children)
        for i, item in enumerate(results):
            artist = item["artist"] or ""
            if len(artist) > 26:
                artist = artist[:25].rstrip() + "…"
            iid = str(i)
            tree.insert(
                "", "end", iid=iid, values=(f"{i + 1}", item["title"], artist)
            )
            if i % 2:
                tree.item(iid, tags=("odd",))

    def _clear_search(self, _event=None) -> None:
        if self._search_job is not None:
            try:
                self.root.after_cancel(self._search_job)
            except tk.TclError:
                pass
            self._search_job = None
        if self.search_var.get():
            self.search_var.set("")
        self._search_mode = False
        self._result_paths = []
        self.qtitle.configure(text="A CONTINUACIÓN")
        self._last_index = -1
        self._last_count = -1
        try:
            self._refresh_queue(self.box.status())
        except Exception:  # noqa: BLE001
            pass

    def _open_folder(self) -> None:
        path = self.cfg.music_dir
        path.mkdir(parents=True, exist_ok=True)
        self._open_path(path)

    def _open_config(self) -> None:
        self._open_settings()

    def _open_config_file(self) -> None:
        path = Path(self.cfg.base_dir) / "config.toml"
        if not path.exists():
            example = Path(self.cfg.base_dir) / "config.example.toml"
            if example.exists():
                path.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
        try:
            if sys.platform == "win32":
                subprocess.Popen(["notepad.exe", str(path)])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-t", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except OSError:
            log.warning("No se pudo abrir %s", path)

    def _pick_folder(self, var: tk.StringVar) -> None:
        chosen = filedialog.askdirectory(
            parent=self._settings, initialdir=var.get() or str(self.cfg.music_dir)
        )
        if chosen:
            var.set(chosen)

    def _open_settings(self) -> None:
        existing = getattr(self, "_settings", None)
        if existing is not None:
            try:
                if existing.winfo_exists():
                    existing.lift()
                    existing.focus_force()
                    return
            except tk.TclError:
                pass

        dlg = tk.Toplevel(self.root)
        self._settings = dlg
        dlg.title("Ajustes")
        dlg.configure(bg=PANEL)
        dlg.resizable(False, False)
        dlg.transient(self.root)
        dlg.protocol("WM_DELETE_WINDOW", dlg.destroy)
        dlg.bind("<Escape>", lambda _e: dlg.destroy())

        def section(text: str, row: int) -> None:
            tk.Label(
                dlg, text=text, bg=PANEL, fg=MUTED, font=(FAMILY, 8, "bold")
            ).grid(row=row, column=0, sticky="w", padx=24, pady=(16, 6))

        entry_opts = dict(
            bg=PANEL_2,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=LINE,
            highlightcolor=ACCENT,
            font=(FAMILY, 11),
        )

        section("HORARIO", 0)
        times = tk.Frame(dlg, bg=PANEL)
        times.grid(row=1, column=0, sticky="w", padx=24)
        start_var = tk.StringVar(value=self.cfg.start)
        end_var = tk.StringVar(value=self.cfg.end)
        tk.Label(times, text="De", bg=PANEL, fg=TEXT, font=(FAMILY, 10)).pack(side="left")
        tk.Entry(times, textvariable=start_var, width=7, **entry_opts).pack(
            side="left", padx=(8, 16), ipady=4
        )
        tk.Label(times, text="a", bg=PANEL, fg=TEXT, font=(FAMILY, 10)).pack(side="left")
        tk.Entry(times, textvariable=end_var, width=7, **entry_opts).pack(
            side="left", padx=(8, 0), ipady=4
        )

        section("DÍAS", 2)
        days_frame = tk.Frame(dlg, bg=PANEL)
        days_frame.grid(row=3, column=0, sticky="w", padx=18)
        day_vars: dict[int, tk.BooleanVar] = {}
        for index, name in enumerate(["L", "M", "X", "J", "V", "S", "D"]):
            var = tk.BooleanVar(value=index in self.cfg.days)
            day_vars[index] = var
            tk.Checkbutton(
                days_frame,
                text=name,
                variable=var,
                bg=PANEL,
                fg=TEXT,
                selectcolor=PANEL_2,
                activebackground=PANEL,
                activeforeground=TEXT,
                highlightthickness=0,
                bd=0,
                font=(FAMILY, 10),
                padx=2,
            ).pack(side="left")

        section("CARPETA DE MÚSICA", 4)
        folder_row = tk.Frame(dlg, bg=PANEL)
        folder_row.grid(row=5, column=0, sticky="ew", padx=24)
        dlg.grid_columnconfigure(0, weight=1)
        dir_var = tk.StringVar(value=str(self.cfg.music_dir))
        tk.Entry(
            folder_row, textvariable=dir_var, **entry_opts
        ).pack(side="left", fill="x", expand=True, ipady=4)
        tk.Button(
            folder_row,
            text="Examinar…",
            command=lambda: self._pick_folder(dir_var),
            bg=PANEL_2,
            fg=TEXT,
            activebackground="#232b27",
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 9),
        ).pack(side="left", padx=(8, 0), ipady=4)

        section("OPCIONES", 6)
        restart_var = tk.BooleanVar(value=self.cfg.restart_daily)
        screen_var = tk.BooleanVar(value=self.cfg.screen_power)
        autostart_var = tk.BooleanVar(value=self.cfg.autostart)
        options = tk.Frame(dlg, bg=PANEL)
        options.grid(row=7, column=0, sticky="w", padx=18)
        for text, var in (
            ("Abrir al iniciar sesión", autostart_var),
            ("Empezar de cero (barajar) cada día", restart_var),
            ("Apagar el monitor fuera de horario (Raspberry)", screen_var),
        ):
            tk.Checkbutton(
                options,
                text=text,
                variable=var,
                bg=PANEL,
                fg=TEXT,
                selectcolor=PANEL_2,
                activebackground=PANEL,
                activeforeground=TEXT,
                highlightthickness=0,
                bd=0,
                font=(FAMILY, 10),
            ).pack(anchor="w", pady=1)

        section("WEB (OPCIONAL)", 8)
        web_row = tk.Frame(dlg, bg=PANEL)
        web_row.grid(row=9, column=0, sticky="w", padx=24)
        pin_var = tk.StringVar(value=self.cfg.pin)
        tk.Entry(
            web_row, textvariable=pin_var, show="•", width=18, **entry_opts
        ).pack(side="left", ipady=4)
        tk.Label(
            web_row,
            text="  vacío = web desactivada · mínimo 4",
            bg=PANEL,
            fg=MUTED,
            font=(FAMILY, 9),
        ).pack(side="left", padx=(10, 0))

        footer = tk.Frame(dlg, bg=PANEL)
        footer.grid(row=10, column=0, sticky="ew", padx=24, pady=(20, 18))

        def save() -> None:
            start = start_var.get().strip()
            end = end_var.get().strip()
            try:
                parse_time(start)
                parse_time(end)
            except ConfigError as exc:
                messagebox.showerror("MusicBox", str(exc), parent=dlg)
                return

            days = [index for index, var in day_vars.items() if var.get()]
            if not days:
                messagebox.showerror("MusicBox", "Elige al menos un día.", parent=dlg)
                return

            pin = pin_var.get().strip()
            if pin and len(pin) < 4:
                messagebox.showerror(
                    "MusicBox", "El PIN debe tener al menos 4 caracteres.", parent=dlg
                )
                return

            folder = Path(dir_var.get().strip()).expanduser()
            if not folder.exists():
                create = messagebox.askyesno(
                    "MusicBox",
                    f"La carpeta no existe:\n{folder}\n\n¿Quieres crearla?",
                    parent=dlg,
                )
                if not create:
                    return
                try:
                    folder.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    messagebox.showerror(
                        "MusicBox", f"No se pudo crear la carpeta:\n{exc}", parent=dlg
                    )
                    return

            self.box.update_settings(
                start=start,
                end=end,
                days=days,
                music_dir=folder,
                screen_power=screen_var.get(),
                restart_daily=restart_var.get(),
                pin=pin,
                autostart=autostart_var.get(),
            )
            try:
                self.box.save_settings()
            except OSError as exc:
                messagebox.showerror(
                    "MusicBox", f"No se pudo guardar config.toml:\n{exc}", parent=dlg
                )
                return

            from .autostart import set_enabled

            if not set_enabled(autostart_var.get(), Path(self.cfg.base_dir)):
                messagebox.showwarning(
                    "MusicBox",
                    "El resto de ajustes se guardaron, pero no se pudo cambiar\n"
                    "el arranque automático del sistema.",
                    parent=dlg,
                )

            dlg.destroy()
            self._last_index = -1
            self._last_count = -1
            self.refresh()

        tk.Button(
            footer,
            text="Ver config.toml",
            command=self._open_config_file,
            bg=PANEL,
            fg=MUTED,
            activebackground=PANEL_2,
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 9),
        ).pack(side="left")
        tk.Button(
            footer,
            text="Guardar",
            command=save,
            bg=ACCENT,
            fg="#17130b",
            activebackground="#d99a17",
            activeforeground="#17130b",
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 9, "bold"),
            padx=18,
            pady=6,
        ).pack(side="right")
        tk.Button(
            footer,
            text="Cancelar",
            command=dlg.destroy,
            bg=PANEL_2,
            fg=TEXT,
            activebackground="#232b27",
            activeforeground=TEXT,
            relief="flat",
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            font=(FAMILY, 9),
            padx=14,
            pady=6,
        ).pack(side="right", padx=(0, 8))

        dlg.update_idletasks()
        width = max(dlg.winfo_reqwidth(), 520)
        height = dlg.winfo_reqheight()
        x = max(0, (dlg.winfo_screenwidth() - width) // 2)
        y = max(0, (dlg.winfo_screenheight() - height) // 2)
        dlg.geometry(f"{width}x{height}+{x}+{y}")
        self._dark_titlebar(dlg)
        dlg.grab_set()
        dlg.focus_force()

    @staticmethod
    def _open_path(path: Path) -> None:
        try:
            if sys.platform == "win32":
                os.startfile(str(path))  # noqa: S606
            elif sys.platform == "darwin":
                subprocess.Popen(["open", str(path)])
            else:
                subprocess.Popen(["xdg-open", str(path)])
        except OSError:
            log.warning("No se pudo abrir %s", path)

    def _toggle_fullscreen(self) -> None:
        self._set_fullscreen(not bool(self.root.attributes("-fullscreen")))

    def _request_show(self) -> None:
        self._show_requested = True

    def _request_quit(self) -> None:
        self._quit_requested = True

    def _set_fullscreen(self, value: bool) -> None:
        try:
            self.root.attributes("-fullscreen", value)
        except tk.TclError:
            pass

    def _clock(self) -> None:
        self.clock_label.configure(text=datetime.now().strftime("%H:%M"))
        self.root.after(15000, self._clock)

    def close(self) -> None:
        for handle in (self._tray, self._media):
            if handle is not None:
                try:
                    handle.stop()
                except Exception:  # noqa: BLE001
                    pass
        self._tray = None
        self._media = None
        try:
            self.box.stop()
        finally:
            self.root.destroy()


def run(box: MusicBox, cfg: Config, fullscreen: bool = False) -> None:
    root = tk.Tk()
    app = MusicBoxApp(root, box, cfg)
    if fullscreen:
        app._set_fullscreen(True)
    try:
        root.mainloop()
    except KeyboardInterrupt:
        app.close()
