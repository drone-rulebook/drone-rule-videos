# -*- coding: utf-8 -*-
"""見本D：ショート「ドット絵のゲーム」型（縦 1080x1920・約30秒）。出力名 d_dot。

anime-douga スキルのテイスト1（レトロゲーム）：
- 270x480 の小さい画面に16色で描き、最近傍で4倍に拡大（1080x1920）
- 日本語は 540x960 の層に、なめらか処理なし（fontmode "1"）で描いて2倍に拡大
- 会話ウィンドウ（黒い箱に白の二重線）に1文字ずつ・読み終わりに ▼ 点滅
- コマンド選択の ▶、STAGE 表示、黒いブロックの場面転換、矩形波などの合成効果音
声：VOICEVOX 白上虎太郎（ふつう・speed 1.1）。時刻はすべて tts() が返した秒数から組む。
文は SCRIPTS.md「D.」のものだけを使う。

手元で絵だけ見る：D_PREVIEW="1.5,7.0" D_PREVIEW_DIR=<フォルダ> python3 make_d_dot.py
"""
import math
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

NAME = "d_dot"
W, H = 1080, 1920
CW, CH = 270, 480          # ドットの画面（4倍に拡大）
SC = W // CW
TW, TH = CW * 2, CH * 2    # 文字の層（2倍に拡大）
FPS = C.FPS
SR = C.SR
VOICE = dict(speaker="白上虎太郎", style="ふつう", speed=1.1)

# ---------------- 16色 ----------------
PAL = {
    "k": (14, 14, 30),      # 黒（ふち・ウィンドウ）
    "n": (30, 38, 92),      # 紺（夜空）
    "b": (46, 98, 212),     # 青
    "s": (98, 158, 250),    # 空
    "S": (170, 210, 255),   # 明るい空
    "w": (250, 250, 250),   # 白
    "l": (194, 200, 214),   # 明るい灰
    "g": (122, 130, 150),   # 灰
    "d": (66, 70, 90),      # 暗い灰
    "r": (230, 54, 54),     # 赤
    "o": (250, 144, 38),    # 橙
    "y": (252, 222, 66),    # 黄
    "G": (66, 186, 82),     # 緑
    "D": (28, 110, 58),     # 深緑
    "B": (152, 88, 46),     # 茶（れんが）
    "c": (82, 216, 234),    # 水色
}


def P(ch, a=255):
    return PAL[ch] + (a,)


