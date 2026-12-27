"""Small, DPI-aware Tk drawing helpers. All dimensions are in design pixels."""
import math
import tkinter as tk
from tkinter import font
from functools import lru_cache

W, H = 928, 608
PAPER, FOG = "#ffffff", "#f4f7f5"
INK, SUB, LINE = "#172f2b", "#536c66", "#d9e4df"
FOREST, LEAF, MINT, LIME = "#103832", "#086951", "#d9f4e9", "#bcf596"
PALE, ROSE, AMBER = "#b3d5c9", "#a63733", "#ffc475"


@lru_cache(maxsize=96)
def face(size, bold, mono):
    return font.Font(family="Consolas" if mono else "Segoe UI",
                     size=-size, weight="bold" if bold else "normal")


class Board(tk.Canvas):
    def __init__(self, parent, scale, w, h, bg=PAPER, focus=False):
        self.s = scale
        super().__init__(parent, width=self.px(w), height=self.px(h), bg=bg,
                         bd=0, highlightthickness=0, takefocus=focus)

    def px(self, value):
        return round(value * self.s)

    def coords_px(self, coords):
        return [self.px(n) for n in coords]

    def typeface(self, size, bold=False, mono=False):
        return face(self.px(size), bold, mono)

    def text(self, x, y, words, size=14, ink=INK, bold=False, anchor="w",
             mono=False, limit=0, **kwargs):
        f = self.typeface(size, bold, mono)
        if limit and f.measure(words) > self.px(limit):
            while words and f.measure(words + "…") > self.px(limit):
                words = words[:-1]
            words += "…"
        return self.create_text(self.px(x), self.px(y), text=words, font=f,
                                anchor=anchor, fill=ink, **kwargs)

    def line(self, *coords, ink=LINE, width=1, **kwargs):
        return self.create_line(*self.coords_px(coords), fill=ink, width=max(1, self.px(width)),
                                capstyle="round", joinstyle="round", **kwargs)

    def circle(self, x, y, r, fill="", border="", width=1, **kwargs):
        return self.create_oval(*self.coords_px((x-r, y-r, x+r, y+r)), fill=fill,
                                outline=border, width=max(1, self.px(width)), **kwargs)

    def box(self, x, y, w, h, color, r=10, border="", width=1, **kwargs):
        r = min(w/2, h/2, r)
        if not r:
            return self.create_rectangle(*self.coords_px((x, y, x+w, y+h)),
                                         outline=border, fill=color, **kwargs)
        pts = (x+r, y, x+w-r, y, x+w, y, x+w, y+r, x+w, y+h-r, x+w, y+h,
               x+w-r, y+h, x+r, y+h, x, y+h, x, y+h-r, x, y+r, x, y)
        return self.create_polygon(*self.coords_px(pts), smooth=True, splinesteps=24,
                                   fill=color, outline=border, width=max(1, self.px(width)), **kwargs)

    def icon(self, x, y, what, ink=INK, factor=1):
        def stroke(*pts, width=1.6):
            coords = [(x if i % 2 == 0 else y) + factor*v for i, v in enumerate(pts)]
            self.line(*coords, ink=ink, width=width*factor)

        def round_box(dx, dy, w, h):
            self.box(x+dx*factor, y+dy*factor, w*factor, h*factor, "", 2*factor, ink, 1.5*factor)

        if what == "lock":
            round_box(-6.5, -1, 13, 9)
            stroke(-4, -1, -4, -5, -3, -7, 0, -8, 3, -7, 4, -5, 4, -1)
            stroke(0, 2.7, 0, 4.4)
        elif what == "check":
            stroke(-6, 0, -2, 4, 6, -5, width=2.2)
        elif what == "plus":
            stroke(-6, 0, 6, 0, width=2)
            stroke(0, -6, 0, 6, width=2)
        elif what == "copy":
            round_box(-3, -3, 10, 11)
            stroke(3, -6, 3, -7.5, -7, -7.5, -7, 3, -6, 3)
        elif what in ("right", "left"):
            d = 1 if what == "right" else -1
            stroke(-7*d, 0, 7*d, 0)
            stroke(d, -6, 7*d, 0, d, 6)
        elif what == "search":
            self.circle(x-1.5*factor, y-1.5*factor, 5.5*factor, border=ink, width=1.5*factor)
            stroke(3, 3, 7, 7)
        elif what == "help":
            self.circle(x, y, 8*factor, border=ink, width=1.5*factor)
            self.text(x, y-0.3, "?", 13*factor, ink, True, "center")
        elif what in ("eye", "hidden"):
            stroke(-9, 0, -6, -3, -3, -4.8, 0, -5.5, 3, -4.8, 6, -3, 9, 0,
                   6, 3, 3, 4.8, 0, 5.5, -3, 4.8, -6, 3, -9, 0)
            self.circle(x, y, 2.5*factor, fill=ink)
            if what == "hidden":
                stroke(-7, -7, 7, 7)
        elif what == "clock":
            self.circle(x, y, 7.5*factor, border=ink, width=1.6*factor)
            stroke(0, -4, 0, 0, 3, 2)
        elif what == "edit":
            stroke(-7, 7, -6, 2, 4, -8, 8, -4, -2, 6, -7, 7)
            stroke(1, -5, 5, -1)
        elif what == "shield":
            stroke(0, -8, 7, -5, 6, 2, 4, 5, 0, 8, -4, 5, -6, 2, -7, -5, 0, -8)
            stroke(-3, 0, -1, 2, 3, -2)

    def star(self, x, y, r, color):
        points = []
        for i in range(8):
            length = r if i % 2 == 0 else r*.26
            points.extend([x+length*math.cos(math.pi*i/4), y+length*math.sin(math.pi*i/4)])
        self.create_polygon(*self.coords_px(points), fill=color)

    def orbits(self, x, y, radius, color, tilt=0):
        for i in range(3):
            points = []
            a = math.radians(tilt + 48*i)
            for n in range(121):
                t = math.tau*n/120
                dx, dy = radius*math.cos(t), .47*radius*math.sin(t)
                points += [x+dx*math.cos(a)-dy*math.sin(a), y+dx*math.sin(a)+dy*math.cos(a)]
            self.line(*points, ink=color, width=.85)

    def brand(self, x, y, dark=False):
        ink, on = (PAPER, FOREST) if dark else (INK, PAPER)
        self.box(x, y-18, 36, 36, LIME if dark else FOREST, 11)
        self.icon(x+18, y, "shield", on if dark else LIME, 1.33)
        self.text(x+48, y-1, "Orbit", 24, ink, True)
        self.line(x+124, y-10, x+124, y+10, ink="#497068" if dark else LINE)
        self.text(x+140, y+1, "2FA Toolkit", 14, PALE if dark else SUB, True)

    def control(self, x, y, w, h, callback, paint, bg=PAPER):
        b = Board(self, self.s, w, h, bg=bg, focus=True)
        b.place(x=self.px(x), y=self.px(y))
        b.configure(cursor="hand2")
        b.hot = False

        def refresh(event=None):
            b.delete("all")
            paint(b, b.hot)
            if b.focus_get() == b:
                b.box(2, 2, w-4, h-4, "", 8, "#429cff", 2)

        def hover(flag):
            b.hot = flag
            refresh()

        def invoke(event):
            callback()
            return "break"

        b.bind("<FocusIn>", refresh)
        b.bind("<FocusOut>", refresh)
        b.bind("<Enter>", lambda e: hover(True))
        b.bind("<Leave>", lambda e: hover(False))
        b.bind("<ButtonRelease-1>", lambda e: invoke(e) if 0 <= e.x < b.winfo_width()
               and 0 <= e.y < b.winfo_height() else None)
        b.bind("<Return>", invoke)
        b.bind("<space>", invoke)
        b.refresh = refresh
        refresh()
        return b

    def button(self, x, y, w, h, title, callback, kind="primary", icon=None,
               bg=PAPER, size=14):
        # Normal fill, hover fill, text, outline
        fills = {
            "primary": (LEAF, "#055740", PAPER, ""),
            "bright": (LIME, "#a9e783", FOREST, ""),
            "soft": (MINT, "#c3ecda", LEAF, ""),
            "light": (PAPER, FOG, INK, LINE),
            "link": (bg, "#edf6f0", LEAF, ""),
            "dark": (bg, "#285049", PALE, ""),
            "outline": (bg, "#214b42", PAPER, "#658980"),
            "remove": (ROSE, "#8f2f2b", PAPER, ""),
            "warning": (bg, "#fff0ed", ROSE, ""),
        }

        def paint(b, hot):
            normal, hover, ink, edge = fills[kind]
            b.box(.8, .8, w-1.6, h-1.6, hover if hot else normal, 9, edge)
            offset = 0
            if icon:
                text_w = b.typeface(size, True).measure(title)/b.s
                b.icon((w-text_w)/2-(5 if title else 0), h/2, icon, ink)
                offset = 13 if title else 0
            if title:
                b.text(w/2+offset, h/2-.5, title, size, ink, True, "center")

        return self.control(x, y, w, h, callback, paint, bg)

    def entry(self, x, y, w, h=44, secret=False, hint="", search=False, limit=0, value=""):
        edge = self.box(x, y, w, h, PAPER, 9, LINE, 1.2)
        pad = 39 if search else 14
        if search:
            self.icon(x+20, y+h/2, "search", SUB)
        entry = tk.Entry(self, font=self.typeface(15), fg=INK, bg=PAPER, relief="flat",
                         insertbackground=INK, selectbackground=LEAF, selectforeground=PAPER,
                         borderwidth=0, highlightthickness=0, show="•" if secret else "",
                         exportselection=False)
        if limit:
            check = self.register(lambda text: len(text) <= limit)
            entry.configure(validate="key", validatecommand=(check, "%P"))
            entry.bind("<Destroy>", lambda e: self.deletecommand(check))
        entry.place(x=self.px(x+pad), y=self.px(y+h/2), anchor="w",
                    width=self.px(w-pad-(45 if secret else 13)), height=self.px(h-12))
        if value:
            entry.insert(0, value)
        placeholder = None
        if hint:
            placeholder = tk.Label(self, text=hint, bg=PAPER, fg="#70847e", borderwidth=0,
                                   font=self.typeface(14), padx=1, pady=0, cursor="xterm")
            placeholder.bind("<Button-1>", lambda e: entry.focus_set())

        def focus(on):
            self.itemconfigure(edge, outline=LEAF if on else LINE, width=self.px(1.5 if on else 1))
            if placeholder:
                if on or entry.get():
                    placeholder.place_forget()
                else:
                    placeholder.place(x=self.px(x+pad), y=self.px(y+h/2), anchor="w")

        self.tag_bind(edge, "<Button-1>", lambda e: entry.focus_set())
        entry.bind("<FocusIn>", lambda e: focus(True))
        entry.bind("<FocusOut>", lambda e: focus(False))
        focus(False)
        if secret:
            def toggle():
                entry.configure(show="" if entry.cget("show") else "•")
                eye.refresh()
                entry.focus_set()

            def draw(button, hot):
                button.icon(17, 16, "eye" if entry.cget("show") else "hidden", LEAF if hot else SUB)
            eye = self.control(x+w-39, y+(h-32)/2, 34, 32, toggle, draw)
            entry.bind("<<Copy>>", lambda e: "break")
            entry.bind("<<Cut>>", lambda e: "break")
        return entry

    def choice(self, x, y, w, options, default, height=40):
        current = [default]
        buttons = []
        width = (w-5*(len(options)-1))/len(options)

        def choose(option):
            current[0] = option
            for button in buttons:
                button.refresh()

        for i, label in enumerate(options):
            def draw(b, hot, label=label):
                active = label == current[0]
                b.box(1, 1, width-2, height-2, MINT if active else (FOG if hot else PAPER),
                      8, LEAF if active else LINE)
                b.text(width/2, height/2, str(label), 13, LEAF if active else SUB, True, "center")
            buttons.append(self.control(x+i*(width+5), y, width, height,
                                        lambda label=label: choose(label), draw))
        return lambda: current[0]
