"""물방울 채팅창 그림/애니메이션 (Pillow 로 부드럽게 그림, 창과는 무관한 순수 그리기 코드).

BubbleArt(k, msgs)       : 말풍선 한 장을 미리 그려 둔다 (그림자·유리 질감·메시지·입력칸).
art.frame(mode, t)       : 애니메이션의 한 장면(RGBA) — mode: "in" 등장 / "idle" / "pop" 보낼 때 / "out" 퇴장
"""
import math
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SS = 2            # 부드러운 가장자리를 위해 2배로 그렸다가 줄임
MAX_LINES = 8     # 말풍선에 보여 줄 메시지 줄 수 (지난 메시지 포함). 방금 보낸 메시지는 이보다 길어도 다 보여 준다.
_FONTS = ["malgun.ttf", "malgunsl.ttf", "gulim.ttc",
          "/usr/share/fonts/truetype/nanum/NanumSquareRoundB.ttf", "arial.ttf"]

BODY = {"in": 0.62, "out": 0.42, "pop": 0.38}   # 말풍선 본체가 움직이는 시간(초)
# 전체 재생 시간(초): 본체가 멈춘 뒤에도 작은 물방울이 끝까지 날아가 사라질 때까지 이어진다.
# (예전에는 본체 시간에서 재생을 끊어서 물방울이 사라지다 말고 멈춰 보였다)
DUR = {"in": 0.80, "out": 0.75, "pop": 0.72}


def _font(px):
    for f in _FONTS:
        try:
            return ImageFont.truetype(f, px)
        except Exception:
            continue
    return ImageFont.load_default()


def _vgrad(w, h, top, bot):
    """세로 그라데이션 RGBA"""
    g = Image.new("RGBA", (1, h))
    px = g.load()
    for y in range(h):
        t = y / max(1, h - 1)
        px[0, y] = tuple(int(top[i] + (bot[i] - top[i]) * t) for i in range(4))
    return g.resize((w, h))