# ---------------- ドットの文字（5x7、英数字だけ） ----------------
PF = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".###.", "#...#", "#....", "#....", "#....", "#...#", ".###."],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".###.", "#...#", "#....", "#.###", "#...#", "#...#", ".####"],
    "L": ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    "P": ["####.", "#...#", "#...#", "####.", "#....", "#....", "#...."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "S": [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    "T": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "0": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", ".###."],
    "g": [".....", ".....", ".####", "#...#", "#...#", ".####", "....#", "....#", ".###."],
    "?": [".###.", "#...#", "....#", "...#.", "..#..", ".....", "..#.."],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    " ": ["....."] * 7,
}


def ptext_w(s, sc):
    return (len(s) * 6 - 1) * sc


def ptext(d, x, y, s, sc, col, shadow=None):
    """ドットの文字を描く（shadow は右下1ドットの影の色）"""
    if shadow:
        ptext(d, x + sc // 2 + 1, y + sc // 2 + 1, s, sc, shadow)
    for i, ch in enumerate(s):
        g = PF[ch]
        for ry, row in enumerate(g):
            for cx, v in enumerate(row):
                if v == "#":
                    x0 = x + (i * 6 + cx) * sc
                    y0 = y + ry * sc
                    d.rectangle([x0, y0, x0 + sc - 1, y0 + sc - 1], fill=PAL[col])


# ---------------- 主役のドローン（設計図は1つだけ。全場面で使い回す） ----------------
def _half(*segs):
    """左半分（32字）を (文字, 数) の並びで書く"""
    s = "".join(ch * n for ch, n in segs)
    assert len(s) == 32, (s, len(s))
    return s


# 左半分だけを書き、右は鏡に映して作る（64x20）
_L = [
    _half((".", 32)),                                                             # 0 プロペラ（動きは別に描く）
    _half((".", 8), ("k", 3), (".", 21)),                                         # 1 ハブ
    _half((".", 6), ("k", 1), ("l", 5), ("k", 1), (".", 11), ("k", 8)),           # 2 モーター上・ドーム上
    _half((".", 6), ("k", 1), ("w", 1), ("l", 3), ("g", 1), ("k", 1), (".", 9), ("k", 2), ("w", 8)),
    _half((".", 6), ("k", 1), ("d", 5), ("k", 1), (".", 7), ("k", 2), ("w", 10)),
    _half((".", 4), ("k", 16), ("w", 12)),                                        # 5 アーム上
    _half((".", 4), ("k", 1), ("l", 13), ("k", 1), ("l", 1), ("w", 12)),          # 6 アーム
    _half((".", 4), ("k", 1), ("g", 13), ("k", 1), ("o", 13)),                    # 7 アーム・橙の帯
    _half((".", 4), ("k", 15), ("o", 13)),                                        # 8 アーム下・橙の帯
    _half((".", 18), ("k", 1), ("l", 1), ("w", 8), ("k", 4)),                     # 9 レンズ上
    _half((".", 18), ("k", 1), ("l", 1), ("w", 7), ("k", 1), ("b", 4)),
    _half((".", 18), ("k", 1), ("l", 1), ("w", 6), ("k", 1), ("b", 3), ("n", 2)),
    _half((".", 18), ("k", 1), ("l", 1), ("w", 6), ("k", 1), ("b", 3), ("n", 2)),
    _half((".", 18), ("k", 1), ("l", 1), ("w", 7), ("k", 1), ("b", 4)),
    _half((".", 18), ("k", 1), ("l", 9), ("k", 4)),                               # 14 レンズ下
    _half((".", 19), ("k", 13)),                                                  # 15 腹
    _half((".", 22), ("k", 1), (".", 9)),                                         # 16 脚
    _half((".", 21), ("k", 1), (".", 10)),
    _half((".", 20), ("k", 1), (".", 11)),
    _half((".", 15), ("k", 9), (".", 8)),                                         # 19 足
]
DRONE_MAP = [r + r[::-1] for r in _L]
# 左右で違う所：レンズの光
DRONE_MAP[10] = DRONE_MAP[10][:29] + "c" + DRONE_MAP[10][30:]
DRONE_MAP[11] = DRONE_MAP[11][:28] + "c" + DRONE_MAP[11][29:]
DW, DH = 64, 20
MOTORS = (9, 54)


def _map_img(rows):
    h = len(rows)
    w = max(len(r) for r in rows)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    px = im.load()
    for y, r in enumerate(rows):
        for x, ch in enumerate(r):
            if ch != ".":
                px[x, y] = P(ch)
    return im


def _drone_variants():
    out = {}
    base = _map_img(DRONE_MAP)
    for blade in (0, 1):
        for led in (0, 1):
            im = base.copy()
            px = im.load()
            for cx in MOTORS:
                if blade == 0:   # 長い羽
                    for x in range(cx - 9, cx + 10):
                        px[x, 0] = P("d")
                    for x in (cx - 9, cx - 8, cx + 8, cx + 9):
                        px[x, 0] = P("g")
                else:            # 回って短く見える羽
                    for x in range(cx - 4, cx + 5):
                        px[x, 0] = P("g")
                    for x in (cx - 9, cx - 7, cx + 7, cx + 9):
                        px[x, 0] = P("l")
            if led:
                px[5, 7] = P("r"); px[58, 7] = P("G")
            out[(blade, led)] = im
    return out


DRONE = _drone_variants()


def draw_drone(img, x, y, t):
    blade = int(t * FPS) % 2
    led = int(t * 2.2) % 2
    img.paste(DRONE[(blade, led)], (int(x), int(y)), DRONE[(blade, led)])


def bob(t, amp=2, per=1.1):
    return int(round(amp * math.sin(2 * math.pi * t / per)))


# ---------------- 小物（手続きで描く） ----------------
def draw_battery(d, x, y):
    """バッテリー（32x15）"""
    k, dd, g, G, l = PAL["k"], PAL["d"], PAL["g"], PAL["G"], PAL["l"]
    d.rectangle([x, y, x + 28, y + 14], fill=k)
    d.rectangle([x + 1, y + 1, x + 27, y + 13], fill=dd)
    d.rectangle([x + 1, y + 1, x + 27, y + 2], fill=g)
    d.line([x + 1, y + 1, x + 27, y + 1], fill=l)
    for i in range(3):
        d.rectangle([x + 4 + i * 8, y + 5, x + 9 + i * 8, y + 10], fill=G)
    d.rectangle([x + 29, y + 4, x + 31, y + 10], fill=k)
    d.rectangle([x + 29, y + 5, x + 30, y + 9], fill=g)


def draw_accessory(d, x, y):
    """取り外せる付属品（26x20。具体的な品物に見えない、留め具つきの小箱）"""
    k, l, w, yy, g = PAL["k"], PAL["l"], PAL["w"], PAL["y"], PAL["g"]
    d.rectangle([x + 7, y, x + 18, y + 1], fill=k)
    d.rectangle([x + 7, y, x + 8, y + 5], fill=k)
    d.rectangle([x + 17, y, x + 18, y + 5], fill=k)
    d.rectangle([x, y + 5, x + 25, y + 19], fill=k)
    d.rectangle([x + 1, y + 6, x + 24, y + 18], fill=l)
    d.rectangle([x + 1, y + 6, x + 24, y + 7], fill=w)
    for i in range(3):
        d.line([x + 4, y + 10 + i * 3, x + 10, y + 10 + i * 3], fill=g)
    d.rectangle([x + 14, y + 9, x + 22, y + 17], fill=k)
    d.rectangle([x + 15, y + 10, x + 21, y + 16], fill=yy)
    d.rectangle([x + 16, y + 11, x + 17, y + 12], fill=w)


def draw_cross(d, x, y, s=26):
    """赤い ✕（ふちつき）"""
    for off, col in ((2, PAL["k"]), (0, PAL["r"])):
        for i in range(s):
            for j in range(-2 - off // 2, 3 + off // 2):
                for (px, py) in ((x + i, y + i + j), (x + s - 1 - i, y + i + j)):
                    d.point((px, py), fill=col)


def draw_wall(d, x, top, w, ground):
    """100g のかべ（れんが）。ground より下には描かない"""
    if top >= ground:
        return
    k, B, o, dd, l, g = PAL["k"], PAL["B"], PAL["o"], PAL["d"], PAL["l"], PAL["g"]
    d.rectangle([x, top, x + w - 1, ground - 1], fill=k)
    bh, bw = 7, 14
    for row, yy in enumerate(range(top + 4, ground, bh)):
        off = 0 if row % 2 == 0 else bw // 2
        for xx in range(x - off, x + w, bw):
            x0, x1 = max(x + 1, xx + 1), min(x + w - 2, xx + bw - 1)
            y0, y1 = yy + 1, min(ground - 1, yy + bh - 1)
            if x1 >= x0 and y1 >= y0:
                d.rectangle([x0, y0, x1, y1], fill=B)
                d.line([x0, y0, x1, y0], fill=o)
    d.rectangle([x - 2, top, x + w + 1, top + 4], fill=k)
    d.rectangle([x - 1, top + 1, x + w, top + 3], fill=g)
    d.line([x - 1, top + 1, x + w, top + 1], fill=l)
    # 看板「100g」
    pw = ptext_w("100g", 2) + 8
    px0 = x + (w - pw) // 2
    py0 = top + 12
    if py0 + 26 < ground:
        d.rectangle([px0, py0, px0 + pw - 1, py0 + 25], fill=k)
        d.rectangle([px0 + 1, py0 + 1, px0 + pw - 2, py0 + 24], fill=PAL["w"])
        ptext(d, px0 + 4, py0 + 4, "100g", 2, "k")


def draw_sparkle(d, x, y, big, col="y"):
    c = PAL[col]
    w = PAL["w"]
    if big:
        d.rectangle([x - 4, y, x + 4, y], fill=c)
        d.rectangle([x, y - 4, x, y + 4], fill=c)
        d.rectangle([x - 1, y - 1, x + 1, y + 1], fill=c)
        d.point((x, y), fill=w)
    else:
        d.rectangle([x - 2, y, x + 2, y], fill=c)
        d.rectangle([x, y - 2, x, y + 2], fill=c)
        d.point((x, y), fill=w)


def draw_window(d, x0, y0, x1, y1):
    """黒い箱に白の二重線（角は1ドット落とす）"""
    k, w = PAL["k"], PAL["w"]
    d.rectangle([x0, y0, x1, y1], fill=k)
    if y1 - y0 < 8:
        d.rectangle([x0 + 1, y0, x1 - 1, y1], outline=w)
        return
    d.rectangle([x0 + 1, y0 + 1, x1 - 1, y1 - 1], outline=w)
    d.rectangle([x0 + 3, y0 + 3, x1 - 3, y1 - 3], outline=w)
    for (px, py) in ((x0 + 1, y0 + 1), (x1 - 1, y0 + 1), (x0 + 1, y1 - 1), (x1 - 1, y1 - 1)):
        d.point((px, py), fill=k)


def draw_down_tri(d, x, y):     # ▼（7x4）
    for i, wdt in enumerate((7, 5, 3, 1)):
        o = (7 - wdt) // 2
        d.line([x + o, y + i, x + o + wdt - 1, y + i], fill=PAL["w"])


def draw_cursor(d, x, y, col="w"):   # ▶（6x11）
    for i, h in enumerate((11, 9, 7, 5, 3, 1)):
        o = (11 - h) // 2
        d.line([x + i, y + o, x + i, y + o + h - 1], fill=PAL[col])


# ---------------- 背景 ----------------
VP_Y0, VP_Y1 = 46, 288          # 遊ぶ画面（ビューポート）の上下
VPH = VP_Y1 - VP_Y0
GROUND = 204                    # ビューポート内の地面の高さ


def _cloud(w, h, seed):
    rng = np.random.default_rng(seed)
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    blobs = [(w * 0.3, h * 0.62, h * 0.42), (w * 0.55, h * 0.45, h * 0.5), (w * 0.78, h * 0.65, h * 0.36)]
    for (cx, cy, r) in blobs:
        r2 = r + rng.uniform(-1, 1)
        d.ellipse([cx - r2 * 1.25, cy - r2, cx + r2 * 1.25, cy + r2], fill=P("w"))
    d.rectangle([w * 0.18, h * 0.78, w * 0.9, h - 1], fill=P("w"))
    px = im.load()
    for y in range(h):          # 下の影
        for x in range(w):
            if px[x, y][3] and y > h * 0.72:
                px[x, y] = P("S")
    return im


CLOUDS = [(_cloud(46, 18, 1), 30, 22, 2.2), (_cloud(34, 14, 2), 160, 60, 3.4), (_cloud(56, 20, 3), 96, 118, 2.8)]


def draw_day(vp, t):
    d = ImageDraw.Draw(vp)
    d.rectangle([0, 0, CW, VPH], fill=PAL["s"])
    d.rectangle([0, 120, CW, VPH], fill=PAL["S"])
    for y in range(112, 120):   # ディザで空の色を変える
        for x in range((y % 2), CW, 2):
            d.point((x, y), fill=PAL["S"])
    for (im, x0, y0, spd) in CLOUDS:
        span = CW + im.width + 20
        x = int((x0 - t * spd) % span) - im.width
        vp.paste(im, (x, y0), im)
    # 遠くの丘
    for x in range(CW):
        h = int(14 + 7 * math.sin(x * 0.045) + 4 * math.sin(x * 0.13 + 1.3))
        d.line([x, GROUND - h, x, GROUND], fill=PAL["D"])
    # 地面
    d.rectangle([0, GROUND, CW, VPH], fill=PAL["B"])
    d.rectangle([0, GROUND, CW, GROUND + 4], fill=PAL["G"])
    d.line([0, GROUND, CW, GROUND], fill=PAL["w"] if False else PAL["G"])
    for x in range(0, CW, 6):
        d.point((x + 2, GROUND - 1), fill=PAL["G"])
        d.point((x, GROUND + 5), fill=PAL["D"])
    for x in range(3, CW, 11):
        for y in range(GROUND + 10, VPH, 9):
            d.point((x + (y % 4), y), fill=PAL["o"])


_srng = np.random.default_rng(7)
STARS = [(int(_srng.integers(0, CW)), int(_srng.integers(54, 330)), int(_srng.integers(0, 3))) for _ in range(46)]


def draw_night(cv, t):
    d = ImageDraw.Draw(cv)
    d.rectangle([0, 0, CW, CH], fill=PAL["n"])
    d.rectangle([0, 0, CW, 40], fill=PAL["k"])
    for y in range(40, 52):
        for x in range((y % 2), CW, 2):
            d.point((x, y), fill=PAL["k"])
    for i, (x, y, p) in enumerate(STARS):
        on = (int(t * 3 + i * 0.7) % 4) != 0
        if on:
            d.point((x, y), fill=PAL["w"] if p else PAL["y"])
            if p == 2 and (int(t * 3 + i) % 3 == 0):
                d.point((x - 1, y), fill=PAL["l"]); d.point((x + 1, y), fill=PAL["l"])
    # 街と丘のシルエット
    rng = np.random.default_rng(3)
    x = 0
    while x < CW:
        bw = int(rng.integers(10, 22)); bh = int(rng.integers(18, 52))
        d.rectangle([x, 360 - bh, x + bw - 2, CH], fill=PAL["k"])
        for wy in range(360 - bh + 4, 356, 6):
            for wx in range(x + 2, x + bw - 4, 4):
                if rng.random() < 0.35:
                    d.point((wx, wy), fill=PAL["y"])
        x += bw
    d.rectangle([0, 360, CW, CH], fill=PAL["k"])
    d.rectangle([0, 362, CW, 364], fill=PAL["D"])


# ---------------- 文字（2倍の層・なめらか処理なし） ----------------
def ttext(td, xy, s, size, fill="w", stroke=0, sfill="k", anchor="la", weight="Bold"):
    td.text(xy, s, font=C.font(weight, size), fill=P(fill), anchor=anchor,
            stroke_width=stroke, stroke_fill=P(sfill))


# ---------------- 台本（SCRIPTS.md「D.」の文だけ） ----------------
SAY = {
    "q": "100グラムの判定に使う重量に、入らないのは、どれ？",
    "a": "正解は、シー。バッテリー以外の、取り外せる付属品です。",
    "e1": "重量は、本体とバッテリーの合計。",
    "e2": "バッテリー以外の取り外せる付属品は含まない。",
    "e3": "100グラム未満は『模型航空機』になる。",
}
SHOW = {   # ウィンドウに出す文（1行13字まで）
    "q": "100グラムの判定に使う\n『重量』に入らないのは\nどれ？",
    "a": "正解は、C。\nバッテリー以外の\n取り外せる付属品です。",
    "e1": "重量は、本体と\nバッテリーの合計。",
    "e2": "バッテリー以外の\n取り外せる付属品は\n含まない。",
    "e3": "100グラム未満は\n『模型航空機』になる。",
}
CHOICES = [("A", "本体"), ("B", "バッテリー"), ("C", "バッテリー以外の\n取り外せる付属品")]
STAGE_TITLE = "100グラムのかべ"
SECTION = "教則（第5版）3.1.1(1)"
CREDIT_SRC = C.KYOSOKU_CREDIT + " p.7"
CREDIT_VOICE = C.voice_credit("白上虎太郎")


def build():
    """声を作り、その秒数から全部の時刻を組む"""
    V = {k: C.tts(s, **VOICE) for k, s in SAY.items()}
    D = {k: v[1] for k, v in V.items()}
    T = {}
    T["press"] = 2.1                      # PRESS START を押す
    T["tr1"] = 2.8                        # 黒いブロックで場面転換
    T["play"] = T["tr1"] + 0.42           # 遊ぶ画面へ
    T["banner0"], T["banner1"] = T["play"] + 0.55, T["play"] + 2.55
    T["msg"] = T["banner1"] + 0.1         # 会話ウィンドウが開く
    T["q"] = T["msg"] + 0.25
    T["cmd"] = T["q"] + D["q"] + 0.3      # コマンドの窓
    moves = [0.0, 0.8, 1.6, 2.3, 2.8]     # ▶ A→B→C→B→C
    T["moves"] = [T["cmd"] + m for m in moves]
    T["sel"] = T["cmd"] + 3.4             # 決定
    T["get"] = T["sel"] + 0.45            # 正解（アイテム取得音）
    T["a"] = T["get"] + 0.15
    T["e1"] = T["a"] + D["a"] + 0.45
    T["e2"] = T["e1"] + D["e1"] + 0.35
    T["e3"] = T["e2"] + D["e2"] + 0.35
    T["tr2"] = T["e3"] + D["e3"] + 0.9
    T["clear"] = T["tr2"] + 0.42
    T["end"] = T["clear"] + 4.8
    pages = []
    for k in ("q", "a", "e1", "e2", "e3"):
        pages.append(dict(key=k, t0=T[k], text=SHOW[k], tdur=max(0.6, D[k] * 0.85)))
    return V, D, T, pages


V, D, T, PAGES = build()
TR = [(T["tr1"], 0.42, 0.42), (T["tr2"], 0.42, 0.42)]   # (閉じ始め, 閉じる秒, 開く秒)


def page_at(t):
    cur = None
    for p in PAGES:
        if p["t0"] <= t:
            cur = p
    return cur


def nchars(s):
    return len(s.replace("\n", ""))


def cursor_at(t):
    idx = 0
    for i, tm in enumerate(T["moves"]):
        if t >= tm:
            idx = [0, 1, 2, 1, 2][i]
    return idx


# ---------------- 場面ごとの絵 ----------------
def scene_title(cv, td, t):
    d = ImageDraw.Draw(cv)
    draw_night(cv, t)
    # ロゴの箱が上から落ちてくる
    p = C.ease_out(C.prog(t, 0.05, 0.45))
    dy = int(round(-150 * (1 - p)))
    bx0, by0, bx1, by1 = 20, 74 + dy, 218, 180 + dy
    draw_window(d, bx0, by0, bx1, by1)
    d.rectangle([bx0 + 5, by0 + 5, bx1 - 5, by1 - 5], fill=PAL["n"])
    ttext(td, ((bx0 + bx1), (by0 + 12) * 2), "ドローン", 62, "y", 4, "k", "ma", "Black")
    ttext(td, ((bx0 + bx1), (by0 + 56) * 2), "検定クエスト", 52, "w", 4, "k", "ma", "Black")
    # ドローンが左から飛んでくる
    q = C.ease_out(C.prog(t, 0.35, 0.9))
    x = int(round(-70 + (87 + 70) * q))
    draw_drone(cv, x, 204 + bob(t), t)
    # PRESS START
    show = False
    if 1.0 <= t < T["press"]:
        show = int((t - 1.0) / 0.45) % 2 == 0
    elif t >= T["press"]:
        show = int((t - T["press"]) / 0.07) % 2 == 0
    if show:
        s = "PRESS START"
        ptext(d, 119 - ptext_w(s, 2) // 2, 262, s, 2, "w", shadow="k")


def hud(cv, td, t):
    d = ImageDraw.Draw(cv)
    ptext(d, 8, 26, "STAGE 1", 2, "w")
    ttext(td, ((8 + ptext_w("STAGE 1", 2) + 8) * 2, 26 * 2 - 3), STAGE_TITLE, 26, "y")


def scene_play(cv, td, t, fin):
    d = ImageDraw.Draw(cv)
    hud(cv, td, t)
    vp = Image.new("RGB", (CW, VPH), PAL["s"])
    vd = ImageDraw.Draw(vp)
    draw_day(vp, t)
    V0 = VP_Y0
    labels = []        # (x, y[vp], 文, 大きさ, 色)

    # --- かべ（問いの間と e3）。地面にもぐる／せり上がる ---
    wall_x, wall_w, wall_top = 150, 60, 92
    if t < T["e1"]:
        sink = 0
    elif t < T["e3"]:
        sink = int(round((GROUND - wall_top) * C.ease_in_out(C.prog(t, T["e1"], 0.35))))
    else:
        sink = int(round((GROUND - wall_top) * (1 - C.ease_out(C.prog(t, T["e3"], 0.35)))))
    draw_wall(vd, wall_x, wall_top + sink, wall_w, GROUND)
    # 地面を描き直して、もぐったかべを隠す
    vd.rectangle([wall_x - 3, GROUND, wall_x + wall_w + 3, GROUND + 4], fill=PAL["G"])

    # --- ドローンの位置 ---
    enter = C.ease_out(C.prog(t, T["play"] + 0.1, 0.9))
    qx, qy = int(round(-70 + (22 + 70) * enter)), 66
    if t < T["e1"]:
        dx, dy = qx, qy
        hop = C.prog(t, T["get"], 0.4)
        if 0 < hop < 1:
            dy -= int(round(8 * math.sin(math.pi * hop)))
    elif t < T["e3"]:
        m = C.ease_out(C.prog(t, T["e1"], 0.35))
        dx, dy = int(round(22 + (6 - 22) * m)), int(round(66 + (100 - 66) * m))
    else:
        m = C.ease_out(C.prog(t, T["e3"], 0.35))
        dx, dy = int(round(6 + (22 - 6) * m)), int(round(100 + (104 - 100) * m))
    draw_drone(vp, dx, dy + bob(t), t)

    # --- 考え中の「？」 ---
    if T["cmd"] <= t < T["sel"]:
        bx, by = dx + 52, dy - 24 + bob(t)
        vd.rectangle([bx, by, bx + 15, by + 18], fill=PAL["k"])
        vd.rectangle([bx + 1, by + 1, bx + 14, by + 17], fill=PAL["w"])
        vd.rectangle([bx + 1, by + 19, bx + 4, by + 19], fill=PAL["k"])
        vd.rectangle([bx + 1, by + 20, bx + 2, by + 20], fill=PAL["k"])
        if int(t / 0.35) % 2 == 0:
            ptext(vd, bx + 3, by + 2, "?", 2, "k")
    # --- 正解のきらきら ---
    if T["get"] <= t < T["get"] + 1.4:
        k = int((t - T["get"]) / 0.12)
        pts = [(-6, -6), (68, -4), (-10, 14), (72, 16), (30, -14), (44, 26)]
        for i, (sx, sy) in enumerate(pts):
            if (k + i) % 3 != 0:
                draw_sparkle(vd, dx + sx, dy + sy + bob(t), (k + i) % 2 == 0, "y" if i % 2 else "c")

    # --- 解説の図 ---
    if T["e1"] <= t < T["e3"]:
        e1 = T["e1"]
        if t >= e1 + 0.2:
            labels.append((38, 124, "本体", 26, "w"))
        if t >= e1 + D["e1"] * 0.4:
            o = -4 if t < e1 + D["e1"] * 0.4 + 0.1 else 0
            vd.rectangle([74, 109 + o, 82, 110 + o], fill=PAL["k"])
            vd.rectangle([77, 106 + o, 78, 113 + o], fill=PAL["k"])
            draw_battery(vd, 88, 103 + o)
            labels.append((104, 124, "バッテリー", 26, "w"))
        if t >= e1 + D["e1"] * 0.75:
            yb = 88
            vd.rectangle([4, yb, 122, yb + 1], fill=PAL["y"])
            vd.rectangle([4, yb, 5, yb + 7], fill=PAL["y"])
            vd.rectangle([121, yb, 122, yb + 7], fill=PAL["y"])
            vd.rectangle([62, yb - 5, 63, yb], fill=PAL["y"])
            labels.append((63, 54, "重量", 34, "y"))
    if T["e2"] <= t < T["e3"]:
        o = -4 if t < T["e2"] + 0.1 else 0
        draw_accessory(vd, 172, 98 + o)
        labels.append((185, 124, "取り外せる", 24, "w"))
        labels.append((185, 139, "付属品", 24, "w"))
        tx = T["e2"] + D["e2"] * 0.62
        if t >= tx and (t >= tx + 0.45 or int((t - tx) / 0.08) % 2 == 0):
            draw_cross(vd, 171, 93, 28)
    if t >= T["e3"]:
        if t >= T["e3"] + 0.3:
            labels.append((54, 128, "100g未満", 26, "w"))
        tb = T["e3"] + D["e3"] * 0.5
        if t >= tb:
            o = -4 if t < tb + 0.1 else 0
            bx0, bx1, by0 = 12, 96, 64 + o
            vd.rectangle([bx0, by0, bx1, by0 + 22], fill=PAL["k"])
            vd.rectangle([bx0 + 1, by0 + 1, bx1 - 1, by0 + 21], fill=PAL["y"])
            vd.rectangle([52, by0 + 23, 56, by0 + 24], fill=PAL["k"])
            vd.rectangle([53, by0 + 23, 55, by0 + 23], fill=PAL["y"])
            labels.append((54, by0 + 4, "模型航空機", 28, "k_on_y"))

    cv.paste(vp, (0, V0))
    for (x, y, s, size, col) in labels:
        if col == "k_on_y":
            ttext(td, (x * 2, (V0 + y) * 2 - 2), s, size, "k", 0, anchor="ma")
        else:
            ttext(td, (x * 2, (V0 + y) * 2), s, size, col, 3, "k", "ma")

    # --- ステージの帯（STAGE 1） ---
    if T["banner0"] <= t < T["banner1"] + 0.15:
        op = C.prog(t, T["banner0"], 0.15)
        cl = 1 - C.prog(t, T["banner1"], 0.15)
        hh = int(round(36 * min(op, cl)))
        cy = V0 + 90
        if hh > 0:
            d.rectangle([0, cy - hh, CW, cy + hh], fill=PAL["k"])
            d.line([0, cy - hh, CW, cy - hh], fill=PAL["w"])
            d.line([0, cy + hh, CW, cy + hh], fill=PAL["w"])
        if hh >= 36:
            ptext(d, 119 - ptext_w("STAGE 1", 3) // 2, cy - 27, "STAGE 1", 3, "w", shadow="d")
            ttext(td, (119 * 2, (cy + 3) * 2), STAGE_TITLE, 38, "y", 0, anchor="ma")

    # --- コマンドの窓（A/B/C） ---
    close_t = T["e1"] - 0.15
    if T["cmd"] <= t < close_t + 0.12:
        x0, y0, x1, y1 = 6, 190, 232, 288
        op = C.prog(t, T["cmd"], 0.12)
        cl = 1 - C.prog(t, close_t, 0.12)
        f = min(op, cl)
        if f < 1:
            mid = (y0 + y1) // 2
            hh = int((y1 - y0) / 2 * f)
            if hh >= 2:
                draw_window(d, x0, mid - hh, x1, mid + hh)
        else:
            draw_window(d, x0, y0, x1, y1)
            ly = [(y0 + 9) * 2 + i * 40 for i in range(4)]
            row_line = {0: 0, 1: 1, 2: 2}
            for i, (letter, label) in enumerate(CHOICES):
                col = "w"
                if T["sel"] <= t < T["get"] and i == 2:
                    col = "y" if int((t - T["sel"]) / 0.08) % 2 == 0 else "w"
                elif t >= T["get"]:
                    col = "y" if i == 2 else "g"
                yl = ly[row_line[i]]
                ttext(td, (54, yl), letter, 32, col)
                for j, part in enumerate(label.split("\n")):
                    ttext(td, (88, yl + j * 40), part, 32, col)
            ci = cursor_at(t)
            if t < T["sel"] or int(t / 0.25) % 2 == 0 or t >= T["get"]:
                cy = ly[row_line[ci]] // 2 + 4
                draw_cursor(d, 14, cy, "w")

    # --- 会話ウィンドウ ---
    if t >= T["msg"]:
        x0, y0, x1, y1 = 6, 294, 232, 380
        op = C.prog(t, T["msg"], 0.12)
        if op < 1:
            mid = (y0 + y1) // 2
            hh = int((y1 - y0) / 2 * op)
            if hh >= 2:
                draw_window(d, x0, mid - hh, x1, mid + hh)
        else:
            draw_window(d, x0, y0, x1, y1)
            pg = page_at(t)
            if pg:
                n = nchars(pg["text"])
                k = int(n * C.clamp((t - pg["t0"]) / pg["tdur"]))
                left = k
                for i, line in enumerate(pg["text"].split("\n")):
                    if left <= 0:
                        break
                    ttext(td, (36, (y0 + 11) * 2 + i * 40), line[:left], 32, "w")
                    left -= len(line)
                waiting = k >= n and not (T["cmd"] <= t < T["get"])
                if waiting and int(t / 0.4) % 2 == 0:
                    draw_down_tri(d, x1 - 16, y1 - 11)


def scene_clear(cv, td, t, fin):
    d = ImageDraw.Draw(cv)
    tc = t - T["clear"]
    vp = Image.new("RGB", (CW, VPH), PAL["s"])
    vd = ImageDraw.Draw(vp)
    draw_day(vp, t)
    # 花火（ドットが広がる）
    bursts = [(0.25, 46, 40, "y"), (0.65, 186, 34, "c"), (1.05, 116, 54, "r"), (1.6, 60, 70, "w"),
              (2.0, 176, 74, "y"), (2.6, 110, 32, "c"), (3.1, 40, 46, "r"), (3.6, 190, 52, "y")]
    for (tb, bx, by, col) in bursts:
        p = (tc - tb) / 0.8
        if 0 <= p < 1:
            r = int(round(4 + 22 * C.ease_out(p)))
            for k in range(10):
                a = 2 * math.pi * k / 10
                px, py = int(bx + r * math.cos(a)), int(by + r * math.sin(a) + 6 * p * p)
                if p < 0.75 or (k + int(tc * 20)) % 2:
                    vd.rectangle([px, py, px + 1, py + 1], fill=PAL[col])
    # ドローン（くるっと上がって、真ん中でゆれる）
    up = C.ease_out(C.prog(tc, 0.1, 0.6))
    dy = int(round(120 - 26 * up)) + bob(t, 3, 0.9)
    draw_drone(vp, 87, dy, t)
    if tc > 0.6:
        k = int(tc / 0.15)
        for i, (sx, sy) in enumerate([(-8, -2), (72, -4), (32, -16), (-4, 24), (68, 24)]):
            if (k + i) % 3 != 0:
                draw_sparkle(vd, 87 + sx, dy + sy, (k + i) % 2 == 0, "y")
    cv.paste(vp, (0, VP_Y0))
    # STAGE CLEAR
    s = "STAGE CLEAR"
    sp = C.ease_out(C.prog(tc, 0.15, 0.35))
    sy = int(round(VP_Y0 - 30 + (VP_Y0 + 24 - (VP_Y0 - 30)) * sp))
    if tc >= 0.15:
        ptext(d, 119 - ptext_w(s, 3) // 2, sy, s, 3, "y", shadow="k")
    # 出典とクレジットのウィンドウ
    if tc >= 0.5:
        x0, y0, x1, y1 = 6, 294, 232, 380
        op = C.prog(tc, 0.5, 0.12)
        if op < 1:
            mid = (y0 + y1) // 2
            hh = int((y1 - y0) / 2 * op)
            if hh >= 2:
                draw_window(d, x0, mid - hh, x1, mid + hh)
        else:
            draw_window(d, x0, y0, x1, y1)
            a, b = CREDIT_SRC.split("「", 1)
            lines = [(SECTION, "y"), (a, "w"), ("「" + b, "w"), (CREDIT_VOICE, "w")]
            top = (y0 + y1) * SC // 2 - (len(lines) * 44) // 2
            for i, (s2, col) in enumerate(lines):
                fin.append(((x0 + 12) * SC, top + i * 44, s2, 30, col, 0, "la"))


def blocks_cover(t):
    """場面転換の黒いブロック：(覆う割合, 閉じる途中か) を返す。None なら転換中でない"""
    for (t0, c, o) in TR:
        if t0 <= t < t0 + c:
            return ("close", (t - t0) / c)
        if t0 + c <= t < t0 + c + o:
            return ("open", (t - t0 - c) / o)
    return None


_rng = np.random.default_rng(11)
BS = 15
BX, BY = CW // BS, CH // BS
ORDER = np.array([[(bx / (BX - 1)) * 0.35 + (by / (BY - 1)) * 0.5 + _rng.uniform(0, 0.15)
                   for bx in range(BX)] for by in range(BY)])


def frame(t):
    cv = Image.new("RGB", (CW, CH), PAL["k"])
    tl = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    td = ImageDraw.Draw(tl)
    td.fontmode = "1"
    fin = []   # 仕上がりの大きさで描く小さい文字（出典など）
    if t < T["play"]:
        scene_title(cv, td, t)
    elif t < T["clear"]:
        scene_play(cv, td, t, fin)
    else:
        scene_clear(cv, td, t, fin)
    big = cv.resize((W, H), Image.NEAREST).convert("RGBA")
    big.alpha_composite(tl.resize((W, H), Image.NEAREST))
    bd = ImageDraw.Draw(big)
    bd.fontmode = "1"
    # 声のクレジット（いつも右上に小さく）
    bd.text((926, (VP_Y0 + 4) * SC), CREDIT_VOICE, font=C.font("Bold", 26), fill=P("w"), anchor="ra",
            stroke_width=3, stroke_fill=P("k"))
    for (x, y, s, size, col, stroke, anchor) in fin:
        bd.text((x, y), s, font=C.font("Bold", size), fill=P(col), anchor=anchor,
                stroke_width=stroke, stroke_fill=P("k"))
    bc = blocks_cover(t)
    if bc:
        mode, p = bc
        for by in range(BY):
            for bx in range(BX):
                o = ORDER[by, bx] / 1.0
                vis = o < p if mode == "close" else o >= p
                if vis:
                    bd.rectangle([bx * BS * SC, by * BS * SC, (bx + 1) * BS * SC - 1, (by + 1) * BS * SC - 1], fill=P("k"))
    return big.convert("RGB")


# ---------------- 効果音（矩形波・三角波・ノイズを合成） ----------------
def _tt(n):
    return np.arange(n) / SR


def _fade(x, ms=6):
    k = min(len(x), int(SR * ms / 1000))
    if k > 0:
        x[-k:] *= np.linspace(1, 0, k)
    return x


def sq(freq, dur, vol=0.12, duty=0.5, a=0.002, r=None, slide=None):
    n = max(1, int(SR * dur))
    t = _tt(n)
    if slide:
        ph = np.cumsum(np.linspace(freq, slide, n)) / SR
    else:
        ph = freq * t
    x = np.where((ph % 1.0) < duty, 1.0, -1.0)
    env = np.minimum(1, t / a)
    if r:
        env = env * np.exp(-t / r)
    return _fade((vol * x * env).astype(np.float32))


def tri(freq, dur, vol=0.15, r=None):
    n = max(1, int(SR * dur))
    t = _tt(n)
    ph = (freq * t) % 1.0
    x = 4 * np.abs(ph - 0.5) - 1
    env = np.minimum(1, t / 0.003)
    if r:
        env = env * np.exp(-t / r)
    return _fade((vol * x * env).astype(np.float32))


def chip_noise(dur, vol=0.1, r=0.05, step=20, seed=1):
    n = max(1, int(SR * dur))
    rng = np.random.default_rng(seed)
    v = rng.choice([-1.0, 1.0], n // step + 2)
    x = np.repeat(v, step)[:n]
    return _fade((vol * x * np.exp(-_tt(n) / r)).astype(np.float32))


def note(name):
    names = {"C": -9, "C#": -8, "D": -7, "D#": -6, "E": -5, "F": -4, "F#": -3, "G": -2, "G#": -1, "A": 0, "A#": 1, "B": 2}
    pitch, octv = name[:-1], int(name[-1])
    return 440.0 * 2 ** ((names[pitch] + 12 * (octv - 4)) / 12)


def seq(notes, fn, **kw):
    parts = []
    for nm, du in notes:
        if nm == "-":
            parts.append(np.zeros(int(SR * du), np.float32))
        else:
            parts.append(fn(note(nm), du, **kw))
    return np.concatenate(parts)


def mix(*xs):
    n = max(len(x) for x in xs)
    out = np.zeros(n, np.float32)
    for x in xs:
        out[:len(x)] += x
    return out


SFX = {
    "blip": sq(1568, 0.022, 0.045, 0.25),
    "cursor": sq(1046, 0.045, 0.10, 0.25, r=0.03),
    "decide": np.concatenate([sq(784, 0.055, 0.12, 0.25), sq(1175, 0.11, 0.12, 0.25, r=0.08)]),
    "pop": sq(523, 0.07, 0.09, 0.5, slide=1046),
    "item": mix(seq([("C5", .075), ("E5", .075), ("G5", .075), ("C6", .34)], sq, vol=0.11, duty=0.25),
                seq([("C4", .075), ("E4", .075), ("G4", .075), ("C5", .34)], tri, vol=0.13)),
    "buzz": mix(sq(150, 0.24, 0.09, 0.5, r=0.2), sq(157, 0.24, 0.07, 0.25, r=0.2)),
    "jingle": mix(seq([("A4", .085), ("D5", .085), ("F#5", .085), ("A5", .3)], sq, vol=0.10, duty=0.25),
                  seq([("D4", .255), ("D4", .3)], tri, vol=0.12)),
    "thud": mix(chip_noise(0.2, 0.16, 0.05, 40, 2), sq(70, 0.2, 0.14, 0.5, r=0.06)),
    "trans": seq([("C6", .035), ("A5", .035), ("F5", .035), ("D5", .035), ("B4", .035), ("G4", .035), ("E4", .06)],
                 sq, vol=0.07, duty=0.25),
    "rumble": chip_noise(0.35, 0.10, 0.2, 60, 3),
    "fanfare": mix(
        seq([("G4", .13), ("C5", .13), ("E5", .13), ("G5", .26), ("E5", .13), ("G5", .5), ("-", .06),
             ("A5", .13), ("B5", .13), ("C6", .8)], sq, vol=0.11, duty=0.5),
        seq([("E4", .13), ("G4", .13), ("C5", .13), ("E5", .26), ("C5", .13), ("E5", .5), ("-", .06),
             ("F5", .13), ("G5", .13), ("E5", .8)], sq, vol=0.06, duty=0.125),
        seq([("C3", .39), ("C3", .39), ("C3", .5), ("-", .06), ("F3", .13), ("G3", .13), ("C3", .8)], tri, vol=0.16)),
}


def bgm(dur, voice_spans, t0):
    """遊ぶ画面の小さなBGM（C–Am–F–G をくり返す）。声の間は下げる"""
    beat = 60 / 132
    e8 = beat / 2
    chords = [("C3", ["C5", "E5", "G5", "E5"]), ("A2", ["A4", "C5", "E5", "C5"]),
              ("F2", ["A4", "C5", "F5", "C5"]), ("G2", ["B4", "D5", "G5", "D5"])]
    parts_b, parts_a = [], []
    total = 0.0
    i = 0
    while total < dur + 2:
        root, arp = chords[i % 4]
        for k in range(8):
            f = note(root) * (2 if k % 2 else 1)
            parts_b.append(tri(f, e8, 0.10, r=0.25))
        for k in range(16):
            parts_a.append(sq(note(arp[k % 4]), e8 / 2, 0.018, 0.125, r=0.05))
        total += 8 * e8
        i += 1
    x = mix(np.concatenate(parts_b), np.concatenate(parts_a))[:int(SR * dur)]
    g = np.ones(len(x), np.float32)
    for (a, b) in voice_spans:
        ia, ib = int((a - t0 - 0.1) * SR), int((b - t0 + 0.15) * SR)
        ia, ib = max(0, ia), min(len(x), ib)
        if ib > ia:
            g[ia:ib] = 0.45
    g = np.convolve(g, np.ones(2400) / 2400, "same").astype(np.float32)   # なめらかに
    fade = int(SR * 0.3)
    x[-fade:] *= np.linspace(1, 0, fade)
    return x * g


def build_audio(path):
    tr = C.Track()
    tr.add(0.5, SFX["thud"])
    tr.add(T["press"], SFX["decide"])
    for (t0, c, o) in TR:
        tr.add(t0, SFX["trans"])
    tr.add(T["banner0"], SFX["jingle"])
    tr.add(T["msg"], SFX["pop"], 0.8)
    # 声
    for k in ("q", "a", "e1", "e2", "e3"):
        tr.add(T[k], V[k][0])
    # 1文字ずつの音（2文字に1回、小さく）
    for pg in PAGES:
        s = pg["text"].replace("\n", "")
        n = len(s)
        for i, ch in enumerate(s):
            if i % 2 == 0 and ch not in "、。『』？":
                tr.add(pg["t0"] + pg["tdur"] * i / n, SFX["blip"])
    # コマンド
    tr.add(T["cmd"], SFX["pop"], 0.8)
    for tm in T["moves"][1:]:
        tr.add(tm, SFX["cursor"])
    tr.add(T["sel"], SFX["decide"])
    tr.add(T["get"], SFX["item"])
    # 解説の図
    tr.add(T["e1"], SFX["rumble"], 0.7)
    tr.add(T["e1"] + D["e1"] * 0.4, SFX["pop"])
    tr.add(T["e1"] + D["e1"] * 0.75, SFX["pop"])
    tr.add(T["e2"], SFX["pop"])
    tr.add(T["e2"] + D["e2"] * 0.62, SFX["buzz"])
    tr.add(T["e3"], SFX["rumble"], 0.7)
    tr.add(T["e3"] + D["e3"] * 0.5, SFX["decide"])
    # BGM（遊ぶ画面の間）
    spans = [(T[k], T[k] + D[k]) for k in ("q", "a", "e1", "e2", "e3")]
    tr.add(T["play"], bgm(T["tr2"] - T["play"], spans, T["play"]), 1.0)
    # ステージクリア
    tr.add(T["clear"] + 0.1, SFX["fanfare"])
    tr.render(T["end"], path)
    return path


SHEET = None


def sheet_times():
    return [
        (1.6, "タイトル"),
        (T["tr1"] + 0.6, "転換"),
        (T["banner0"] + 1.0, "STAGE 1"),
        (T["q"] + D["q"] + 0.1, "問い"),
        (T["moves"][2] + 0.1, "選択肢"),
        (T["a"] + D["a"], "正解C"),
        (T["e2"] - 0.05, "解説1"),
        (T["e3"] - 0.05, "解説2"),
        (T["tr2"] - 0.05, "解説3"),
        (T["clear"] + 2.0, "CLEAR"),
    ]


def main():
    prev = os.environ.get("D_PREVIEW")
    if prev:
        outd = os.environ.get("D_PREVIEW_DIR", C.OUT)
        os.makedirs(outd, exist_ok=True)
        for s in prev.split(","):
            tt = float(s)
            frame(tt).save(os.path.join(outd, f"d_dot_{tt:05.2f}.png"))
        print({k: (round(v, 2) if isinstance(v, float) else v) for k, v in T.items() if k != "moves"})
        return
    print("時刻：", {k: round(v, 2) for k, v in T.items() if k != "moves"})
    vid = os.path.join(C.OUT, NAME + "_video.mp4")
    wav = os.path.join(C.OUT, NAME + "_audio.wav")
    mp4 = os.path.join(C.OUT, NAME + ".mp4")
    build_audio(wav)
    C.encode(frame, T["end"], (W, H), vid)
    C.mux(vid, wav, mp4)
    os.remove(vid)
    os.remove(wav)
    C.contact_sheet(frame, sheet_times(), os.path.join(C.OUT, NAME + "_sheet.jpg"), thumb_w=300)
    print("できあがり：", mp4)


if __name__ == "__main__":
    main()
