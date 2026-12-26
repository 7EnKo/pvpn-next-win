"""Windows GUI — a faithful replica of the Android Proton VPN-Next client.

Everything visual is copied from the mobile app (Dark theme):

* palette from ``ui/theme/ProtonNextTheme.kt`` (backgroundNorm BalticSea
  #1C1B24, glass cards Bastille #292733 at 40% over the background,
  brand CornflowerBlue #6D4AFF, text shades CadetBlue/Dolphin);
* home screen = world map (the app's own ``assets/world.svg`` rendered
  to PNG, land shade15, borders shade50) with a pin on the selected /
  connected country, status pill on top, then the ConnectionStatusCard
  (32dp corners): status line, location row with the country flag,
  full-width 58dp «Быстрое подключение» / «Отключить» button;
* countries = glass cards 20dp with a 36x24 flag, bold country name,
  load indicator (Earth icon + % coloured by load) and progress bar;
* settings = SettingsCategory sections (titleMedium bold headings,
  20dp glass cards) with SettingRowWithIcon rows: 36dp circle
  (brand at 12% alpha) + 20dp brand icon, title bodyLarge medium,
  subtitle bodySmall weak, chevron or a Material switch;
* bottom navigation = floating LiquidGlassBottomBar pill (70dp,
  32dp corners, 24dp side margins): House / Globe / CogWheel icons,
  active item gets a 40dp circle at brand 15% alpha.  The Android bar
  also has Профили (WindowTerminal); it has no Windows equivalent.
* Russian labels are taken verbatim from ``res/values-ru/strings.xml``.

Flags and icons are the app's own vector drawables rendered to PNG
(``pvpn_next_win/assets/``); pin coordinates come from HomeMap.kt
(oldMapLocations translated to the new map).  Because Tk cannot do
translucency, glass surfaces are pre-composited onto the background
colour with PIL — visually identical on the solid background.

State is polled from the real tunnel service, so connections made
from the CLI show up here and vice versa.
"""
from __future__ import annotations

import json
import os
import sys
import threading
import tkinter as tk
from tkinter import messagebox

from .core import AppCore
from .netutil import is_ipv4_cidr, normalize_cidr
from .version import VERSION

# -- palette (ProtonColors.Dark) -------------------------------------------
BG = "#1C1B24"         # backgroundNorm (shade10 BalticSea)
BG_DEEP = "#0C0C14"    # shade0 Cinder
CARD = "#292733"       # shade15 Bastille (glass 40% over BG, composited)
CARD_EDGE = "#4A4658"  # shade40 GunPowder (glass top border approx.)
TEXT = "#FFFFFF"
TEXT_WEAK = "#A7A4B5"  # shade80 CadetBlue
TEXT_HINT = "#6D697D"  # shade60 Dolphin
ACCENT = "#6D4AFF"     # brandNorm CornflowerBlue
ACCENT_DIM = "#4D34B3"  # brandDarken20 SanMarino
ACCENT_LIGHT = "#8A6EFF"  # brandLighten20 Portage (dark textAccent)
SUCCESS = "#4AB89A"    # notificationSuccess PuertoRico
WARNING = "#FFB84D"    # notificationWarning TexasRose
DANGER = "#F08FA4"     # notificationError Mauvelous
F = "Segoe UI"

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")


def _asset_path(*parts):
    p = os.path.join(ASSETS, *parts)
    if os.path.exists(p):
        return p
    # PyInstaller --onefile unpacks data next to the executable dir / _MEIPASS
    base = getattr(sys, "_MEIPASS", os.path.dirname(sys.executable))
    p2 = os.path.join(base, "pvpn_next_win", "assets", *parts)
    return p2 if os.path.exists(p2) else p


def _hex_rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))


def _tint_image(img, hex_color):
    """Recolour a monochrome PNG (black glyph on transparent) to hex_color."""
    r, g, b = _hex_rgb(hex_color)
    from PIL import Image as _Im
    solid = _Im.new("RGBA", img.size, (r, g, b, 255))
    solid.putalpha(img.getchannel("A"))
    return solid


def _round_corners(img, radius):
    from PIL import Image as _Im, ImageDraw as _Draw
    mask = _Im.new("L", img.size, 0)
    d = _Draw.Draw(mask)
    d.rounded_rectangle([0, 0, img.width - 1, img.height - 1], radius=radius, fill=255)
    out = img.copy()
    a = out.getchannel("A")
    from PIL import ImageChops as _Chops
    out.putalpha(_Chops.multiply(a, mask))
    return out


class ImageCache:
    """Tk PhotoImage cache with tinting/resizing via PIL."""

    def __init__(self):
        self._tk = {}
        self._pil_raw = {}

    def _raw(self, path):
        if path not in self._pil_raw:
            from PIL import Image
            self._pil_raw[path] = Image.open(path).convert("RGBA")
        return self._pil_raw[path]

    def get(self, name, size=48, tint=None, radius=0, bg=None):
        """name: icon name ('house') or 'flag:nl' or 'map'."""
        key = (name, size, tint, radius, bg)
        if key in self._tk:
            return self._tk[key]
        from PIL import Image, ImageTk
        if name.startswith("flag:"):
            cc = name[5:].lower()
            p = _asset_path("flags", f"{cc}.png")
            if not os.path.exists(p):
                self._tk[key] = None
                return None
            img = self._raw(p).copy()
            # flags are 108x72 (3:2); fit into size x size*2/3 box
            w, h = size, max(2, int(size * 2 / 3))
            img = img.resize((w, h), Image.LANCZOS)
            if radius:
                img = _round_corners(img, radius)
            if bg:
                canvas = Image.new("RGBA", img.size, _hex_rgb(bg) + (255,))
                canvas.alpha_composite(img)
                img = canvas
        elif name == "map":
            p = _asset_path("world_map.png")
            img = self._raw(p).copy()
            w = size
            h = max(2, int(size * 700 / 1536))
            img = img.resize((w, h), Image.LANCZOS)
        else:
            p = _asset_path(f"icon_{name}.png")
            if not os.path.exists(p):
                self._tk[key] = None
                return None
            img = self._raw(p).copy()
            img = img.resize((size, size), Image.LANCZOS)
            if tint:
                img = _tint_image(img, tint)
            if bg:
                canvas = Image.new("RGBA", img.size, _hex_rgb(bg) + (255,))
                canvas.alpha_composite(img)
                img = canvas
        photo = ImageTk.PhotoImage(img)
        self._tk[key] = photo
        return photo


IMG = ImageCache()


