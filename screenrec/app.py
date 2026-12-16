"""PC 화면 녹화기 (Windows). 실행: python app.py"""
import ctypes
import json
import os
import queue
import sys
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import numpy as np

from recorder import Recorder

if sys.platform == "win32":
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # 실제 픽셀 크기로 캡처
    except Exception:
        pass

CONF_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "ScreenRec")
CONF = os.path.join(CONF_DIR, "config.json")
DEFAULT = {
    "save_dir": os.path.join(os.path.expanduser("~"), "Videos", "ScreenRec"),
    "fps": 30, "scale": 100, "monitor": 1, "mic": "(기본 마이크)", "use_mic": True,
    "split": False, "split_min": 10, "cursor": True, "beep": False,
    "hk_start": "f9", "hk_stop": "f10", "hk_pause": "f8", "hk_mute": "f7",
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
class ScreenGrabber:
    def __init__(self, monitor_idx, cursor):
        import mss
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
        self.root = tk.Tk()
        self.root.title("화면 녹화기")
        self.root.resizable(False, False)
        self._build()
        self._register_hotkeys()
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
        ttk.Separator(f).grid(row=r, column=0, columnspan=3, sticky="ew", pady=6)
        r += 1
        self.hk = {}
        for key, label in [("hk_start", "녹화 시작"), ("hk_stop", "녹화 종료"),
                           ("hk_pause", "일시정지/재시작"), ("hk_mute", "음성 끄기/켜기")]:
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

    # ----- 단축키 -----
    def _register_hotkeys(self):
        import keyboard
        for h in getattr(self, "_hk_handles", []):  # 우리가 등록한 것만 해제 (전체 해제는 처음에 오류남)
            try:
                keyboard.remove_hotkey(h)
            except Exception:
                pass
        self._hk_handles = []
        for key, ev in [("hk_start", "start"), ("hk_stop", "stop"), ("hk_pause", "pause"), ("hk_mute", "mute")]:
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

    def _poll(self):
        try:
            while True:
                ev = self.events.get_nowait()
                {"start": self._start, "stop": self._stop, "pause": self._pause, "mute": self._mute}[ev]()
        except queue.Empty:
            pass
        if self.rec and self.rec._stop.is_set():  # 캡처/저장 오류로 스스로 멈춘 경우
            self._stop()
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
            grab = ScreenGrabber(idx, self.v_cursor.get())
        except Exception as e:
            messagebox.showerror("화면 캡처", str(e)); return
        self.rec = Recorder(grab, grab.size, self.v_dir.get(), fps=self.v_fps.get(),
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
        self._beep(880)

    def _stop(self):
        if not self.rec:
            return
        rec, self.rec = self.rec, None
        self._beep(440)
        files = rec.stop()
        self.root.deiconify()
        msg = "저장 완료:\n" + "\n".join(files)
        if rec.error:
            msg += "\n\n알림: " + rec.error
        self.v_status.set(f"저장됨 ({len(files)}개 파일)")
        messagebox.showinfo("녹화 종료", msg)

    def _pause(self):
        if self.rec:
            self._beep(660 if self.rec.toggle_pause() else 880)

    def _mute(self):
        if self.rec:
            self._beep(500 if self.rec.toggle_mute() else 900)

    def _save_cfg(self):
        c = self.cfg
        c.update(save_dir=self.v_dir.get(), fps=self.v_fps.get(), scale=self.v_scale.get(),
                 monitor=self.mons.index(self.v_mon.get()) + 1, mic=self.v_mic.get(),
                 use_mic=self.v_usemic.get(), split=self.v_split.get(), split_min=self.v_min.get(),
                 cursor=self.v_cursor.get(), beep=self.v_beep.get(),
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
        self.root.destroy()

    def run(self):
        self.root.mainloop()


if __name__ == "__main__":
    App().run()
