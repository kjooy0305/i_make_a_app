"""PC 화면 녹화기 (Windows). 실행: python app.py"""
import ctypes
import json
import os
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

import appaudio
from chatbubble import ChatBubble, Toast
from recorder import Recorder

if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 실제 픽셀 크기로 캡처
    except Exception:
        pass

if sys.platform == "win32":
    try:  # 작업표시줄 고정/실행 중 아이콘이 같은 앱으로 묶이게 고유 ID 지정
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SuwonDS.ScreenRec")
    except Exception:
        pass

CONF_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ScreenRec")
CONF = os.path.join(CONF_DIR, "config.json")
DEFAULT = {
    "save_dir": os.path.join(os.path.expanduser("~"), "Videos", "ScreenRec"),
    "fps": 30, "scale": 100, "monitor": 1, "mic": "(기본 마이크)", "use_mic": True,
    "split": False, "split_min": 10, "cursor": True, "beep": False,
    "hk_start": "f9", "hk_stop": "f10", "hk_pause": "f8", "hk_mute": "f7", "hk_app": "f6", "hk_chat": "f4", "chat_rec": False, "osd": True,
    "app_on": False, "layered": False, "app_target": appaudio.AUTO,
}

# ---------- 마우스 커서 (mss 는 커서를 안 찍으므로 직접 합성) ----------
_ARROW = ["X", "XX", "XWX", "XWWX", "XWWWX", "XWWWWX", "XWWWWWX", "XWWWWWWX", "XWWWWWWWX",
          "XWWWWWWWWX", "XWWWWWXXXXX", "XWWXWWX", "XWX XWWX", "XX XWWX", "X  XWWX", "    XWWX", "     XX"]


class _CI(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint32), ("flags", ctypes.c_uint32), ("hCursor", ctypes.c_void_p),
                ("x", ctypes.c_long), ("y", ctypes.c_long)]


def draw_cursor(img, left, top):
    if sys.platform != "win32":
        return
    ci = _CI(); ci.cbSize = ctypes.sizeof(_CI)
    if not ctypes.windll.user32.GetCursorInfo(ctypes.byref(ci)) or not (ci.flags & 1):
        return
    cx, cy = ci.x - left, ci.y - top
    h, w = img.shape[:2]
    for dy, row in enumerate(_ARROW):
        y = cy + dy
        if not 0 <= y < h:
            continue
        for dx, ch in enumerate(row):
            x = cx + dx
            if ch in "XW" and 0 <= x < w:
                img[y, x] = (0, 0, 0) if ch == "X" else (255, 255, 255)


# ---------- 화면 캡처 ----------
def _set_layered_capture(on):
    """mss 의 BitBlt 는 CAPTUREBLT(투명/오버레이 창 포함) 플래그를 쓰는데, 이 플래그가
    녹화 중 실제 마우스 커서를 계속 깜빡이게 만든다. 기본은 끄고, 필요할 때만 켠다."""
    import importlib
    for name in ("mss.windows.gdi", "mss.windows"):
        try:
            m = importlib.import_module(name)
        except Exception:
            continue
        if hasattr(m, "CAPTUREBLT"):
            m.CAPTUREBLT = 0x40000000 if on else 0


RED, YELLOW, GREEN, GRAY = (235, 64, 52), (245, 190, 40), (60, 200, 110), (150, 155, 165)


class ScreenGrabber:
    def __init__(self, monitor_idx, cursor, layered=False):
        import mss
        _set_layered_capture(layered)
        self.mss = mss
        self.idx, self.cursor = monitor_idx, cursor
        self.local = threading.local()
        with mss.mss() as s:
            m = s.monitors[monitor_idx]
        self.region = dict(m)
        self.size = (m["width"], m["height"])

    def __call__(self):
        sct = getattr(self.local, "sct", None)
        if sct is None:
            sct = self.local.sct = self.mss.mss()
        raw = sct.grab(self.region)
        img = np.ascontiguousarray(np.asarray(raw)[:, :, :3])  # BGRA → BGR
        if self.cursor:
            draw_cursor(img, self.region["left"], self.region["top"])
        return img