def _load_pins():
    try:
        with open(_asset_path("pin_locations.json"), encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


PINS = _load_pins()

COUNTRY_RU = {
    "US": "США", "NL": "Нидерланды", "DE": "Германия", "GB": "Великобритания",
    "FR": "Франция", "PL": "Польша", "JP": "Япония", "SG": "Сингапур",
    "CA": "Канада", "CH": "Швейцария", "SE": "Швеция", "NO": "Норвегия",
    "FI": "Финляндия", "AT": "Австрия", "BE": "Бельгия", "CZ": "Чехия",
    "DK": "Дания", "ES": "Испания", "IT": "Италия", "PT": "Португалия",
    "RO": "Румыния", "SK": "Словакия", "HU": "Венгрия", "IE": "Ирландия",
    "LT": "Литва", "LV": "Латвия", "EE": "Эстония", "HR": "Хорватия",
    "BG": "Болгария", "GR": "Греция", "TR": "Турция", "UA": "Украина",
    "IL": "Израиль", "AE": "ОАЭ", "IN": "Индия", "KR": "Корея",
    "AU": "Австралия", "NZ": "Новая Зеландия", "BR": "Бразилия",
    "MX": "Мексика", "AR": "Аргентина", "ZA": "ЮАР", "IS": "Исландия",
    "LU": "Люксембург", "MD": "Молдова", "GE": "Грузия", "KZ": "Казахстан",
}

STRATEGIES = [
    ("auto", "Авто", "Прямой запрос → DoH → Cloudflare → Deno"),
    ("direct", "Напрямую", "Только прямое подключение к API"),
    ("cloudflare", "Прокси Cloudflare", "Через защищённый прокси Cloudflare"),
    ("deno", "Прокси Deno", "Через зеркало Deno Deploy"),
    ("mirrors", "Зеркала Proton (DoH)", "Динамические зеркала через DNS-over-HTTPS"),
    ("custom_proxy", "Свой прокси", "SOCKS/HTTPS-прокси из настроек"),
    ("event", "Event-обход", "Временный обход из удалённого конфига"),
]
STRATEGY_TITLES = {k: t for k, t, _ in STRATEGIES}


def _blend(fg_hex, alpha, bg_hex):
    """Composite fg at alpha over bg -> hex string (Tk has no alpha)."""
    f = _hex_rgb(fg_hex)
    b = _hex_rgb(bg_hex)
    out = tuple(round(f[i] * alpha + b[i] * (1 - alpha)) for i in range(3))
    return "#%02X%02X%02X" % out


# Glass card colour: backgroundSecondary = shade20 at 40% over backgroundNorm
GLASS = _blend("#3B3747", 0.4, BG)          # ~#24222E
GLASS_BAR = _blend("#3B3747", 0.85, BG)     # bottom bar (alpha .85)
GLASS_CIRCLE = _blend(ACCENT, 0.15, GLASS)  # active nav circle
ICON_CIRCLE = _blend(ACCENT, 0.12, GLASS)   # settings icon circle


def _rounded_rect(canvas, x1, y1, x2, y2, r, **kw):
    fill = kw.get("fill", "")
    outline = kw.get("outline", fill)
    width = kw.get("width", 1)
    tags = kw.get("tags", ())
    r = max(1, int(r))
    ids = [
        canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=outline, width=width),
        canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline=outline, width=width),
        canvas.create_oval(x1, y1, x1 + 2 * r, y1 + 2 * r, fill=fill, outline=outline, width=width),
        canvas.create_oval(x2 - 2 * r, y1, x2, y1 + 2 * r, fill=fill, outline=outline, width=width),
        canvas.create_oval(x1, y2 - 2 * r, x1 + 2 * r, y2, fill=fill, outline=outline, width=width),
        canvas.create_oval(x2 - 2 * r, y2 - 2 * r, x2, y2, fill=fill, outline=outline, width=width),
    ]
    if tags:
        for t in (tags if isinstance(tags, (list, tuple)) else (tags,)):
            for i in ids:
                canvas.addtag_withtag(t, i)
    return ids