def _glass(w, h, r, top=(246, 252, 255, 238), bot=(205, 233, 252, 238), edge=(120, 190, 235, 255)):
    """유리 물방울 느낌의 둥근 사각형 (w,h 는 2배 크기 기준)"""
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    img.paste(_vgrad(w, h, top, bot), (0, 0), mask)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), r, outline=edge, width=max(2, SS + 1))
    # 안쪽 흰 테두리(빛 굴절)
    d.rounded_rectangle((SS * 2, SS * 2, w - 1 - SS * 2, h - 1 - SS * 2), max(1, r - SS * 2),
                        outline=(255, 255, 255, 150), width=SS)
    # 위쪽 광택
    hl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    hd = ImageDraw.Draw(hl)
    hd.ellipse((int(w * 0.05), int(-h * 0.25), int(w * 0.95), int(min(h * 0.42, r * 1.7))), fill=(255, 255, 255, 95))
    hl = hl.filter(ImageFilter.GaussianBlur(max(1, r // 5)))
    hm = Image.new("L", (w, h), 0)
    ImageDraw.Draw(hm).rounded_rectangle((SS * 3, SS * 3, w - 1 - SS * 3, h - 1 - SS * 3), max(1, r - SS * 3), fill=255)
    img.alpha_composite(Image.composite(hl, Image.new("RGBA", (w, h), (0, 0, 0, 0)), hm))
    return img


def _drop(d_px):
    """작은 물방울 하나 (지름 d_px, 최종 크기)"""
    s = d_px * SS * 2
    im = _glass(s, s, s // 2)
    dr = ImageDraw.Draw(im)
    dr.ellipse((s * 0.22, s * 0.16, s * 0.46, s * 0.36), fill=(255, 255, 255, 215))
    return im.resize((d_px, d_px), Image.LANCZOS)


class BubbleArt:
    def __init__(self, k=1.0, msgs=(), seed=None, in_h=None, max_h=None):
        """in_h: 입력칸 글자 영역 높이(여러 줄을 치면 커진다), max_h: 그림 전체가 넘으면 안 되는 높이(화면 높이)."""
        self.k = k
        self.rnd = random.Random(seed)
        f = lambda v: int(round(v * k))
        self.f = f
        self.bw = f(360)                                   # 말풍선 본체 너비
        self.tail = f(34)
        self.mx, self.top_room, self.bot_room = f(40), f(120), f(60)
        self.in_h = max(f(24), int(in_h or 0))
        fixed = f(20) + f(8) + self.in_h + f(12) + f(14)   # 메시지를 뺀 본체 높이
        room = (max_h or f(1400)) - self.top_room - self.tail - self.bot_room - fixed
        self.font = _font(f(14) * SS)
        self.rows = self._layout(list(msgs), max(1, room // f(20) - 1))
        # 긴 메시지는 여러 줄로 접어서 보여 주므로, 본체 높이는 내용에 맞춰 달라진다
        self.bh = fixed + sum(f(8) + len(r) * f(20) + f(6) for r in self.rows)
        self.W = self.bw + 2 * self.mx
        self.H = self.top_room + self.bh + self.tail + self.bot_room
        self.anchor = (self.W // 2, self.top_room + self.bh + self.tail)   # 꼬리 끝 (기준점)
        self._render_base()
        self._sprites = [_drop(f(d)) for d in (7, 10, 14, 18)]
        self._parts = {}

    # ---------- 정지 그림 ----------
    def _render_base(self):
        f, S = self.f, SS
        bh = self.bh
        pad = f(36)                                        # 그림자 여유
        w, h = self.bw + 2 * pad, bh + self.tail + 2 * pad
        img = Image.new("RGBA", (w * S, h * S), (0, 0, 0, 0))
        # 그림자
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle(((pad + f(6)) * S, (pad + f(14)) * S, (pad + self.bw - f(6)) * S,
                                              (pad + bh + f(12)) * S), f(28) * S, fill=(20, 70, 120, 105))
        img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(f(13) * S)))
        # 본체
        body = _glass(self.bw * S, bh * S, f(28) * S)
        img.alpha_composite(body, (pad * S, pad * S))
        d = ImageDraw.Draw(img)
        # 반짝이는 점과 곡선 광택
        ox, oy = pad * S, pad * S
        d.arc((ox + f(14) * S, oy + f(9) * S, ox + f(70) * S, oy + f(52) * S), 185, 262,
              fill=(255, 255, 255, 235), width=f(3) * S)
        d.ellipse((ox + f(72) * S, oy + f(10) * S, ox + f(79) * S, oy + f(15) * S), fill=(255, 255, 255, 235))
        # 꼬리 물방울 둘
        cx = (pad + self.bw // 2) * S
        for dia, yy in ((f(18), bh + f(4)), (f(9), bh + f(24))):
            dp = _drop(dia * S)
            img.alpha_composite(dp, (cx - dia * S // 2, (pad + yy) * S))
        # 메시지 알약
        font, lh = self.font, f(20)
        y = pad + f(20)
        for lines in self.rows:
            tw = max(int(d.textlength(t, font=font)) for t in lines)
            pw, ph = tw + f(26) * S, (f(8) + len(lines) * lh) * S
            x2 = (pad + self.bw - f(20)) * S
            pill = _glass(pw, ph, min(ph // 2, f(14) * S), top=(214, 240, 255, 255), bot=(168, 218, 250, 255),
                          edge=(110, 180, 228, 255))
            img.alpha_composite(pill, (x2 - pw, y * S))
            for i, t in enumerate(lines):
                d.text((x2 - pw + f(13) * S, (y + f(4) + i * lh) * S + lh * S // 2), t, font=font,
                       fill=(18, 62, 92, 255), anchor="lm")
            y += f(8) + len(lines) * lh + f(6)
        # 입력칸 (흰 알약 — 여러 줄을 치면 위로 커진다)
        ih = self.in_h + f(12)
        ix, iy, iw = pad + f(16), pad + bh - f(14) - ih, self.bw - f(32)
        d.rounded_rectangle((ix * S, iy * S, (ix + iw) * S, (iy + ih) * S), min(ih // 2, f(18)) * S,
                            fill=(255, 255, 255, 255), outline=(130, 195, 235, 255), width=S + 1)
        self.base = img.resize((w, h), Image.LANCZOS)
        self.pad = pad
        # 기준점(꼬리 끝)의 base 안 좌표, 입력칸의 프레임 좌표
        self.base_anchor = (pad + self.bw // 2, pad + bh + self.tail)
        bx, by = self.anchor[0] - self.base_anchor[0], self.anchor[1] - self.base_anchor[1]
        self.input_rect = (bx + ix + f(14), by + iy + f(6), iw - f(28), ih - f(12))

    def _layout(self, msgs, max_lines):
        """보여 줄 메시지들을 줄 단위로 접는다. 반환: [[줄, 줄, ...], ...] (오래된 것부터)
        방금 보낸 메시지는 통째로 보여 주고, 지난 메시지는 전체 MAX_LINES 줄 안에서 최근 것부터 채운다."""
        limit = (self.bw - self.f(90)) * SS
        rows, used = [], 0
        for i, m in enumerate(reversed(msgs)):
            lines = self._wrap(m, self.font, limit)
            if i == 0:
                if len(lines) > max_lines:                 # 화면보다 긴 글: 끝부분을 보여 준다 (txt 에는 전부 저장됨)
                    lines = lines[-max_lines:]
                    lines[0] = "…" + lines[0][1:]
            elif used + len(lines) > min(MAX_LINES, max_lines - len(rows) - 1):
                break
            rows.insert(0, lines)
            used += len(lines)
        return rows

    @staticmethod
    def _wrap(m, font, limit):
        """글을 너비 limit 에 맞춰 여러 줄로 나눈다 (되도록 띄어쓰기에서 나눔)."""
        d = ImageDraw.Draw(Image.new("L", (1, 1)))
        lines, cur = [], ""
        for ch in m:
            if ch == "\n":
                lines.append(cur); cur = ""
            elif not cur or d.textlength(cur + ch, font=font) <= limit:
                cur += ch
            elif ch == " ":
                lines.append(cur); cur = ""
            else:
                i = cur.rfind(" ")
                if i >= len(cur) // 2:
                    lines.append(cur[:i]); cur = cur[i + 1:] + ch
                else:
                    lines.append(cur); cur = ch
        lines.append(cur)
        return [ln for ln in lines if ln.strip()] or [""]

    # ---------- 작은 물방울 입자 ----------
    def _particles(self, mode):
        if mode in self._parts:
            return self._parts[mode]
        r, f = self.rnd, self.f
        ps = []
        if mode == "in":      # 아래에서 보글보글 올라오는 방울
            for _ in range(10):
                ps.append(dict(x=r.uniform(-self.bw * 0.36, self.bw * 0.36), y=r.uniform(0, f(40)),
                               vy=-r.uniform(f(90), f(190)), sway=r.uniform(f(4), f(12)), ph=r.uniform(0, 6.3),
                               sp=r.randrange(4), t0=r.uniform(0, 0.25), life=r.uniform(0.35, 0.6)))
        elif mode == "out":   # 터지며 흩어지는 방울
            for i in range(12):
                a = -math.pi / 2 + r.uniform(-1.5, 1.5)
                v = r.uniform(f(90), f(230))
                ps.append(dict(x=r.uniform(-self.bw * 0.25, self.bw * 0.25), y=-self.bh * 0.55,
                               vx=math.cos(a) * v, vy=math.sin(a) * v, sp=r.randrange(4),
                               t0=r.uniform(0.3, 0.5), life=r.uniform(0.35, 0.5)))
        else:                 # pop: 보낼 때 위로 톡톡
            for _ in range(6):
                ps.append(dict(x=r.uniform(-self.bw * 0.3, self.bw * 0.3), y=-self.bh - self.tail + f(10),
                               vy=-r.uniform(f(60), f(120)), sway=r.uniform(f(3), f(8)), ph=r.uniform(0, 6.3),
                               sp=r.randrange(3), t0=r.uniform(0, 0.15), life=r.uniform(0.4, 0.6)))
        self._parts[mode] = ps
        return ps

    def _draw_particles(self, frame, mode, t):
        ax, ay = self.anchor
        for p in self._particles(mode):
            lt = (t * DUR[mode] - p["t0"] * BODY[mode]) / (p["life"])
            if not 0 <= lt <= 1:
                continue
            sec = lt * p["life"]
            ease = 1 - (1 - lt) ** 2
            if "vx" in p:
                x, y = p["x"] + p["vx"] * sec * (1.4 - 0.4 * lt), p["y"] + p["vy"] * sec + self.f(160) * sec * sec
            else:
                x = p["x"] + math.sin(p["ph"] + lt * 6) * p["sway"]
                y = p["y"] + p["vy"] * p["life"] * ease
            sp = self._sprites[p["sp"]]
            sc = (0.5 + 0.5 * min(1, lt * 4)) * (1 - 0.35 * lt)
            a = min(1, lt * 5) * (1 - lt) ** 0.8
            sz = max(2, int(sp.width * sc))
            s2 = sp.resize((sz, sz), Image.BILINEAR)
            if a < 0.99:
                s2.putalpha(s2.getchannel("A").point(lambda v, a=a: int(v * a)))
            frame.alpha_composite(s2, (int(ax + x - sz / 2), int(ay + y - sz / 2)))

    # ---------- 한 장면 ----------
    def frame(self, mode="idle", t=1.0):
        """mode 의 진행도 t(0~1) 장면. 반환: (RGBA 이미지, 입력칸 불투명도 0~1)"""
        f = self.f
        sx = sy = 1.0
        dy, alpha, in_a = 0.0, 1.0, 1.0
        full = t                                           # 전체 진행도 (물방울 입자용)
        if mode in DUR:                                    # 본체는 BODY 시간 안에 움직임을 끝낸다
            t = min(1.0, t * DUR[mode] / BODY[mode])
        if mode == "in":
            # 물방울이 솟아오름: 스프링으로 커지며, 출렁(가로/세로가 번갈아 늘어남)
            s = 1 - math.exp(-7.5 * t) * math.cos(11.5 * t) * 0.72
            wob = math.exp(-5.2 * t) * math.sin(15 * t)
            sx, sy = s * (1 + 0.10 * wob), s * (1 - 0.13 * wob)
            dy = f(46) * (1 - min(1, t / 0.45)) ** 3
            alpha = min(1.0, t / 0.18)
            in_a = max(0.0, min(1.0, (t - 0.62) / 0.25))
        elif mode == "pop":
            wob = math.exp(-5 * t) * math.sin(18 * t)
            sx, sy = 1 + 0.035 * wob, 1 - 0.05 * wob
        elif mode == "out":
            in_a = 0.0
            if t < 0.28:      # 살짝 눌렸다가(준비 동작)
                p = t / 0.28
                sx, sy = 1 + 0.06 * math.sin(p * math.pi / 2), 1 - 0.10 * math.sin(p * math.pi / 2)
            else:             # 길쭉하게 늘어나며 떠올라 사라짐
                p = (t - 0.28) / 0.72
                e = p * p
                sx, sy = (1.06 - 0.5 * e), (0.90 + 0.28 * math.sin(p * math.pi) - 0.45 * e)
                dy = -f(120) * e
                alpha = max(0.0, 1 - p ** 1.6)
        frame = Image.new("RGBA", (self.W, self.H), (0, 0, 0, 0))
        if alpha > 0.01 and sx > 0.02 and sy > 0.02:
            b = self.base
            if abs(sx - 1) > 0.002 or abs(sy - 1) > 0.002:
                b = b.resize((max(1, int(b.width * sx)), max(1, int(b.height * sy))), Image.BILINEAR)
            else:
                sx = sy = 1.0                              # 거의 제 크기면 정확히 제자리에 (1픽셀 떨림 방지)
            if alpha < 0.995:
                b = b.copy() if b is self.base else b
                b.putalpha(b.getchannel("A").point(lambda v: int(v * alpha)))
            ax, ay = self.anchor
            frame.alpha_composite(b, (int(ax - self.base_anchor[0] * sx),
                                      int(ay + dy - self.base_anchor[1] * sy)))
        if mode in DUR and full < 1.0:                     # 마지막 장면에는 입자를 남기지 않는다
            self._draw_particles(frame, mode, full)
        return frame, in_a


def toast_image(k, text, color):
    """단축키 상태 알림(작은 알약 모양). 반환: RGBA 이미지"""
    f, S = (lambda v: int(round(v * k))), SS
    font = _font(f(16) * S)
    tw = int(ImageDraw.Draw(Image.new("L", (1, 1))).textlength(text, font=font))
    pad, h = f(16), f(44)
    w = f(22) + f(14) + f(10) + tw // S + f(24)
    img = Image.new("RGBA", ((w + 2 * pad) * S, (h + 2 * pad) * S), (0, 0, 0, 0))
    sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle((pad * S, (pad + f(4)) * S, (pad + w) * S, (pad + h + f(4)) * S),
                                         h * S // 2, fill=(0, 0, 0, 120))
    img.alpha_composite(sh.filter(ImageFilter.GaussianBlur(f(7) * S)))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((pad * S, pad * S, (pad + w) * S, (pad + h) * S), h * S // 2,
                        fill=(24, 30, 40, 235), outline=(255, 255, 255, 70), width=S)
    cx, cy, r = (pad + f(22) + f(7)) * S, (pad + h // 2) * S, f(7) * S
    d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=tuple(color) + (255,))
    d.text(((pad + f(22) + f(14) + f(10)) * S, cy), text, font=font, fill=(255, 255, 255, 255), anchor="lm")
    return img.resize((w + 2 * pad, h + 2 * pad), Image.LANCZOS)
