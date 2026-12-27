"""Orbit • a local TOTP authenticator for Windows."""
from __future__ import annotations

import ctypes
import gc
from dataclasses import replace
import hmac
import math
import os
from pathlib import Path
import time
import tkinter as tk
from tkinter import messagebox

from clip import CodeClipboard
from paint import (Board, W, H, PAPER, FOG, INK, SUB, LINE, FOREST, LEAF, MINT,
                   LIME, PALE, ROSE, AMBER)
from tokens import Account, InputError, ALGORITHMS, parse_uri, check_unique
from vault import Vault, VaultError, default_path

IDLE_SECONDS = 300
# These are PUBLIC examples, not suitable for enrollment. Demo never writes to a vault.
SAMPLES = (
    Account("Studio Mail", "alex@example.org", "JBSWY3DPEHPK3PXP"),
    Account("Northwind", "alex@northwind.example", "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", "SHA256"),
    Account("Campus Lab", "student@example.org", "MZXW6YTBOJXW47TFOI2A", "SHA512", 8, 60),
)
TINTS = (("#caeee1", "#0b5d48"), ("#fce4c8", "#8f451e"), ("#e2e2ff", "#50489e"),
         ("#f9dfe7", "#952c57"), ("#dbeafa", "#21588d"))


def grouped(code):
    n = len(code)//2
    return code[:n] + " " + code[n:]


