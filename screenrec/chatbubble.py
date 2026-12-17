"""녹화 중 메모용 '물방울 채팅창'.

- 단축키로 물방울처럼 떠오르며 나타나고, 닫을 때는 위로 떠오르며 방울이 터지듯 사라진다.
- Enter = 보내기(기록), Esc 또는 단축키 한 번 더 = 닫기. 입력이 없으면 몇 초 뒤 저절로 사라진다.
- 기본으로 녹화 영상에는 찍히지 않는다 (Windows 의 '캡처에서 제외' 기능).
"""
import ctypes
import math
import random
import sys
import tkinter as tk
import tkinter.font as tkfont

KEY = "#ff00ff"          # 투명 처리할 색
BODY, EDGE, SHINE = "#e9f7ff", "#9fd3f2", "#ffffff"
PILL, PILL_EDGE, TXT = "#c4e8ff", "#8cc9ee", "#17415c"
MAX_MSG = 4
IDLE_HIDE_MS = 6000


def _ease_out_back(t):
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * (t - 1) ** 3 + c1 * (t - 1) ** 2


def _rr(c, x1, y1, x2, y2, r, **kw):
    pts = [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2,
           x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r, x1, y1 + r, x1, y1]
    return c.create_polygon(pts, smooth=True, **kw)


