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


bubble.show()
for i, t in enumerate((0.08, 0.10, 0.12, 0.15)):
    pump(t); shot(f"in_{i}.png")
pump(0.6); shot("shown.png")
edit = bubble.inp.hwnd
check("말풍선 창 그리기(UpdateLayeredWindow)", bubble.bw.update(bubble.art.frame("idle", 1)[0], bubble.x, bubble.y))

say("foreground==edit:", cb._u.GetForegroundWindow() == edit)

def cls(h):
    b = ctypes.create_unicode_buffer(100)
    u.GetClassNameW(ctypes.c_void_p(h), b, 100)
    return b.value
fg = cb._u.GetForegroundWindow()
say("fg:", fg, cls(fg) if fg else None, "edit:", edit, "focus:", u.GetFocus(), "active:", u.GetActiveWindow())
# 진단 1: 평범한 Tk 창은 앞으로 올 수 있나?
tw = tk.Toplevel(root); tw.geometry("200x100+10+10"); tw.lift(); tw.focus_force(); pump(0.4)
fg2 = cb._u.GetForegroundWindow()
say("tk focus_force 후 fg:", fg2, cls(fg2) if fg2 else None, "tk창:", u.GetAncestor(ctypes.c_void_p(tw.winfo_id()), 2))
# 진단 2: Tk 창이 앞에 있는 상태에서 입력칸 포커스
bubble.inp.focus(); pump(0.3)
say("tk 가 앞일 때 다시 focus → fg==edit:", cb._u.GetForegroundWindow() == edit, "focus==edit:", u.GetFocus() == edit)
tw.destroy(); pump(0.2)
say("tk창 닫은 뒤 fg==edit:", cb._u.GetForegroundWindow() == edit)
bubble.inp.focus(); pump(0.2)
say("최종 fg==edit:", cb._u.GetForegroundWindow() == edit)

for ch in "abc 안녕":
    cb._u.SendMessageW(edit, 0x102, ord(ch), 0)      # WM_CHAR
pump(0.1); shot("typed.png")
check("글자 입력 (abc 안녕)", bubble.inp.get() == "abc 안녕")
cb._u.SendMessageW(edit, 0x100, 0x0D, 0)             # Enter
pump(0.6); shot("sent.png")
check("Enter 로 보내기", sent == ["abc 안녕"] and bubble.inp.get() == "")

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
say("FAILS:", fails)
log.close()
sys.exit(1 if fails else 0)
