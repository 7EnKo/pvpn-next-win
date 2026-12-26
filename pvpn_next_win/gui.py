"""Windows GUI — a faithful replica of the Android Proton VPN-Next client.

Layout, palette and Russian labels follow the mobile app (Dark theme in
``ui/theme/ProtonNextTheme.kt`` and ``res/values-ru/strings.xml``):

* background ``backgroundNorm`` = BalticSea (#1C1B24), cards use the
  translucent "liquid glass" surfaces approximated here with flat
  Bastille/BlackCurrant fills and 32dp/20dp corner radii;
* home = status at the top, a large connection card (status, location
  row that opens the country list, full-width 58dp connect button)
  and recent connections below it;
* bottom navigation: Главная / Страны / Настройки (the Android bar also
  has Профили, which has no Windows equivalent and is omitted).

Connection state is polled from the real tunnel service, so connections
made from the CLI show up here and vice versa.
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from .core import AppCore
from .netutil import is_ipv4_cidr, normalize_cidr
from .version import VERSION

# Palette mirrored from ProtonNextTheme.kt (ProtonColors.Dark)
BG = "#1C1B24"        # backgroundNorm (shade10 / BalticSea)
BG_DEEP = "#0C0C14"   # shade0 / Cinder
CARD = "#292733"      # shade15 / Bastille (glass card approx.)
CARD2 = "#3B3747"     # shade20 / BlackCurrant (chips, fields)
STROKE = "#3B3747"
TEXT = "#FFFFFF"      # shade100
TEXT_WEAK = "#A7A4B5"  # shade80 / CadetBlue
TEXT_HINT = "#6D697D"  # shade60 / Dolphin
ACCENT = "#6D4AFF"    # brandNorm / CornflowerBlue
ACCENT_DIM = "#4D34B3"  # brandDarken20 / SanMarino
ACCENT_LIGHT = "#8A6EFF"  # brandLighten20 / Portage (textAccent in dark)
SUCCESS = "#4AB89A"   # notificationSuccess / PuertoRico
WARNING = "#FFB84D"   # notificationWarning / TexasRose
DANGER = "#F08FA4"    # notificationError / Mauvelous

F = "Segoe UI"

COUNTRY_RU = {
    "US": "США", "NL": "Нидерланды", "DE": "Германия", "GB": "Великобритания",
    "FR": "Франция", "PL": "Польша", "JP": "Япония", "SG": "Сингапур",
    "CA": "Канада", "CH": "Швейцария", "SE": "Швеция", "NO": "Норвегия",
    "FI": "Финляндия", "AT": "Австрия", "BE": "Бельгия", "CZ": "Чехия",
    "DK": "Дания", "ES": "Испания", "IT": "Италия", "PT": "Португалия",
    "RO": "Румыния", "SK": "Словакия", "HU": "Венгрия", "IE": "Ирландия",
    "LT": "Литва", "LV": "Латвия", "EE": "Эстония", "HR": "Хорватия",
    "BG": "Болгария", "GR": "Грузия", "TR": "Турция", "UA": "Украина",
    "IL": "Израиль", "AE": "ОАЭ", "IN": "Индия", "KR": "Корея",
    "AU": "Австралия", "NZ": "Новая Зеландия", "BR": "Бразилия",
    "MX": "Мексика", "AR": "Аргентина", "ZA": "ЮАР", "IS": "Исландия",
    "LU": "Люксембург", "MD": "Молдова", "GE": "Грузия", "KZ": "Казахстан",
}
COUNTRY_RU["GR"] = "Греция"
COUNTRY_RU["GE"] = "Грузия"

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


def rounded(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw):
    """Filled rounded rectangle built from two rectangles + four ovals.
    (A smooth polygon overshoots at the corners in Tk.)"""
    fill = kw.get("fill", "")
    outline = kw.get("outline", fill)
    tags = kw.get("tags", ())
    r = max(1, int(r))
    ids = [
        canvas.create_rectangle(x1 + r, y1, x2 - r, y2, fill=fill, outline=outline, width=kw.get("width", 1)),
        canvas.create_rectangle(x1, y1 + r, x2, y2 - r, fill=fill, outline=outline, width=kw.get("width", 1)),
        canvas.create_oval(x1, y1, x1 + 2 * r, y1 + 2 * r, fill=fill, outline=outline, width=kw.get("width", 1)),
        canvas.create_oval(x2 - 2 * r, y1, x2, y1 + 2 * r, fill=fill, outline=outline, width=kw.get("width", 1)),
        canvas.create_oval(x1, y2 - 2 * r, x1 + 2 * r, y2, fill=fill, outline=outline, width=kw.get("width", 1)),
        canvas.create_oval(x2 - 2 * r, y2 - 2 * r, x2, y2, fill=fill, outline=outline, width=kw.get("width", 1)),
    ]
    if tags:
        for i in ids:
            for t in (tags if isinstance(tags, (list, tuple)) else (tags,)):
                canvas.addtag_withtag(t, i)
    return ids[0]


def _bind_click(widget, cmd):
    widget.bind("<Button-1>", lambda _e: cmd())
    widget.configure(cursor="hand2")


def _bind_all_click(widget, cmd):
    """Bind click on a widget and every descendant created so far."""
    targets = [widget] + list(widget.winfo_children())
    # include grandchildren (labels inside inner frames)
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


class Toggle(tk.Canvas):
    """Material 3 switch: checked track brandNorm, thumb white;
    unchecked track shade20, thumb shade60 (SwitchDefaults in Android)."""
    def __init__(self, parent, value: bool, command=None, bg=CARD):
        super().__init__(parent, width=52, height=32, bg=bg, highlightthickness=0, cursor="hand2")
        self.value = bool(value)
        self.command = command
        self.bind("<Button-1>", self._click)
        self._draw()

    def _draw(self):
        self.delete("all")
        if self.value:
            rounded(self, 1, 1, 51, 31, 15, fill=ACCENT, outline=ACCENT)
            self.create_oval(28, 5, 48, 27, fill=TEXT, outline=TEXT)
        else:
            rounded(self, 1, 1, 51, 31, 15, fill=CARD2, outline=CARD2)
            self.create_oval(5, 8, 23, 24, fill=TEXT_HINT, outline=TEXT_HINT)

    def _click(self, _e=None):
        self.value = not self.value
        self._draw()
        if self.command:
            self.command(self.value)

    def set(self, value: bool):
        self.value = bool(value)
        self._draw()


class Card(tk.Frame):
    """Rounded card (Android liquidGlass surface) with an inner body frame."""
    def __init__(self, parent, bg=CARD, radius=20, pad=16, outer_bg=None):
        self._outer = outer_bg or BG
        super().__init__(parent, bg=self._outer)
        self._bg = bg
        self._radius = radius
        self.canvas = tk.Canvas(self, bg=self._outer, highlightthickness=0, height=10)
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._win = self.canvas.create_window(pad, pad, anchor="nw", window=self.body)
        self._pad = pad
        self.body.bind("<Configure>", self._resize)
        self.canvas.bind("<Configure>", self._resize)

    def _resize(self, _e=None):
        w = max(self.canvas.winfo_width(), 2)
        h = max(self.body.winfo_height() + self._pad * 2, 2)
        self.canvas.configure(height=h)
        self.canvas.delete("shape")
        rounded(self.canvas, 0, 0, w - 1, h - 1, self._radius, fill=self._bg, outline=self._bg, tags="shape")
        self.canvas.tag_lower("shape")
        self.canvas.itemconfigure(self._win, width=w - self._pad * 2)


class BigButton(tk.Canvas):
    """Full-width 58dp Material button with 18dp corners (Android connect button)."""
    def __init__(self, parent, text, command, bg=ACCENT, fg=TEXT, height=58, font_size=15):
        super().__init__(parent, height=height, bg=BG, highlightthickness=0, cursor="hand2")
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
        rounded(self, 0, 0, w - 1, h - 1, 18, fill=self._bgc, outline=self._bgc)
        self.create_text(w / 2, h / 2, text=self._text, fill=self._fg, font=self._font)


class App(tk.Tk):
    def __init__(self, core: AppCore):
        super().__init__()
        self.core = core
        self.title("Proton VPN-Next")
        self.geometry("420x840")
        self.minsize(390, 640)
        self.configure(bg=BG)
        self._screen = None
        self._stack: list[tuple[str, dict]] = []
        self._connected: bool | None = None
        self._busy = False
        self._nav_buttons: dict[str, tuple] = {}

        self.content = tk.Frame(self, bg=BG)
        self.content.pack(fill="both", expand=True)

        # Bottom navigation bar (Android LiquidGlassBottomBar:
        # Главная / Страны / Настройки; Профили has no Windows equivalent)
        nav = tk.Frame(self, bg=BG_DEEP, height=72)
        nav.pack(fill="x", side="bottom")
        nav.pack_propagate(False)
        for key, icon, label in (("home", "⌂", "Главная"), ("countries", "◎", "Страны"),
                                 ("settings", "⚙", "Настройки")):
            cell = tk.Frame(nav, bg=BG_DEEP, cursor="hand2")
            cell.pack(side="left", fill="both", expand=True)
            ic = tk.Label(cell, text=icon, bg=BG_DEEP, fg=TEXT_HINT, font=(F, 17))
            ic.pack(pady=(10, 0))
            lb = tk.Label(cell, text=label, bg=BG_DEEP, fg=TEXT_HINT, font=(F, 10))
            lb.pack()
            for w in (cell, ic, lb):
                w.bind("<Button-1>", lambda _e, k=key: self.go(k, root=True))
            self._nav_buttons[key] = (ic, lb, cell)

        self.go("home")
        self.after(1000, self._tick)

    # -- navigation ---------------------------------------------------------
    def _paint_nav(self, root_key: str | None):
        for key, (ic, lb, cell) in self._nav_buttons.items():
            col = ACCENT_LIGHT if key == root_key else TEXT_HINT
            ic.configure(fg=col)
            lb.configure(fg=col)

    def go(self, key: str, root: bool = False, **kw):
        if root:
            self._stack = []
        if key == "home":
            self._stack = []
        self._screen = key
        self._paint_nav(key if key in ("home", "countries", "settings") else None)
        for w in self.content.winfo_children():
            w.destroy()
        builder = getattr(self, "screen_" + key, None)
        if builder:
            builder(**kw)

    def push(self, key: str, **kw):
        self._stack.append((self._screen or "home", {}))
        self._screen = key
        self._paint_nav(None)
        for w in self.content.winfo_children():
            w.destroy()
        builder = getattr(self, "screen_" + key, None)
        if builder:
            builder(**kw)

    def back(self):
        prev = self._stack.pop() if self._stack else "home"
        key = prev[0] if isinstance(prev, tuple) else prev
        self._screen = key
        self._paint_nav(key if key in ("home", "countries", "settings") else None)
        for w in self.content.winfo_children():
            w.destroy()
        getattr(self, "screen_" + key, self.screen_home)()

    # -- helpers -------------------------------------------------------------
    def _header(self, title: str, back: bool = False):
        """MainHeader (headlineMedium bold, padding 8dp/24dp) with optional back."""
        bar = tk.Frame(self.content, bg=BG)
        bar.pack(fill="x", padx=16, pady=(18, 8))
        if back:
            b = tk.Label(bar, text="‹", bg=BG, fg=TEXT, font=(F, 24), cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda _e: self.back())
        tk.Label(bar, text=title, bg=BG, fg=TEXT, font=(F, 20, "bold")).pack(
            side="left", padx=(10 if back else 8, 0))
        return bar

    def _scroll(self, outer_pad=16):
        wrap = tk.Frame(self.content, bg=BG)
        wrap.pack(fill="both", expand=True, padx=outer_pad, pady=(4, 8))
        canvas = tk.Canvas(wrap, bg=BG, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg=BG)
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        inner.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(win, width=e.width))

        def _wheel(e):
            canvas.yview_scroll(int(-1 * (e.delta / 120)) or (-1 if e.delta > 0 else 1), "units")

        # Bind only to this canvas (previous version used bind_all and leaked
        # a handler on every screen rebuild).
        canvas.bind("<MouseWheel>", _wheel)
        canvas.bind("<Button-4>", lambda _e: canvas.yview_scroll(-3, "units"))
        canvas.bind("<Button-5>", lambda _e: canvas.yview_scroll(3, "units"))
        return inner

    def _row(self, parent, title, subtitle=None, right=None, command=None, bg=CARD, chevron=False):
        row = tk.Frame(parent, bg=bg)
        row.pack(fill="x", pady=2)
        left = tk.Frame(row, bg=bg)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=title, bg=bg, fg=TEXT, font=(F, 12)).pack(anchor="w")
        if subtitle:
            tk.Label(left, text=subtitle, bg=bg, fg=TEXT_HINT, font=(F, 10),
                     wraplength=300, justify="left").pack(anchor="w")
        arrow = None
        if chevron:
            arrow = tk.Label(row, text="\u203a", bg=bg, fg=TEXT_HINT, font=(F, 18))
            arrow.pack(side="right")
        elif right is not None:
            right.pack(side="right")
        if command:
            _bind_all_click(row, command)
        return row

    def _section(self, parent, title):
        tk.Label(parent, text=title.upper(), bg=BG, fg=TEXT_HINT, font=(F, 10, "bold")).pack(
            anchor="w", pady=(16, 6))

    def _entry(self, parent, placeholder=None):
        ent = tk.Entry(parent, bg=CARD2, fg=TEXT, insertbackground=TEXT, relief="flat",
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
        if v == getattr(ent, "_placeholder", None):
            return ""
        return v

    # -- background work --------------------------------------------------------
    def run_bg(self, fn, done=None):
        def worker():
            try:
                res = fn()
                err = None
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
        name = COUNTRY_RU.get(cc, cc)
        city = s.get("City") or ""
        return (cc, name, (city + " · " if city else "") + (s.get("Name") or ""))

    def _connect(self, server_name: str):
        def job():
            return self.core.connect(server_name)

        def done(res):
            ok, msg = res
            if ok:
                self._log_line(msg)
            else:
                messagebox.showerror("PVPN-Next", msg)
            self.go("home")
        self.run_bg(job, done)

    def _disconnect(self):
        self.run_bg(self.core.disconnect, lambda _r: self.go("home"))

    def _log_line(self, msg: str):
        try:
            self.core.settings["last_message"] = msg
        except Exception:
            pass

    def _fastest(self) -> str:
        srv = self._servers()
        # Tier may come back as int 0 or string "0" depending on the API payload.
        cand = [s for s in srv if str(s.get("Tier", "")) == "0"] or srv
        if not cand:
            return ""
        best = min(cand, key=lambda s: float(s.get("Load", 100) or 100))
        return best.get("Name") or ""

    # -- HOME (Android DashboardScreen / ConnectionStatusCard) ------------------
    def screen_home(self):
        from .tunnel import tunnel_status
        st = tunnel_status()
        up = st == "up"
        self._connected = up

        # Status at the top (Android VpnStatusTop): lock + bold status text
        top = tk.Frame(self.content, bg=BG)
        top.pack(fill="x", pady=(20, 4))
        inner = tk.Frame(top, bg=BG)
        inner.pack(anchor="center")
        if self._busy:
            icon, status_txt, status_col = "◌", "Подключение…", ACCENT_LIGHT
        elif up:
            icon, status_txt, status_col = "●", "Подключено", SUCCESS
        else:
            icon, status_txt, status_col = "●", "Не подключено", DANGER
        tk.Label(inner, text=icon, bg=BG, fg=status_col, font=(F, 20, "bold")).pack(side="left")
        tk.Label(inner, text=status_txt, bg=BG, fg=status_col, font=(F, 18, "bold")).pack(
            side="left", padx=(8, 0))
        tk.Label(self.content, text="Proton VPN-Next · неофициальный порт Android-клиента",
                 bg=BG, fg=TEXT_HINT, font=(F, 9)).pack(anchor="center", pady=(0, 6))

        server_name = self.core.settings.get("last_server") or ""
        srv = self._server_by_name(server_name) if server_name else None
        cc, cname, subt = self._server_label(srv)

        # Connection card (Android: 32dp corners, 20dp padding)
        card = Card(self.content, bg=CARD, radius=28, pad=20)
        card.pack(fill="x", padx=16, pady=(10, 6))
        b = card.body

        # Status line inside the card (when connected show the location there too)
        status_line = "Подключено" if up else "Не подключено"
        if self._busy:
            status_line = "Подключение…"
        tk.Label(b, text=status_line, bg=CARD, fg=(SUCCESS if up else TEXT),
                 font=(F, 14, "bold")).pack(anchor="w")

        # Location row — opens the country list (Android onChangeQuickConnect)
        loc = tk.Frame(b, bg=CARD, cursor="hand2")
        loc.pack(fill="x", pady=(14, 4))
        badge = tk.Label(loc, text=cc, bg=CARD2, fg=TEXT, font=(F, 12, "bold"), width=4, height=1)
        badge.pack(side="left")
        info = tk.Frame(loc, bg=CARD)
        info.pack(side="left", padx=12, fill="x", expand=True)
        if up and srv:
            title = f"{cname}, {srv.get('City') or ''}".strip(", ")
            sub = srv.get("Name") or ""
        elif srv:
            title = cname
            sub = subt or "Выберите локацию"
        else:
            title = "Самый быстрый сервер"
            sub = "Выберите локацию"
        tk.Label(info, text=title, bg=CARD, fg=TEXT, font=(F, 13, "bold")).pack(anchor="w")
        tk.Label(info, text=sub, bg=CARD, fg=TEXT_WEAK, font=(F, 10)).pack(anchor="w")
        tk.Label(loc, text="›", bg=CARD, fg=TEXT_HINT, font=(F, 20)).pack(side="right")
        _bind_all_click(loc, lambda: self.go("countries"))

        # Full-width connect button (Android: 58dp high, 18dp corners)
        btn_text = "Отключить" if up else "Быстрое подключение"
        if self._busy:
            btn_text = "Подключение…"
        btn = BigButton(b, btn_text, lambda: None, bg=(ACCENT_DIM if up else ACCENT))
        btn.pack(fill="x", pady=(16, 0))
        if up:
            btn.bind("<Button-1>", lambda _e: self._disconnect())
        elif not self._busy:
            target = server_name or self._fastest()
            btn.bind("<Button-1>", lambda _e, t=target: self._connect(t) if t else
                     messagebox.showinfo("PVPN-Next", "Список серверов пуст. Обновите его в настройках."))

        # Certificate hint (only when a certificate exists)
        try:
            ci = self.core.certificate_info()
            if ci.get("has_cert"):
                tk.Label(b, text=f"Сертификат действует до {ci.get('expires', '—')}",
                         bg=CARD, fg=TEXT_HINT, font=(F, 9)).pack(anchor="w", pady=(10, 0))
        except Exception:
            pass

        # Recent connections (Android RecentConnectionsCard below the card)
        recents = self.core.settings.get("recent_servers") or []
        if recents:
            tk.Label(self.content, text="НЕДАВНИЕ ПОДКЛЮЧЕНИЯ", bg=BG, fg=TEXT_HINT,
                     font=(F, 10, "bold")).pack(anchor="w", padx=16, pady=(16, 6))
            box = Card(self.content, bg=CARD, radius=20, pad=14)
            box.pack(fill="x", padx=16)
            for name in recents[:4]:
                s = self._server_by_name(name)
                cc2, cn2, sub2 = self._server_label(s)
                self._row(box.body, f"{cc2}  {cn2}", sub2, chevron=True,
                          command=lambda n=name: self._connect(n))

    # -- COUNTRIES -------------------------------------------------------------
    def screen_countries(self, query: str = ""):
        self._header("Выберите страну")
        ent = self._entry(self.content, placeholder="Поиск страны")
        ent.pack(fill="x", padx=16, pady=(0, 10))
        if query:
            ent.delete(0, "end")
            ent.insert(0, query)
            ent.configure(fg=TEXT)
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
                         bg=BG, fg=TEXT_HINT, font=(F, 11)).pack(pady=20)
                return
            for cc, items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
                name = COUNTRY_RU.get(cc, cc)
                card = Card(box, bg=CARD, radius=18, pad=12)
                card.pack(fill="x", pady=4)
                row = card.body
                tk.Label(row, text=cc, bg=CARD2, fg=TEXT, font=(F, 11, "bold"), width=3, height=1).pack(side="left")
                tk.Label(row, text=f"{name}  ({len(items)})", bg=CARD, fg=TEXT, font=(F, 12)).pack(side="left", padx=10)
                tk.Label(row, text="›", bg=CARD, fg=TEXT_HINT, font=(F, 18)).pack(side="right")
                _bind_all_click(row, lambda c=cc: self.push("country_servers", cc=c))
        ent.bind("<KeyRelease>", render)
        render()

    def screen_country_servers(self, cc: str):
        self._header(f"{COUNTRY_RU.get(cc, cc)}", back=True)
        box = self._scroll()
        items = [s for s in self._servers() if (s.get("ExitCountry") or "").upper() == cc]
        items.sort(key=lambda s: float(s.get("Load", 100) or 100))
        if not items:
            tk.Label(box, text="Нет серверов", bg=BG, fg=TEXT_HINT, font=(F, 11)).pack(pady=20)
            return
        for s in items[:60]:
            name = s.get("Name") or ""
            city = s.get("City") or ""
            load = s.get("Load")
            sub = city + (f" · загрузка {load}%" if load not in (None, "") else "")
            card = Card(box, bg=CARD, radius=16, pad=12)
            card.pack(fill="x", pady=3)
            lbl = tk.Label(card.body, text=name, bg=CARD, fg=TEXT, font=(F, 12, "bold"))
            lbl.pack(anchor="w")
            tk.Label(card.body, text=sub, bg=CARD, fg=TEXT_HINT, font=(F, 10)).pack(anchor="w")
            _bind_all_click(card.body, lambda n=name: self._connect(n))

    # -- SETTINGS ----------------------------------------------------------------
    def screen_settings(self):
        self._header("Настройки")
        box = self._scroll()

        self._section(box, "Подключение")
        card = Card(box, bg=CARD, radius=20, pad=12)
        card.pack(fill="x")
        b = card.body
        split_on = bool(self.core.settings.get("split_tunnel_enabled") or self.core.settings.get("ru_direct"))
        self._row(b, "Раздельное туннелирование", "Вкл" if split_on else "Выкл",
                  chevron=True, command=lambda: self.push("split"))
        self._row(b, "Обход блокировки API",
                  STRATEGY_TITLES.get(str(self.core.settings.get("strategy")), str(self.core.settings.get("strategy"))),
                  chevron=True, command=lambda: self.push("api"))
        self._row(b, "AmneziaWG (обфускация)",
                  str(self.core.settings.get("awg")) if self.core.settings.get("use_awg") else "Выкл",
                  chevron=True, command=lambda: self.push("awg"))
        self._row(b, "Пользовательский DNS", str(self.core.settings.get("dns")),
                  chevron=True, command=lambda: self.push("dns"))

        self._section(box, "Сертификат")
        card2 = Card(box, bg=CARD, radius=20, pad=12)
        card2.pack(fill="x")
        self._row(card2.body, "Управление сертификатом", "Расширенный, автообновление",
                  chevron=True, command=lambda: self.push("cert"))

        self._section(box, "Аккаунт")
        card3 = Card(box, bg=CARD, radius=20, pad=12)
        card3.pack(fill="x")
        b3 = card3.body
        self._row(b3, "Обновить список серверов", "Запросить у Proton",
                  chevron=True, command=lambda: self._fetch_servers())
        self._row(b3, "Гостевой вход", "", chevron=True,
                  command=lambda: self.run_bg(self.core.guest_login, lambda r: self.go("settings")))
        self._row(b3, "Выйти", "", chevron=True, command=lambda: self._logout())

        self._section(box, "О приложении")
        card4 = Card(box, bg=CARD, radius=20, pad=12)
        card4.pack(fill="x")
        b4 = card4.body
        tk.Label(b4, text=f"Версия {VERSION}", bg=CARD, fg=TEXT_HINT, font=(F, 10)).pack(anchor="w")
        self._row(b4, "Проверить обновления", "GitHub Releases",
                  chevron=True, command=self._check_update)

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
            if messagebox.askyesno("Обновления",
                                    f"Доступна версия {info['version']}.\nОбновить сейчас?"):
                self._do_update(info["url"])
        self.run_bg(job, done)

    def _do_update(self, url: str):
        if not url:
            messagebox.showinfo("Обновления", "В релизе нет файла для Windows.")
            return

        def job():
            import os
            import tempfile
            from .updater import apply_update, download
            dest = os.path.join(tempfile.gettempdir(), "pvpn-next-update.exe")
            download(url, dest)
            apply_update(dest)
            return True

        def done(_r):
            self.destroy()
        self.run_bg(job, done)

    # -- split tunnelling screen -------------------------------------------------
    def screen_split(self):
        self._header("Раздельное туннелирование", back=True)
        box = self._scroll()
        s = self.core.settings

        card = Card(box, bg=CARD, radius=20, pad=14)
        card.pack(fill="x")
        b = card.body

        def mk_toggle(parent, key, title, subtitle):
            row = tk.Frame(parent, bg=CARD)
            row.pack(fill="x", pady=7)
            left = tk.Frame(row, bg=CARD)
            left.pack(side="left", fill="x", expand=True)
            tk.Label(left, text=title, bg=CARD, fg=TEXT, font=(F, 12)).pack(anchor="w")
            if subtitle:
                tk.Label(left, text=subtitle, bg=CARD, fg=TEXT_HINT, font=(F, 10), wraplength=290,
                         justify="left").pack(anchor="w")

            def on_change(val, k=key):
                self.core.settings[k] = bool(val)
                self.core.save_settings()
            t = Toggle(row, bool(s.get(key)), on_change, bg=CARD)
            t.pack(side="right")
            return t

        mk_toggle(b, "split_tunnel_enabled", "Включить", "Трафик к указанным адресам идёт мимо VPN")
        mk_toggle(b, "ru_direct", "Российские адреса напрямую",
                  "Готовый список префиксов RIR (скачивается один раз)")
        mk_toggle(b, "allow_lan", "Разрешить подключения LAN", "Обход VPN для трафика локальной сети")
        mk_toggle(b, "keep_ssh", "Сохранять SSH-сессии", "Текущие подключения к портам 22/7777 остаются вне VPN")

        self._section(box, "Исключённые IP-адреса и домены")
        card2 = Card(box, bg=CARD, radius=20, pad=14)
        card2.pack(fill="x")
        b2 = card2.body
        ent = self._entry(b2, placeholder="IP/CIDR или домен, например 192.168.0.0/24")
        ent.pack(fill="x", pady=(0, 8))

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

        tk.Button(b2, text="Добавить", bg=ACCENT, fg=TEXT, relief="flat", font=(F, 11, "bold"),
                  command=add).pack(anchor="e")

        # NOTE: rows must go into b2 (the exclusions card), not b (toggles card).
        for ip in (self.core.settings.get("excluded_ips") or []):
            row = tk.Frame(b2, bg=CARD)
            row.pack(fill="x", pady=3)
            tk.Label(row, text=ip, bg=CARD, fg=TEXT, font=(F, 11)).pack(side="left")
            x = tk.Label(row, text="✕", bg=CARD, fg=TEXT_HINT, font=(F, 11), cursor="hand2")
            x.pack(side="right")

            def rm(v=ip):
                lst = [i for i in (self.core.settings.get("excluded_ips") or []) if i != v]
                self.core.settings["excluded_ips"] = lst
                self.core.save_settings()
                self.push("split")
            x.bind("<Button-1>", lambda _e: rm())
        for d in (self.core.settings.get("excluded_domains") or []):
            row = tk.Frame(b2, bg=CARD)
            row.pack(fill="x", pady=3)
            tk.Label(row, text="домен: " + d, bg=CARD, fg=TEXT_WEAK, font=(F, 11)).pack(side="left")
            x = tk.Label(row, text="✕", bg=CARD, fg=TEXT_HINT, font=(F, 11), cursor="hand2")
            x.pack(side="right")

            def rmd(v=d):
                lst = [i for i in (self.core.settings.get("excluded_domains") or []) if i != v]
                self.core.settings["excluded_domains"] = lst
                self.core.save_settings()
                self.push("split")
            x.bind("<Button-1>", lambda _e: rmd())

    # -- API bypass screen --------------------------------------------------------
    def screen_api(self):
        self._header("Обход блокировки API", back=True)
        box = self._scroll()
        cur = self.core.settings.get("strategy")
        card = Card(box, bg=CARD, radius=20, pad=12)
        card.pack(fill="x")
        for key, title, sub in STRATEGIES:
            mark = "●" if key == cur else "○"
            col_title = title

            def pick(k=key):
                self.core.settings["strategy"] = k
                self.core.save_settings()
                self.push("api")
            self._row(card.body, f"{mark} {col_title}", sub, command=pick)

    # -- AWG screen --------------------------------------------------------------
    def screen_awg(self):
        self._header("AmneziaWG", back=True)
        box = self._scroll()
        card = Card(box, bg=CARD, radius=20, pad=14)
        card.pack(fill="x")
        b = card.body
        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x")
        tk.Label(row, text="Использовать AmneziaWG", bg=CARD, fg=TEXT, font=(F, 12)).pack(side="left")

        def on_sw(val):
            self.core.settings["use_awg"] = bool(val)
            self.core.save_settings()
        Toggle(row, bool(self.core.settings.get("use_awg")), on_sw, bg=CARD).pack(side="right")
        tk.Label(b, text="Параметры (Jc=3,Jmin=1,Jmax=3)", bg=CARD, fg=TEXT_HINT,
                 font=(F, 10)).pack(anchor="w", pady=(12, 4))
        ent = self._entry(b)
        ent.pack(fill="x")
        ent.insert(0, str(self.core.settings.get("awg") or ""))

        def save():
            self.core.settings["awg"] = ent.get().strip()
            self.core.save_settings()
            self.push("awg")
        tk.Button(b, text="Сохранить", bg=ACCENT, fg=TEXT, relief="flat", font=(F, 11, "bold"),
                  command=save).pack(anchor="e", pady=(10, 0))

    # -- DNS screen ---------------------------------------------------------------
    def screen_dns(self):
        self._header("Пользовательский DNS", back=True)
        box = self._scroll()
        card = Card(box, bg=CARD, radius=20, pad=14)
        card.pack(fill="x")
        b = card.body
        tk.Label(b, text="DNS-серверы через VPN (через запятую)", bg=CARD, fg=TEXT_HINT,
                 font=(F, 10)).pack(anchor="w")
        ent = self._entry(b)
        ent.pack(fill="x", pady=6)
        ent.insert(0, str(self.core.settings.get("dns") or ""))

        def save():
            self.core.settings["dns"] = ent.get().strip() or "1.1.1.1"
            self.core.save_settings()
            self.push("dns")
        tk.Button(b, text="Сохранить", bg=ACCENT, fg=TEXT, relief="flat", font=(F, 11, "bold"),
                  command=save).pack(anchor="e")

    # -- CERT screen (Android "Управление сертификатом") ----------------------------
    def screen_cert(self):
        self._header("Управление сертификатом", back=True)
        box = self._scroll()
        try:
            ci = self.core.certificate_info()
        except Exception:
            ci = {}

        card = Card(box, bg=CARD, radius=20, pad=16)
        card.pack(fill="x")
        b = card.body
        active = bool(ci.get("has_cert"))
        tk.Label(b, text=("● Активен" if active else "● Нет сертификата"), bg=CARD,
                 fg=(SUCCESS if active else DANGER), font=(F, 12, "bold")).pack(anchor="w")
        for label, key in (("Выдан", "issued"), ("Истекает", "expires"), ("ID", "serial")):
            r = tk.Frame(b, bg=CARD)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=label, bg=CARD, fg=TEXT_HINT, font=(F, 11)).pack(side="left")
            tk.Label(r, text=str(ci.get(key) or "—"), bg=CARD, fg=TEXT, font=(F, 11)).pack(side="right")

        card2 = Card(box, bg=CARD, radius=20, pad=14)
        card2.pack(fill="x", pady=8)
        b2 = card2.body
        row = tk.Frame(b2, bg=CARD)
        row.pack(fill="x")
        tk.Label(row, text="Расширенный сертификат (1 год)", bg=CARD, fg=TEXT, font=(F, 12)).pack(side="left")

        def on_ext(val):
            self.core.settings["extended_cert"] = bool(val)
            self.core.save_settings()
        Toggle(row, bool(self.core.settings.get("extended_cert", True)), on_ext, bg=CARD).pack(side="right")

        def refresh():
            if not messagebox.askokcancel("Сертификат",
                                          "Принудительно обновить сертификат?\nБудет создана новая пара ключей."):
                return
            ext = bool(self.core.settings.get("extended_cert", True))
            self.run_bg(lambda: self.core.refresh_certificate(extended=ext),
                        lambda _r: self.push("cert"))
        tk.Button(b2, text="Обновить сейчас", bg=ACCENT, fg=TEXT, relief="flat", font=(F, 12, "bold"),
                  command=refresh).pack(fill="x", pady=(12, 0))
        tk.Label(b2, text="Автообновление сертификата", bg=CARD, fg=TEXT, font=(F, 11)).pack(anchor="w", pady=(12, 0))
        tk.Label(b2, text="Сертификат обновляется автоматически перед истечением срока.", bg=CARD,
                 fg=TEXT_HINT, font=(F, 9), wraplength=310, justify="left").pack(anchor="w")


def launch_gui():
    core = AppCore()
    app = App(core)
    app.mainloop()


if __name__ == "__main__":
    launch_gui()