def _arc_pts(cx, cy, r, a0, a1, n=6):
    import math
    return [(cx + r * math.cos(a0 + (a1 - a0) * i / n),
             cy + r * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]


def _corner_tiles(parent, radius, inner, outer):
    """Corner tiles as REAL widgets placed over the parent's corners.

    Tk canvas window-items always render above graphic items, so a
    canvas polygon/mask under a frame body is invisible.  Small canvas
    widgets stacked above the frame actually paint the rounded look.
    """
    import math
    r = int(radius)
    specs = {
        "tl": [(r, 0)] + _arc_pts(r, r, r, -math.pi / 2, -math.pi) + [(0, r), (r, r)],
        "tr": [(0, 0)] + _arc_pts(0, r, r, -math.pi / 2, 0) + [(r, r), (0, r)],
        "br": _arc_pts(0, 0, r, 0, math.pi / 2) + [(0, 0)],
        "bl": [(r, r)] + _arc_pts(r, 0, r, math.pi / 2, math.pi) + [(r, 0)],
    }
    places = {
        "tl": dict(x=0, y=0),
        "tr": dict(relx=1.0, y=0, anchor="ne"),
        "bl": dict(x=0, rely=1.0, anchor="sw"),
        "br": dict(relx=1.0, rely=1.0, anchor="se"),
    }
    tiles = {}
    for name, pts in specs.items():
        c = tk.Canvas(parent, width=r, height=r, bg=outer, highlightthickness=0)
        c.create_polygon(pts, fill=inner, outline=inner)
        c.place(**places[name])
        tiles[name] = c
    return tiles


def _draw_corners(canvas, w, h, r, fill, tag):
    """Paint corner cut-outs on a plain canvas (no window items)."""
    import math
    r = max(2, min(int(r), w // 2, h // 2))
    canvas.delete(tag)
    canvas.create_polygon([(0, 0), (r, 0)] + _arc_pts(r, r, r, -math.pi / 2, -math.pi) + [(0, r)],
                          fill=fill, outline=fill, tags=tag)
    canvas.create_polygon([(w - r, 0), (w, 0), (w, r)] + _arc_pts(w - r, r, r, 0, -math.pi / 2),
                          fill=fill, outline=fill, tags=tag)
    canvas.create_polygon([(w, h - r), (w, h), (w - r, h)] + _arc_pts(w - r, h - r, r, math.pi / 2, 0),
                          fill=fill, outline=fill, tags=tag)
    canvas.create_polygon([(r, h), (0, h), (0, h - r)] + _arc_pts(r, h - r, r, math.pi, math.pi / 2),
                          fill=fill, outline=fill, tags=tag)
    canvas.tag_raise(tag)

def _bind_all_click(widget, cmd):
    targets = [widget]
    stack = list(widget.winfo_children())
    while stack:
        w = stack.pop()
        targets.append(w)
        stack.extend(w.winfo_children())
    for w in targets:
        try:
            w.bind("<Button-1>", lambda _e: cmd())
            w.configure(cursor="hand2")
        except Exception:
            pass


def _icon_label(parent, name, size=20, tint=ACCENT, bg=None):
    """Icon label; Tk shows images pixel-for-pixel, so size == display px."""
    photo = IMG.get(name, size=int(size), tint=tint, bg=bg)
    if photo is None:
        return tk.Label(parent, text="", bg=bg or GLASS, width=size, height=size)
    lbl = tk.Label(parent, image=photo, bg=bg or GLASS, bd=0, highlightthickness=0)
    lbl.image = photo
    return lbl


def _flag_label(parent, cc, w=36, bg=None):
    photo = IMG.get(f"flag:{cc.lower()}", size=int(w), radius=max(2, int(w / 6)), bg=bg or GLASS)
    if photo is None:
        return tk.Label(parent, text=cc.upper(), bg=CARD, fg=TEXT, font=(F, 10, "bold"),
                        width=max(2, w // 10), height=1)
    lbl = tk.Label(parent, image=photo, bg=bg or GLASS, bd=0, highlightthickness=0)
    lbl.image = photo
    return lbl


class Toggle(tk.Canvas):
    """Material 3 switch (SwitchDefaults: checked track brand, thumb white;
    unchecked track shade20, thumb shade60)."""
    def __init__(self, parent, value: bool, command=None, bg=GLASS):
        super().__init__(parent, width=52, height=32, bg=bg, highlightthickness=0, cursor="hand2")
        self.value = bool(value)
        self.command = command
        self.bind("<Button-1>", self._click)
        self._draw()

    def _draw(self):
        self.delete("all")
        # track 52x32 r16; thumb 24px (on) / 16px (off), centred vertically
        if self.value:
            _rounded_rect(self, 1, 1, 51, 31, 15, fill=ACCENT, outline=ACCENT)
            self.create_oval(25, 4, 49, 28, fill=TEXT, outline=TEXT)
        else:
            track = _blend("#3B3747", 0.55, GLASS)  # shade20 at ~55% over card
            _rounded_rect(self, 1, 1, 51, 31, 15, fill=track, outline=track)
            self.create_oval(6, 8, 22, 24, fill=TEXT_HINT, outline=TEXT_HINT)

    def _click(self, _e=None):
        self.value = not self.value
        self._draw()
        if self.command:
            self.command(self.value)

    def set(self, value: bool):
        self.value = bool(value)
        self._draw()


class ActionButton(tk.Canvas):
    """Rounded pill button (18dp corners like BigButton), used for the
    Добавить/Сохранить/Обновить actions instead of square tk.Buttons."""
    def __init__(self, parent, text, command, bg=ACCENT, fg=TEXT, height=44, font_size=13):
        super().__init__(parent, height=height, bg=GLASS, highlightthickness=0, cursor="hand2")
        self._text = text
        self._bgc = bg
        self._fg = fg
        self._font = (F, font_size, "bold")
        self._cmd = command
        self.bind("<Button-1>", lambda _e: self._cmd())
        self.bind("<Configure>", self._draw)

    def _draw(self, _e=None):
        w = max(self.winfo_width(), 2)
        h = max(self.winfo_height(), 2)
        self.delete("all")
        _rounded_rect(self, 0, 0, w - 1, h - 1, 18, fill=self._bgc, outline=self._bgc)
        _draw_corners(self, w, h, 18, self.cget("bg"), "btncorners")
        self.create_text(w / 2, h / 2, text=self._text, fill=self._fg, font=self._font)


class GlassCard(tk.Frame):
    """liquidGlass surface: rounded rect + 0.8dp top highlight border."""
    def __init__(self, parent, bg=GLASS, radius=20, pad=0, outer_bg=BG):
        super().__init__(parent, bg=outer_bg)
        self._bg = bg
        self._radius = radius
        self._pad = pad
        self.canvas = tk.Canvas(self, bg=outer_bg, highlightthickness=0, height=10)
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(pad, pad, anchor="nw", window=self.body)
        self.body.bind("<Configure>", self._resize)
        self.canvas.bind("<Configure>", self._resize)
        # corner tiles last so they paint over the square body frame
        _corner_tiles(self.canvas, radius, bg, outer_bg)

    def _resize(self, _e=None):
        if getattr(self, "_resizing", False):
            return
        self._resizing = True
        try:
            w = max(self.canvas.winfo_width(), 2)
            self.canvas.itemconfigure(self._win, width=w - self._pad * 2)
            self.body.update_idletasks()
            self._body_h = max(self.body.winfo_reqheight(), 2)
            h = self._body_h + self._pad * 2
            # stretch the window so the body fills the card (Tk does not
            # auto-resize canvas windows; height 0 clipped the content)
            self.canvas.itemconfigure(self._win, height=self._body_h)
            h = max(h, 2)
            if self.canvas.winfo_height() != h:
                self.canvas.configure(height=h)
            self.canvas.delete("shape")
            _rounded_rect(self.canvas, 0, 0, w - 1, h - 1, self._radius,
                          fill=self._bg, outline=self._bg, tags="shape")
            edge = _blend("#FFFFFF", 0.10, self._bg)
            self.canvas.create_line(self._radius, 0, w - self._radius, 0,
                                    fill=edge, width=1, tags="shape")
            self.canvas.tag_lower("shape")
        finally:
            self._resizing = False

class BigButton(tk.Canvas):
    """Full-width 58dp button, 18dp corners (Android connect button)."""
    def __init__(self, parent, text, command, bg=ACCENT, fg=TEXT, height=58, font_size=15):
        super().__init__(parent, height=height, bg=GLASS, highlightthickness=0, cursor="hand2")
        self._text = text
        self._bgc = bg
        self._fg = fg
        self._font = (F, font_size, "bold")
        self._cmd = command
        self.bind("<Button-1>", lambda _e: self._cmd())
        self.bind("<Configure>", self._draw)

    def _draw(self, _e=None):
        w = max(self.winfo_width(), 2)
        h = max(self.winfo_height(), 2)
        self.delete("all")
        _rounded_rect(self, 0, 0, w - 1, h - 1, 18, fill=self._bgc, outline=self._bgc)
        _draw_corners(self, w, h, 18, self.cget("bg"), "btncorners")
        self.create_text(w / 2, h / 2, text=self._text, fill=self._fg, font=self._font)


class LoadBar(tk.Canvas):
    """LoadProgressBar: 4dp expressive progress, track at 10% alpha."""
    def __init__(self, parent, load, bg=GLASS):
        super().__init__(parent, height=4, bg=bg, highlightthickness=0)
        self._load = max(0, min(100, int(load or 0)))
        self.bind("<Configure>", self._draw)

    def _draw(self, _e=None):
        w = max(self.winfo_width(), 2)
        self.delete("all")
        load = self._load
        col = SUCCESS if load < 40 else (WARNING if load < 70 else DANGER)
        track = _blend(col, 0.10, GLASS)
        _rounded_rect(self, 0, 0, w - 1, 3, 2, fill=track, outline=track)
        fw = max(4, int(w * load / 100))
        _rounded_rect(self, 0, 0, fw - 1, 3, 2, fill=col, outline=col)


class App(tk.Tk):
    def __init__(self, core: AppCore):
        super().__init__()
        self.core = core
        self.title("Proton VPN-Next")
        self.geometry("420x860")
        self.minsize(390, 640)
        self.configure(bg=BG)
        self._screen = None
        self._stack: list[tuple[str, dict]] = []
        self._connected: bool | None = None
        self._busy = False
        self._nav_cells = {}

        # Scrollable content above, floating bottom bar overlaid at the end
        self.content = tk.Frame(self, bg=BG)
        self.content.pack(fill="both", expand=True)

        # Floating LiquidGlassBottomBar (pill, 24dp margins, 70dp high)
        bar_wrap = tk.Frame(self, bg=BG)
        bar_wrap.pack(fill="x", side="bottom", padx=24, pady=(0, 16))
        self._nav_canvas = tk.Canvas(bar_wrap, height=70, bg=BG, highlightthickness=0)
        self._nav_canvas.pack(fill="x")
        self._nav_canvas.bind("<Configure>", self._draw_nav_bg)
        nav_inner = tk.Frame(self._nav_canvas, bg=GLASS_BAR)
        self._nav_win = self._nav_canvas.create_window(0, 0, anchor="nw", window=nav_inner)
        self._nav_inner = nav_inner
        for key, icon in (("home", "house"), ("countries", "globe"), ("settings", "cog_wheel")):
            cell = tk.Frame(nav_inner, bg=GLASS_BAR, cursor="hand2")
            cell.pack(side="left", fill="both", expand=True)
            slot = tk.Frame(cell, bg=GLASS_BAR, width=40, height=40)
            slot.pack(pady=(15, 0))
            slot.pack_propagate(False)
            img_lbl = _icon_label(slot, icon, size=24, tint=TEXT_WEAK, bg=GLASS_BAR)
            img_lbl.place(relx=0.5, rely=0.5, anchor="center")
            for w in (cell, slot, img_lbl):
                w.bind("<Button-1>", lambda _e, k=key: self.go(k, root=True))
            self._nav_cells[key] = (cell, slot, img_lbl, icon)

        self._nav_tiles = _corner_tiles(self._nav_canvas, 35, GLASS_BAR, BG)
        self.go("home")
        self.after(1000, self._tick)

    def _draw_nav_bg(self, e=None):
        w = max(self._nav_canvas.winfo_width(), 2)
        h = 70
        self._nav_canvas.delete("navbg")
        _rounded_rect(self._nav_canvas, 0, 0, w - 1, h - 1, 35, fill=GLASS_BAR, outline=GLASS_BAR, tags="navbg")
        edge = _blend("#FFFFFF", 0.10, GLASS_BAR)
        self._nav_canvas.create_line(35, 0, w - 35, 0, fill=edge, width=1, tags="navbg")
        self._nav_canvas.tag_lower("navbg")
        # rounded corners come from _corner_tiles widgets over the bar
        for t in getattr(self, "_nav_tiles", {}).values():
            try:
                t.lift()
            except Exception:
                pass
        self._nav_canvas.itemconfigure(self._nav_win, width=w, height=h)

    def _paint_nav(self, root_key):
        for key, (cell, slot, img_lbl, icon) in self._nav_cells.items():
            active = key == root_key
            # 40dp circle at brand 15% (GLASS_CIRCLE), rendered by PIL so
            # the corners stay transparent over the bar colour.
            try:
                from PIL import Image as _Im, ImageDraw as _Dr, ImageTk as _ITk
                if not hasattr(self, "_nav_circle"):
                    self._nav_circle = {}
                ck = (icon, ACCENT_LIGHT if active else TEXT_WEAK, GLASS_CIRCLE if active else GLASS_BAR)
                if ck not in self._nav_circle:
                    img = _Im.new("RGBA", (40, 40), (0, 0, 0, 0))
                    if active:
                        _Dr.Draw(img).ellipse([0, 0, 39, 39], fill=_hex_rgb(GLASS_CIRCLE) + (255,))
                    from PIL import Image as _I2
                    raw = _I2.open(_asset_path(f"icon_{icon}.png")).convert("RGBA").resize((24, 24), _I2.LANCZOS)
                    tinted = _tint_image(raw, ck[1])
                    img.alpha_composite(tinted, (8, 8))
                    self._nav_circle[ck] = _ITk.PhotoImage(img)
                img_lbl.configure(image=self._nav_circle[ck], bg=GLASS_BAR)
                img_lbl.image = self._nav_circle[ck]
                continue
            except Exception:
                pass
            bg = GLASS_CIRCLE if active else GLASS_BAR
            cell.configure(bg=GLASS_BAR)
            slot.configure(bg=bg)
            photo = IMG.get(icon, size=24, tint=(ACCENT_LIGHT if active else TEXT_WEAK), bg=bg)
            if photo:
                img_lbl.configure(image=photo, bg=bg)
                img_lbl.image = photo

    # -- navigation ---------------------------------------------------------
    def go(self, key: str, root: bool = False, **kw):
        if root or key == "home":
            self._stack = []
        self._screen = key
        self._paint_nav(key if key in ("home", "countries", "settings") else None)
        for w in self.content.winfo_children():
            w.destroy()
        builder = getattr(self, "screen_" + key, None)
        if builder:
            builder(**kw)
        self.after_idle(self._settle_cards)

    def _settle_cards(self):
        def walk(w):
            if isinstance(w, GlassCard):
                try:
                    w._resize()
                except Exception:
                    pass
            for c in w.winfo_children():
                walk(c)
        walk(self.content)

    def push(self, key: str, **kw):
        self._stack.append((self._screen or "home", {}))
        self._screen = key
        self._paint_nav(None)
        for w in self.content.winfo_children():
            w.destroy()
        builder = getattr(self, "screen_" + key, None)
        if builder:
            builder(**kw)
        self.after_idle(self._settle_cards)

    def back(self):
        prev = self._stack.pop() if self._stack else "home"
        key = prev[0] if isinstance(prev, tuple) else prev
        self._screen = key
        self._paint_nav(key if key in ("home", "countries", "settings") else None)
        for w in self.content.winfo_children():
            w.destroy()
        getattr(self, "screen_" + key, self.screen_home)()

    # -- helpers -------------------------------------------------------------
    def _main_header(self, title):
        tk.Label(self.content, text=title, bg=BG, fg=TEXT, font=(F, 22, "bold")).pack(
            anchor="w", padx=24, pady=(24, 12))

    def _nav_header(self, title):
        bar = tk.Frame(self.content, bg=BG)
        bar.pack(fill="x", padx=8, pady=(12, 4))
        b = _icon_label(bar, "arrow_left", size=24, tint=TEXT, bg=BG)
        b.pack(side="left", padx=(8, 8))
        _bind_all_click(b, lambda: self.back())
        tk.Label(bar, text=title, bg=BG, fg=TEXT, font=(F, 17, "bold")).pack(side="left")
        return bar

    def _scroll(self, outer_pad=16):
        wrap = tk.Frame(self.content, bg=BG)
        wrap.pack(fill="both", expand=True, padx=outer_pad, pady=(4, 20))
        canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0)
        sb = tk.Scrollbar(wrap, orient="vertical", command=canvas.yview, bg=BG,
                          troughcolor=BG, activebackground=ACCENT, highlightthickness=0, bd=0)
        inner = tk.Frame(canvas, bg=BG)
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))

        def _wheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)) or (-1 if e.delta > 0 else 1), "units")
        canvas.bind("<MouseWheel>", _wheel)
        canvas.bind("<Button-4>", lambda _e: canvas.yview_scroll(-3, "units"))
        canvas.bind("<Button-5>", lambda _e: canvas.yview_scroll(3, "units"))
        return inner

    def _setting_row(self, parent, title, subtitle=None, icon=None, command=None, toggle=None):
        """SettingRowWithIcon: 36dp brand circle + 20dp icon, medium title,
        weak subtitle, chevron (or toggle) on the right. Padding 16h/12v."""
        row = tk.Frame(parent, bg=GLASS)
        row.pack(fill="x")
        inner = tk.Frame(row, bg=GLASS)
        inner.pack(fill="x", padx=16, pady=12)
        if icon:
            # 36dp circle (brand 12%): PIL image with transparent corners
            # composited on the card colour, so no square corners show.
            try:
                from PIL import Image as _Im, ImageDraw as _Dr, ImageTk as _ITk
                if not hasattr(self, "_icon_circle_img"):
                    img = _Im.new("RGBA", (36, 36), (0, 0, 0, 0))
                    _Dr.Draw(img).ellipse([0, 0, 35, 35], fill=_hex_rgb(ICON_CIRCLE) + (255,))
                    self._icon_circle_img = _ITk.PhotoImage(img)
                circ_photo = self._icon_circle_img
            except Exception:
                circ_photo = None
            circ = tk.Frame(inner, bg=GLASS, width=36, height=36)
            circ.pack(side="left")
            circ.pack_propagate(False)
            if circ_photo:
                bg_lbl = tk.Label(circ, image=circ_photo, bg=GLASS, bd=0, highlightthickness=0)
                bg_lbl.image = circ_photo
                bg_lbl.place(relx=0.5, rely=0.5, anchor="center")
            ic = _icon_label(circ, icon, size=26, tint=ACCENT, bg=ICON_CIRCLE)
            ic.place(relx=0.5, rely=0.5, anchor="center")
        else:
            tk.Frame(inner, bg=GLASS, width=8).pack(side="left")
        left = tk.Frame(inner, bg=GLASS)
        left.pack(side="left", fill="x", expand=True, padx=(16, 8))
        tk.Label(left, text=title, bg=GLASS, fg=TEXT, font=(F, 12, "bold"),
                 wraplength=260, justify="left").pack(anchor="w")
        if subtitle:
            tk.Label(left, text=subtitle, bg=GLASS, fg=TEXT_WEAK, font=(F, 10),
                     wraplength=250, justify="left").pack(anchor="w", pady=(2, 0))
        if toggle is not None:
            t = Toggle(inner, toggle[0], toggle[1], bg=GLASS)
            t.pack(side="right")
        elif command:
            ch = _icon_label(inner, "chevron_right", size=20, tint=_blend(TEXT_WEAK, 0.5, GLASS), bg=GLASS)
            ch.pack(side="right")
        if command:
            _bind_all_click(row, command)
        return row

    def _category(self, parent, title):
        """SettingsCategory: bold titleMedium heading + 20dp glass card."""
        tk.Label(parent, text=title, bg=BG, fg=TEXT, font=(F, 13, "bold")).pack(
            anchor="w", padx=12, pady=(24, 8))
        card = GlassCard(parent, bg=GLASS, radius=20, pad=0)
        card.pack(fill="x")
        return card.body

    def _entry(self, parent, placeholder=None):
        ent = tk.Entry(parent, bg=CARD, fg=TEXT, insertbackground=TEXT, relief="flat",
                       bd=0, highlightthickness=0, font=(F, 12))
        if placeholder:
            ent.insert(0, placeholder)
            ent.configure(fg=TEXT_HINT)

            def _in(_e):
                if ent.get() == placeholder:
                    ent.delete(0, "end")
                    ent.configure(fg=TEXT)

            def _out(_e):
                if not ent.get().strip():
                    ent.insert(0, placeholder)
                    ent.configure(fg=TEXT_HINT)

            ent.bind("<FocusIn>", _in)
            ent.bind("<FocusOut>", _out)
            ent._placeholder = placeholder  # type: ignore[attr-defined]
        return ent

    @staticmethod
    def _entry_value(ent) -> str:
        v = ent.get().strip()
        return "" if v == getattr(ent, "_placeholder", None) else v

    def _load_indicator(self, parent, load):
        try:
            load = int(load)
        except Exception:
            load = 0
        col = SUCCESS if load < 40 else (WARNING if load < 70 else DANGER)
        row = tk.Frame(parent, bg=GLASS)
        row.pack(side="right")
        ic = _icon_label(row, "earth", size=16, tint=col, bg=GLASS)
        ic.pack(side="left")
        tk.Label(row, text=f"{load}%", bg=GLASS, fg=col, font=(F, 10, "bold")).pack(
            side="left", padx=(4, 0))
        return row

    # -- background work --------------------------------------------------------
    def run_bg(self, fn, done=None):
        def worker():
            try:
                res, err = fn(), None
            except Exception as e:  # noqa: BLE001
                res, err = None, e

            def finish():
                self._busy = False
                if err is not None:
                    messagebox.showerror("PVPN-Next", str(err))
                if done:
                    done(res)
            self.after(0, finish)
        self._busy = True
        threading.Thread(target=worker, daemon=True).start()

    def _tick(self):
        try:
            from .tunnel import tunnel_status
            st = tunnel_status()
            if st in ("up", "down"):
                up = st == "up"
                if up != self._connected:
                    self._connected = up
                    if self._screen == "home":
                        self.go("home")
        except Exception:
            pass
        self.after(1200, self._tick)

    # -- data helpers ----------------------------------------------------------
    def _servers(self) -> list[dict]:
        try:
            return self.core.load_servers()
        except Exception:
            return []

    def _server_by_name(self, name: str) -> dict | None:
        for s in self._servers():
            if s.get("Name") == name:
                return s
        return None

    def _server_label(self, s: dict | None) -> tuple[str, str, str]:
        if not s:
            return ("??", "Самый быстрый сервер", "")
        cc = (s.get("ExitCountry") or "??").upper()
        return (cc, COUNTRY_RU.get(cc, cc),
                ((s.get("City") or "") + " · " if s.get("City") else "") + (s.get("Name") or ""))

    def _avg_load(self, items):
        vals = []
        for s in items:
            try:
                vals.append(int(s.get("Load") or 0))
            except Exception:
                pass
        return round(sum(vals) / len(vals)) if vals else 0

    def _fastest(self) -> str:
        srv = self._servers()
        cand = [s for s in srv if str(s.get("Tier", "")) == "0"] or srv
        if not cand:
            return ""
        return min(cand, key=lambda s: float(s.get("Load", 100) or 100)).get("Name") or ""

    def _connect(self, server_name: str):
        def done(res):
            ok, msg = res
            if not ok:
                messagebox.showerror("PVPN-Next", msg)
            self.go("home")
        self.run_bg(lambda: self.core.connect(server_name), done)

    def _disconnect(self):
        self.run_bg(self.core.disconnect, lambda _r: self.go("home"))

    # -- HOME (DashboardScreen) -------------------------------------------------
    def screen_home(self):
        from .tunnel import tunnel_status
        up = tunnel_status() == "up"
        self._connected = up
        server_name = self.core.settings.get("last_server") or ""
        srv = self._server_by_name(server_name) if server_name else None
        cc, cname, subt = self._server_label(srv)

        box = self._scroll(outer_pad=0)

        # Map area (top ~55%): world map + pin + status pill on top
        map_wrap = tk.Frame(box, bg=BG)
        map_wrap.pack(fill="x")
        map_canvas = tk.Canvas(map_wrap, bg=BG, highlightthickness=0, height=310)
        map_canvas.pack(fill="x")

        def _draw_map(_e=None):
            map_canvas.delete("mapall")
            map_canvas.delete("statusall")
            cw = max(map_canvas.winfo_width(), 2)
            ch = 310
            iw = int(ch * 1536 / 700)    # fill height, crop sides (Android-like)
            ih = int(iw * 700 / 1536)
            photo = IMG.get("map", size=iw)
            ox = (cw - iw) / 2
            oy = 62
            if photo:
                map_canvas.create_image(ox, oy, anchor="nw", image=photo, tags="mapall")
            pin_col = ACCENT if self._busy else (SUCCESS if up else DANGER)
            if srv and cc in PINS:
                px, py = PINS[cc]
                cx = ox + px * iw / 1536
                cy = oy + py * iw / 1536
                r = 26
                map_canvas.create_oval(cx - r, cy - r, cx + r, cy + r,
                                       outline=pin_col, width=3, tags="mapall")
                map_canvas.create_oval(cx - 9, cy - 9, cx + 9, cy + 9,
                                       fill=TEXT, outline=TEXT, tags="mapall")
                map_canvas.create_oval(cx - 4, cy - 4, cx + 4, cy + 4,
                                       fill=pin_col, outline=pin_col, tags="mapall")
            # status pill drawn ON the canvas (no box over the map)
            try:
                from tkinter import font as _tkfont
                fnt = _tkfont.Font(family=F, size=17, weight="bold")
                tw = fnt.measure(st_txt)
                icon_photo = IMG.get(ic_name, size=32, tint=st_col)
                if icon_photo:
                    map_canvas.create_image(cw / 2 - tw / 2 - 24, 32, image=icon_photo,
                                            tags="statusall")
                map_canvas.create_text(cw / 2 + 20, 32, text=st_txt, fill=st_col,
                                       font=(F, 17, "bold"), anchor="center", tags="statusall")
            except Exception:
                pass
        map_canvas.bind("<Configure>", _draw_map)
        map_canvas.after(50, _draw_map)

        # Status (VpnStatusTop) values; drawn on the map canvas above
        if self._busy:
            ic_name, st_txt, st_col = "lock_open_filled_2", "Подключение…", ACCENT_LIGHT
        elif up:
            ic_name, st_txt, st_col = "lock_filled", "Подключено", SUCCESS
        else:
            ic_name, st_txt, st_col = "lock_open_filled_2", "Не подключено", TEXT

        # Certificate banner (only when expiring/missing would show in Android;
        # here show a subtle line when a certificate exists)
        try:
            ci = self.core.certificate_info()
        except Exception:
            ci = {}
        if not ci.get("has_cert"):
            banner = GlassCard(box, bg=GLASS, radius=16, pad=12)
            banner.pack(fill="x", padx=16, pady=(0, 8))
            tk.Label(banner.body, text="Нет сертификата. Войдите гостем в настройках.",
                     bg=GLASS, fg=WARNING, font=(F, 11)).pack(anchor="w")

        # Connection card (32dp corners, 20dp padding)
        card = GlassCard(box, bg=GLASS, radius=28, pad=20)
        card.pack(fill="x", padx=16, pady=(4, 8))
        b = card.body
        status_line = "Подключено" if up else "Не подключено"
        if self._busy:
            status_line = "Подключение…"
        tk.Label(b, text=status_line, bg=GLASS, fg=(SUCCESS if up else TEXT),
                 font=(F, 15, "bold")).pack(anchor="w")

        # Location row -> country list (onChangeQuickConnect)
        loc = tk.Frame(b, bg=GLASS, cursor="hand2")
        loc.pack(fill="x", pady=(16, 4))
        if srv:
            _flag_label(loc, cc, w=48, bg=GLASS).pack(side="left")
        else:
            _icon_label(loc, "bolt", size=24, tint=ACCENT_LIGHT, bg=GLASS).pack(side="left")
        info = tk.Frame(loc, bg=GLASS)
        info.pack(side="left", padx=(12, 0), fill="x", expand=True)
        if srv:
            title = f"{cname}, {srv.get('City') or ''}".strip(", ")
            sub = srv.get("Name") or ""
        else:
            title, sub = "Самый быстрый сервер", "Выберите локацию"
        tk.Label(info, text=title, bg=GLASS, fg=TEXT, font=(F, 14, "bold")).pack(anchor="w")
        tk.Label(info, text=sub, bg=GLASS, fg=TEXT_WEAK, font=(F, 11)).pack(anchor="w", pady=(2, 0))
        _icon_label(loc, "chevron_right", size=22, tint=TEXT_WEAK, bg=GLASS).pack(side="right")
        _bind_all_click(loc, lambda: self.go("countries"))

        btn_text = "Отключить" if up else "Быстрое подключение"
        if self._busy:
            btn_text = "Подключение…"
        btn = BigButton(b, btn_text, lambda: None, bg=(ACCENT_DIM if up else ACCENT))
        btn.pack(fill="x", pady=(18, 0))
        if up:
            btn.bind("<Button-1>", lambda _e: self._disconnect())
        elif not self._busy:
            target = server_name or self._fastest()
            btn.bind("<Button-1>", lambda _e, t=target: self._connect(t) if t else
                     messagebox.showinfo("PVPN-Next", "Список серверов пуст. Обновите его в настройках."))

        if ci.get("has_cert"):
            tk.Label(b, text=f"Сертификат действует до {ci.get('expires', '—')}",
                     bg=GLASS, fg=TEXT_HINT, font=(F, 10)).pack(anchor="w", pady=(12, 0))

        # Recent connections
        recents = self.core.settings.get("recent_servers") or []
        tk.Label(box, text="НЕДАВНИЕ ПОДКЛЮЧЕНИЯ", bg=BG, fg=TEXT, font=(F, 13, "bold")).pack(
            anchor="w", padx=28, pady=(20, 8))
        if recents:
            rcard = GlassCard(box, bg=GLASS, radius=20, pad=0)
            rcard.pack(fill="x", padx=16)
            rcard.after_idle(rcard._resize)
            for name in recents[:4]:
                s = self._server_by_name(name)
                cc2, cn2, sub2 = self._server_label(s)
                rowf = tk.Frame(rcard.body, bg=GLASS)
                rowf.pack(fill="x", padx=16, pady=10)
                _flag_label(rowf, cc2, w=36, bg=GLASS).pack(side="left")
                inf = tk.Frame(rowf, bg=GLASS)
                inf.pack(side="left", padx=(12, 0), fill="x", expand=True)
                tk.Label(inf, text=cn2, bg=GLASS, fg=TEXT, font=(F, 13, "bold")).pack(anchor="w")
                tk.Label(inf, text=sub2, bg=GLASS, fg=TEXT_WEAK, font=(F, 11)).pack(anchor="w")
                _icon_label(rowf, "chevron_right", size=20, tint=_blend(TEXT_WEAK, 0.5, GLASS), bg=GLASS).pack(side="right")
                _bind_all_click(rowf, lambda n=name: self._connect(n))
        else:
            tk.Label(box, text="Здесь появятся серверы, к которым вы подключались.",
                     bg=BG, fg=TEXT_HINT, font=(F, 11)).pack(anchor="w", padx=28)

    # -- COUNTRIES -------------------------------------------------------------
    def screen_countries(self, query: str = ""):
        self._main_header("Выберите страну")
        search_row = tk.Frame(self.content, bg=BG)
        search_row.pack(fill="x", padx=16, pady=(0, 10))
        ent = self._entry(search_row, placeholder="Поиск страны")
        ent.pack(fill="x", ipady=6)
        if query:
            ent.delete(0, "end"); ent.insert(0, query); ent.configure(fg=TEXT)
        box = self._scroll()

        def render(*_a):
            q = self._entry_value(ent).lower()
            for w in box.winfo_children():
                w.destroy()
            groups: dict[str, list[dict]] = {}
            for s in self._servers():
                cc = (s.get("ExitCountry") or "??").upper()
                name = COUNTRY_RU.get(cc, cc)
                if q and q not in name.lower() and q not in cc.lower():
                    continue
                groups.setdefault(cc, []).append(s)
            if not groups:
                tk.Label(box, text="Ничего не найдено. Загрузите список серверов в настройках.",
                         bg=BG, fg=TEXT_HINT, font=(F, 12)).pack(pady=20)
                return
            connected_cc = None
            last = self.core.settings.get("last_server") or ""
            ls = self._server_by_name(last) if last else None
            if ls:
                connected_cc = (ls.get("ExitCountry") or "").upper()
            for cc, items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
                name = COUNTRY_RU.get(cc, cc)
                card = GlassCard(box, bg=GLASS, radius=20, pad=0)
                card.pack(fill="x", pady=5)
                body = card.body
                rowf = tk.Frame(body, bg=GLASS)
                rowf.pack(fill="x", padx=16, pady=12)
                flag_wrap = tk.Frame(rowf, bg=GLASS)
                flag_wrap.pack(side="left")
                _flag_label(flag_wrap, cc, w=36, bg=GLASS).pack(side="left")
                if cc == connected_cc:
                    dot = tk.Frame(flag_wrap, bg=GLASS)
                    dot.pack(side="left", padx=(6, 0))
                    c = tk.Canvas(dot, width=10, height=10, bg=GLASS, highlightthickness=0)
                    c.pack()
                    c.create_oval(1, 1, 9, 9, fill=SUCCESS, outline=SUCCESS)
                tk.Label(rowf, text=name, bg=GLASS, fg=TEXT, font=(F, 13, "bold")).pack(
                    side="left", padx=(16, 0))
                self._load_indicator(rowf, self._avg_load(items))
                _bind_all_click(rowf, lambda c=cc: self.push("country_servers", cc=c))
                LoadBar(body, self._avg_load(items), bg=GLASS).pack(fill="x", padx=16, pady=(0, 10))
        ent.bind("<KeyRelease>", render)
        render()

    def screen_country_servers(self, cc: str):
        self._nav_header(COUNTRY_RU.get(cc, cc))
        box = self._scroll()
        items = [s for s in self._servers() if (s.get("ExitCountry") or "").upper() == cc]
        items.sort(key=lambda s: float(s.get("Load", 100) or 100))
        if not items:
            tk.Label(box, text="Нет серверов", bg=BG, fg=TEXT_HINT, font=(F, 12)).pack(pady=20)
            return
        last = self.core.settings.get("last_server") or ""
        for s in items[:60]:
            name = s.get("Name") or ""
            load = s.get("Load") or 0
            card = GlassCard(box, bg=GLASS, radius=20, pad=0)
            card.pack(fill="x", pady=5)
            body = card.body
            rowf = tk.Frame(body, bg=GLASS)
            rowf.pack(fill="x", padx=16, pady=14)
            tk.Label(rowf, text=name, bg=GLASS, fg=TEXT, font=(F, 13, "bold")).pack(side="left")
            self._load_indicator(rowf, load)
            if name == last:
                c = tk.Canvas(rowf, width=10, height=10, bg=GLASS, highlightthickness=0)
                c.pack(side="right", padx=(10, 0))
                c.create_oval(1, 1, 9, 9, fill=SUCCESS, outline=SUCCESS)
            _bind_all_click(rowf, lambda n=name: self._connect(n))
            LoadBar(body, load, bg=GLASS).pack(fill="x", padx=16, pady=(0, 12))

    # -- SETTINGS ----------------------------------------------------------------
    def screen_settings(self):
        self._main_header("Настройки")
        box = self._scroll()
        s = self.core.settings

        body = self._category(box, "Подключение")
        split_on = bool(s.get("split_tunnel_enabled") or s.get("ru_direct"))
        self._setting_row(body, "Раздельное туннелирование", "Вкл" if split_on else "Выкл",
                          icon="servers", command=lambda: self.push("split"))
        self._setting_row(body, "Обход блокировки API",
                          STRATEGY_TITLES.get(str(s.get("strategy")), str(s.get("strategy"))),
                          icon="shield", command=lambda: self.push("api"))
        self._setting_row(body, "Обфускация",
                          str(s.get("awg")) if s.get("use_awg") else "Выкл",
                          icon="cloud", command=lambda: self.push("awg"))
        self._setting_row(body, "Пользовательский DNS", str(s.get("dns")),
                          icon="servers", command=lambda: self.push("dns"))
        self._setting_row(body, "Управление сертификатом", "Расширенный, автообновление",
                          icon="shield_filled", command=lambda: self.push("cert"))

        body = self._category(box, "Аккаунт")
        self._setting_row(body, "Обновить список серверов", "Запросить у Proton",
                          icon="arrows_rotate", command=lambda: self._fetch_servers())
        self._setting_row(body, "Гостевой вход", None,
                          icon="mobile", command=lambda: self.run_bg(self.core.guest_login, lambda r: self.go("settings")))
        self._setting_row(body, "Выйти", "Вы уверены, что хотите выйти?",
                          icon="arrow_out_from_rectangle", command=lambda: self._logout())

        body = self._category(box, "О приложении")
        self._setting_row(body, "О приложении", f"Версия {VERSION}",
                          icon="info_circle", command=lambda: None)
        self._setting_row(body, "Проверить обновления", "GitHub Releases",
                          icon="arrow_down_circle", command=self._check_update)

    def _logout(self):
        if not messagebox.askyesno("PVPN-Next", "Вы уверены, что хотите выйти?"):
            return
        self.run_bg(self.core.logout, lambda _r: self.go("settings"))

    def _fetch_servers(self):
        self.run_bg(lambda: self.core.fetch_servers(), lambda r: self.go("settings"))

    def _check_update(self):
        def job():
            from .updater import check_for_update
            return check_for_update(VERSION)

        def done(info):
            if not info:
                messagebox.showinfo("Обновления", f"У вас последняя версия ({VERSION}).")
                return
            if messagebox.askyesno("Обновления", f"Доступна версия {info['version']}.\nОбновить сейчас?"):
                self._do_update(info["url"])
        self.run_bg(job, done)

    def _do_update(self, url: str):
        if not url:
            messagebox.showinfo("Обновления", "В релизе нет файла для Windows.")
            return

        def job():
            import os, tempfile
            from .updater import apply_update, download
            dest = os.path.join(tempfile.gettempdir(), "pvpn-next-update.exe")
            download(url, dest)
            apply_update(dest)
            return True
        self.run_bg(job, lambda _r: self.destroy())

    # -- split tunnelling ---------------------------------------------------------
    def screen_split(self):
        self._nav_header("Раздельное туннелирование")
        box = self._scroll()
        s = self.core.settings

        body = self._category(box, "Раздельное туннелирование")

        def mk(key, title, subtitle):
            def on_change(val, k=key):
                self.core.settings[k] = bool(val)
                self.core.save_settings()
            self._setting_row(body, title, subtitle, icon=None, toggle=(bool(s.get(key)), on_change))
        mk("split_tunnel_enabled", "Включить", "Трафик к указанным адресам идёт мимо VPN")
        mk("ru_direct", "Российские адреса напрямую", "Готовый список префиксов RIR (скачивается один раз)")
        mk("allow_lan", "Разрешить подключения LAN", "Обход VPN для трафика локальной сети")
        mk("keep_ssh", "Сохранять SSH-сессии", "Текущие подключения к портам 22/7777 остаются вне VPN")

        body = self._category(box, "Исключённые адреса")
        wrap = tk.Frame(body, bg=GLASS)
        wrap.pack(fill="x", padx=16, pady=(4, 12))
        ent = self._entry(wrap, placeholder="IP/CIDR или домен, например 192.168.0.0/24")
        ent.pack(fill="x", ipady=5)

        def add():
            val = self._entry_value(ent)
            if not val:
                return
            if is_ipv4_cidr(val):
                n = normalize_cidr(val)
                ips = list(self.core.settings.get("excluded_ips") or [])
                if n and n not in ips:
                    ips.append(n)
                self.core.settings["excluded_ips"] = ips
            else:
                doms = list(self.core.settings.get("excluded_domains") or [])
                if val not in doms:
                    doms.append(val)
                self.core.settings["excluded_domains"] = doms
            self.core.settings["split_tunnel_enabled"] = True
            self.core.save_settings()
            self.push("split")

        ActionButton(wrap, "Добавить", add).pack(fill="x", pady=(8, 0))

        def del_row(text, remove):
            rowf = tk.Frame(body, bg=GLASS)
            rowf.pack(fill="x", padx=16, pady=4)
            tk.Label(rowf, text=text, bg=GLASS, fg=TEXT, font=(F, 12)).pack(side="left")
            x = _icon_label(rowf, "cross", size=18, tint=TEXT_HINT, bg=GLASS)
            x.pack(side="right")
            _bind_all_click(x, remove)
        for ip in (s.get("excluded_ips") or []):
            def rm(v=ip):
                self.core.settings["excluded_ips"] = [i for i in (self.core.settings.get("excluded_ips") or []) if i != v]
                self.core.save_settings(); self.push("split")
            del_row(ip, rm)
        for d in (s.get("excluded_domains") or []):
            def rmd(v=d):
                self.core.settings["excluded_domains"] = [i for i in (self.core.settings.get("excluded_domains") or []) if i != v]
                self.core.save_settings(); self.push("split")
            del_row("домен: " + d, rmd)

    # -- API bypass ---------------------------------------------------------------
    def screen_api(self):
        self._nav_header("Обход блокировки API")
        box = self._scroll()
        cur = self.core.settings.get("strategy")
        body = self._category(box, "Стратегия маршрутизации")
        for key, title, sub in STRATEGIES:
            mark = "●" if key == cur else "○"

            def pick(k=key):
                self.core.settings["strategy"] = k
                self.core.save_settings()
                self.push("api")
            self._setting_row(body, f"{mark} {title}", sub, icon=None, command=pick)

    # -- AWG -----------------------------------------------------------------------
    def screen_awg(self):
        self._nav_header("Обфускация")
        box = self._scroll()
        s = self.core.settings
        body = self._category(box, "AmneziaWG")

        def on_sw(val):
            self.core.settings["use_awg"] = bool(val)
            self.core.save_settings()
        self._setting_row(body, "Использовать AmneziaWG", None, icon=None,
                          toggle=(bool(s.get("use_awg")), on_sw))
        wrap = tk.Frame(body, bg=GLASS)
        wrap.pack(fill="x", padx=16, pady=(8, 12))
        tk.Label(wrap, text="Параметры (Jc=3,Jmin=1,Jmax=3)", bg=GLASS, fg=TEXT_HINT,
                 font=(F, 11)).pack(anchor="w", pady=(0, 6))
        ent = self._entry(wrap)
        ent.pack(fill="x", ipady=5)
        ent.insert(0, str(s.get("awg") or ""))

        def save():
            self.core.settings["awg"] = ent.get().strip()
            self.core.save_settings()
            self.push("awg")
        ActionButton(wrap, "Сохранить", save).pack(fill="x", pady=(10, 0))

    # -- DNS ------------------------------------------------------------------------
    def screen_dns(self):
        self._nav_header("Пользовательский DNS")
        box = self._scroll()
        body = self._category(box, "Пользовательский DNS-сервер")
        wrap = tk.Frame(body, bg=GLASS)
        wrap.pack(fill="x", padx=16, pady=(4, 12))
        tk.Label(wrap, text="DNS-серверы через VPN (через запятую)", bg=GLASS, fg=TEXT_HINT,
                 font=(F, 11)).pack(anchor="w")
        ent = self._entry(wrap)
        ent.pack(fill="x", ipady=5, pady=6)
        ent.insert(0, str(self.core.settings.get("dns") or ""))

        def save():
            self.core.settings["dns"] = ent.get().strip() or "1.1.1.1"
            self.core.save_settings()
            self.push("dns")
        ActionButton(wrap, "Сохранить", save).pack(fill="x")

    # -- CERT -------------------------------------------------------------------------
    def screen_cert(self):
        self._nav_header("Управление сертификатом")
        box = self._scroll()
        try:
            ci = self.core.certificate_info()
        except Exception:
            ci = {}
        body = self._category(box, "Сертификат")
        wrap = tk.Frame(body, bg=GLASS)
        wrap.pack(fill="x", padx=16, pady=(6, 12))
        active = bool(ci.get("has_cert"))
        tk.Label(wrap, text=("● Активен" if active else "● Нет сертификата"), bg=GLASS,
                 fg=(SUCCESS if active else DANGER), font=(F, 13, "bold")).pack(anchor="w")
        for label, key in (("Выдан", "issued"), ("Истекает", "expires"), ("ID", "serial")):
            r = tk.Frame(wrap, bg=GLASS)
            r.pack(fill="x", pady=4)
            tk.Label(r, text=label, bg=GLASS, fg=TEXT_HINT, font=(F, 12)).pack(side="left")
            tk.Label(r, text=str(ci.get(key) or "—"), bg=GLASS, fg=TEXT, font=(F, 12)).pack(side="right")

        body = self._category(box, "Обновление")

        def on_ext(val):
            self.core.settings["extended_cert"] = bool(val)
            self.core.save_settings()
        self._setting_row(body, "Расширенный сертификат (1 год)", None, icon=None,
                          toggle=(bool(self.core.settings.get("extended_cert", True)), on_ext))
        wrap = tk.Frame(body, bg=GLASS)
        wrap.pack(fill="x", padx=16, pady=(4, 12))

        def refresh():
            if not messagebox.askokcancel("Сертификат", "Принудительно обновить сертификат?\nБудет создана новая пара ключей."):
                return
            ext = bool(self.core.settings.get("extended_cert", True))
            self.run_bg(lambda: self.core.refresh_certificate(extended=ext), lambda _r: self.push("cert"))
        ActionButton(wrap, "Обновить сейчас", refresh).pack(fill="x")
        tk.Label(wrap, text="Автообновление сертификата", bg=GLASS, fg=TEXT, font=(F, 12)).pack(
            anchor="w", pady=(14, 0))
        tk.Label(wrap, text="Сертификат обновляется автоматически перед истечением срока.", bg=GLASS,
                 fg=TEXT_HINT, font=(F, 10), wraplength=320, justify="left").pack(anchor="w", pady=(4, 0))


def launch_gui():
    core = AppCore()
    app = App(core)
    app.mainloop()


if __name__ == "__main__":
    launch_gui()