class Orbit:
    def __init__(self, root, path: Path, clip=None, scale=None):
        self.root = root
        self.path = path
        self.clip = clip or CodeClipboard()
        self.vault = None
        self.demo = False
        self.board = None
        self.current = 0
        self.query = ""
        self.page = 0
        self.hidden = False
        self.last_action = time.monotonic()
        self.timer = None
        root.title("Orbit  •  2FA Toolkit")
        root.resizable(False, False)
        sw, sh = root.winfo_screenwidth(), root.winfo_screenheight()
        self.scale = scale or min(root.winfo_fpixels("1i")/96, (sw-48)/W, (sh-116)/H, 2.25)
        width, height = round(W*self.scale), round(H*self.scale)
        root.geometry(f"{width}x{height}+{max(0,(sw-width)//2)}+{max(0,(sh-height)//2-20)}")
        root.configure(bg=PAPER)
        self._window_icon()
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.bind("<Control-l>", lambda e: self.lock())
        root.bind("<Control-f>", self.find)
        root.bind("<Control-c>", self.copy_shortcut)
        root.bind("<Escape>", lambda e: self.back() if self.back else None)
        for event in ("<KeyPress>", "<ButtonPress>", "<MouseWheel>"):
            root.bind_all(event, self.activity, add=True)
        self.welcome()
        self.tick()

    def _window_icon(self):
        image = tk.PhotoImage(width=32, height=32, master=self.root)
        for i in range(32):
            for j in range(32):
                if (max(0, abs(i-15.5)-7.5)**2 + max(0, abs(j-15.5)-7.5)**2) < 64:
                    mark = (8 <= i <= 14 and abs(j-7-i) < 2.3) or (
                        14 <= i <= 24 and abs(j+i-35) < 2.3)
                    image.put(LIME if mark else FOREST, (i, j))
        self.root.iconphoto(True, image)

    @property
    def accounts(self):
        return SAMPLES if self.demo else self.vault.accounts

    def activity(self, event=None):
        self.last_action = time.monotonic()

    def tick(self):
        self.clip.clear_if_due()
        idle = time.monotonic() - self.last_action >= IDLE_SECONDS
        if self.vault and idle:
            self.lock("Locked after five minutes of inactivity.")
        elif self.screen == "welcome" and idle and any(e.get() for e in self.entries.values()):
            self.welcome("Cleared the password fields after five minutes.")
        elif self.update_clock:
            self.update_clock(time.time())
        self.timer = self.root.after(200, self.tick)

    def scene(self, name, back=None):
        if self.board:
            self.board.destroy()
        self.board = b = Board(self.root, self.scale, W, H)
        b.pack()
        self.root.focus_set()
        self.screen, self.back = name, back
        self.update_clock = None
        self.entries = {}
        self.submit = None
        self.status = None
        self.rows = []
        self.copy_note = None
        self.get_digits = self.get_algorithm = self.search = None
        self.last_second = None
        return b

    def message(self, text, good=False):
        if self.status:
            self.board.itemconfigure(self.status, text=text, fill=LEAF if good else ROSE)

    def welcome(self, note=""):
        b = self.scene("welcome")
        existing = self.path.exists()
        b.box(0, 0, 392, H, FOREST, 0)
        b.brand(36, 47, True)
        b.orbits(195, 275, 177, "#2a564c", -28)
        b.star(78, 146, 11, LIME)
        b.star(316, 390, 8, AMBER)
        b.circle(263, 118, 4, "#6ca18b")
        b.circle(46, 359, 3, PALE)
        b.circle(353, 207, 3, LIME)
        b.circle(99, 416, 3, "#6ca18b")
        b.box(50, 204, 292, 154, "#0a2d28", 23)
        b.box(50, 198, 292, 154, "#1c4b42", 23, "#40695c")
        b.circle(79, 231, 4, LIME)
        b.text(92, 230, "SAMPLE CODE", 12, PALE, True)
        code = b.text(73, 282, "", 40, PAPER, True, mono=True)
        b.text(74, 326, "Refreshes every 30 seconds", 13, PALE)

        def show(now):
            if int(now) == self.last_second:
                return
            self.last_second = int(now)
            b.itemconfigure(code, text=grouped(SAMPLES[0].code(now)))
            self.ring(289, 279, 24, SAMPLES[0].remaining(now), 30)
        self.update_clock = show
        show(time.time())
        b.text(196, 472, "See how it works", 22, PAPER, True, "center")
        b.text(196, 503, "Try sample accounts without saving anything.", 14, PALE, anchor="center")
        b.button(109, 530, 174, 44, "Try demo", self.start_demo, "outline", "right", FOREST)

        b.button(765, 24, 133, 40, "Quick guide", self.guide, "link", "help")
        x, w = 450, 420
        y = 144 if existing else 90
        b.text(x, y, "Unlock your vault" if existing else "Create your vault", 32, INK, True)
        b.text(x, y+43, "Open the codes saved on this Windows account." if existing else
               "Keep your sign-in codes on this PC.", 16, SUB)
        b.text(x, y+103, "Vault password", 14, INK, True)
        if not existing:
            b.text(x+w, y+103, "12+ characters", 13, SUB, anchor="e")
        password = self.entries["password"] = b.entry(x, y+120, w, 48, True)
        last = password
        if not existing:
            b.text(x, y+198, "Confirm password", 14, INK, True)
            last = self.entries["confirm"] = b.entry(x, y+215, w, 48, True)
            password.bind("<Return>", lambda event: last.focus_set())
        btn_y = y + (223 if existing else 318)
        self.status = b.text(x, btn_y-30, note, 13, SUB, width=b.px(w))
        self.submit = lambda: self.authenticate(existing)
        last.bind("<Return>", lambda event: self.authenticate(existing))
        b.button(x, btn_y, w, 49, "Unlock vault" if existing else "Create vault",
                 self.submit, icon="lock", size=15)
        b.line(x, 493, x+w, 493)
        b.icon(x+10, 525, "shield", LEAF, 1.1)
        b.text(x+32, 524, "Local only  ·  Windows encryption", 14, INK, True)
        b.text(x+32, 554, "There’s no password reset. Keep your sites’ recovery\n"
               "codes somewhere safe outside this PC.", 13, SUB)
        password.focus_set()

    def authenticate(self, existing):
        password = self.entries["password"].get()
        if not existing and password != self.entries["confirm"].get():
            self.message("The passwords don’t match. Please retype them.")
            return
        try:
            self.vault = (Vault.unlock if existing else Vault.create)(self.path, password)
        except (InputError, VaultError) as error:
            self.message(str(error))
            return
        self.activity()
        self.demo = False
        self.reset_selection()
        self.dashboard()

    def reset_selection(self):
        self.current, self.query, self.page, self.hidden = 0, "", 0, False

    def start_demo(self):
        if self.vault:
            return
        self.reset_selection()
        self.demo = True
        self.dashboard()

    def release(self):
        self.clip.clear_if_due(True)
        if self.vault:
            self.vault.lock()
        self.demo = False
        self.vault = None
        self.reset_selection()

    def lock(self, note=""):
        if self.vault or self.demo:
            self.release()
            self.welcome(note)
            gc.collect()

    def close(self):
        if self.timer:
            self.root.after_cancel(self.timer)
        self.release()
        self.root.destroy()

    def header(self, back=False):
        b = self.board
        b.brand(30, 38)
        if self.demo:
            b.box(295, 24, 108, 28, "#fff0d7", 14)
            b.text(349, 38, "Demo mode", 13, "#804610", True, "center")
        else:
            b.circle(308, 38, 4, LEAF)
            b.text(322, 38, "Local vault", 14, SUB)
        if back:
            b.button(588, 18, 159, 40, "Accounts", self.dashboard, "link", "left")
        else:
            b.button(600, 18, 147, 40, "Quick guide", self.guide, "link", "help")
        b.button(762, 18, 136, 40, "Exit demo" if self.demo else "Lock vault",
                 self.lock, "light", "left" if self.demo else "lock")
        b.line(0, 76, W, 76)

    def dashboard(self):
        b = self.scene("dashboard", self.lock)
        self.header()
        b.box(0, 77, 312, H-77, FOG, 0)
        b.line(312, 77, 312, H)
        b.text(28, 118, "Accounts", 22, INK, True)
        b.text(284, 119, str(len(self.accounts)), 16, SUB, True, "e")
        self.search = b.entry(28, 150, 256, 41, hint="Search accounts", search=True, value=self.query)
        self.search.bind("<KeyRelease>", self.filter_rows)
        self.search.bind("<Return>", self.select_first)
        self.search.bind("<<Paste>>", lambda e: self.root.after_idle(self.filter_rows), add=True)
        self.search.bind("<<Cut>>", lambda e: self.root.after_idle(self.filter_rows), add=True)
        if self.demo:
            b.button(27, 534, 258, 46, "Go to my vault" if self.path.exists() else "Create my vault",
                     self.lock, "primary", "right", FOG)
        else:
            b.button(27, 534, 258, 46, "Add account", self.add, "primary", "plus", FOG)
        self.fill_rows()
        if not self.accounts:
            b.orbits(620, 231, 104, "#d5e8dd", -25)
            b.circle(620, 231, 41, MINT)
            b.icon(620, 231, "shield", LEAF, 2.4)
            b.star(542, 169, 9, LEAF)
            b.star(694, 288, 7, "#8aba41")
            b.text(620, 357, "Add your first account", 27, INK, True, "center")
            b.text(620, 405, "Choose the authenticator app option on your site.\n"
                   "Use its setup key to start generating codes here.", 15, SUB,
                   anchor="center", justify="center")
            b.button(517, 461, 206, 46, "Add account", self.add, icon="plus")
            return
        self.show_code()

    def find(self, event):
        if self.screen == "dashboard":
            self.search.focus_set()
            self.search.select_range(0, "end")
            return "break"

    def matches(self):
        query = self.query.strip().casefold()
        return [i for i, a in enumerate(self.accounts)
                if query in (a.service+" "+a.username).casefold()]

    def filter_rows(self, event=None):
        if self.screen == "dashboard" and self.query != self.search.get():
            self.query = self.search.get()
            self.page = 0
            self.fill_rows()

    def select_first(self, event=None):
        self.filter_rows()
        results = self.matches()
        if results:
            self.select(results[0])

    def select(self, index):
        self.current = index
        self.dashboard()

    def page_by(self, delta):
        self.page += delta
        self.fill_rows()

    def fill_rows(self):
        b = self.board
        for row in self.rows:
            row.destroy()
        self.rows = []
        b.delete("rows")
        matches = self.matches()
        pages = max(1, math.ceil(len(matches)/4))
        self.page = max(0, min(self.page, pages-1))
        if not matches:
            b.text(29, 237, "No matching accounts" if self.accounts else "No accounts yet",
                   14, SUB, tags="rows")
        for j, i in enumerate(matches[self.page*4:self.page*4+4]):
            a = self.accounts[i]
            def paint(row, hot, i=i, a=a):
                active = i == self.current
                if active or hot:
                    row.box(1, 1, 266, 65, "#e0efe7" if active else "#eaf1ed", 11)
                color, ink = TINTS[i % len(TINTS)]
                row.box(10, 13, 40, 40, color, 12)
                row.text(30, 33, a.service[0].upper()[:1], 18, ink, True, "center")
                row.text(63, 22, a.service, 15, INK, True, limit=181)
                row.text(63, 44, a.username or "Personal", 13, SUB, limit=181)
                if active:
                    row.circle(251, 33, 3.5, LEAF)
            self.rows.append(b.control(22, 205+j*69, 268, 67,
                                       lambda i=i: self.select(i), paint, FOG))
        if pages > 1:
            b.text(156, 502, f"{self.page+1}  /  {pages}", 13, SUB, True, "center", tags="rows")
            for x, delta, icon in [(27, -1, "left"), (239, 1, "right")]:
                if 0 <= self.page+delta < pages:
                    self.rows.append(b.button(x, 485, 46, 34, "",
                                              lambda d=delta: self.page_by(d), "link", icon, FOG))

    def ring(self, x, y, radius, remaining, period):
        b = self.board
        b.delete("countdown")
        color = AMBER if remaining <= 5 else LIME
        b.circle(x, y, radius, border="#40685d", width=3, tags="countdown")
        b.create_arc(*b.coords_px((x-radius, y-radius, x+radius, y+radius)), start=90,
                     extent=-min(359.99, 360*remaining/period), style="arc", outline=color,
                     width=b.px(3.4), tags="countdown")
        b.text(x, y-1, f"{remaining}s", 15 if radius < 30 else 19, color, True, "center",
               tags="countdown")

    def show_code(self):
        b, a = self.board, self.accounts[self.current]
        color, ink = TINTS[self.current % len(TINTS)]
        b.box(354, 115, 54, 54, color, 15)
        b.text(381, 142, a.service[0].upper()[:1], 24, ink, True, "center")
        b.text(425, 127, a.service, 24, INK, True, limit=337)
        b.text(425, 157, a.username or "Personal", 15, SUB, limit=342)
        if not self.demo:
            b.button(775, 122, 113, 40, "Manage", self.manage, "light", "edit")
        b.box(354, 199, 534, 246, FOREST, 22)
        b.text(384, 239, "SIGN-IN CODE", 13, PALE, True)
        b.button(508, 222, 94, 34, "Show" if self.hidden else "Hide", self.toggle_code,
                 "dark", "hidden" if self.hidden else "eye", FOREST, 13)
        code = b.text(380, 302, "", 56 if a.digits == 8 else 63, PAPER, True, mono=True)
        b.button(382, 366, 174, 48, "Copy code", self.copy, "bright", "copy", FOREST, 15)
        self.copy_note = b.text(575, 390, "", 14, PALE)
        self.copied_at = None

        def show(now):
            if int(now) == self.last_second:
                return
            self.last_second = int(now)
            remaining = a.remaining(now)
            shown = "•"*a.digits if self.hidden else a.code(now)
            b.itemconfigure(code, text=grouped(shown))
            self.ring(808, 300, 41, remaining, a.period)
            if self.copied_at is None or now - self.copied_at >= 3:
                msg = "Refreshing soon" if remaining <= 5 else f"Refreshes every {a.period} seconds"
                b.itemconfigure(self.copy_note, text=msg, fill=AMBER if remaining <= 5 else PALE)
        self.update_clock = show
        show(time.time())
        if self.demo:
            b.text(355, 481, "Practice sign-in", 16, INK, True)
            b.text(355, 507, "Enter the sample code above.", 14, SUB)
            practice = self.entries["code"] = b.entry(355, 531, 188, 44, hint="Your code")
            self.submit = self.check_demo
            practice.bind("<Return>", lambda e: self.check_demo())
            b.button(555, 530, 111, 46, "Check", self.check_demo)
            self.status = b.text(682, 553, "", 13, SUB, True, width=b.px(205))
        else:
            b.icon(365, 486, "clock", SUB)
            b.text(386, 486, f"Time-based   ·   {a.digits} digits   ·   {a.algorithm}", 14, SUB)
            b.line(354, 520, 888, 520)
            b.icon(365, 558, "lock", LEAF)
            b.text(386, 558, "Locks after 5 minutes without a click or keypress.", 14, SUB)

    def toggle_code(self):
        self.hidden = not self.hidden
        self.dashboard()

    def check_demo(self):
        entered = self.entries["code"].get().replace(" ", "")
        expected = self.accounts[self.current].code()
        ok = entered.isascii() and hmac.compare_digest(entered, expected)
        self.message("Success! Code matched." if ok else "Try the current code.", ok)

    def copy_shortcut(self, event):
        if self.screen == "dashboard" and self.accounts and not isinstance(event.widget, tk.Entry):
            self.copy()
            return "break"

    def copy(self):
        if not self.accounts:
            return
        account = self.accounts[self.current]
        now = time.time()
        self.copied_at = now
        try:
            self.clip.copy(self.root.winfo_id(), account.code(now), account.period-now % account.period)
            text, color = "Copied to clipboard", LIME
        except OSError:
            text, color = "Clipboard busy. Try again.", AMBER
        self.board.itemconfigure(self.copy_note, text=text, fill=color)

    def form_base(self, title, subtitle):
        b = self.scene("form", self.dashboard)
        self.header(back=True)
        b.box(0, 77, 312, H-77, FOG, 0)
        b.line(312, 77, 312, H)
        b.text(357, 126, title, 27, INK, True)
        b.text(357, 162, subtitle, 14, SUB)
        self.status = b.text(357, 507, "", 13, ROSE, width=b.px(530))
        return b

    def tips(self, title, instructions):
        b = self.board
        b.text(30, 127, title, 20, INK, True)
        for i, (heading, body) in enumerate(instructions):
            y = 184+i*119
            b.circle(44, y, 14, MINT)
            b.text(44, y, str(i+1), 14, LEAF, True, "center")
            b.text(68, y-1, heading, 15, INK, True)
            b.text(68, y+18, body, 14, SUB, anchor="nw", width=b.px(216))

    def names(self, y, account=None):
        b = self.board
        for x, key, title, hint in ((357, "service", "Service name", "e.g. Example Mail"),
                                     (627, "username", "Username (optional)", "e.g. alex@example.org")):
            b.text(x, y, title, 14, INK, True)
            self.entries[key] = b.entry(x, y+18, 254, hint=hint,
                                        value=getattr(account, key) if account else "")

    def actions(self, title, command, kind="primary"):
        b = self.board
        self.submit = command
        for entry in self.entries.values():
            entry.bind("<Return>", lambda e: command())
        b.button(554, 534, 121, 45, "Cancel", self.dashboard, "light")
        b.button(689, 534, 193, 45, title, command, kind)

    def add(self, link=False):
        if not self.vault:
            return
        b = self.form_base("Add account", "Use the details from your service’s two-factor authentication settings.")
        self.tips("Where to find it", (
            ("Open security settings", "On the site you’re adding, choose two-factor authentication."),
            ("Choose authenticator app", "Look for “Can’t scan?” or “Enter manually” below the QR code."),
            ("Confirm on the site", "Enter your first code there, then save the site’s recovery codes separately."),
        ))
        for x, title, flag in [(357, "Setup key", False), (516, "Setup link", True)]:
            b.button(x, 190, 151, 38, title, lambda flag=flag: self.add(flag),
                     "soft" if link == flag else "light")
        if link:
            b.text(357, 263, "Authenticator link", 14, INK, True)
            self.entries["uri"] = b.entry(357, 282, 524, 46, True, "otpauth://totp/…")
            self.entries["uri"].focus_set()
            b.text(357, 364, "The link contains your private setup key. Orbit reads the name,\n"
                   "key and code settings on this PC. No website will open.", 14, SUB)
            b.text(357, 429, "Only use a link supplied by your own service.", 14, LEAF, True)
        else:
            self.names(257)
            b.text(357, 349, "Setup key", 14, INK, True)
            self.entries["secret"] = b.entry(357, 366, 524, 44, True, "Base32 key from your service")
            b.text(357, 438, "Algorithm", 14, INK, True)
            b.text(627, 438, "Digits", 14, INK, True)
            b.text(767, 438, "Seconds", 14, INK, True)
            self.get_algorithm = b.choice(357, 453, 254, ALGORITHMS, "SHA1", 37)
            self.get_digits = b.choice(627, 453, 123, (6, 8), 6, 37)
            self.entries["period"] = b.entry(767, 453, 114, 37, value="30")
            self.entries["service"].focus_set()
        self.actions("Add account", self.commit_account)

    def commit_account(self):
        values = {name: entry.get() for name, entry in self.entries.items()}
        try:
            if "uri" in values:
                account = parse_uri(values["uri"])
            else:
                period = values["period"].strip()
                if not period.isascii() or not period.isdecimal() or len(period) > 3:
                    raise InputError("Use a refresh time from 5 to 300 seconds.")
                account = Account(values["service"], values["username"], values["secret"],
                                  self.get_algorithm(), self.get_digits(), int(period))
            check_unique(self.accounts, account)
            self.vault.save([*self.accounts, account])
        except (InputError, VaultError) as error:
            self.message(str(error))
            return
        self.reset_selection()
        self.current = len(self.accounts)-1
        self.page = self.current//4
        self.dashboard()

    def manage(self):
        if not self.vault:
            return
        a = self.accounts[self.current]
        b = self.form_base("Manage account", "Renaming an account won’t change the codes it generates.")
        self.tips("Account details", (
            ("Code settings", f"{a.algorithm}   ·   {a.digits} digits\nEvery {a.period} seconds"),
            ("Changing the key?", "Set up a new key with the site before removing the old entry."),
            ("Keep access", "Check your recovery codes or another way to sign in first."),
        ))
        self.names(213, a)
        b.line(357, 343, 881, 343)
        b.text(357, 390, "Remove from this PC", 16, INK, True)
        b.text(357, 435, "This will not turn off two-factor authentication\non the service itself.", 14, SUB)
        b.button(737, 402, 144, 44, "Remove…", self.confirm_remove, "warning")
        self.actions("Save changes", self.rename)
        self.entries["service"].focus_set()

    def rename(self):
        try:
            a = replace(self.accounts[self.current], service=self.entries["service"].get(),
                        username=self.entries["username"].get())
            check_unique(self.accounts, a, self.current)
            accounts = list(self.accounts)
            accounts[self.current] = a
            self.vault.save(accounts)
        except (InputError, VaultError) as error:
            self.message(str(error))
            return
        self.query, self.page = "", self.current//4
        self.dashboard()

    def confirm_remove(self):
        b = self.form_base("Remove account?", "This permanently deletes its setup key from this vault.")
        a = self.accounts[self.current]
        b.text(30, 129, "Removing", 19, INK, True)
        b.text(30, 184, a.service, 18, INK, True, limit=250)
        b.text(30, 213, a.username or "Personal", 14, SUB, limit=250)
        b.text(357, 248, "Make sure you can still sign in.", 20, ROSE, True)
        b.text(357, 304, "First disable this authenticator on the site or confirm you have\n"
               "a different way to sign in. Recovery codes can help you get back in.", 15, SUB)
        b.text(357, 390, "Orbit cannot restore deleted keys.", 15, INK, True)
        self.actions("Remove account", self.remove, "remove")

    def remove(self):
        try:
            self.vault.save([a for i, a in enumerate(self.accounts) if i != self.current])
        except VaultError as error:
            self.message(str(error))
            return
        self.clip.clear_if_due(True)
        self.reset_selection()
        self.dashboard()

    def guide(self):
        go_back = self.dashboard if self.demo or self.vault else self.welcome
        b = self.scene("guide", go_back)
        b.brand(30, 38)
        b.button(768, 18, 126, 40, "Back", go_back, "light", "left")
        b.line(0, 76, W, 76)
        b.text(49, 135, "Using Orbit", 28, INK, True)
        items = [
            ("Start on the website", "Find two-factor authentication in your account’s security settings. Choose an authenticator app and look for the manual key below the QR code."),
            ("Add the account", "Choose Add account. Enter a service name and setup key or paste an otpauth://totp/ link. Keep the default settings unless the service specifies others."),
            ("Finish setup", "Type the current code on the site to confirm. Store its recovery codes separately. Don’t share setup keys, links or sign-in codes."),
            ("If a code fails", "Check the account and wait for a fresh code. Sync your Windows clock. Confirm the site’s key, algorithm, digits and refresh time."),
        ]
        for i, (title, body) in enumerate(items):
            x, y = 50+429*(i % 2), 205+(i//2)*154
            b.circle(x+14, y, 14, MINT)
            b.text(x+14, y, str(i+1), 14, LEAF, True, "center")
            b.text(x+41, y-2, title, 17, INK, True)
            b.text(x+41, y+20, body, 14, SUB, anchor="nw", width=b.px(335))
        b.box(46, 497, 836, 72, FOG, 13)
        b.icon(74, 533, "lock", LEAF)
        b.text(99, 519, "Ctrl+L  Lock vault      ·      Ctrl+F  Find an account      ·      Esc  Go back", 14, INK, True)
        b.text(99, 546, "Save recovery codes outside this PC. A lost vault password can’t be reset.", 14, SUB)


def main():
    if os.name != "nt":
        raise SystemExit("Orbit requires Windows 10 or 11 with Python and Tk.")
    ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    try:
        Orbit(root, default_path())
    except (VaultError, OSError) as error:
        root.withdraw()
        messagebox.showerror("Orbit", str(error), parent=root)
        root.destroy()
        return
    root.mainloop()


if __name__ == "__main__":
    main()
