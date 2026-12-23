"""녹화 중 메모용 '물방울 채팅창' (Windows 전용).

- 그림은 bubbleart.py 가 Pillow 로 부드럽게 그리고, 여기서는 그 그림을 '픽셀 단위 반투명 창'에 띄운다.
  → 가장자리가 매끄럽고 그림자·유리 질감·크기 변화(출렁임) 애니메이션이 가능.
- 입력칸은 Windows 기본 EDIT 창을 말풍선 위에 겹쳐 놓는다.
  (Tk 입력칸은 한글 조합 중인 글자를 바로 보여 주지 못해서, Windows 가 직접 그리는 입력칸을 쓴다.)
- 긴 글은 잘리지 않는다: 입력칸은 줄이 넘어가면 위로 커지고, 보낸 메시지는 말풍선 안에서 여러 줄로 접힌다.
- Enter = 보내기(기록), Esc 또는 단축키 한 번 더 = 닫기. 입력이 없으면 몇 초 뒤 저절로 사라진다.
- 기본으로 녹화 영상에는 찍히지 않는다 (Windows 의 '캡처에서 제외').
"""
import collections
import ctypes
import sys
import time

import numpy as np

from bubbleart import DUR, BubbleArt, toast_image

IDLE_HIDE_MS = 6000
MAX_IN_LINES = 5          # 입력칸이 커지는 최대 줄 수 (더 길게 치면 입력칸 안에서 위로 밀려 올라간다)
WIN = sys.platform == "win32"

