"""실제 앱을 Windows 에서 돌려 보는 시험: 녹화 시작 → Ctrl+F7 로 채팅창 → 입력 → 닫기 → 녹화 종료."""
import ctypes
import os
import sys
import tempfile
import time
import traceback

HERE = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(HERE, ".."))
OUT = os.path.join(HERE, "out")
os.makedirs(OUT, exist_ok=True)
os.environ["APPDATA"] = tempfile.mkdtemp()
log = open(os.path.join(OUT, "app_result.txt"), "w", encoding="utf-8")


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s.encode("ascii", "backslashreplace").decode())
    log.write(s + "\n"); log.flush()


from tkinter import messagebox  # noqa: E402
for n in ("showinfo", "showerror", "showwarning"):
    setattr(messagebox, n, lambda title, msg="", _n=n, **k: say(f"[{_n}] {title}: {msg}"))

import app  # noqa: E402
import av  # noqa: E402
from PIL import ImageGrab  # noqa: E402

u = ctypes.windll.user32
a = app.App()
a.root.report_callback_exception = lambda *e: say("!! 콜백 예외:\n" + "".join(traceback.format_exception(*e)))
rec_dir = os.path.join(OUT, "rec")
a.v_dir.set(rec_dir)
a.v_usemic.set(False)
a.hk["hk_chat"].set("ctrl+f7")
a._register_hotkeys()


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        a.root.update()
        time.sleep(0.005)


def key(*vks):
    for v in vks:      # 실제 키보드처럼 스캔 코드도 함께 보낸다
        u.keybd_event(v, u.MapVirtualKeyW(v, 0), 0, 0); time.sleep(0.03)
    for v in reversed(vks):
        u.keybd_event(v, u.MapVirtualKeyW(v, 0), 2, 0); time.sleep(0.03)


def state(tag):
    r = a.rec
    say(f"{tag}: rec={'있음' if r else '없음'}",
        f"paused={r.paused} muted={r.muted} stopped={r._stop.is_set()} err={r.error}" if r else "",
        f"chat={'보임' if a.chat and a.chat.visible else '안보임'}")


pump(1.0)
key(0x78)                      # F9 녹화 시작
pump(3.0); state("F9 뒤")
t_start = time.time()
key(0x11, 0x76)                # Ctrl+F7 채팅창
pump(1.5); state("Ctrl+F7 뒤")
ImageGrab.grab().save(os.path.join(OUT, "app_chat.png"))
for v in (0x41, 0x42, 0x43):   # abc
    key(v)
pump(0.3)
key(0x0D); pump(0.8); state("Enter 뒤")
key(0x1B); pump(1.2); state("Esc 뒤")
pump(2.0); state("2초 더 뒤")
key(0x11, 0x76); pump(1.0); state("Ctrl+F7 다시")
key(0x11, 0x76); pump(1.0); state("Ctrl+F7 또(닫기)")
pump(1.0)
elapsed = time.time() - t_start + 3.0
key(0x79)                      # F10 종료
pump(4.0); state("F10 뒤")

files = []
for root_, _d, fs in os.walk(rec_dir):
    files += [os.path.join(root_, f) for f in fs]
say("파일:", [os.path.basename(f) for f in files])
ok = False
for f in files:
    if f.endswith(".mp4"):
        c = av.open(f)
        n = sum(1 for _ in c.decode(video=0))
        c.close()
        say(f"{os.path.basename(f)}: 영상 프레임 {n}개 (= {n / 30:.1f}초), 실제 녹화 시간 약 {elapsed:.1f}초")
        ok = n >= elapsed * 30 * 0.8
    if f.endswith(".txt"):
        say("채팅 기록:\n" + open(f, encoding="utf-8-sig").read())
say("PASS 녹화 정상" if ok else "FAIL 녹화가 끊기거나 저장 안 됨")
log.close()
os._exit(0 if ok else 1)
