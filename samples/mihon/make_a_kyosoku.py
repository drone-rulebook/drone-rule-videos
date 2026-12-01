# -*- coding: utf-8 -*-
"""見本A：ショート「教則の実物」型（縦 1080x1920・約30秒）。出力 out/a_kyosoku.mp4 と out/a_kyosoku_sheet.jpg

机に置いた教則のページ（PDF 15／紙面 p.9）をカメラで撮っているような画面。
- 上の黒い帯に太い字幕（白い字・黒いふち）。問題と選択肢も帯の中（紙の上には重ねない）。
- 問題のあいだは紙がピンぼけ → 原文の場面でピントが合い、問題の行へ寄る。
- pdf_find() の行に黄色のマーカーを左から引く。赤ペンの丸。最後は別のメモ用紙に赤ペンで3行。
- 時刻はすべて tts() が返した秒数から組む（本番で声の長さが変わっても、絵と声がずれない）。
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

NAME = "a_kyosoku"
W, H = 1080, 1920
SPK, STYLE, SPEED = "青山龍星", "ノーマル", 1.1
PDF_PAGE, PAPER_NO = 15, 9
SECTION = "教則（第5版）3.1.1(2)4)"
LINE1 = "機体認証の有効期間は、第一種は１年、第二種は３年である。"
LINE2 = "技能証明の有効期間は、一等及び二等ともに３年である。"
RING1 = "第一種は１年"

WHITE = (255, 255, 255)
YELLOW = (255, 214, 0)
RED = (212, 26, 32)
MARK = (255, 228, 30)
BAND = (14, 14, 14)
SAFE_R = 940      # これより右は Shorts のボタン
CAP_CX = 500      # 字幕の中心（右の140pxを避けて少し左）
CAP_MAXW = 860

VOICE = [
    ("q1", "機体認証の有効期間。"),
    ("q2", "第二種は、何年でしょう？"),
    ("c1", "エー、1年。"),
    ("c2", "ビー、3年。"),
    ("c3", "シー、5年。"),
    ("ans", "正解は、ビー、3年です。"),
    ("g1", "教則には、こう書いてあります。"),
    ("g2", "機体認証の有効期間は、第一種は1年、第二種は3年である。"),
    ("x1", "ついでに、技能証明は、一等も二等も3年。"),
    ("x2", "機体認証の第一種1年と、取り違えに注意です。"),
    ("end", "毎日18時、教則の原文で1問です。"),
]


# ---------------- 小さな道具 ----------------
def mat_t(x, y):
    return np.array([[1, 0, x], [0, 1, y], [0, 0, 1]], float)


def mat_s(s):
    return np.array([[s, 0, 0], [0, s, 0], [0, 0, 1]], float)


def mat_r(deg):
    a = math.radians(deg)
    return np.array([[math.cos(a), -math.sin(a), 0], [math.sin(a), math.cos(a), 0], [0, 0, 1]], float)


def persp_data(M):
    """出力の画素 → 入力の座標 の 3x3（射影）から PIL の PERSPECTIVE の8つ"""
    M = M / M[2, 2]
    return (M[0, 0], M[0, 1], M[0, 2], M[1, 0], M[1, 1], M[1, 2], M[2, 0], M[2, 1])


def apply_pts(M, pts):
    p = np.asarray(pts, float)
    q = (M @ np.vstack([p.T, np.ones(len(p))])).T
    return q[:, :2] / q[:, 2:3]


def keystone(k=0.0001, cx=540.0, cy=1150.0):
    """カメラが机を少し手前から見下ろしている感じ（奥＝画面の上が少し小さい）"""
    return mat_t(cx, cy) @ np.array([[1, 0, 0], [0, 1, 0], [0, -k, 1]], float) @ mat_t(-cx, -cy)


def with_alpha(im, a):
    if a >= 0.999:
        return im
    im = im.copy()
    im.putalpha(im.getchannel("A").point(lambda v: int(v * a)))
    return im


def paste_rgba(dst, im, cx, cy, a=1.0, scale=1.0):
    if a <= 0.003:
        return
    if abs(scale - 1) > 0.002:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BICUBIC)
    im = with_alpha(im, a)
    dst.paste(im, (int(round(cx - im.width / 2)), int(round(cy - im.height / 2))), im)


def blit(dst, src, M):
    """src（RGBA）を、src→画面 の行列 M で dst に貼る（見える範囲だけ変形する）"""
    w, h = src.size
    c = apply_pts(M, [(0, 0), (w, 0), (w, h), (0, h)])
    x0, y0 = max(0, int(math.floor(c[:, 0].min()))), max(0, int(math.floor(c[:, 1].min())))
    x1, y1 = min(dst.width, int(math.ceil(c[:, 0].max()))), min(dst.height, int(math.ceil(c[:, 1].max())))
    if x1 <= x0 or y1 <= y0:
        return
    Mi = np.linalg.inv(M) @ mat_t(x0, y0)
    piece = src.transform((x1 - x0, y1 - y0), Image.PERSPECTIVE, persp_data(Mi), Image.BILINEAR, fillcolor=(0, 0, 0, 0))
    dst.paste(piece, (x0, y0), piece)


def draw_stroke(img, pts, width, color, alpha=1.0, ss=3):
    """なめらかな太い線（3倍で描いて縮める）"""
    if len(pts) < 2 or alpha <= 0.003:
        return
    p = np.asarray(pts, float)
    pad = width + 2
    x0, y0 = int(max(0, p[:, 0].min() - pad)), int(max(0, p[:, 1].min() - pad))
    x1, y1 = int(min(img.width, p[:, 0].max() + pad)), int(min(img.height, p[:, 1].max() + pad))
    if x1 <= x0 or y1 <= y0:
        return
    m = Image.new("L", ((x1 - x0) * ss, (y1 - y0) * ss), 0)
    d = ImageDraw.Draw(m)
    q = [((x - x0) * ss, (y - y0) * ss) for x, y in p]
    wd = max(1, int(width * ss))
    d.line(q, fill=255, width=wd, joint="curve")
    r = wd / 2
    for (x, y) in (q[0], q[-1]):
        d.ellipse((x - r, y - r, x + r, y + r), fill=255)
    m = m.reduce(ss)
    if alpha < 0.999:
        m = m.point(lambda v: int(v * alpha))
    img.paste(Image.new("RGB", m.size, color), (x0, y0), m)


def pen_loop(cx, cy, rx, ry, rot=-4.0, seed=1, start=205.0, sweep=395.0, n=110):
    """手で描いた丸（少しゆがみ、描き終わりが始まりを少し越える）"""
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 6.28, 3)
    th = np.radians(start + np.linspace(0, sweep, n))
    k = np.linspace(0, 1, n)
    r = 1 + 0.035 * np.sin(3 * th + ph[0]) + 0.02 * np.sin(5 * th + ph[1]) + 0.06 * k
    x = rx * r * np.cos(th)
    y = ry * r * np.sin(th) * (1 + 0.05 * np.sin(th + ph[2]))
    a = math.radians(rot)
    xr = x * math.cos(a) - y * math.sin(a)
    yr = x * math.sin(a) + y * math.cos(a)
    return np.stack([cx + xr, cy + yr], 1)


def text_block(lines, size, weight="Bold", stroke=None, gap=1.26, align="center"):
    """字幕の画像（白い字に黒いふち）。lines は文字列か [(文, 色), ...] の並び"""
    f = C.font(weight, size)
    sw = stroke if stroke is not None else max(3, round(size * 0.1))
    segs = [[(ln, WHITE)] if isinstance(ln, str) else ln for ln in lines]
    widths = [sum(f.getlength(s) for s, _ in sg) for sg in segs]
    lh = int(size * gap)
    im = Image.new("RGBA", (int(max(widths) + 2 * sw + 8), lh * len(segs) + 2 * sw + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for i, sg in enumerate(segs):
        x = (im.width - widths[i]) / 2 if align == "center" else sw + 4
        y = sw + 4 + lh * (i + 0.5)
        for s, col in sg:
            d.text((x, y), s, font=f, fill=col, anchor="lm", stroke_width=sw, stroke_fill=(0, 0, 0))
            x += f.getlength(s)
    return im


def fit_size(lines, size, maxw, weight="Bold"):
    while size > 54:
        f = C.font(weight, size)
        w = max(sum(f.getlength(s) for s, _ in ([(ln, 0)] if isinstance(ln, str) else ln)) for ln in lines)
        if w + 2 * round(size * 0.1) <= maxw:
            return size
        size -= 2
    return size


def tick_sfx(seed):
    r = C.recorded("tick", 0.45, 0.6)
    if r is not None:
        return r
    n = int(C.SR * 0.07)
    t = np.arange(n) / C.SR
    click = 0.4 * np.sin(2 * np.pi * 2300 * t) * np.exp(-t / 0.007) + 0.25 * np.sin(2 * np.pi * 1150 * t) * np.exp(-t / 0.012)
    tk = C.sfx("tick", seed)
    click[:len(tk)] += 1.6 * tk
    return click.astype(np.float32)


# ---------------- 動画 ----------------
class Video:
    def __init__(self):
        # 声と時刻
        self.V = {k: C.tts(s, speaker=SPK, style=STYLE, speed=SPEED) for k, s in VOICE}
        d = {k: v[1] for k, v in self.V.items()}
        T = {}
        t = 0.30
        T["q1"] = t; t += d["q1"] + 0.06      # 1行目は最初のこまから出しておく（表示は0秒から）
        T["q2"] = t; t += d["q2"] + 0.35
        for k in ("c1", "c2", "c3"):
            T[k] = t; t += d[k] + 0.12
        t += 0.15
        T["count"] = t; t += 3.0
        T["reveal"] = t
        T["ans"] = t + 0.25; t = T["ans"] + d["ans"] + 0.45
        T["trans"] = t
        T["g1"] = t + 0.45; t = T["g1"] + d["g1"] + 0.12
        T["g2"] = t; t += d["g2"] + 0.40
        T["x1"] = t; t += d["x1"] + 0.12
        T["x2"] = t; t += d["x2"] + 0.35
        T["memo"] = t
        T["end"] = t + 0.75
        T["write"] = t + 0.85
        self.WRITE_D, self.WRITE_GAP = 0.62, 0.12
        write_done = T["write"] + 3 * self.WRITE_D + 2 * self.WRITE_GAP
        T["under"] = write_done + 0.1
        T["dur"] = max(T["end"] + d["end"], write_done + 0.55) + 2.1
        # マーカーと赤丸の時刻
        T["m1"], T["m1d"] = T["g2"] + 0.05, min(1.8, max(1.0, 0.55 * d["g2"]))
        T["m2"] = max(T["x1"] + 0.28 * d["x1"], T["x1"] + 0.9)
        T["m2d"] = min(1.6, max(0.9, 0.5 * d["x1"]))
        T["ring"] = T["x2"] + 0.1
        T["g2b"] = T["g2"] + 0.62 * d["g2"]
        self.T, self.d = T, d
        self.dur = T["dur"]

        # 教則のページ（加工しない。段階的に縮めた版を持つ）
        page = C.pdf_page(PDF_PAGE).convert("RGBA")
        self.PW, self.PH = page.size
        self.levels = {1.0: page, 0.5: page.reduce(2), 0.25: page.reduce(4)}
        self.box1 = C.pdf_find(PDF_PAGE, LINE1)
        self.box2 = C.pdf_find(PDF_PAGE, LINE2)
        self.ring_box = C.pdf_find(PDF_PAGE, RING1)[0]
        b1 = self.box1[0]
        u = self.box1 + self.box2
        self.l1c = ((b1[0] + b1[2]) / 2, (b1[1] + b1[3]) / 2)
        self.uc = ((min(b[0] for b in u) + max(b[2] for b in u)) / 2, (min(b[1] for b in u) + max(b[3] for b in u)) / 2)

        self.K = keystone()
        self._make_desk()
        self._make_screen_masks()
        self._make_overlays()
        self._make_memo()

    # ---------- 机 ----------
    def _make_desk(self):
        self.D0 = (-2600.0, -3600.0)
        self.DS = 0.25
        dw, dh = int((5100 - self.D0[0]) * self.DS), int((6600 - self.D0[1]) * self.DS)
        rng = np.random.default_rng(7)

        def noise(sw, sh, size):
            a = rng.standard_normal((sh, sw)).astype(np.float32)
            im = Image.fromarray(((a - a.min()) / (a.max() - a.min()) * 255).astype(np.uint8))
            return np.asarray(im.resize(size, Image.BICUBIC), np.float32) / 255.0

        yy, xx = np.mgrid[0:dh, 0:dw].astype(np.float32)
        ang = math.radians(8)
        v = -xx * math.sin(ang) + yy * math.cos(ang)
        u = xx * math.cos(ang) + yy * math.sin(ang)
        n1 = noise(10, 14, (dw, dh))
        n3 = noise(40, 60, (dw, dh))
        n2 = noise(dw // 70 + 2, dh // 2, (dw, dh))     # 木目の細いすじ
        n4 = noise(dw // 25 + 2, dh // 6, (dw, dh))
        warp = v + 160 * n1 + 45 * n3 + 18 * np.sin(u / 210.0)
        rings = np.sin(warp * 2 * np.pi / 90.0) * 0.6 + np.sin(warp * 2 * np.pi / 31.0 + 1.3) * 0.4
        val = 0.50 + 0.06 * rings + 0.20 * (n2 - 0.5) + 0.12 * (n4 - 0.5) + 0.22 * (n1 - 0.5)
        val = np.clip(val, 0, 1)[..., None]
        dark, light = np.array([40, 29, 22], np.float32), np.array([98, 72, 52], np.float32)
        desk = dark + (light - dark) * val
        # 紙の落ち影（左上から光）
        sh = Image.new("L", (dw, dh), 0)
        px0, py0 = (0 - self.D0[0]) * self.DS, (0 - self.D0[1]) * self.DS
        px1, py1 = (self.PW - self.D0[0]) * self.DS, (self.PH - self.D0[1]) * self.DS
        ImageDraw.Draw(sh).rectangle((px0 + 7, py0 + 11, px1 + 7, py1 + 11), fill=255)
        soft = np.asarray(sh.filter(ImageFilter.GaussianBlur(16)), np.float32) / 255
        sh2 = Image.new("L", (dw, dh), 0)
        ImageDraw.Draw(sh2).rectangle((px0 + 1, py0 + 2, px1 + 1.5, py1 + 2.5), fill=255)
        hard = np.asarray(sh2.filter(ImageFilter.GaussianBlur(2)), np.float32) / 255
        desk *= (1 - 0.55 * soft - 0.35 * hard)[..., None]
        self.desk = Image.fromarray(np.clip(desk, 0, 255).astype(np.uint8))

    def _make_screen_masks(self):
        yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
        r = np.sqrt(((xx - 540) / 760) ** 2 + ((yy - 1100) / 1150) ** 2)
        vig = 1 - 0.30 * np.clip(r - 0.45, 0, 1) ** 1.4
        light = 1.0 - 0.05 * (xx / W) - 0.04 * (yy / H)
        b = np.clip((yy - 1360) / 560, 0, 1)
        bottom = 1 - 0.55 * (b * b * (3 - 2 * b))
        m = np.clip(vig * light * bottom * 0.985, 0, 1)
        self.shade = Image.fromarray((m * 255).astype(np.uint8)).convert("RGB")
        rng = np.random.default_rng(3)
        self.grain = []
        for _ in range(4):
            g = np.clip(128 + rng.normal(0, 2.4, (H // 2, W // 2)), 0, 255).astype(np.uint8)
            g = Image.fromarray(g).resize((W, H), Image.BILINEAR)
            self.grain.append(Image.merge("RGB", (g, g, g)))

    # ---------- 帯の文字 ----------
    def _make_overlays(self):
        T = self.T
        self.q1 = text_block(["機体認証の有効期間"], 88, "Black")
        self.q2 = text_block([[("第二種", YELLOW), ("は何年？", WHITE)]], 106, "Black")
        self.a1 = text_block(["正解は、"], 88, "Black")
        self.a2 = text_block([[("B　3年", YELLOW), ("です。", WHITE)]], 106, "Black")
        self.ch = [text_block([f"{k}　{v}"], 100, "Black", align="left") for k, v in (("A", "1年"), ("B", "3年"), ("C", "5年"))]
        fB = C.font("Black", 100)
        self.chB_w = fB.getlength("B　3年")
        self.digits = {k: text_block([str(k)], 230, "Black", stroke=12) for k in (3, 2, 1)}
        # 原文の場面からの字幕（読み上げの区切りごと、1〜2行）
        chunks = [
            (T["g1"], ["教則には、", "こう書いてあります。"]),
            (T["g2"], ["機体認証の有効期間は、", "第一種は1年、"]),
            (T["g2b"], [[("第二種は3年", YELLOW), ("である。", WHITE)]]),
            (T["x1"], ["ついでに、技能証明は、", [("一等も二等も3年", YELLOW), ("。", WHITE)]]),
            (T["x2"], ["機体認証の第一種1年と、", [("取り違えに注意", YELLOW), ("です。", WHITE)]]),
            (T["end"], ["毎日18時、", "教則の原文で1問です。"]),
        ]
        size = min(fit_size(ls, 80, CAP_MAXW) for _, ls in chunks)
        self.caps = []
        for i, (t0, ls) in enumerate(chunks):
            t1 = chunks[i + 1][0] if i + 1 < len(chunks) else self.dur + 1
            self.caps.append((t0, t1, text_block(ls, size, "Black")))
        self.cap_size = size
        self.section = text_block([SECTION], 32, "Medium", stroke=0, align="left")
        # 小さなクレジット（下のボタンの帯より上、右の140pxより左）
        src = C.KYOSOKU_CREDIT + f"p.{PAPER_NO}"
        f = C.font("Medium", 23)
        lines = [src] if f.getlength(src) <= 880 else [C.KYOSOKU_CREDIT, f"p.{PAPER_NO}"]
        cr = text_block(lines + [C.voice_credit(SPK)], 23, "Medium", stroke=2, gap=1.35, align="left")
        pad = 14   # 紙の字の上でも読めるよう、字のまわりにうすい黒のぼかし
        halo = Image.new("L", (cr.width + 2 * pad, cr.height + 2 * pad), 0)
        halo.paste(cr.getchannel("A"), (pad, pad))
        halo = halo.filter(ImageFilter.MaxFilter(7)).filter(ImageFilter.GaussianBlur(6)).point(lambda v: int(v * 0.72))
        self.credit = Image.new("RGBA", halo.size, (0, 0, 0, 0))
        self.credit.putalpha(halo)
        self.credit.alpha_composite(cr, (pad, pad))

    # ---------- まとめのメモ用紙 ----------
    def _make_memo(self):
        MW, MH = 960, 520
        rng = np.random.default_rng(11)
        base = np.full((MH, MW, 3), 251, np.float32)
        base += rng.normal(0, 1.6, (MH, MW, 1))
        base = Image.fromarray(np.clip(base, 0, 255).astype(np.uint8))
        d = ImageDraw.Draw(base)
        rule_y = [165, 305, 445]
        for y in rule_y:
            d.line((24, y, MW - 24, y), fill=(206, 210, 215), width=2)
        self.memo_base, self.memo_pad = C.paper_shadow(base, radius=20, offset=(0, 12), opacity=120)
        self.MW, self.MH = MW, MH
        size = 60
        f = C.font("Medium", size)
        x_val = 60 + f.getlength("機体認証") + size * 0.55
        specs = [
            [(60, "機体認証"), (x_val, "第一種1年")],
            [(x_val, "第二種3年")],
            [(60, "技能証明"), (60 + f.getlength("技能証明") + size * 0.55, "一等・二等とも3年")],
        ]
        self.memo_lines, self.memo_under = [], []
        for i, sp in enumerate(specs):
            layer = Image.new("RGBA", (MW, MH), (0, 0, 0, 0))
            x_end, x_start = 0, sp[0][0]
            slope = (-0.012, 0.006, -0.008)[i]     # 行ごとに少し右上がり・右下がり
            for j, (x, s) in enumerate(sp):
                x_end, xs3 = self._hand(layer, x, rule_y[i] - 12, s, size, seed=100 + 10 * i + j, slope=slope, x_ref=sp[0][0])
                if "3年" in s:
                    self.memo_under.append((xs3, x_end, rule_y[i] - 12 + slope * (xs3 - sp[0][0]) + 12, slope))
            self.memo_lines.append((layer, x_start - 10, x_end + 10, rule_y[i]))

    def _hand(self, layer, x, baseline, s, size, seed, slope=0.0, x_ref=0.0):
        """赤ペンで書いたような字（1字ずつ大きさ・傾き・高さ・字間を揺らし、少し右に傾ける）"""
        rng = np.random.default_rng(seed)
        sh = math.tan(math.radians(9))
        x3 = None
        for k, ch in enumerate(s):
            if s[k:k + 2] == "3年":
                x3 = x
            sz = int(size * rng.uniform(0.92, 1.08))
            f = C.font("Medium", sz)
            cw = f.getlength(ch)
            tile = Image.new("RGBA", (int(sz * 1.7), int(sz * 1.7)), (0, 0, 0, 0))
            a = int(255 * rng.uniform(0.84, 1.0))
            ImageDraw.Draw(tile).text((tile.width / 2, tile.height / 2), ch, font=f, fill=RED + (a,), anchor="mm",
                                      stroke_width=1, stroke_fill=RED + (a,))
            tile = tile.transform(tile.size, Image.AFFINE, (1, sh, -sh * tile.height / 2, 0, 1, 0), Image.BICUBIC)
            tile = tile.rotate(rng.uniform(-7, 6), resample=Image.BICUBIC)
            cx = x + cw / 2
            cy = baseline + slope * (x - x_ref) - size * 0.42 + rng.uniform(-4.5, 4.5)
            layer.alpha_composite(tile, (int(cx - tile.width / 2), int(cy - tile.height / 2)))
            x += cw * rng.uniform(0.93, 1.02)
        return x, x3

    def memo_image(self, t):
        im = self.memo_base.copy()
        p = self.memo_pad
        for i, (layer, xs, xe, by) in enumerate(self.memo_lines):
            t0 = self.T["write"] + i * (self.WRITE_D + self.WRITE_GAP)
            pr = C.prog(t, t0, self.WRITE_D)
            if pr <= 0:
                continue
            if pr < 1:
                xr = xs + (xe - xs) * pr
                a = np.asarray(layer.getchannel("A"), np.float32)
                xx = np.arange(self.MW, dtype=np.float32)
                m = np.clip((xr - xx) / 22.0, 0, 1)[None, :]
                lay = layer.copy()
                lay.putalpha(Image.fromarray((a * m).astype(np.uint8)))
            else:
                lay = layer
            im.alpha_composite(lay, (p, p))
        # 書き終わったら「3年」に赤ペンで下線
        for j, (x0, x1, y, slope) in enumerate(self.memo_under):
            pr = C.ease_out(C.prog(t, self.T["under"] + 0.22 * j, 0.2))
            if pr > 0:
                xs = np.linspace(x0 - 6, x0 - 6 + (x1 - x0 + 16) * pr, 16)
                ys = y + slope * (xs - x0) + 2.5 * np.sin(xs / 23 + j) + 4 * (xs - x0) / max(1, x1 - x0)
                draw_stroke(im, [(xx + p, yy + p) for xx, yy in zip(xs, ys)], 6, RED, 0.92)
        return im

    # ---------- カメラ ----------
    def _state(self, name, t):
        T = self.T
        if name == "quiz":
            return dict(P=(1240.0, 0.0), S=(512.0, 880.0), z=0.36 * (1 + 0.007 * t), phi=-4.0 + 0.04 * t, blur=7.0)
        if name == "line1":
            u = max(0.0, t - (T["trans"] + 1.1))
            return dict(P=self.l1c, S=(482.0, 862.0), z=0.76 * (1 + 0.008 * u), phi=-1.3, blur=0.0)
        if name == "both":
            u = max(0.0, t - (T["x1"] + 0.9))
            return dict(P=self.uc, S=(486.0, 905.0), z=0.68 * (1 + 0.006 * u), phi=-1.0, blur=0.0)
        if name == "memo":
            u = max(0.0, t - (T["memo"] + 0.85))
            return dict(P=self.uc, S=(486.0, 702.0), z=0.58 * (1 + 0.006 * u), phi=-1.7, blur=0.0)
        raise KeyError(name)

    @staticmethod
    def _lerp(a, b, e):
        out = {}
        for k in a:
            if k == "z":
                out[k] = math.exp(math.log(a[k]) + (math.log(b[k]) - math.log(a[k])) * e)
            elif isinstance(a[k], tuple):
                out[k] = tuple(x + (y - x) * e for x, y in zip(a[k], b[k]))
            else:
                out[k] = a[k] + (b[k] - a[k]) * e
        return out

    def cam(self, t):
        T = self.T
        segs = [("quiz", "line1", T["trans"], 1.1), ("line1", "both", T["x1"], 0.9), ("both", "memo", T["memo"], 0.85)]
        cur = "quiz"
        for a, b, t0, dd in segs:
            if t < t0:
                return self._state(a, t)
            if t < t0 + dd:
                st = self._lerp(self._state(a, t0), self._state(b, t0 + dd), C.ease_in_out((t - t0) / dd))
                if a == "quiz":
                    st["blur"] = 7.0 * (1 - C.ease_in_out(C.prog(t, t0, 0.8)))
                return st
            cur = b
        return self._state(cur, t)

    def cam_matrix(self, st, t, shake=True):
        """ページの座標 → 画面の座標"""
        sx = sy = sr = 0.0
        if shake:   # 手持ちのような小さな揺れ
            sx = 2.2 * math.sin(2 * math.pi * 0.23 * t + 0.7) + 1.2 * math.sin(2 * math.pi * 0.61 * t + 2.1) + 0.5 * math.sin(2 * math.pi * 1.37 * t + 4.0)
            sy = 2.0 * math.sin(2 * math.pi * 0.19 * t + 1.9) + 1.1 * math.sin(2 * math.pi * 0.53 * t + 0.4) + 0.5 * math.sin(2 * math.pi * 1.21 * t + 2.6)
            sr = 0.07 * math.sin(2 * math.pi * 0.17 * t + 1.2) + 0.03 * math.sin(2 * math.pi * 0.47 * t)
        P, S = st["P"], st["S"]
        return self.K @ mat_t(S[0] + sx, S[1] + sy) @ mat_r(st["phi"] + sr) @ mat_s(st["z"]) @ mat_t(-P[0], -P[1])

    # ---------- 紙の上の印 ----------
    def _marker(self, img, M, box, pr, seed):
        x0, y0, x1, y1 = box
        x0 += 3
        xe = x0 + (x1 + 4 - x0) * pr
        if xe - x0 < 4:
            return
        n = max(3, int((xe - x0) / 30))
        xs = np.linspace(x0, xe, n)
        top = y0 - 7 + 2.5 * np.sin(xs / 97 + seed) + 1.3 * np.sin(xs / 31 + 2 * seed)
        bot = y1 + 9 + 2.5 * np.sin(xs / 83 + 3 * seed) + 1.3 * np.sin(xs / 27 + seed)
        sl = 7
        pts = [(x + sl, y) for x, y in zip(xs, top)] + [(x - sl, y) for x, y in zip(xs[::-1], bot[::-1])]
        q = apply_pts(M, pts)
        bx0, by0 = int(max(0, q[:, 0].min() - 2)), int(max(0, q[:, 1].min() - 2))
        bx1, by1 = int(min(img.width, q[:, 0].max() + 3)), int(min(img.height, q[:, 1].max() + 3))
        if bx1 <= bx0 or by1 <= by0:
            return
        m = Image.new("L", (bx1 - bx0, by1 - by0), 0)
        ImageDraw.Draw(m).polygon([(x - bx0, y - by0) for x, y in q], fill=int(255 * 0.9))
        m = np.asarray(m.filter(ImageFilter.GaussianBlur(0.7)), np.float32)[..., None] / 255
        reg = np.asarray(img.crop((bx0, by0, bx1, by1)), np.float32)
        col = np.array(MARK, np.float32) / 255
        out = reg * (1 - m * (1 - col))     # 下の字が透ける（掛け合わせ）
        img.paste(Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)), (bx0, by0))

    def _page_marks(self, img, M, t):
        T = self.T
        pr1 = C.ease_in_out(C.prog(t, T["m1"], T["m1d"]) ** 0.9)
        for b in self.box1:
            self._marker(img, M, b, pr1, 1.3)
        pr2 = C.ease_in_out(C.prog(t, T["m2"], T["m2d"]) ** 0.9)
        for b in self.box2:
            self._marker(img, M, b, pr2, 2.1)
        pr3 = C.ease_out(C.prog(t, T["ring"], 0.55))
        if pr3 > 0:
            x0, y0, x1, y1 = self.ring_box
            loop = pen_loop((x0 + x1) / 2 + 14, (y0 + y1) / 2 + 2, (x1 - x0) / 2 + 26, (y1 - y0) / 2 + 24, rot=-3, seed=5)
            k = max(2, int(len(loop) * pr3))
            sc = math.sqrt(abs(np.linalg.det(M[:2, :2])))
            draw_stroke(img, apply_pts(M, loop[:k]), 13 * sc, RED, 0.92)

    # ---------- 1こま ----------
    def _shoot(self, st, M, t, half):
        if half:
            size, Mo = (W // 2, H // 2), mat_s(0.5) @ M     # 半分の大きさで描いてぼかす
        else:
            size, Mo = (W, H), M
        zeff = st["z"] * (0.5 if half else 1.0)
        inv = np.linalg.inv(Mo)
        Md = mat_s(self.DS) @ mat_t(-self.D0[0], -self.D0[1]) @ inv
        img = self.desk.transform(size, Image.PERSPECTIVE, persp_data(Md), Image.BILINEAR)
        lv = 1.0 if zeff >= 0.65 else (0.5 if zeff >= 0.3 else 0.25)   # 縮めすぎてチラつかないよう、近い大きさの版を使う
        pg = self.levels[lv].transform(size, Image.PERSPECTIVE, persp_data(mat_s(lv) @ inv), Image.BILINEAR, fillcolor=(0, 0, 0, 0))
        img.paste(pg, (0, 0), pg)
        if t >= self.T["m1"]:
            self._page_marks(img, Mo, t)
        if t >= self.T["memo"]:
            self._memo(img, Mo, t)
        if half:
            img = img.filter(ImageFilter.GaussianBlur(max(0.3, st["blur"] / 2))).resize((W, H), Image.BILINEAR)
        return img

    def render_camera(self, t):
        st = self.cam(t)
        M = self.cam_matrix(st, t)
        b = st["blur"]
        if b >= 1.8:
            img = self._shoot(st, M, t, True)
        elif b <= 0.3:
            img = self._shoot(st, M, t, False)
        else:   # ピントが合う途中は、ぼけた絵とくっきりの絵を混ぜて、切り替わりの段差を消す
            img = Image.blend(self._shoot(st, M, t, False), self._shoot(st, M, t, True), (b - 0.3) / 1.5)
        img = ImageChops.multiply(img, self.shade)
        img = ImageChops.add(img, self.grain[int(t * C.FPS) % 4], 1.0, -128)
        return img

    def _memo(self, img, M, t):
        T = self.T
        t_rest = T["memo"] + 0.85
        stR = self._state("memo", t_rest)
        MR = self.cam_matrix(stR, t_rest, shake=False)
        MRi = np.linalg.inv(MR)
        e = C.ease_out(C.prog(t, T["memo"] + 0.2, 0.6))
        if e <= 0:
            return
        sc_target, sc_from = (488.0, 1092.0), (600.0, 2350.0)
        sc = tuple(a + (b - a) * e for a, b in zip(sc_from, sc_target))
        rot_screen = -9.0 + 7.0 * e
        wc = apply_pts(MRi, [sc])[0]
        k = (900.0 / self.MW) / stR["z"]
        p = self.memo_pad
        Mobj = mat_t(wc[0], wc[1]) @ mat_r(rot_screen - stR["phi"]) @ mat_s(k) @ mat_t(-(p + self.MW / 2), -(p + self.MH / 2))
        blit(img, self.memo_image(t), M @ Mobj)

    def band_h(self, t):
        """上の黒い帯：問いの間は 560 → 選択肢で 1000 に広がる → 原文の場面で 560 に戻る"""
        T = self.T
        e1 = C.ease_in_out(C.prog(t, T["c1"] - 0.3, 0.35))
        e2 = C.ease_in_out(C.prog(t, T["trans"] + 0.1, 0.8))
        return 560 + 440 * e1 - 440 * e2

    def overlay(self, img, t):
        T = self.T
        bh = self.band_h(t)
        img.paste(BAND, (0, 0, W, int(round(bh))))
        fade = 1 - C.prog(t, T["trans"], 0.25)
        if fade > 0:
            self._quiz(img, t, fade)
        # 原文の場面からの字幕
        for t0, t1, im in self.caps:
            if t0 <= t < t1:
                a = C.ease_out(C.prog(t, t0, 0.14))
                paste_rgba(img, im, CAP_CX, 345 + 14 * (1 - a), a)
        a = C.prog(t, T["g1"], 0.3)
        if a > 0:
            paste_rgba(img, self.section, 58 + self.section.width / 2, 522, a * 0.9)
        cr = self.credit
        img.paste(cr, (36, 1532 - cr.height), cr)
        return img

    def _quiz(self, img, t, fade):
        T = self.T
        # 問い → 正解
        sw = C.prog(t, T["ans"] - 0.05, 0.15)
        if sw < 1:
            for im, t0, y in ((self.q1, -1.0, 250), (self.q2, T["q2"], 378)):
                a = C.ease_out(C.prog(t, t0, 0.16))
                paste_rgba(img, im, CAP_CX, y + 16 * (1 - a), a * (1 - sw) * fade)
        if sw > 0:
            paste_rgba(img, self.a1, CAP_CX, 250, sw * fade)
            paste_rgba(img, self.a2, CAP_CX, 378, sw * fade)
        # 選択肢
        dim = C.prog(t, T["reveal"] + 0.15, 0.3)
        for i, (im, key, y) in enumerate(zip(self.ch, ("c1", "c2", "c3"), (578, 708, 838))):
            p = C.prog(t, T[key], 0.16)
            if p <= 0:
                continue
            a = (1 - 0.65 * dim if i != 1 else 1.0) * min(1, p * 1.6) * fade
            s = 1 + 0.12 * (1 - C.ease_out(p))
            paste_rgba(img, im, 170 + im.width / 2, y, a, s)
        # 3・2・1
        for i, k in enumerate((3, 2, 1)):
            t0 = T["count"] + i
            if t0 <= t < t0 + 1:
                p = C.prog(t, t0, 0.2)
                cx, cy, r = 782, 708, 122
                ring = [(cx + r * math.cos(a), cy + r * math.sin(a)) for a in np.linspace(-math.pi / 2, 1.5 * math.pi, 90)]
                draw_stroke(img, ring, 9, (90, 90, 90), fade)
                rem = 1 - (t - t0)
                kk = max(2, int(90 * rem))
                draw_stroke(img, ring[:kk], 10, WHITE, fade)
                paste_rgba(img, self.digits[k], cx, cy + 4, min(1, p * 2) * fade, 1 + 0.28 * (1 - C.ease_out(p)))
        # 正解の赤い丸
        p = C.ease_out(C.prog(t, T["reveal"], 0.45))
        if p > 0:
            cx = 170 + 10 + self.chB_w / 2
            loop = pen_loop(cx, 712, self.chB_w / 2 + 62, 80, rot=-5, seed=2)
            k = max(2, int(len(loop) * p))
            draw_stroke(img, loop[:k], 11, RED, 0.95 * fade)

    def frame(self, t):
        img = self.render_camera(t)
        self.overlay(img, t)
        return img

    # ---------- 音 ----------
    def audio(self, path):
        T = self.T
        tr = C.Track()
        for k, _ in VOICE:
            tr.add(T[k], self.V[k][0])
        tr.add(T["q1"] - 0.05, C.sfx("pop", 1), 0.9)
        tr.add(T["q2"] - 0.03, C.sfx("pop", 2), 0.7)
        for i, k in enumerate(("c1", "c2", "c3")):
            tr.add(T[k] - 0.02, C.sfx("pop", 3 + i), 0.8)
        for i in range(3):
            tr.add(T["count"] + i, tick_sfx(10 + i), 1.0)
        tr.add(T["reveal"], C.sfx("marker", 21), 1.3)     # 赤ペンで丸
        tr.add(T["reveal"] + 0.12, C.sfx("ding"), 1.0)
        tr.add(T["trans"] + 0.05, C.sfx("whoosh", 4), 0.7)
        for key, dk, sd in (("m1", "m1d", 30), ("m2", "m2d", 40)):
            n = max(1, int(math.ceil(T[dk] / 0.4)))
            for j in range(n):
                tr.add(T[key] + j * 0.4, C.sfx("marker", sd + j), 1.0)
        tr.add(T["ring"], C.sfx("marker", 51), 1.2)
        tr.add(T["memo"] + 0.2, C.sfx("paper", 6), 1.4)
        for i in range(3):
            t0 = T["write"] + i * (self.WRITE_D + self.WRITE_GAP)
            tr.add(t0, C.sfx("marker", 60 + i), 0.8)
            tr.add(t0 + 0.3, C.sfx("marker", 70 + i), 0.6)
        tr.add(T["under"], C.sfx("marker", 80), 0.7)
        tr.add(T["under"] + 0.22, C.sfx("marker", 81), 0.7)
        return tr.render(self.dur, path)

    def sheet_times(self):
        T, d = self.T, self.d
        return [
            (T["q2"] + d["q2"] * 0.7, "問い"),
            (T["count"] + 1.3, "3・2・1"),
            (T["ans"] + d["ans"] * 0.6, "正解"),
            (T["trans"] + 0.55, "寄る"),
            (T["m1"] + T["m1d"] + 0.3, "原文マーカー"),
            (T["ring"] + 0.9, "ついで"),
            (self.dur - 0.5, "まとめ"),
        ]


def main():
    v = Video()
    T = v.T
    print(f"長さ {v.dur:.2f}秒  " + "  ".join(f"{k}={T[k]:.2f}" for k in ("q1", "count", "reveal", "trans", "g2", "x1", "memo", "end")))
    out = os.path.join(C.OUT, NAME + ".mp4")
    sheet = os.path.join(C.OUT, NAME + "_sheet.jpg")
    C.contact_sheet(v.frame, v.sheet_times(), sheet)
    silent = os.path.join(C.OUT, NAME + "_noaudio.mp4")
    wav = os.path.join(C.OUT, NAME + ".wav")
    C.encode(v.frame, v.dur, (W, H), silent)
    v.audio(wav)
    C.mux(silent, wav, out)
    for p in (silent, wav):
        if os.path.exists(p):
            os.remove(p)
    print("できました：", out, sheet)


if __name__ == "__main__":
    main()