if WIN:
    from ctypes import wintypes
    _u, _g, _k32 = ctypes.windll.user32, ctypes.windll.gdi32, ctypes.windll.kernel32
    P = ctypes.c_void_p
    _WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, P, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)

    class _BMIH(ctypes.Structure):
        _fields_ = [("biSize", wintypes.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                    ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD), ("biCompression", wintypes.DWORD),
                    ("biSizeImage", wintypes.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                    ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wintypes.DWORD),
                    ("biClrImportant", wintypes.DWORD)]

    class _BLEND(ctypes.Structure):
        _fields_ = [("op", ctypes.c_byte), ("flags", ctypes.c_byte), ("alpha", ctypes.c_ubyte),
                    ("fmt", ctypes.c_byte)]

    def _sig(fn, res, *args):
        fn.restype, fn.argtypes = res, list(args)

    _sig(_u.CreateWindowExW, P, wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD,
         ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, P, P, P, P)
    _sig(_u.DestroyWindow, wintypes.BOOL, P)
    _sig(_u.ShowWindow, wintypes.BOOL, P, ctypes.c_int)
    _sig(_u.GetDC, P, P)
    _sig(_u.ReleaseDC, ctypes.c_int, P, P)
    _sig(_u.UpdateLayeredWindow, wintypes.BOOL, P, P, ctypes.POINTER(wintypes.POINT),
         ctypes.POINTER(wintypes.SIZE), P, ctypes.POINTER(wintypes.POINT), wintypes.DWORD,
         ctypes.POINTER(_BLEND), wintypes.DWORD)
    _sig(_u.SetLayeredWindowAttributes, wintypes.BOOL, P, wintypes.DWORD, ctypes.c_ubyte, wintypes.DWORD)
    _sig(_u.SetWindowDisplayAffinity, wintypes.BOOL, P, wintypes.DWORD)
    _sig(_u.SetWindowLongPtrW, P, P, ctypes.c_int, P)
    _sig(_u.CallWindowProcW, ctypes.c_ssize_t, P, P, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
    _sig(_u.SendMessageW, ctypes.c_ssize_t, P, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t)
    _sig(_u.GetWindowTextLengthW, ctypes.c_int, P)
    _sig(_u.GetWindowTextW, ctypes.c_int, P, wintypes.LPWSTR, ctypes.c_int)
    _sig(_u.SetWindowTextW, wintypes.BOOL, P, wintypes.LPCWSTR)
    _sig(_u.GetForegroundWindow, P)
    _sig(_u.SetForegroundWindow, wintypes.BOOL, P)
    _sig(_u.BringWindowToTop, wintypes.BOOL, P)
    _sig(_u.SetFocus, P, P)
    _sig(_u.GetWindowThreadProcessId, wintypes.DWORD, P, P)
    _sig(_u.AttachThreadInput, wintypes.BOOL, wintypes.DWORD, wintypes.DWORD, wintypes.BOOL)
    _sig(_u.GetSystemMetrics, ctypes.c_int, ctypes.c_int)
    _sig(_u.MoveWindow, wintypes.BOOL, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL)
    _sig(_g.GetTextMetricsW, wintypes.BOOL, P, P)
    _sig(_g.CreateCompatibleDC, P, P)
    _sig(_g.DeleteDC, wintypes.BOOL, P)
    _sig(_g.CreateDIBSection, P, P, P, wintypes.UINT, ctypes.POINTER(P), P, wintypes.DWORD)
    _sig(_g.SelectObject, P, P, P)
    _sig(_g.DeleteObject, wintypes.BOOL, P)
    _sig(_g.CreateFontW, P, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
         wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD,
         wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR)

    EX_LAYERED, EX_TOPMOST, EX_TRANSPARENT, EX_TOOL, EX_NOACT = 0x80000, 0x8, 0x20, 0x80, 0x08000000
    WS_POPUP = 0x80000000


class _BubbleWindow:
    """픽셀 단위 반투명 창. update(이미지) 로 화면에 그린다. 클릭은 뒤 창으로 통과."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        self.hwnd = _u.CreateWindowExW(EX_LAYERED | EX_TOPMOST | EX_TRANSPARENT | EX_TOOL | EX_NOACT,
                                       "Static", "", WS_POPUP, 0, 0, w, h, None, None, None, None)
        if not self.hwnd:
            raise OSError("채팅창을 만들 수 없습니다")
        self.sdc = _u.GetDC(None)
        self.mdc = _g.CreateCompatibleDC(self.sdc)
        self.bmp = self.old = None
        self._alloc(w, h)
        self.shown = False

    def _alloc(self, w, h):
        """그림을 담을 메모리(비트맵)를 만든다. 말풍선 크기가 바뀌면 다시 만든다."""
        bmi = _BMIH(ctypes.sizeof(_BMIH), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)   # 위→아래, 32비트
        bits = P()
        bmp = _g.CreateDIBSection(self.sdc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0)
        if not bmp:
            raise OSError("채팅창 그림 메모리를 만들 수 없습니다")
        old = _g.SelectObject(self.mdc, bmp)
        if self.bmp:
            _g.DeleteObject(self.bmp)
        else:
            self.old = old
        self.bmp, self.bits, self.w, self.h = bmp, bits, w, h

    def update(self, img, x, y, alpha=255):
        if img.size != (self.w, self.h):
            self._alloc(*img.size)
        a = np.asarray(img, dtype=np.uint8)                       # RGBA
        al = a[..., 3:4].astype(np.uint16)
        out = np.empty_like(a)
        out[..., :3] = ((a[..., 2::-1].astype(np.uint16) * al + 127) // 255).astype(np.uint8)  # BGR, 알파 곱
        out[..., 3] = a[..., 3]
        ctypes.memmove(self.bits, out.ctypes.data, out.nbytes)
        ok = _u.UpdateLayeredWindow(self.hwnd, self.sdc, ctypes.byref(wintypes.POINT(x, y)),
                                    ctypes.byref(wintypes.SIZE(self.w, self.h)), self.mdc,
                                    ctypes.byref(wintypes.POINT(0, 0)), 0,
                                    ctypes.byref(_BLEND(0, 0, int(alpha), 1)), 2)   # ULW_ALPHA
        if not self.shown:
            _u.ShowWindow(self.hwnd, 4)                           # SW_SHOWNOACTIVATE
            self.shown = True
        return bool(ok)

    def close(self):
        _g.SelectObject(self.mdc, self.old)
        _g.DeleteObject(self.bmp)
        _g.DeleteDC(self.mdc)
        _u.ReleaseDC(None, self.sdc)
        _u.DestroyWindow(self.hwnd)


class _InputWindow:
    """Windows 기본 EDIT 을 독립 창으로 띄운 입력칸 — 한글 조합 글자가 그 자리에서 바로 보인다."""

    def __init__(self, owner, x, y, w, h, font_px, events):
        # 주의: 아래 창 프로시저는 Tk 가 화면 메시지를 처리하는 도중에 불린다. 그 안에서 Tk 기능
        # (after 등)을 부르면 파이썬이 통째로 죽는다. 그래서 여기서는 '무슨 키가 눌렸는지'만
        # events 에 적어 두고, 실제 처리는 ChatBubble 이 타이머로 꺼내서 한다.
        # 여러 줄 입력칸(ES_MULTILINE | ES_AUTOVSCROLL): 길게 치면 옆으로 밀려 앞이 안 보이는 대신 다음 줄로 넘어간다
        self.hwnd = _u.CreateWindowExW(EX_LAYERED | EX_TOPMOST | EX_TOOL, "EDIT", "",
                                       WS_POPUP | 0x4 | 0x40, x, y, w, h, owner, None, None, None)
        if not self.hwnd:
            raise OSError("입력칸을 만들 수 없습니다")
        self.set_alpha(0.0)
        self.font = _g.CreateFontW(-font_px, 0, 0, 0, 400, 0, 0, 0, 129, 0, 0, 5, 0, "Malgun Gothic")
        _u.SendMessageW(self.hwnd, 0x30, self.font or 0, 1)       # WM_SETFONT
        self.line_h = int(font_px * 1.4)                          # 한 줄 높이 (아래에서 실제 값으로 바꿈)
        dc = _u.GetDC(self.hwnd)
        if dc:
            tm = (ctypes.c_long * 24)()                           # TEXTMETRICW: 첫 값이 글자 높이
            prev = _g.SelectObject(dc, self.font) if self.font else None
            if _g.GetTextMetricsW(dc, tm) and tm[0] > 0:
                self.line_h = int(tm[0])
            if prev:
                _g.SelectObject(dc, prev)
            _u.ReleaseDC(self.hwnd, dc)

        def proc(hwnd, msg, wp, lp):
            if msg == 0x100:                                      # WM_KEYDOWN
                if wp == 0x0D:
                    events.append("enter"); return 0
                if wp == 0x1B:
                    events.append("esc"); return 0
                events.append("key")
            elif msg == 0x102 and wp in (0x0D, 0x1B):             # WM_CHAR: 경고음 방지
                return 0
            return _u.CallWindowProcW(self._old, hwnd, msg, wp, lp)

        self._proc = _WNDPROC(proc)                               # 참조 유지 필수
        self._old = _u.SetWindowLongPtrW(self.hwnd, -4, ctypes.cast(self._proc, P))
        _u.ShowWindow(self.hwnd, 5)

    def set_alpha(self, a):
        _u.SetLayeredWindowAttributes(self.hwnd, 0, int(max(0.0, min(1.0, a)) * 255), 2)

    def get(self):
        n = _u.GetWindowTextLengthW(self.hwnd)
        buf = ctypes.create_unicode_buffer(n + 1)
        _u.GetWindowTextW(self.hwnd, buf, n + 1)
        return buf.value

    def clear(self):
        _u.SetWindowTextW(self.hwnd, "")

    def lines(self):
        """지금 입력한 글이 차지하는 줄 수"""
        return max(1, int(_u.SendMessageW(self.hwnd, 0xBA, 0, 0)))    # EM_GETLINECOUNT

    def move(self, x, y, w, h):
        _u.MoveWindow(self.hwnd, x, y, w, h, True)
        _u.SendMessageW(self.hwnd, 0x115, 6, 0)                   # WM_VSCROLL, SB_TOP: 밀려 올라간 글을 되돌리고
        _u.SendMessageW(self.hwnd, 0xB7, 0, 0)                    # EM_SCROLLCARET: 커서가 보이게

    def focus(self):
        """다른 앱(게임 등)이 앞에 있어도 입력 포커스를 가져온다."""
        fg = _u.GetForegroundWindow()
        t_fg = _u.GetWindowThreadProcessId(fg, None) if fg else 0
        t_me = _k32.GetCurrentThreadId()
        if t_fg and t_fg != t_me:
            _u.AttachThreadInput(t_fg, t_me, True)
        _u.SetForegroundWindow(self.hwnd)
        _u.BringWindowToTop(self.hwnd)
        _u.SetFocus(self.hwnd)
        if t_fg and t_fg != t_me:
            _u.AttachThreadInput(t_fg, t_me, False)
        if _u.GetForegroundWindow() != self.hwnd:
            # 그래도 안 되면: Alt 를 누른 상태에서는 Windows 가 앞 창 전환을 허용한다
            _u.keybd_event(0x12, 0, 0, 0)
            _u.SetForegroundWindow(self.hwnd)
            _u.keybd_event(0x12, 0, 2, 0)
            _u.SetFocus(self.hwnd)

    def hide(self):
        _u.ShowWindow(self.hwnd, 0)

    def close(self):
        _u.SetWindowLongPtrW(self.hwnd, -4, self._old)
        _u.DestroyWindow(self.hwnd)
        if self.font:
            _g.DeleteObject(self.font)


class Toast:
    """단축키를 눌렀을 때 화면 위쪽에 잠깐 뜨는 상태 알림. 녹화 영상에는 찍히지 않는다."""
    SHOW, FADE_IN, FADE_OUT = 1.6, 0.14, 0.35

    def __init__(self, root):
        self.root = root
        self.bw = self._after = None
        self.k = max(1.0, root.winfo_fpixels("1i") / 96.0)

    def show(self, text, color=(255, 255, 255)):
        if not WIN:
            return
        self.close()
        try:
            self.img = toast_image(self.k, text, color)
            self.bw = _BubbleWindow(*self.img.size)
            _u.SetWindowDisplayAffinity(self.bw.hwnd, 0x11)      # 캡처에서 제외
        except Exception:
            self.bw = None
            return
        self.x = (_u.GetSystemMetrics(0) - self.img.width) // 2
        self.y0 = int(36 * self.k)
        self._t0 = time.perf_counter()
        self._tick()

    def _tick(self):
        self._after = None
        if self.bw is None:
            return
        e = time.perf_counter() - self._t0
        if e >= self.SHOW:
            self.close()
            return
        a = min(1.0, e / self.FADE_IN, (self.SHOW - e) / self.FADE_OUT)
        slide = (1 - min(1.0, e / self.FADE_IN)) ** 2
        self.bw.update(self.img, self.x, self.y0 - int(14 * self.k * slide), max(0, int(a * 255)))
        self._after = self.root.after(15 if a < 1 else 60, self._tick)

    def close(self):
        if self._after:
            self.root.after_cancel(self._after)
            self._after = None
        if self.bw is not None:
            try:
                self.bw.close()
            except Exception:
                pass
            self.bw = None


class ChatBubble:
    def __init__(self, root, on_send, exclude_capture=lambda: True, on_visible=lambda v: None):
        self.root, self.on_send = root, on_send
        self.exclude_capture, self.on_visible = exclude_capture, on_visible
        self.visible = False
        self.msgs = []
        self.bw = self.inp = self.art = None
        self._anim = self._idle = self._poll_id = None
        self._events = collections.deque()
        self._prev_fg = None
        self._in_lines, self._line_h = 1, 0
        self.k = max(1.0, root.winfo_fpixels("1i") / 96.0)

    def _layout(self):
        """지금 메시지·입력 줄 수에 맞는 말풍선 그림을 만들고 위치를 정한다 (꼬리 끝은 늘 같은 자리, 위로 커진다)."""
        sw, sh = _u.GetSystemMetrics(0), _u.GetSystemMetrics(1)
        m = int(24 * self.k)
        in_h = self._in_lines * self._line_h + int(2 * self.k) if self._line_h else None
        self.art = a = BubbleArt(self.k, self.msgs, in_h=in_h, max_h=sh - m)
        self.x, self.y = (sw - a.W) // 2, sh - a.H - m
        if self.inp is not None:
            ix, iy, iw, ih = a.input_rect
            self.inp.move(self.x + ix, self.y + iy, iw, ih)

    def _fit_input(self):
        """입력한 글의 줄 수가 바뀌면 입력칸과 말풍선을 그만큼 키우거나 줄인다."""
        if self.inp is None or self.bw is None:
            return
        n = min(MAX_IN_LINES, self.inp.lines())
        if n == self._in_lines:
            return
        self._in_lines = n
        self._layout()
        if self._anim is None:                                    # 애니메이션 중이면 다음 장면부터 저절로 반영
            self.bw.update(self.art.frame("idle", 1)[0], self.x, self.y)

    # ---------- 공개 ----------
    def toggle(self):
        self.hide() if self.visible else self.show()

    def show(self):
        if self.visible or not WIN:
            return
        self._destroy()                                           # 퇴장 애니메이션 중이면 정리
        self.visible = True
        self._prev_fg = _u.GetForegroundWindow()
        self._in_lines, self._line_h = 1, 0
        self._layout()
        a = self.art
        self.bw = _BubbleWindow(a.W, a.H)
        ix, iy, iw, ih = a.input_rect
        self._events.clear()
        self.inp = _InputWindow(self.bw.hwnd, self.x + ix, self.y + iy, iw, ih, a.f(17), self._events)
        self._line_h = self.inp.line_h
        self._layout()                                            # 실제 글자 높이에 맞춰 입력칸 크기를 다시 잡는다
        aff = 0x11 if self.exclude_capture() else 0               # WDA_EXCLUDEFROMCAPTURE
        _u.SetWindowDisplayAffinity(self.bw.hwnd, aff)
        _u.SetWindowDisplayAffinity(self.inp.hwnd, aff)
        self.on_visible(True)
        self._ensure_focus(6)                                     # 떠오르는 중에도 바로 칠 수 있게
        self._play("in")
        self._reset_idle()
        self._poll()

    def hide(self, instant=False):
        if not self.visible:
            return
        self.visible = False
        self._cancel_idle()
        if instant or self.bw is None:
            self._destroy()
            return
        self.inp.hide()
        self._restore_focus()
        self._play("out", self._destroy)

    def _ensure_focus(self, tries):
        """입력칸이 앞 창이 될 때까지 몇 번 다시 시도한다 (창이 막 만들어진 직후엔 실패할 수 있음)."""
        if not self.visible or self.inp is None:
            return
        if _u.GetForegroundWindow() != self.inp.hwnd:
            self.inp.focus()
            if tries > 1:
                self.root.after(60, lambda: self._ensure_focus(tries - 1))

    def reset(self):
        self.msgs = []

    # ---------- 동작 ----------
    def _send(self):
        if not self.visible or self.inp is None:
            return
        text = " ".join(self.inp.get().split())                   # 붙여 넣은 글의 줄바꿈은 띄어쓰기로
        if not text:
            return
        self.inp.clear()
        self.msgs.append(text)
        del self.msgs[:-30]                                       # 화면에 보일 만큼만 기억 (기록은 txt 에 전부 남음)
        try:
            self.on_send(text)
        except Exception:
            pass
        self._in_lines = 1
        self._layout()                                            # 새 메시지가 들어간 그림
        self._play("pop")
        self._reset_idle()

    def _poll(self):
        """입력칸이 적어 둔 키 이벤트를 꺼내 처리 (Tk 타이머에서 실행 → 안전)"""
        self._poll_id = None
        while self._events:
            ev = self._events.popleft()
            if not self.visible:
                break
            if ev == "enter":
                self._send()
            elif ev == "esc":
                self.hide()
            else:
                self._reset_idle()
        if self.visible:
            try:
                self._fit_input()
            except Exception:
                pass
            self._poll_id = self.root.after(25, self._poll)

    def _reset_idle(self):
        self._cancel_idle()
        self._idle = self.root.after(IDLE_HIDE_MS, self._idle_hide)

    def _cancel_idle(self):
        if self._idle:
            self.root.after_cancel(self._idle)
            self._idle = None

    def _idle_hide(self):
        self._idle = None
        if self.visible and self.inp and not self.inp.get().strip():
            self.hide()
        elif self.visible:
            self._reset_idle()

    # ---------- 애니메이션 (실제 흐른 시간 기준 → 컴퓨터가 느려도 속도 일정) ----------
    def _play(self, mode, done=None):
        self._stop_anim()
        self._mode, self._t0, self._done = mode, time.perf_counter(), done
        self._tick()

    def _tick(self):
        self._anim = None
        if self.bw is None:
            return
        t = min(1.0, (time.perf_counter() - self._t0) / DUR[self._mode])
        img, in_a = self.art.frame(self._mode, t)
        self.bw.update(img, self.x, self.y)
        if self.inp and self.visible:
            self.inp.set_alpha(in_a)
        if t < 1.0:
            self._anim = self.root.after(6, self._tick)
        elif self._done:
            done, self._done = self._done, None
            done()

    def _stop_anim(self):
        if self._anim:
            self.root.after_cancel(self._anim)
            self._anim = None

    def _destroy(self):
        self._stop_anim()
        if self._poll_id and not self.visible:
            self.root.after_cancel(self._poll_id)
            self._poll_id = None
        was = self.bw is not None
        for o in (self.inp, self.bw):
            if o is not None:
                try:
                    o.close()
                except Exception:
                    pass
        self.inp = self.bw = None
        if was:
            self.on_visible(False)

    def _restore_focus(self):
        """닫으면 원래 쓰던 창(게임 등)으로 포커스를 돌려준다."""
        if self._prev_fg:
            try:
                _u.SetForegroundWindow(self._prev_fg)
            except Exception:
                pass
