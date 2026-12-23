"""Windows 에서 물방울 채팅창을 실제로 띄워 보는 시험 (GitHub Actions windows 러너용).
화면을 찍어 out/ 에 저장하고, 입력·한글·Enter 동작을 확인한다."""
import ctypes
import os
import sys
import time
import tkinter as tk

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ctypes.windll.shcore.SetProcessDpiAwareness(2)
from PIL import ImageGrab  # noqa: E402

import chatbubble as cb  # noqa: E402

OUT = os.path.join(os.path.dirname(__file__), "out")
os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, "result.txt"), "w", encoding="utf-8")


def say(*a):
    s = " ".join(str(x) for x in a)
    print(s.encode("ascii", "backslashreplace").decode())
    log.write(s + "\n"); log.flush()


root = tk.Tk()
root.withdraw()
sent = []
bubble = cb.ChatBubble(root, sent.append, exclude_capture=lambda: False)
u = ctypes.windll.user32


def pump(sec):
    end = time.time() + sec
    while time.time() < end:
        root.update()
        time.sleep(0.004)


def shot(name):
    ImageGrab.grab().save(os.path.join(OUT, name))


fails = []


def check(name, cond):
    say(("PASS " if cond else "FAIL ") + name)
    if not cond:
        fails.append(name)


import subprocess
def cls(h):
    b = ctypes.create_unicode_buffer(100)
    u.GetClassNameW(ctypes.c_void_p(h), b, 100)
    return b.value
# 실제 상황처럼 다른 앱(메모장)이 앞에 있는 상태에서 채팅창을 띄운다
note = subprocess.Popen(["notepad.exe"])
pump(3.0)
fg0 = cb._u.GetForegroundWindow()
say("채팅창 띄우기 전 앞 창:", cls(fg0) if fg0 else None)
bubble.show()
for i, t in enumerate((0.08, 0.10, 0.12, 0.15)):
    pump(t); shot(f"in_{i}.png")
pump(0.6); shot("shown.png")
edit = bubble.inp.hwnd
check("말풍선 창 그리기(UpdateLayeredWindow)", bubble.bw.update(bubble.art.frame("idle", 1)[0], bubble.x, bubble.y))

say("foreground==edit:", cb._u.GetForegroundWindow() == edit)

check("입력칸이 포커스를 가짐", cb._u.GetForegroundWindow() == edit)
if cb._u.GetForegroundWindow() != edit:   # 이후 시험을 위해 Tk 창을 거쳐 포커스 확보
    tw = tk.Toplevel(root); tw.focus_force(); pump(0.4); bubble.inp.focus(); pump(0.3); tw.destroy(); pump(0.2)
    say("우회 후 fg==edit:", cb._u.GetForegroundWindow() == edit)

for ch in "abc 안녕":
    cb._u.SendMessageW(edit, 0x102, ord(ch), 0)      # WM_CHAR
pump(0.1); shot("typed.png")
check("글자 입력 (abc 안녕)", bubble.inp.get() == "abc 안녕")
cb._u.SendMessageW(edit, 0x100, 0x0D, 0)             # Enter
pump(0.6); shot("sent.png")
check("Enter 로 보내기", sent == ["abc 안녕"] and bubble.inp.get() == "")

# ---- 긴 글이 잘리지 않는지: 입력칸이 여러 줄로 커지고, 보낸 뒤 말풍선에서도 여러 줄로 다 보여야 한다 ----
class RECT(ctypes.Structure):
    _fields_ = [("l", ctypes.c_long), ("t", ctypes.c_long), ("r", ctypes.c_long), ("b", ctypes.c_long)]


def rect(h):
    r = RECT(); u.GetWindowRect(ctypes.c_void_p(h), ctypes.byref(r)); return r


LONG = "긴 메모 시험입니다 보스 패턴이 바뀌는 순간을 적어 둡니다 끝까지 보여야 합니다 abcdefghijklmnopqrstuvwxyz 0123456789 마지막글자끝"
r1 = rect(edit)
for ch in LONG:
    cb._u.SendMessageW(edit, 0x102, ord(ch), 0)
pump(0.3); shot("long_typed.png")
r2 = rect(edit)
say("입력 줄 수:", bubble.inp.lines(), "입력칸 높이:", r1.b - r1.t, "->", r2.b - r2.t, "아래쪽:", r1.b, "->", r2.b)
check("긴 글을 치면 입력칸이 여러 줄로 커짐", bubble.inp.lines() >= 2 and (r2.b - r2.t) > (r1.b - r1.t))
check("입력칸 아래쪽 위치는 그대로(위로 커짐)", abs(r2.b - r1.b) <= 1)
check("입력칸 높이가 줄 수와 맞음", (r2.b - r2.t) >= bubble.inp.lines() * bubble.inp.line_h)
first_vis = cb._u.SendMessageW(edit, 0xCE, 0, 0)     # EM_GETFIRSTVISIBLELINE
check("입력한 글의 첫 줄이 가려지지 않음", first_vis == 0)
check("입력칸 글이 그대로", bubble.inp.get() == LONG)
cb._u.SendMessageW(edit, 0x100, 0x0D, 0)             # Enter
pump(0.9); shot("long_sent.png")
r3 = rect(edit)
check("긴 글이 통째로 보내짐", sent[-1:] == [LONG] and bubble.inp.get() == "")
shown = "".join("".join(ln) for ln in bubble.art.rows[-1]).replace(" ", "")
check("말풍선에 긴 글이 잘리지 않고 여러 줄로 표시", len(bubble.art.rows[-1]) >= 2 and shown == LONG.replace(" ", ""))
check("보낸 뒤 입력칸이 한 줄로 돌아옴", (r3.b - r3.t) == (r1.b - r1.t) and abs(r3.b - r1.b) <= 1)
wr = rect(bubble.bw.hwnd)
say("말풍선 창:", wr.l, wr.t, wr.r, wr.b, "그림:", bubble.art.W, bubble.art.H)
check("말풍선 창 크기가 그림과 같음", (wr.r - wr.l, wr.b - wr.t) == (bubble.art.W, bubble.art.H))
for i in range(12):                                   # 메시지를 많이 보내도 죽지 않고 화면 안에 있음
    for ch in f"메모 {i}":
        cb._u.SendMessageW(edit, 0x102, ord(ch), 0)
    cb._u.SendMessageW(edit, 0x100, 0x0D, 0); pump(0.12)
