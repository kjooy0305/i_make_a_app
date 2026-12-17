"""물방울 채팅창 그림/애니메이션 (Pillow 로 부드럽게 그림, 창과는 무관한 순수 그리기 코드).

BubbleArt(k, msgs)       : 말풍선 한 장을 미리 그려 둔다 (그림자·유리 질감·메시지·입력칸).
art.frame(mode, t)       : 애니메이션의 한 장면(RGBA) — mode: "in" 등장 / "idle" / "pop" 보낼 때 / "out" 퇴장
"""
import math
import random

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SS = 2            # 부드러운 가장자리를 위해 2배로 그렸다가 줄임
MAX_MSG = 4
_FONTS = ["malgun.ttf", "malgunsl.ttf", "gulim.ttc",
          "/usr/share/fonts/truetype/nanum/NanumSquareRoundB.ttf", "arial.ttf"]

DUR = {"in": 0.62, "out": 0.42, "pop": 0.38}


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
    def __init__(self, k=1.0, msgs=(), seed=None):
        self.k = k
        self.msgs = list(msgs)[-MAX_MSG:]
        self.rnd = random.Random(seed)
        f = lambda v: int(round(v * k))
        self.f = f
        self.bw = f(360)                                   # 말풍선 본체 너비
        self.max_bh = f(20) + MAX_MSG * f(34) + f(8) + f(36) + f(14)
        self.tail = f(34)
        self.mx, self.top_room, self.bot_room = f(40), f(120), f(60)
        self.W = self.bw + 2 * self.mx
        self.H = self.top_room + self.max_bh + self.tail + self.bot_room
        self.anchor = (self.W // 2, self.top_room + self.max_bh + self.tail)   # 꼬리 끝 (기준점)
        self._render_base()
        self._sprites = [_drop(f(d)) for d in (7, 10, 14, 18)]
        self._parts = {}

    # ---------- 정지 그림 ----------
    def _render_base(self):
        f, S = self.f, SS
        n = len(self.msgs)
        bh = f(20) + n * f(34) + f(8) + f(36) + f(14)
        self.bh = bh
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
        font = _font(f(14) * S)
        y = pad + f(20)
        for m in self.msgs:
            t = self._clip(m, font, (self.bw - f(90)) * S)
            tw = int(d.textlength(t, font=font))
            pw, ph = tw + f(26) * S, f(28) * S
            x2 = (pad + self.bw - f(20)) * S
            pill = _glass(pw, ph, ph // 2, top=(214, 240, 255, 255), bot=(168, 218, 250, 255),
                          edge=(110, 180, 228, 255))
            img.alpha_composite(pill, (x2 - pw, y * S))
            d.text((x2 - pw + f(13) * S, y * S + ph // 2), t, font=font, fill=(18, 62, 92, 255), anchor="lm")
            y += f(34)
        # 입력칸 (흰 알약)
        ix, iy, iw, ih = pad + f(16), pad + bh - f(14) - f(36), self.bw - f(32), f(36)
        d.rounded_rectangle((ix * S, iy * S, (ix + iw) * S, (iy + ih) * S), ih * S // 2,
                            fill=(255, 255, 255, 255), outline=(130, 195, 235, 255), width=S + 1)
        self.base = img.resize((w, h), Image.LANCZOS)
        self.pad = pad
        # 기준점(꼬리 끝)의 base 안 좌표, 입력칸의 프레임 좌표
        self.base_anchor = (pad + self.bw // 2, pad + bh + self.tail)
        bx, by = self.anchor[0] - self.base_anchor[0], self.anchor[1] - self.base_anchor[1]
        self.input_rect = (bx + ix + f(14), by + iy + f(6), iw - f(28), ih - f(12))

    @staticmethod
    def _clip(m, font, limit):
        d = ImageDraw.Draw(Image.new("L", (1, 1)))
        if d.textlength(m, font=font) <= limit:
            return m
        while m and d.textlength(m + "…", font=font) > limit:
            m = m[:-1]
        return m + "…"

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
            lt = (t * DUR[mode] - p["t0"] * DUR[mode]) / (p["life"])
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
            if alpha < 0.995:
                b = b.copy() if b is self.base else b
                b.putalpha(b.getchannel("A").point(lambda v: int(v * alpha)))
            ax, ay = self.anchor
            frame.alpha_composite(b, (int(ax - self.base_anchor[0] * sx),
                                      int(ay + dy - self.base_anchor[1] * sy)))
        if mode in DUR:
            self._draw_particles(frame, mode, t)
        return frame, in_a