class ChatBubble:
    def __init__(self, root, on_send, exclude_capture=lambda: True):
        self.root, self.on_send, self.exclude_capture = root, on_send, exclude_capture
        self.win = None
        self.visible = False
        self.msgs = []
        self._anim = None
        self._idle = None
        self._prev_fg = None
        self.k = max(1.0, root.winfo_fpixels("1i") / 96.0)

    # ---------- 공개 ----------
    def toggle(self):
        if self.visible:
            self.hide()
        else:
            self.show()

    def show(self):
        if self.visible:
            return
        self.visible = True
        self._prev_fg = self._fg_hwnd()
        self._build()
        self._animate_in()

    def hide(self, instant=False):
        if not self.visible:
            return
        self.visible = False
        self._cancel_idle()
        if instant or self.win is None:
            self._destroy()
            return
        self._animate_out()

    def reset(self):
        self.msgs = []

    # ---------- 만들기 ----------
    def _fp(self, v):
        return int(v * self.k)

    def _build(self):
        k = self._fp
        self.W = k(360)
        self.H = k(18) + MAX_MSG * k(32) + k(50) + k(34) + k(90)  # 최대 높이로 고정 (+꼬리, 떠오를 여유)
        w = self.win = tk.Toplevel(self.root)
        w.overrideredirect(True)
        w.attributes("-topmost", True)
        w.configure(bg=KEY)
        try:
            w.attributes("-transparentcolor", KEY)
        except tk.TclError:
            pass
        try:
            w.attributes("-alpha", 0.0)
        except tk.TclError:
            pass
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        x, y = (sw - self.W) // 2, sh - self.H - k(70)
        w.geometry(f"{self.W}x{self.H}+{x}+{y}")
        self.c = tk.Canvas(w, width=self.W, height=self.H, bg=KEY, highlightthickness=0, bd=0)
        self.c.pack()
        self.font = tkfont.Font(family="Malgun Gothic", size=10)
        self.entry = tk.Entry(self.c, relief="flat", bd=0, bg="#ffffff", fg=TXT, insertbackground=TXT,
                              font=("Malgun Gothic", 11))
        self._entry_item = self.c.create_window(k(24), 0, window=self.entry, anchor="nw",
                                                width=self.W - k(48), height=k(30), tags=("all",))
        self._draw()
        self.entry.bind("<Return>", lambda e: self._send())
        self.entry.bind("<Escape>", lambda e: self.hide())
        self.entry.bind("<Key>", lambda e: self._reset_idle())
        w.update_idletasks()
        self._apply_capture_exclusion()

    def _draw(self):
        k, c = self._fp, self.c
        c.delete("shape")
        n = len(self.msgs[-MAX_MSG:])
        body_h = k(18) + n * k(32) + k(8) + k(30) + k(12)   # 위 여백 + 메시지 + 입력줄 + 아래 여백
        bot = self.H - k(90)                 # 꼬리 끝 y (고정)
        body_bot = bot - k(34)
        top = body_bot - body_h
        c.coords(self._entry_item, k(24), body_bot - k(12) - k(30))
        # 본체(물방울 유리 느낌)
        _rr(c, k(8), top, self.W - k(8), body_bot, k(26), fill=BODY, outline=EDGE, width=2, tags=("all", "shape"))
        c.create_arc(k(20), top + k(8), k(70), top + k(44), start=95, extent=70, style="arc",
                     outline=SHINE, width=3, tags=("all", "shape"))
        c.create_oval(k(78), top + k(11), k(86), top + k(16), fill=SHINE, outline="", tags=("all", "shape"))
        # 꼬리: 작은 방울 둘
        cx = self.W // 2
        c.create_oval(cx - k(9), bot - k(30), cx + k(9), bot - k(12), fill=BODY, outline=EDGE, width=2, tags=("all", "shape"))
        c.create_oval(cx - k(4), bot - k(9), cx + k(4), bot - k(1), fill=BODY, outline=EDGE, width=2, tags=("all", "shape"))
        # 지난 메시지 (오래된 게 위, 새 게 아래)
        y = top + k(18)
        for m in self.msgs[-MAX_MSG:]:
            t = self._clip(m)
            wd = self.font.measure(t) + k(26)
            x2 = self.W - k(24)
            _rr(c, x2 - wd, y, x2, y + k(26), k(13), fill=PILL, outline=PILL_EDGE, tags=("all", "shape"))
            c.create_text(x2 - wd // 2, y + k(13), text=t, font=self.font, fill=TXT, tags=("all", "shape"))
            y += k(32)

    def _clip(self, m):
        limit = self.W - self._fp(110)
        if self.font.measure(m) <= limit:
            return m
        while m and self.font.measure(m + "…") > limit:
            m = m[:-1]
        return m + "…"

    # ---------- 동작 ----------
    def _send(self):
        text = self.entry.get().strip()
        if not text:
            return
        self.entry.delete(0, "end")
        self.msgs.append(text)
        try:
            self.on_send(text)
        except Exception:
            pass
        self._draw()
        self._pop()
        self._reset_idle()

    def _reset_idle(self):
        self._cancel_idle()
        self._idle = self.root.after(IDLE_HIDE_MS, self._idle_hide)

    def _cancel_idle(self):
        if self._idle:
            self.root.after_cancel(self._idle)
            self._idle = None

    def _idle_hide(self):
        self._idle = None
        if self.visible and not self.entry.get().strip():
            self.hide()
        elif self.visible:
            self._reset_idle()

    # ---------- 애니메이션 ----------
    def _stop_anim(self):
        if self._anim:
            self.root.after_cancel(self._anim)
            self._anim = None

    def _set_alpha(self, a):
        try:
            self.win.attributes("-alpha", max(0.0, min(0.96, a)))
        except tk.TclError:
            pass

    def _bubbles(self, n, spread, rise, life_steps):
        """작은 물방울들이 떠오르며 사라지는 효과 데이터"""
        k = self._fp
        cx, base = self.W // 2, self.H - k(90) - k(20)
        return [dict(x=cx + random.uniform(-spread, spread) * k(1), y=base + random.uniform(-6, 6) * k(1),
                     r=random.uniform(2.5, 6.5) * k(1), vx=random.uniform(-0.6, 0.6) * k(1),
                     vy=-random.uniform(rise * 0.6, rise) * k(1), delay=random.randint(0, life_steps // 3))
                for _ in range(n)]

    def _draw_bubbles(self, bs, step, life):
        c = self.c
        c.delete("fx")
        for b in bs:
            s = step - b["delay"]
            if s < 0 or s > life:
                continue
            p = s / life
            x, y = b["x"] + b["vx"] * s, b["y"] + b["vy"] * s
            r = b["r"] * (1 - 0.5 * p)
            c.create_oval(x - r, y - r, x + r, y + r, outline=EDGE if p < 0.85 else KEY, fill=BODY,
                          width=1, tags=("fx",))

    def _animate_in(self):
        self._stop_anim()
        self._focus_later()
        off0 = self._fp(70)
        self.c.move("all", 0, off0)
        bs = self._bubbles(7, 90, 2.2, 22)
        total, cur = 24, [off0]

        def step(i=[0]):
            i[0] += 1
            t = min(1.0, i[0] / total)
            off = off0 * (1 - _ease_out_back(t))
            self.c.move("all", 0, off - cur[0])
            cur[0] = off
            self._set_alpha(min(1.0, t * 2.4) * 0.96)
            self._draw_bubbles(bs, i[0], 22)
            if i[0] < total + 8:
                self._anim = self.root.after(16, step)
            else:
                self.c.delete("fx")
                self._anim = None
        step()
        self._reset_idle()

    def _pop(self):
        """메시지를 보낼 때 살짝 튕기는 효과"""
        self._stop_anim()
        bs = self._bubbles(5, 60, 2.0, 16)
        k = self._fp

        def step(i=[0]):
            i[0] += 1
            self._draw_bubbles(bs, i[0], 16)
            if i[0] < 20:
                self._anim = self.root.after(16, step)
            else:
                self.c.delete("fx")
                self._anim = None
        step()

    def _animate_out(self):
        self._stop_anim()
        k = self._fp
        try:
            self.entry.configure(state="disabled")
        except tk.TclError:
            pass
        bs = self._bubbles(9, 120, 3.0, 20)
        total, cur = 20, [0.0]

        def step(i=[0]):
            i[0] += 1
            t = min(1.0, i[0] / total)
            off = -k(110) * (t * t)
            self.c.move("all", 0, off - cur[0])
            cur[0] = off
            self._set_alpha((1 - t) ** 1.4 * 0.96)
            self._draw_bubbles(bs, i[0], 20)
            if i[0] < total + 4:
                self._anim = self.root.after(16, step)
            else:
                self._anim = None
                self._destroy()
                self._restore_focus()
        step()

    def _destroy(self):
        self._stop_anim()
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
            self.win = None

    # ---------- Windows 보조 ----------
    def _hwnd(self):
        if sys.platform != "win32" or self.win is None:
            return None
        return ctypes.windll.user32.GetAncestor(ctypes.c_void_p(self.win.winfo_id()), 2)  # GA_ROOT

    def _fg_hwnd(self):
        return ctypes.windll.user32.GetForegroundWindow() if sys.platform == "win32" else None

    def _apply_capture_exclusion(self):
        """녹화 화면에 채팅창이 찍히지 않게 한다 (옵션으로 끌 수 있음)."""
        if sys.platform != "win32":
            return
        try:
            ctypes.windll.user32.SetWindowDisplayAffinity(
                ctypes.c_void_p(self._hwnd()), 0x11 if self.exclude_capture() else 0)  # WDA_EXCLUDEFROMCAPTURE
        except Exception:
            pass

    def _focus_later(self):
        self.root.after(30, self._focus)

    def _focus(self):
        """다른 앱(게임 등)이 앞에 있어도 입력 포커스를 가져온다."""
        if self.win is None:
            return
        try:
            if sys.platform == "win32":
                u, kk = ctypes.windll.user32, ctypes.windll.kernel32
                hwnd = self._hwnd()
                fg = u.GetForegroundWindow()
                t_fg = u.GetWindowThreadProcessId(fg, None) if fg else 0
                t_me = kk.GetCurrentThreadId()
                if t_fg and t_fg != t_me:
                    u.AttachThreadInput(t_fg, t_me, True)
                u.SetForegroundWindow(hwnd)
                u.BringWindowToTop(hwnd)
                if t_fg and t_fg != t_me:
                    u.AttachThreadInput(t_fg, t_me, False)
            self.win.focus_force()
            self.entry.focus_force()
        except Exception:
            pass

    def _restore_focus(self):
        """닫으면 원래 쓰던 창(게임 등)으로 포커스를 돌려준다."""
        if sys.platform == "win32" and self._prev_fg:
            try:
                ctypes.windll.user32.SetForegroundWindow(ctypes.c_void_p(self._prev_fg))
            except Exception:
                pass
