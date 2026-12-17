"""특정 앱(프로세스)의 소리만 따로 잡아 마이크와 섞기 위한 모듈 (Windows 전용).

- Windows 의 '프로세스 루프백' 캡처(proc-tap 라이브러리)를 쓴다. Windows 11 / Windows 10 최신판 필요.
- 대상: 자동(지금 맨 앞에서 보고 있는 창의 앱을 따라감) 또는 목록에서 고른 앱 하나.
- 다른 앱의 소리(유튜브, 알림음 등)는 대상이 아니면 들어가지 않는다.
"""
import os
import sys
import threading

import numpy as np

AUTO = "(자동: 지금 보고 있는 창의 앱)"
SR = 48000
_IGNORE = {"explorer.exe", "searchhost.exe", "startmenuexperiencehost.exe", "shellexperiencehost.exe",
           "textinputhost.exe", "applicationframehost.exe"}
_OWN = os.path.basename(sys.executable).lower() if sys.platform == "win32" else ""

if sys.platform == "win32":
    import ctypes
    from ctypes import wintypes
    _u, _k = ctypes.windll.user32, ctypes.windll.kernel32
    _u.GetForegroundWindow.restype = ctypes.c_void_p
    _u.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    _u.IsWindowVisible.argtypes = [ctypes.c_void_p]
    _u.GetWindowTextLengthW.argtypes = [ctypes.c_void_p]
    _u.GetWindowTextW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR, ctypes.c_int]
    _k.OpenProcess.restype = ctypes.c_void_p
    _k.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k.QueryFullProcessImageNameW.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.LPWSTR,
                                              ctypes.POINTER(wintypes.DWORD)]
    _k.CloseHandle.argtypes = [ctypes.c_void_p]
    _ENUM = ctypes.WINFUNCTYPE(wintypes.BOOL, ctypes.c_void_p, ctypes.c_void_p)


def exe_of(pid):
    """pid → 실행파일 이름(소문자). 프로세스가 없으면 None."""
    if sys.platform != "win32" or not pid:
        return None
    h = _k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        buf = ctypes.create_unicode_buffer(1024)
        n = wintypes.DWORD(1024)
        if _k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)):
            return os.path.basename(buf.value).lower()
    finally:
        _k.CloseHandle(h)
    return None


def foreground_pid():
    if sys.platform != "win32":
        return None
    hwnd = _u.GetForegroundWindow()
    if not hwnd:
        return None
    pid = wintypes.DWORD()
    _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return pid.value or None


def list_windows():
    """보이는 창이 있는 앱 목록 [(exe, 창제목, pid)] — 앱(exe)당 하나."""
    out, seen = [], set()
    if sys.platform != "win32":
        return out

    def cb(hwnd, _):
        if not _u.IsWindowVisible(hwnd):
            return True
        n = _u.GetWindowTextLengthW(hwnd)
        if n <= 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        _u.GetWindowTextW(hwnd, buf, n + 1)
        pid = wintypes.DWORD()
        _u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        exe = exe_of(pid.value)
        if exe and exe not in seen and exe not in _IGNORE and pid.value != os.getpid():
            seen.add(exe)
            out.append((exe, buf.value, pid.value))
        return True

    _u.EnumWindows(_ENUM(cb), None)
    return out


def app_choices():
    """콤보박스용 문자열 목록: 'AUTO', 'chrome.exe — 제목' ..."""
    return [AUTO] + [f"{e} — {t[:40]}" for e, t, _ in list_windows()]


def choice_to_exe(choice):
    return None if choice == AUTO or not choice else choice.split(" — ")[0].strip().lower()


class AppAudio:
    """대상 앱 소리를 48kHz 모노 int16 으로 모아 두었다가 read(n) 으로 꺼내 준다."""

    CAP = SR // 2  # 최대 0.5초만 보관 (넘치면 오래된 것부터 버림)

    def __init__(self, target_exe=None, enabled=True, capture_factory=None):
        self.target_exe = target_exe        # None = 자동(앞 창 따라가기)
        self.enabled = enabled
        self.error = None
        self.current = None                 # 지금 잡고 있는 exe 이름
        self._factory = capture_factory
        self._buf = np.zeros(0, np.int16)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._cap, self._pid, self._last = None, None, None
        self._th = None

    # ---- 제어 ----
    def start(self):
        self._th = threading.Thread(target=self._run, daemon=True)
        self._th.start()

    def stop(self):
        self._stop.set()
        if self._th:
            self._th.join(timeout=3)
        self._close_cap()

    def toggle(self):
        self.enabled = not self.enabled
        self.clear()
        return self.enabled

    def clear(self):
        with self._lock:
            self._buf = np.zeros(0, np.int16)

    def status(self):
        if not self.enabled:
            return "앱 소리 꺼짐"
        if self.error:
            return "앱 소리 오류"
        return f"앱 소리: {self.current}" if self.current else "앱 소리 대기"

    # ---- 읽기 (마이크 콜백에서 호출) ----
    def read(self, n):
        out = np.zeros(n, np.int16)
        if not self.enabled:
            return out
        with self._lock:
            if len(self._buf) >= n:  # 모자라면 통째로 무음 → 쌓일 때까지 기다림(소리 끊김 최소화)
                out[:] = self._buf[:n]
                self._buf = self._buf[n:]
        return out

    # ---- 내부 ----
    def _on_data(self, data, _frames=-1):
        if not self.enabled:
            return
        a = np.frombuffer(data, np.float32)
        if len(a) < 2:
            return
        mono = a[: len(a) // 2 * 2].reshape(-1, 2).mean(axis=1)
        pcm = (np.clip(mono, -1.0, 1.0) * 32767).astype(np.int16)
        with self._lock:
            b = np.concatenate([self._buf, pcm])
            self._buf = b[-self.CAP:]

    def _resolve(self):
        if self.target_exe:
            for exe, _t, pid in list_windows():
                if exe == self.target_exe:
                    return pid, exe
            return None, None
        pid = foreground_pid()
        exe = exe_of(pid)
        if pid and pid != os.getpid() and exe and exe not in _IGNORE:
            self._last = (pid, exe)
        if self._last and exe_of(self._last[0]) == self._last[1]:
            return self._last
        return None, None

    def _close_cap(self):
        if self._cap is not None:
            try:
                self._cap.stop()
            except Exception:
                pass
        self._cap, self._pid, self.current = None, None, None

    def _open_cap(self, pid):
        if self._factory:
            return self._factory(pid, self._on_data)
        from proctap import ProcessAudioCapture
        return ProcessAudioCapture(pid, on_data=self._on_data, resample_quality="fast")

    def _run(self):
        while not self._stop.wait(0.3):
            try:
                pid, exe = self._resolve() if self.enabled else (None, None)
                if pid != self._pid:
                    self._close_cap()
                    if pid:
                        cap = self._open_cap(pid)
                        cap.start()
                        self._cap, self._pid, self.current, self.error = cap, pid, exe, None
                        self.clear()
            except Exception as e:  # 이 앱은 잡을 수 없음 → 오류 표시하고 계속 시도
                self.error = str(e)
                self._close_cap()
                self._stop.wait(2.0)