pump(0.9); shot("many_sent.png")
check("여러 번 보낸 뒤에도 정상", len(sent) == 14 and bubble.y >= 0 and bubble.bw is not None)
# 아주 긴 글(입력칸 최대 줄 수 초과): 죽지 않고, 커서 쪽이 보이며, 통째로 보내짐
HUGE = "가나다라마바사 아자차카타파하 " * 40
for ch in HUGE:
    cb._u.SendMessageW(edit, 0x102, ord(ch), 0)
pump(0.4); shot("huge_typed.png")
r4 = rect(edit)
say("아주 긴 글 줄 수:", bubble.inp.lines(), "입력칸 높이:", r4.b - r4.t)
check("입력칸은 최대 줄 수까지만 커짐", (r4.b - r4.t) <= cb.MAX_IN_LINES * bubble.inp.line_h + 8 and abs(r4.b - r1.b) <= 1)
cb._u.SendMessageW(edit, 0x100, 0x0D, 0)
pump(0.9); shot("huge_sent.png")
check("아주 긴 글도 통째로 기록", sent[-1] == HUGE.strip() and bubble.y >= 0)

# ---- 실제 한글 IME 로 조합 글자가 바로 보이는지 (러너에 한글 입력기가 있을 때만 의미 있음) ----
try:
    imm = ctypes.windll.imm32
    u.LoadKeyboardLayoutW.restype = ctypes.c_void_p
    hkl = u.LoadKeyboardLayoutW("00000412", 1)
    u.PostMessageW(ctypes.c_void_p(edit), 0x50, 0, ctypes.c_void_p(hkl))
    pump(0.5)
    imm.ImmGetContext.restype = ctypes.c_void_p
    himc = imm.ImmGetContext(ctypes.c_void_p(edit))
    say("hkl", hex(hkl or 0), "himc", himc)
    if himc:
        imm.ImmSetOpenStatus(ctypes.c_void_p(himc), 1)
        imm.ImmSetConversionStatus(ctypes.c_void_p(himc), 1, 0)   # 한글 모드
    pump(0.3)
    u.GetKeyboardLayout.restype = ctypes.c_void_p
    say("현재 자판:", hex(u.GetKeyboardLayout(0) or 0), "IME open:", imm.ImmGetOpenStatus(ctypes.c_void_p(himc)) if himc else None)
    u.keybd_event(0x47, 0, 0, 0); u.keybd_event(0x47, 0, 2, 0); pump(0.3)
    if bubble.inp.get() == "g":      # 아직 영문 → 한/영 키로 전환 시도
        bubble.inp.clear()
        u.keybd_event(0x15, 0, 0, 0); u.keybd_event(0x15, 0, 2, 0); pump(0.4)
        say("한/영 키 누름")
    else:
        bubble.inp.clear()
    steps = []
    for vk in (0x47, 0x4B, 0x53):                    # g k s → ㅎ, 하, 한
        u.keybd_event(vk, 0, 0, 0); u.keybd_event(vk, 0, 2, 0)
        pump(0.35)
        steps.append(bubble.inp.get())
    shot("ime.png")
    say("IME 단계별 입력칸 글자:", steps)
    if steps == ["ㅎ", "하", "한"]:
        say("PASS 한글 조합 글자가 칠 때마다 바로 보임")
    elif steps == ["g", "gk", "gks"]:
        say("SKIP 러너에 한글 입력기가 없어 영문으로 입력됨 (조합 시험 불가)")
    else:
        say("INFO 예상과 다른 결과 — 위 단계별 글자 참고")
    bubble.inp.clear()
except Exception as e:
    say("IME 시험 오류:", repr(e))

bubble.hide()
for i, t in enumerate((0.10, 0.10, 0.10, 0.08)):
    pump(t); shot(f"out_{i}.png")
pump(0.5)
check("닫힌 뒤 창 정리", bubble.bw is None and bubble.inp is None)
fg9 = cb._u.GetForegroundWindow()
say("닫은 뒤 앞 창:", cls(fg9) if fg9 else None, "(처음 앞 창으로 돌아감:", fg9 == fg0, ")")
note.kill()
say("FAILS:", fails)
log.close()
sys.exit(1 if fails else 0)