def list_mics():
    try:
        import sounddevice as sd
        names = []
        for d in sd.query_devices():
            if d["max_input_channels"] > 0 and d["name"] not in names:
                names.append(d["name"])
        return names
    except Exception:
        return []


def list_monitors():
    try:
        import mss
        with mss.mss() as s:
            return [f"{i}번 화면 ({m['width']}x{m['height']})" for i, m in enumerate(s.monitors) if i > 0]
    except Exception:
        return ["1번 화면"]


class App:
    def __init__(self):
        self.cfg = dict(DEFAULT)
        try:
            with open(CONF, encoding="utf-8") as f:
                self.cfg.update(json.load(f))
        except Exception:
            pass
        self.rec = None
        self.events = queue.Queue()
        self.t0 = 0.0          # 녹화 시작 시각
        self.paused_at = None  # 일시정지 시작 시각
        self.paused_sum = 0.0  # 누적 일시정지 시간
        self.tray = None
        self.appaud = None
        self.chat = None
        self.toast = None
        self.chat_path = None
        self.root = tk.Tk()
        self.root.title("화면 녹화기")
        self._set_window_icon()
        self.root.resizable(False, False)
        self._build()
        self._register_hotkeys()
        self._start_tray()
        self.root.protocol("WM_DELETE_WINDOW", self._quit)
        self.root.after(100, self._poll)

    # ----- UI -----
    def _build(self):
        c, pad = self.cfg, dict(padx=8, pady=4)
        f = ttk.Frame(self.root, padding=10); f.grid()
        r = 0
        ttk.Label(f, text="저장 위치").grid(row=r, column=0, sticky="w", **pad)
        self.v_dir = tk.StringVar(value=c["save_dir"])
        ttk.Entry(f, textvariable=self.v_dir, width=38).grid(row=r, column=1, **pad)
        ttk.Button(f, text="찾기", command=self._pick_dir).grid(row=r, column=2, **pad)
        r += 1
        ttk.Label(f, text="화면").grid(row=r, column=0, sticky="w", **pad)
        mons = list_monitors()
        self.v_mon = tk.StringVar(value=mons[min(c["monitor"], len(mons)) - 1])
        ttk.Combobox(f, textvariable=self.v_mon, values=mons, state="readonly", width=35).grid(row=r, column=1, **pad)
        self.mons = mons
        r += 1
        ttk.Label(f, text="마이크").grid(row=r, column=0, sticky="w", **pad)
        mics = ["(기본 마이크)"] + list_mics()
        self.v_mic = tk.StringVar(value=c["mic"] if c["mic"] in mics else mics[0])
        ttk.Combobox(f, textvariable=self.v_mic, values=mics, state="readonly", width=35).grid(row=r, column=1, **pad)
        self.v_usemic = tk.BooleanVar(value=c["use_mic"])
        ttk.Checkbutton(f, text="사용", variable=self.v_usemic).grid(row=r, column=2, **pad)
        r += 1
        ttk.Label(f, text="앱 소리").grid(row=r, column=0, sticky="w", **pad)
        self.v_apptarget = tk.StringVar(value=c["app_target"])
        self.cb_app = ttk.Combobox(f, textvariable=self.v_apptarget, values=appaudio.app_choices(), width=35)
        self.cb_app.grid(row=r, column=1, **pad)
        ttk.Button(f, text="새로고침", command=lambda: self.cb_app.configure(values=appaudio.app_choices())).grid(row=r, column=2, **pad)
        r += 1
        self.v_apprec = tk.BooleanVar(value=c["app_on"])
        ttk.Checkbutton(f, text="선택한 앱의 소리만 녹음 (마이크와 함께, 다른 앱 소리는 제외)",
                        variable=self.v_apprec).grid(row=r, column=0, columnspan=3, sticky="w", **pad)
        r += 1
        ttk.Label(f, text="프레임(fps)").grid(row=r, column=0, sticky="w", **pad)
        self.v_fps = tk.IntVar(value=c["fps"])
        ttk.Combobox(f, textvariable=self.v_fps, values=[15, 24, 30, 60], width=6, state="readonly").grid(row=r, column=1, sticky="w", **pad)
        r += 1
        ttk.Label(f, text="화면 크기(%)").grid(row=r, column=0, sticky="w", **pad)
        self.v_scale = tk.IntVar(value=c["scale"])
        ttk.Combobox(f, textvariable=self.v_scale, values=[100, 75, 50], width=6, state="readonly").grid(row=r, column=1, sticky="w", **pad)
        r += 1
        self.v_split = tk.BooleanVar(value=c["split"])
        ttk.Checkbutton(f, text="영상 나눠서 저장 — 몇 분마다:", variable=self.v_split).grid(row=r, column=0, columnspan=2, sticky="w", **pad)
        self.v_min = tk.IntVar(value=c["split_min"])
        ttk.Spinbox(f, from_=1, to=600, textvariable=self.v_min, width=6).grid(row=r, column=1, sticky="e", **pad)
        ttk.Label(f, text="분").grid(row=r, column=2, sticky="w")
        r += 1
        self.v_cursor = tk.BooleanVar(value=c["cursor"])
        ttk.Checkbutton(f, text="마우스 커서 녹화", variable=self.v_cursor).grid(row=r, column=0, columnspan=2, sticky="w", **pad)
        self.v_beep = tk.BooleanVar(value=c["beep"])
        ttk.Checkbutton(f, text="효과음", variable=self.v_beep).grid(row=r, column=2, sticky="w", **pad)
        r += 1
        self.v_chatrec = tk.BooleanVar(value=c["chat_rec"])
        ttk.Checkbutton(f, text="채팅창도 영상에 함께 녹화 (끄면 채팅창은 영상에 안 찍힘)",
                        variable=self.v_chatrec).grid(row=r, column=0, columnspan=3, sticky="w", **pad)
        r += 1
        self.v_osd = tk.BooleanVar(value=c["osd"])
        ttk.Checkbutton(f, text="단축키를 누르면 화면에 상태 알림 표시 (영상에는 안 찍힘)",
                        variable=self.v_osd).grid(row=r, column=0, columnspan=3, sticky="w", **pad)
        r += 1
        self.v_layered = tk.BooleanVar(value=c["layered"])
        ttk.Checkbutton(f, text="오버레이·투명 창도 녹화 (켜면 실제 마우스가 깜빡일 수 있음)",
                        variable=self.v_layered).grid(row=r, column=0, columnspan=3, sticky="w", **pad)
        r += 1
        ttk.Separator(f).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6)
        r += 1
        self.hk = {}
        for key, label in [("hk_start", "녹화 시작"), ("hk_stop", "녹화 종료"),
                           ("hk_pause", "일시정지/재시작"), ("hk_mute", "음성 끄기/켜기"), ("hk_app", "앱 소리 켜기/끄기"),
                           ("hk_chat", "채팅창 열기/닫기")]:
            ttk.Label(f, text=label).grid(row=r, column=0, sticky="w", **pad)
            v = tk.StringVar(value=c[key]); self.hk[key] = v
            ttk.Label(f, textvariable=v, width=20, relief="sunken", anchor="center").grid(row=r, column=1, **pad)
            ttk.Button(f, text="변경", command=lambda k=key: self._capture_hotkey(k)).grid(row=r, column=2, **pad)
            r += 1
        self.v_status = tk.StringVar(value="대기 중 — 시작 단축키를 누르거나 아래 버튼")
        ttk.Label(f, textvariable=self.v_status, foreground="#555").grid(row=r, column=0, columnspan=3, pady=6)
        r += 1
        ttk.Button(f, text="녹화 시작 (창이 숨겨집니다)", command=lambda: self.events.put("start")).grid(row=r, column=0, columnspan=3, sticky="ew", **pad)

    def _pick_dir(self):
        d = filedialog.askdirectory(initialdir=self.v_dir.get())
        if d:
            self.v_dir.set(d)

    def _set_window_icon(self):
        """창/작업표시줄 아이콘을 exe 아이콘(빨간 원)과 같게 맞춘다."""
        try:
            import base64
            import io
            buf = io.BytesIO()
            self._tray_image((220, 30, 30, 255)).resize((64, 64)).save(buf, "PNG")
            self._icon = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
            self.root.iconphoto(True, self._icon)
        except Exception:
            pass

    # ----- 시스템 트레이 -----
    def _tray_image(self, color):
        from PIL import Image, ImageDraw
        img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.ellipse((6, 6, 58, 58), fill=color, outline=(255, 255, 255, 255), width=4)
        return img

    def _elapsed(self):
        if not self.rec or not self.t0:
            return 0
        now = self.paused_at or time.time()
        return int(now - self.t0 - self.paused_sum)

    def _state_text(self):
        if not self.rec:
            return "대기 중"
        e = self._elapsed()
        t = f"{e // 3600:d}:{e // 60 % 60:02d}:{e % 60:02d}"
        flags = ("일시정지" if self.rec.paused else "녹화 중") + (" · 음성 꺼짐" if self.rec.muted else "")
        if self.appaud:
            flags += " · " + self.appaud.status()
        return f"{flags} {t}"

    def _start_tray(self):
        try:
            import pystray
        except Exception:
            return  # pystray 없으면 트레이 없이 동작
        q = lambda ev: (lambda icon=None, item=None: self.events.put(ev))
        menu = pystray.Menu(
            pystray.MenuItem(lambda i: self._state_text(), None, enabled=False),
            pystray.MenuItem("일시정지 / 재시작", q("pause"), enabled=lambda i: bool(self.rec)),
            pystray.MenuItem("음성 끄기 / 켜기", q("mute"), enabled=lambda i: bool(self.rec)),
            pystray.MenuItem("앱 소리 켜기 / 끄기", q("app"), enabled=lambda i: bool(self.rec and self.appaud)),
            pystray.MenuItem("채팅창 열기 / 닫기", q("chat"), enabled=lambda i: bool(self.rec)),
            pystray.MenuItem("녹화 강제 중지 (저장)", q("stop"), enabled=lambda i: bool(self.rec)),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("설정창 열기", q("show"), default=True),
            pystray.MenuItem("프로그램 종료", q("quit")),
        )
        self._colors = {"idle": (120, 120, 120, 255), "rec": (220, 30, 30, 255), "pause": (240, 180, 0, 255)}
        self.tray = pystray.Icon("ScreenRec", self._tray_image(self._colors["idle"]), "화면 녹화기 — 대기 중", menu)
        self.tray.run_detached()
        self._tray_state = "idle"

    def _update_tray(self):
        if not self.tray:
            return
        st = "idle" if not self.rec else ("pause" if self.rec.paused else "rec")
        try:
            if st != self._tray_state:
                self._tray_state = st
                self.tray.icon = self._tray_image(self._colors[st])
            self.tray.title = "화면 녹화기 — " + self._state_text()
            self.tray.update_menu()  # 메뉴의 상태 줄 갱신
        except Exception:
            pass

    def _notify(self, msg):
        if self.tray:
            try:
                self.tray.notify(msg, "화면 녹화기")
            except Exception:
                pass

    def _show(self):
        self.root.deiconify()
        self.root.lift()

    # ----- 단축키 -----
    def _register_hotkeys(self):
        import keyboard
        for h in getattr(self, "_hk_handles", []):  # 우리가 등록한 것만 해제 (전체 해제는 처음에 오류남)
            try:
                keyboard.remove_hotkey(h)
            except Exception:
                pass
        self._hk_handles = []
        for key, ev in [("hk_start", "start"), ("hk_stop", "stop"), ("hk_pause", "pause"), ("hk_mute", "mute"), ("hk_app", "app"), ("hk_chat", "chat")]:
            try:
                self._hk_handles.append(
                    keyboard.add_hotkey(self.hk[key].get(), lambda e=ev: self.events.put(e)))
            except Exception as e:
                messagebox.showerror("단축키 오류", f"{self.hk[key].get()}: {e}")

    def _capture_hotkey(self, key):
        import keyboard
        self.hk[key].set("키를 누르세요...")

        def run():
            combo = keyboard.read_hotkey(suppress=False)
            self.root.after(0, lambda: (self.hk[key].set(combo), self._register_hotkeys()))
        threading.Thread(target=run, daemon=True).start()

    # ----- 녹화 제어 -----
    def _beep(self, hz):
        if self.v_beep.get() and sys.platform == "win32":
            import winsound
            threading.Thread(target=winsound.Beep, args=(hz, 120), daemon=True).start()

    def _osd(self, text, color):
        """단축키가 먹혔는지 화면 위쪽에 잠깐 보여 준다 (녹화 영상에는 찍히지 않음)."""
        if not self.v_osd.get():
            return
        try:
            if self.toast is None:
                self.toast = Toast(self.root)
            self.toast.show(text, color)
        except Exception:
            pass

    def _poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                {"start": self._start, "stop": self._stop, "pause": self._pause, "mute": self._mute, "app": self._app, "chat": self._chat_toggle,
                 "show": self._show, "quit": self._quit}[ev]()
        except queue.Empty:
            pass
        if self.rec and self.rec._stop.is_set():  # 캡처/저장 오류로 스스로 멈춘 경우
            self._stop()
        self._tick = getattr(self, "_tick", 0) + 1
        if self._tick % 10 == 0:  # 1초마다 트레이 상태 갱신
            self._update_tray()
        self.root.after(100, self._poll)

    def _start(self):
        if self.rec:
            return
        if self.v_split.get() and self.v_min.get() < 1:
            messagebox.showerror("설정", "분할 시간은 1분 이상이어야 합니다."); return
        self._save_cfg()
        idx = self.mons.index(self.v_mon.get()) + 1
        mic = None if self.v_mic.get() == "(기본 마이크)" else self.v_mic.get()
        try:
            grab = ScreenGrabber(idx, self.v_cursor.get(), self.v_layered.get())
        except Exception as e:
            messagebox.showerror("화면 캡처", str(e)); return
        self.appaud = None
        if sys.platform == "win32":
            on = self.v_apprec.get()
            if on:
                try:
                    import proctap  # noqa: F401
                except Exception as e:
                    messagebox.showwarning("앱 소리", f"앱 소리 녹음을 쓸 수 없어 마이크만 녹음합니다.\n{e}")
                    on = False
            self.appaud = appaudio.AppAudio(appaudio.choice_to_exe(self.v_apptarget.get()), enabled=on)
        self.rec = Recorder(grab, grab.size, self.v_dir.get(), fps=self.v_fps.get(), app_audio=self.appaud,
                            seg_seconds=self.v_min.get() * 60 if self.v_split.get() else 0,
                            mic_device=mic, use_mic=self.v_usemic.get(),
                            scale=self.v_scale.get() / 100)
        self.root.withdraw()  # 창을 완전히 숨김 → 화면에 아무 것도 남지 않음
        self.root.after(600, self._really_start)

    def _really_start(self):
        try:
            self.rec.start()
        except Exception as e:
            self.rec = None
            self.root.deiconify()
            messagebox.showerror("녹화 시작 실패", str(e)); return
        self.t0, self.paused_at, self.paused_sum = time.time(), None, 0.0
        self.chat_path = None
        if self.chat:
            self.chat.reset()
        self._beep(880)
        self._osd("녹화 시작", RED)
        self._notify("녹화를 시작했습니다. 트레이 아이콘에서 상태 확인·중지할 수 있어요.")
        self._update_tray()

    def _stop(self):
        if not self.rec:
            return
        rec, self.rec = self.rec, None
        if self.chat:
            self.chat.hide(instant=True)
        if self.toast:
            self.toast.close()
        chat_path, self.chat_path = self.chat_path, None
        err_app = self.appaud.error if self.appaud else None
        self.appaud = None
        self._beep(440)
        files = rec.stop()
        self.root.deiconify()
        msg = "저장 완료:\n" + "\n".join(files)
        if rec.error:
            msg += "\n\n알림: " + rec.error
        if chat_path:
            msg += "\n\n채팅 기록:\n" + chat_path
        if err_app:
            msg += "\n\n앱 소리 알림: " + err_app
        self.v_status.set(f"저장됨 ({len(files)}개 파일)")
        self._update_tray()
        messagebox.showinfo("녹화 종료", msg)

    def _pause(self):
        if self.rec:
            p = self.rec.toggle_pause()
            if p:
                self.paused_at = time.time()
            elif self.paused_at:
                self.paused_sum += time.time() - self.paused_at
                self.paused_at = None
            self._beep(660 if p else 880)
            self._osd("일시정지" if p else "녹화 계속", YELLOW if p else RED)
            self._update_tray()

    def _mute(self):
        if self.rec:
            m = self.rec.toggle_mute()
            self._beep(500 if m else 900)
            self._osd("마이크 끔" if m else "마이크 켬", GRAY if m else GREEN)
            self._update_tray()

    # ----- 채팅창 -----
    def _chat_toggle(self):
        if not self.rec:
            return
        if self.chat is None:
            self.chat = ChatBubble(self.root, self._chat_msg, lambda: not self.v_chatrec.get(), self._chat_visible)
        self.chat.toggle()

    def _chat_visible(self, vis):
        # 채팅창을 영상에 찍으려면 반투명 창 캡처가 필요 → 채팅창이 떠 있는 동안만 켠다 (마우스 깜빡임 최소화)
        _set_layered_capture(self.v_layered.get() or (vis and self.v_chatrec.get()))

    def _chat_msg(self, text):
        """보낸 메시지를 녹화 경과 시간과 함께 txt 에 바로 이어 쓴다 (중간에 꺼져도 남음)."""
        rec = self.rec
        if not rec:
            return
        if not self.chat_path:
            self.chat_path = os.path.join(rec.out_dir, rec.base + "_chat.txt")
            with open(self.chat_path, "w", encoding="utf-8-sig") as f:
                f.write(f"화면 녹화 채팅 기록\n영상: {rec.base}.mp4 (나눠 저장하면 {rec.base}_part001.mp4 ...)\n"
                        f"녹화 시작: {time.strftime('%Y-%m-%d %H:%M:%S', time.localtime(self.t0))}\n"
                        "[시:분:초] = 녹화 시작 후 지난 시간 (일시정지한 시간 제외)\n\n")
        e = self._elapsed()
        with open(self.chat_path, "a", encoding="utf-8") as f:
            f.write(f"[{e // 3600:02d}:{e // 60 % 60:02d}:{e % 60:02d}] {text}\n")

    def _app(self):
        if self.rec and self.appaud:
            on = self.appaud.toggle()
            self._beep(900 if on else 500)
            self._osd("앱 소리 켬" if on else "앱 소리 끔", GREEN if on else GRAY)
            self._update_tray()

    def _save_cfg(self):
        c = self.cfg
        c.update(save_dir=self.v_dir.get(), fps=self.v_fps.get(), scale=self.v_scale.get(),
                 monitor=self.mons.index(self.v_mon.get()) + 1, mic=self.v_mic.get(),
                 use_mic=self.v_usemic.get(), split=self.v_split.get(), split_min=self.v_min.get(),
                 cursor=self.v_cursor.get(), app_on=self.v_apprec.get(), layered=self.v_layered.get(), chat_rec=self.v_chatrec.get(), osd=self.v_osd.get(), app_target=self.v_apptarget.get(), beep=self.v_beep.get(),
                 **{k: v.get() for k, v in self.hk.items()})
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(CONF, "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=1)

    def _quit(self):
        if self.rec:
            self.rec.stop()
        try:
            self._save_cfg()
        except Exception:
            pass
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()
