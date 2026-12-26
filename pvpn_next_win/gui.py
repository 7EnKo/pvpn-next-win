"""Mobile-style Tk GUI (a replica of the Android app's screens).

Bottom navigation: Home / Countries / Settings.  Material-3 dark palette from
the Android client (ProtonNextTheme.kt).  State is polled from the real tunnel
service, so connections made from the CLI show up here and vice versa.
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import messagebox, ttk

from .core import AppCore
from .netutil import is_ipv4_cidr, normalize_cidr
from .version import VERSION

# Material 3 palette mirrored from the Android client
BG = "#0C0C14"
CARD = "#1C1B24"
CARD2 = "#292733"
STROKE = "#3B3747"
TEXT = "#FFFFFF"
TEXT_WEAK = "#A7A4B5"
TEXT_HINT = "#6D697D"
ACCENT = "#6D4AFF"
ACCENT_DIM = "#4D34B3"
SUCCESS = "#4AB89A"
DANGER = "#F08FA4"

F = "Segoe UI"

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


def rounded(canvas: tk.Canvas, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return canvas.create_polygon(pts, smooth=True, **kw)


class Toggle(tk.Canvas):
    def __init__(self, parent, value: bool, command=None, bg=CARD):
        super().__init__(parent, width=46, height=26, bg=bg, highlightthickness=0, cursor="hand2")
        self.value = bool(value)
        self.command = command
        self.bind("<Button-1>", self._click)
        self._draw()

    def _draw(self):
        self.delete("all")
        col = ACCENT if self.value else STROKE
        rounded(self, 1, 1, 45, 25, 12, fill=col, outline=col)
        x = 33 if self.value else 13
        self.create_oval(x - 9, 4, x + 9, 22, fill=TEXT, outline=TEXT)

    def _click(self, _e=None):
        self.value = not self.value
        self._draw()
        if self.command:
            self.command(self.value)

    def set(self, value: bool):
        self.value = bool(value)
        self._draw()


class Card(tk.Frame):
    """A rounded card: a Canvas with an inner frame placed on top."""
    def __init__(self, parent, bg=CARD, radius=18, pad=14):
        super().__init__(parent, bg=BG)
        self._bg = bg
        self._radius = radius
        self.canvas = tk.Canvas(self, bg=BG, highlightthickness=0, height=10)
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
        try:
            self.canvas.configure(bg=BG)
        except Exception:
            pass


class App(tk.Tk):
    def __init__(self, core: AppCore):
        super().__init__()
        self.core = core
        self.title("Proton VPN-Next")
        self.geometry("420x820")
        self.minsize(390, 640)
        self.configure(bg=BG)
        self._screen = None
        self._stack: list[tuple[str, dict]] = []
        self._connected: bool | None = None
        self._busy = False
        self._nav_buttons: dict[str, tk.Label] = {}

        self.content = tk.Frame(self, bg=BG)
        self.content.pack(fill="both", expand=True)

        nav = tk.Frame(self, bg=CARD, height=62)
        nav.pack(fill="x", side="bottom")
        nav.pack_propagate(False)
        for key, icon, label in (("home", "⌂", "Главная"), ("countries", "◎", "Страны"),
                                 ("settings", "⚙", "Настройки")):
            cell = tk.Frame(nav, bg=CARD, cursor="hand2")
            cell.pack(side="left", fill="both", expand=True)
            ic = tk.Label(cell, text=icon, bg=CARD, fg=TEXT_HINT, font=(F, 16))
            ic.pack(pady=(6, 0))
            lb = tk.Label(cell, text=label, bg=CARD, fg=TEXT_HINT, font=(F, 9))
            lb.pack()
            for w in (cell, ic, lb):
                w.bind("<Button-1>", lambda _e, k=key: self.go(k, root=True))
            self._nav_buttons[key] = (ic, lb, cell)

        self.go("home")
        self.after(1000, self._tick)

    # -- navigation ---------------------------------------------------------
    def _paint_nav(self, root_key: str | None):
        for key, (ic, lb, cell) in self._nav_buttons.items():
            active = (key == root_key)
            col = ACCENT if active else TEXT_HINT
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
        bar = tk.Frame(self.content, bg=BG)
        bar.pack(fill="x", padx=16, pady=(14, 6))
        if back:
            b = tk.Label(bar, text="‹", bg=BG, fg=TEXT, font=(F, 22), cursor="hand2")
            b.pack(side="left")
            b.bind("<Button-1>", lambda _e: self.back())
        tk.Label(bar, text=title, bg=BG, fg=TEXT, font=(F, 17, "bold")).pack(side="left", padx=(8 if back else 0, 0))
        return bar

    def _scroll(self, outer_pad=14):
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
        canvas.bind_all("<MouseWheel>", lambda e: canvas.yview_scroll(int(-1 * (e.delta / 120)), "units"))
        return inner

    def _row(self, parent, title, subtitle=None, right=None, command=None, bg=CARD, chevron=False):
        row = tk.Frame(parent, bg=bg)
        row.pack(fill="x", pady=4)
        left = tk.Frame(row, bg=bg)
        left.pack(side="left", fill="x", expand=True)
        tk.Label(left, text=title, bg=bg, fg=TEXT, font=(F, 11)).pack(anchor="w")
        if subtitle:
            tk.Label(left, text=subtitle, bg=bg, fg=TEXT_HINT, font=(F, 9),
                     wraplength=300, justify="left").pack(anchor="w")
        if chevron:
            arrow = tk.Label(row, text="\u203a", bg=bg, fg=TEXT_HINT, font=(F, 16))
            arrow.pack(side="right")
        elif right is not None:
            right.pack(side="right")
        if command:
            for w in (row, left):
                w.bind("<Button-1>", lambda _e: command())
            for c in left.winfo_children():
                c.bind("<Button-1>", lambda _e: command())
            if chevron:
                arrow.bind("<Button-1>", lambda _e: command())
            row.configure(cursor="hand2")
        return row

    def _section(self, parent, title):
        tk.Label(parent, text=title, bg=BG, fg=TEXT_HINT, font=(F, 10, "bold")).pack(
            anchor="w", pady=(12, 4))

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
            up = st in ("up", "running")
            if up != self._connected:
                self._connected = up
                if self._screen in ("home", "home_widgets"):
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
        def done(res):
            self.go("home")
        self.run_bg(self.core.disconnect, done)

    def _log_line(self, msg: str):
        try:
            self.core.settings["last_message"] = msg
        except Exception:
            pass

    # -- HOME --------------------------------------------------------------------
    def screen_home(self):
        from .tunnel import tunnel_status
        st = tunnel_status()
        up = st in ("up", "running")
        self._connected = up

        top = tk.Frame(self.content, bg=BG)
        top.pack(fill="x", padx=16, pady=(14, 4))
        tk.Label(top, text="Proton VPN-Next", bg=BG, fg=TEXT, font=(F, 17, "bold")).pack(side="left")
        pill_txt = "● Подключено" if up else "● Отключено"
        pill_col = SUCCESS if up else TEXT_HINT
        if self._busy:
            pill_txt, pill_col = "● Подключение…", ACCENT
        tk.Label(top, text=pill_txt, bg=BG, fg=pill_col, font=(F, 10, "bold")).pack(side="right")
        tk.Label(self.content, text="Неофициальный порт Android-клиента · GPL-3.0",
                 bg=BG, fg=TEXT_HINT, font=(F, 8)).pack(anchor="w", padx=16)

        server_name = self.core.settings.get("last_server") or ""
        srv = self._server_by_name(server_name) if server_name else None

        # server card
        card = Card(self.content, bg=CARD)
        card.pack(fill="x", padx=14, pady=(12, 6))
        b = card.body
        cc, cname, subt = self._server_label(srv)
        badge = tk.Label(b, text=cc, bg=CARD2, fg=TEXT, font=(F, 13, "bold"), width=4, height=2)
        badge.pack(side="left")
        info = tk.Frame(b, bg=CARD)
        info.pack(side="left", padx=10, fill="x", expand=True)
        tk.Label(info, text=cname, bg=CARD, fg=TEXT, font=(F, 12, "bold")).pack(anchor="w")
        tk.Label(info, text=subt or "выберите сервер", bg=CARD, fg=TEXT_HINT, font=(F, 9)).pack(anchor="w")
        ch = tk.Label(b, text="›", bg=CARD, fg=TEXT_WEAK, font=(F, 18), cursor="hand2")
        ch.pack(side="right")
        for w in (b, badge, info, ch):
            w.bind("<Button-1>", lambda _e: self.go("countries"))

        # big round connect button
        btn_wrap = tk.Frame(self.content, bg=BG)
        btn_wrap.pack(pady=14)
        c = tk.Canvas(btn_wrap, width=190, height=190, bg=BG, highlightthickness=0, cursor="hand2")
        c.pack()
        c.create_oval(5, 5, 185, 185, outline=(SUCCESS if up else STROKE), width=5)
        c.create_oval(18, 18, 172, 172, fill=(ACCENT if up else CARD2), outline="")
        c.create_arc(58, 52, 132, 126, start=45, extent=270, style="arc", outline=TEXT, width=7)
        c.create_line(95, 46, 95, 96, fill=TEXT, width=7, capstyle="round")
        c.create_text(95, 160, text=("Отключить" if up else "Подключить"), fill=TEXT, font=(F, 11, "bold"))
        c.bind("<Button-1>", lambda _e: (self._disconnect() if up else self._connect(server_name or self._fastest())))

        tk.Label(self.content, text=("Подключено" if up else "Отключено"), bg=BG,
                 fg=(SUCCESS if up else TEXT_WEAK), font=(F, 12, "bold")).pack()
        if not up:
            tk.Label(self.content, text="Быстрое подключение", bg=BG, fg=TEXT_HINT,
                     font=(F, 9)).pack(pady=(0, 2))

        # certificate banner
        try:
            ci = self.core.certificate_info()
            if ci.get("has_cert"):
                tk.Label(self.content,
                         text=f"Сертификат: до {ci.get('expires','—')} · ID {ci.get('serial','—')}",
                         bg=BG, fg=TEXT_HINT, font=(F, 8)).pack(pady=(6, 0))
        except Exception:
            pass

        # recent connections
        recents = self.core.settings.get("recent_servers") or []
        if recents:
            tk.Label(self.content, text="Недавние подключения", bg=BG, fg=TEXT_WEAK,
                     font=(F, 10, "bold")).pack(anchor="w", padx=18, pady=(14, 2))
            box = Card(self.content, bg=CARD)
            box.pack(fill="x", padx=14)
            for name in recents[:4]:
                s = self._server_by_name(name)
                cc2, cn2, sub2 = self._server_label(s)
                self._row(box.body, f"{cc2}  {cn2}", sub2, chevron=True,
                          command=lambda n=name: self._connect(n))

    def _fastest(self) -> str:
        srv = self._servers()
        cand = [s for s in srv if str(s.get("Tier", "")) == "0"] or srv
        if not cand:
            return ""
        best = min(cand, key=lambda s: float(s.get("Load", 100) or 100))
        return best.get("Name") or ""

    # -- COUNTRIES -------------------------------------------------------------
    def screen_countries(self, query: str = ""):
        self._header("Выберите страну")
        ent = tk.Entry(self.content, bg=CARD2, fg=TEXT, insertbackground=TEXT, relief="flat", font=(F, 11))
        ent.pack(fill="x", padx=16, pady=(0, 8))
        if not query:
            ent.insert(0, "Поиск страны")
            ent.configure(fg=TEXT_HINT)

            def _focus_in(_e):
                if ent.get() == "Поиск страны":
                    ent.delete(0, "end")
                    ent.configure(fg=TEXT)

            def _focus_out(_e):
                if not ent.get().strip():
                    ent.insert(0, "Поиск страны")
                    ent.configure(fg=TEXT_HINT)

            ent.bind("<FocusIn>", _focus_in)
            ent.bind("<FocusOut>", _focus_out)
        else:
            ent.insert(0, query)
        box = self._scroll()

        def render(*_a):
            q = ent.get().strip().lower()
            if q == "поиск страны":
                q = ""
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
                         bg=BG, fg=TEXT_HINT, font=(F, 10)).pack(pady=20)
                return
            for cc, items in sorted(groups.items(), key=lambda kv: -len(kv[1])):
                name = COUNTRY_RU.get(cc, cc)
                card = Card(box, bg=CARD, pad=12)
                card.pack(fill="x", pady=4)
                row = card.body
                tk.Label(row, text=cc, bg=CARD2, fg=TEXT, font=(F, 11, "bold"), width=3, height=1).pack(side="left")
                tk.Label(row, text=f"{name}  ({len(items)})", bg=CARD, fg=TEXT, font=(F, 11)).pack(side="left", padx=10)
                tk.Label(row, text="›", bg=CARD, fg=TEXT_HINT, font=(F, 16)).pack(side="right")
                for w in (row,) + tuple(row.winfo_children()):
                    w.bind("<Button-1>", lambda _e, c=cc: self.push("country_servers", cc=c))
                    w.configure(cursor="hand2")
        ent.bind("<KeyRelease>", render)
        render()

    def screen_country_servers(self, cc: str):
        self._header(f"{COUNTRY_RU.get(cc, cc)}", back=True)
        box = self._scroll()
        items = [s for s in self._servers() if (s.get("ExitCountry") or "").upper() == cc]
        items.sort(key=lambda s: float(s.get("Load", 100) or 100))
        if not items:
            tk.Label(box, text="Нет серверов", bg=BG, fg=TEXT_HINT, font=(F, 10)).pack(pady=20)
            return
        for s in items[:60]:
            name = s.get("Name") or ""
            city = s.get("City") or ""
            load = s.get("Load")
            sub = city + (f" · загрузка {load}%" if load not in (None, "") else "")
            card = Card(box, bg=CARD, pad=10)
            card.pack(fill="x", pady=3)
            lbl = tk.Label(card.body, text=name, bg=CARD, fg=TEXT, font=(F, 10, "bold"))
            lbl.pack(anchor="w")
            tk.Label(card.body, text=sub, bg=CARD, fg=TEXT_HINT, font=(F, 9)).pack(anchor="w")
            for w in (card.body, lbl):
                w.bind("<Button-1>", lambda _e, n=name: self._connect(n))
                w.configure(cursor="hand2")

    # -- SETTINGS ----------------------------------------------------------------
    def screen_settings(self):
        self._header("Настройки")
        box = self._scroll()

        self._section(box, "НАСТРОЙКИ ПОДКЛЮЧЕНИЯ")
        card = Card(box, bg=CARD, pad=10)
        card.pack(fill="x")
        b = card.body
        self._row(b, "Раздельное туннелирование",
                  "Вкл" if self.core.settings.get("split_tunnel_enabled") or self.core.settings.get("ru_direct") else "Выкл",
                  chevron=True,
                  command=lambda: self.push("split"))
        self._row(b, "Обход блокировки API", str(self.core.settings.get("strategy")),
                  chevron=True,
                  command=lambda: self.push("api"))
        self._row(b, "AmneziaWG (обфускация)",
                  str(self.core.settings.get("awg")) if self.core.settings.get("use_awg") else "Выкл",
                  chevron=True,
                  command=lambda: self.push("awg"))
        self._row(b, "DNS", str(self.core.settings.get("dns")),
                  chevron=True,
                  command=lambda: self.push("dns"))

        self._section(box, "СЕРТИФИКАТ")
        card2 = Card(box, bg=CARD, pad=10)
        card2.pack(fill="x")
        self._row(card2.body, "Управление сертификатом", "Расширенный, автообновление",
                  chevron=True,
                  command=lambda: self.push("cert"))

        self._section(box, "АККАУНТ")
        card3 = Card(box, bg=CARD, pad=10)
        card3.pack(fill="x")
        b3 = card3.body
        self._row(b3, "Обновить список серверов", "Запросить у Proton",
                  chevron=True,
                  command=lambda: self._fetch_servers())
        self._row(b3, "Гостевой вход", "", chevron=True,
                  command=lambda: self.run_bg(self.core.guest_login, lambda r: self.go("settings")))
        self._row(b3, "Выйти", "", chevron=True,
                  command=lambda: self._logout())

        self._section(box, "О ПРИЛОЖЕНИИ")
        card4 = Card(box, bg=CARD, pad=10)
        card4.pack(fill="x")
        b4 = card4.body
        tk.Label(b4, text=f"Версия {VERSION}", bg=CARD, fg=TEXT_HINT, font=(F, 9)).pack(anchor="w")
        self._row(b4, "Проверить обновления", "GitHub Releases",
                  chevron=True,
                  command=self._check_update)

    def _logout(self):
        self.run_bg(self.core.logout, lambda _r: self.go("settings"))

    def _fetch_servers(self):
        def job():
            return self.core.fetch_servers()
        self.run_bg(job, lambda r: self.go("settings"))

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

        card = Card(box, bg=CARD, pad=12)
        card.pack(fill="x")
        b = card.body

        def mk_toggle(parent, key, title, subtitle):
            row = tk.Frame(parent, bg=CARD)
            row.pack(fill="x", pady=6)
            left = tk.Frame(row, bg=CARD)
            left.pack(side="left", fill="x", expand=True)
            tk.Label(left, text=title, bg=CARD, fg=TEXT, font=(F, 11)).pack(anchor="w")
            if subtitle:
                tk.Label(left, text=subtitle, bg=CARD, fg=TEXT_HINT, font=(F, 8), wraplength=280,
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
        mk_toggle(b, "allow_lan", "Разрешить LAN", "Обход VPN для локальной сети (192.168.x.x и др.)")
        mk_toggle(b, "keep_ssh", "Сохранять SSH-сессии", "Текущие подключения к портам 22/7777 остаются вне VPN")

        self._section(box, "ИСКЛЮЧЁННЫЕ IP-АДРЕСА И ДОМЕНЫ")
        card2 = Card(box, bg=CARD, pad=12)
        card2.pack(fill="x")
        b2 = card2.body
        ent = tk.Entry(b2, bg=CARD2, fg=TEXT, insertbackground=TEXT, relief="flat", font=(F, 10))
        ent.pack(fill="x", pady=(0, 6))

        def add():
            val = ent.get().strip()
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

        tk.Button(b2, text="Добавить", bg=ACCENT, fg=TEXT, relief="flat", font=(F, 10, "bold"),
                  command=add).pack(anchor="e")

        for ip in (self.core.settings.get("excluded_ips") or []):
            row = tk.Frame(b, bg=CARD)
            row.pack(fill="x", pady=2)
            tk.Label(row, text=ip, bg=CARD, fg=TEXT, font=(F, 10)).pack(side="left")
            x = tk.Label(row, text="✕", bg=CARD, fg=TEXT_HINT, font=(F, 10), cursor="hand2")
            x.pack(side="right")

            def rm(v=ip):
                lst = [i for i in (self.core.settings.get("excluded_ips") or []) if i != v]
                self.core.settings["excluded_ips"] = lst
                self.core.save_settings()
                self.push("split")
            x.bind("<Button-1>", lambda _e: rm())
        for d in (self.core.settings.get("excluded_domains") or []):
            row = tk.Frame(b, bg=CARD)
            row.pack(fill="x", pady=2)
            tk.Label(row, text="домен: " + d, bg=CARD, fg=TEXT_WEAK, font=(F, 10)).pack(side="left")
            x = tk.Label(row, text="✕", bg=CARD, fg=TEXT_HINT, font=(F, 10), cursor="hand2")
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
        card = Card(box, bg=CARD, pad=10)
        card.pack(fill="x")
        for key, title, sub in STRATEGIES:
            mark = "●" if key == cur else "○"
            col = ACCENT if key == cur else TEXT_HINT

            def pick(k=key):
                self.core.settings["strategy"] = k
                self.core.save_settings()
                self.push("api")
            self._row(card.body, f"{mark} {title}", sub,
                      command=pick)

    # -- AWG screen --------------------------------------------------------------
    def screen_awg(self):
        self._header("AmneziaWG", back=True)
        box = self._scroll()
        card = Card(box, bg=CARD, pad=12)
        card.pack(fill="x")
        b = card.body
        row = tk.Frame(b, bg=CARD)
        row.pack(fill="x")
        tk.Label(row, text="Использовать AmneziaWG", bg=CARD, fg=TEXT, font=(F, 11)).pack(side="left")

        def on_sw(val):
            self.core.settings["use_awg"] = bool(val)
            self.core.save_settings()
        Toggle(row, bool(self.core.settings.get("use_awg")), on_sw, bg=CARD).pack(side="right")
        tk.Label(b, text="Параметры (Jc=3,Jmin=1,Jmax=3)", bg=CARD, fg=TEXT_HINT,
                 font=(F, 9)).pack(anchor="w", pady=(10, 2))
        ent = tk.Entry(b, bg=CARD2, fg=TEXT, insertbackground=TEXT, relief="flat", font=(F, 10))
        ent.pack(fill="x")
        ent.insert(0, str(self.core.settings.get("awg") or ""))

        def save():
            self.core.settings["awg"] = ent.get().strip()
            self.core.save_settings()
            self.push("awg")
        tk.Button(b, text="Сохранить", bg=ACCENT, fg=TEXT, relief="flat", font=(F, 10, "bold"),
                  command=save).pack(anchor="e", pady=(8, 0))

    # -- DNS screen ---------------------------------------------------------------
    def screen_dns(self):
        self._header("DNS", back=True)
        box = self._scroll()
        card = Card(box, bg=CARD, pad=12)
        card.pack(fill="x")
        b = card.body
        tk.Label(b, text="DNS-серверы через VPN (через запятую)", bg=CARD, fg=TEXT_HINT,
                 font=(F, 9)).pack(anchor="w")
        ent = tk.Entry(b, bg=CARD2, fg=TEXT, insertbackground=TEXT, relief="flat", font=(F, 10))
        ent.pack(fill="x", pady=6)
        ent.insert(0, str(self.core.settings.get("dns") or ""))

        def save():
            self.core.settings["dns"] = ent.get().strip() or "1.1.1.1"
            self.core.save_settings()
            self.push("dns")
        tk.Button(b, text="Сохранить", bg=ACCENT, fg=TEXT, relief="flat", font=(F, 10, "bold"),
                  command=save).pack(anchor="e")

    # -- CERT screen (Android "Управление сертификатом") ----------------------------
    def screen_cert(self):
        self._header("Управление сертификатом", back=True)
        box = self._scroll()
        try:
            ci = self.core.certificate_info()
        except Exception:
            ci = {}

        card = Card(box, bg=CARD, pad=14)
        card.pack(fill="x")
        b = card.body
        active = bool(ci.get("has_cert"))
        tk.Label(b, text=("● Активен" if active else "● Нет сертификата"), bg=CARD,
                 fg=(SUCCESS if active else DANGER), font=(F, 11, "bold")).pack(anchor="w")
        for label, key in (("Выдан", "issued"), ("Истекает", "expires"), ("ID", "serial")):
            r = tk.Frame(b, bg=CARD)
            r.pack(fill="x", pady=3)
            tk.Label(r, text=label, bg=CARD, fg=TEXT_HINT, font=(F, 10)).pack(side="left")
            tk.Label(r, text=str(ci.get(key) or "—"), bg=CARD, fg=TEXT, font=(F, 10)).pack(side="right")

        card2 = Card(box, bg=CARD, pad=12)
        card2.pack(fill="x", pady=8)
        b2 = card2.body
        row = tk.Frame(b2, bg=CARD)
        row.pack(fill="x")
        tk.Label(row, text="Расширенный сертификат (1 год)", bg=CARD, fg=TEXT, font=(F, 11)).pack(side="left")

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
        tk.Button(b2, text="Обновить", bg=ACCENT, fg=TEXT, relief="flat", font=(F, 11, "bold"),
                  command=refresh).pack(fill="x", pady=(12, 0))
        tk.Frame(b2, bg=CARD).pack(pady=6)
        tk.Label(b2, text="Автообновление сертификата", bg=CARD, fg=TEXT, font=(F, 10)).pack(anchor="w")
        tk.Label(b2, text="Сертификат обновляется автоматически перед истечением срока.", bg=CARD,
                 fg=TEXT_HINT, font=(F, 8), wraplength=300, justify="left").pack(anchor="w")


def launch_gui():
    core = AppCore()
    app = App(core)
    app.mainloop()


if __name__ == "__main__":
    launch_gui()
