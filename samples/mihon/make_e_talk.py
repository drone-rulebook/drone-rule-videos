# -*- coding: utf-8 -*-
"""見本 E：ショート「会話」型（先輩と新人。縦 1080x1920・約40秒）→ out/e_talk.mp4 / out/e_talk_sheet.jpg

メッセージアプリのような吹き出しが、声に合わせて下から1つずつ積み上がる（左＝新人、右＝先輩）。
背景は実写の空撮をぼかして暗くしたもの。最後に教則のページ（PDF 16／p.10）が下から出てきて、マーカーを引く。
文は SCRIPTS.md の「E.」のとおり（足さない）。時刻は tts() が返した秒数から組む。
"""
import glob, html, json, os, re, subprocess, sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as C  # noqa: E402

W, H = 1080, 1920
FPS = C.FPS
NAME = "e_talk"
SAFE_BOTTOM = H - 380          # これより下は Shorts の題名・ボタン
SAFE_RIGHT = W - 140           # これより右は Shorts のボタン
FOOTAGE_DIR = os.path.join(C.ROOT, "..", "..", "footage", "clips")

# ---------------- 台本（SCRIPTS.md E. の文そのまま。\n は吹き出しの中の改行、〔〕は赤の強調） ----------------
SENPAI = dict(who="先輩", side="R", speaker="青山龍星", style="ノーマル", speed=1.05)
SHINJIN = dict(who="新人", side="L", speaker="白上虎太郎", style="ふつう", speed=1.1)
SCRIPT = [  # (台本の番号, 話す人, 台本の文, 吹き出し[ (表示の文), ... ])  吹き出しを2つに分けても文は同じ
    (1, SHINJIN, "二等を取ったら、夜の点検も、手続きなしで飛ばせるんですか？",
     ["二等を取ったら、\n夜の点検も、手続きなしで\n飛ばせるんですか？"]),
    (2, SENPAI, "条件つきでな。立入管理措置をした夜間飛行は、ⅡAの条件に当たらなければ、カテゴリーⅡBだ。",
     ["条件つきでな。",
      "立入管理措置をした\n夜間飛行は、〔ⅡAの条件に\n当たらなければ〕、\n〔カテゴリーⅡB〕だ。"]),
    (3, SENPAI, "夜間の限定を解除した二等の技能証明を持つ人が、機体認証を受けた機体を、その使用の条件の範囲で飛ばすなら、特段の手続きなく飛ばせる。ただし、飛行マニュアルを作って守ること。",
     ["〔夜間の限定を解除した〕\n二等の技能証明を持つ人が、",
      "機体認証を受けた機体を、\nその使用の条件の範囲で\n飛ばすなら、\n〔特段の手続きなく〕飛ばせる。",
      "ただし、〔飛行マニュアル〕を\n作って守ること。"]),
    (4, SHINJIN, "じゃあ、空港の近くの現場も？",
     ["じゃあ、\n空港の近くの現場も？"]),
    (5, SENPAI, "空港の周り、150メートル以上、催し、危険物、物件投下、最大離陸重量25キロ以上の機体は、カテゴリーⅡA。技能証明があっても、許可・承認が要る。",
     ["空港の周り、\n150メートル以上、\n催し、危険物、物件投下、\n最大離陸重量25キロ以上の\n機体は、〔カテゴリーⅡA〕。",
      "技能証明があっても、\n〔許可・承認が要る〕。"]),
    (6, SENPAI, "あと、特定飛行なら、飛行計画の通報と飛行日誌は、別に要るぞ。",
     ["あと、特定飛行なら、\n飛行計画の通報と\n飛行日誌は、別に要るぞ。"]),
    (7, SENPAI, "教則の、ここだ。",
     ["教則の、ここだ。"]),
]
PDF_N = 16          # PDF のページ（紙面の p.10）
PAPER_PAGE = "p.10"
QUOTES = ["カテゴリーⅡB 飛行に関しては、技能証明を受けた者が機体認証を受けた無人航空機を飛行させる場合には、特段の手続き等なく飛行可能である。",
          "飛行マニュアルを作成し遵守しなければならない。"]
CAPTION = ["カテゴリーⅡAとⅡB、", "取り違えに注意"]
SECTIONS = "3.1.1(2)3)・5)、3.1.2(3)2)、3.1.2(5)4)"
# 読み上げだけの読みがな（表示は変えない）
YOMI = [("ⅡB", "ツービー"), ("ⅡA", "ツーエー")]   # 「カテゴリーⅡB」「ⅡAの条件」なども


def plain(s):
    return s.replace("\n", "").replace("〔", "").replace("〕", "")


for _n, _p, _full, _parts in SCRIPT:   # 画面の文が台本の文と同じか確かめる
    assert "".join(plain(p) for p in _parts) == _full, ("台本と違う", _n)


def yomi(s):
    for a, b in YOMI:
        s = s.replace(a, b)
    return s


# ---------------- 色・字 ----------------
WHITE = (255, 255, 255)
INK = (24, 24, 24)
RED = (200, 16, 28)
YELLOW_BUBBLE = (255, 229, 102)
WHITE_BUBBLE = (250, 250, 250)
F_BUB = C.font("Bold", 50)
F_BUB_RED = C.font("Black", 50)
F_NAME = C.font("Bold", 32)
F_CREDIT = C.font("Medium", 25)
F_CAP = C.font("Black", 80)
F_END = C.font("Medium", 28)
LINE_H = 70
PAD_X, PAD_Y = 30, 22
TEXT_MAX = 660
ICON = 84
L_ICON_X = 30                       # 左の顔の左端
L_BUB_X = L_ICON_X + ICON + 22      # 左の吹き出しの左端
R_ICON_X = SAFE_RIGHT - 6 - ICON    # 右の顔の左端（右端 934 < 940）
R_BUB_X1 = R_ICON_X - 22            # 右の吹き出しの右端

_md = ImageDraw.Draw(Image.new("RGB", (8, 8)))


# ---------------- 顔のアイコン（丸・だ円・線だけ。既存のキャラクターに似せない） ----------------
def face_icon(kind, size=ICON, ss=4):
    S = size * ss
    im = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    u = S / 100.0
    bg = (70, 84, 102) if kind == "先輩" else (120, 150, 176)
    d.ellipse((0, 0, S - 1, S - 1), fill=WHITE)                           # 白いふち
    d.ellipse((4 * u, 4 * u, 96 * u, 96 * u), fill=bg)
    skin = (240, 205, 170)
    d.ellipse((22 * u, 30 * u, 78 * u, 90 * u), fill=skin)                # 顔
    helmet = (255, 205, 40) if kind == "先輩" else (246, 246, 246)
    d.chord((18 * u, 14 * u, 82 * u, 74 * u), 180, 360, fill=helmet)      # ヘルメット
    d.rounded_rectangle((14 * u, 42 * u, 86 * u, 50 * u), radius=3 * u, fill=helmet)   # つば
    d.line((50 * u, 16 * u, 50 * u, 42 * u), fill=tuple(int(c * 0.82) for c in helmet), width=int(3 * u))
    eye = (30, 30, 30)
    if kind == "先輩":
        d.line((32 * u, 57 * u, 44 * u, 55 * u), fill=eye, width=int(3.2 * u))   # まゆ
        d.line((56 * u, 55 * u, 68 * u, 57 * u), fill=eye, width=int(3.2 * u))
        d.ellipse((35 * u, 61 * u, 42 * u, 68 * u), fill=eye)
        d.ellipse((58 * u, 61 * u, 65 * u, 68 * u), fill=eye)
        d.line((42 * u, 79 * u, 58 * u, 79 * u), fill=eye, width=int(3 * u))     # 口
    else:
        d.ellipse((34 * u, 59 * u, 42 * u, 67 * u), fill=eye)
        d.ellipse((58 * u, 59 * u, 66 * u, 67 * u), fill=eye)
        d.ellipse((46 * u, 74 * u, 54 * u, 82 * u), fill=(150, 70, 60))        # 口（小さな丸）
    return im.resize((size, size), Image.LANCZOS)


ICONS = {"先輩": face_icon("先輩"), "新人": face_icon("新人")}


# ---------------- 吹き出し ----------------
def rich_lines(s):
    """'a〔b〕c\nd' → [[(文字, 赤か), ...], ...]（\n で行を分け、はみ出す行だけ折り返す）"""
    out = []
    red = False
    for raw in s.split("\n"):
        cur, cur_w = [], 0.0
        for ch in raw:
            if ch == "〔":
                red = True; continue
            if ch == "〕":
                red = False; continue
            cw = _md.textlength(ch, font=F_BUB_RED if red else F_BUB)
            if cur and cur_w + cw > TEXT_MAX and ch not in "、。」）！？":
                out.append(cur); cur, cur_w = [], 0.0
            cur.append((ch, red)); cur_w += cw
        out.append(cur)
    return out


def line_w(line):
    return sum(_md.textlength(ch, font=F_BUB_RED if r else F_BUB) for ch, r in line)


def bubble_box(lines):
    tw = max(line_w(l) for l in lines)
    return int(tw + 2 * PAD_X), int(len(lines) * LINE_H + 2 * PAD_Y - 6)


def draw_bubble_shape(w, h, color, side, tail, ss=3):
    """角の丸い吹き出し（だいたいの形を3倍で描いて縮め、ふちをなめらかに）＋落ち影"""
    m = 16  # 影と尾のぶんの余白
    Wb, Hb = w + 2 * m, h + 2 * m
    big = Image.new("RGBA", (Wb * ss, Hb * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    x0, y0 = m * ss, m * ss
    d.rounded_rectangle((x0, y0, x0 + w * ss, y0 + h * ss), radius=30 * ss, fill=color + (255,))
    if tail:
        if side == "L":
            d.polygon([(x0 + 2 * ss, y0 + 18 * ss), (x0 - 13 * ss, y0 + 8 * ss), (x0 + 10 * ss, y0 + 40 * ss)], fill=color + (255,))
        else:
            x1 = x0 + w * ss
            d.polygon([(x1 - 2 * ss, y0 + 18 * ss), (x1 + 13 * ss, y0 + 8 * ss), (x1 - 10 * ss, y0 + 40 * ss)], fill=color + (255,))
    shape = big.resize((Wb, Hb), Image.LANCZOS)
    a = shape.split()[3]
    shadow = Image.new("RGBA", (Wb, Hb), (0, 0, 0, 0))
    shadow.putalpha(a.point(lambda v: v * 0.45).filter(ImageFilter.GaussianBlur(6)))
    sh2 = Image.new("RGBA", (Wb, Hb), (0, 0, 0, 0))
    sh2.alpha_composite(shadow, (0, 5))
    sh2.alpha_composite(shape)
    return sh2, m


class Item:
    """スタックの1つ分（吹き出し、または「入力中…」）。img は x0 の位置に置く帯の絵"""

    def __init__(self, kind, side, t_in, img, x0, height, margin, pivot_x, t_out=None):
        self.kind, self.side, self.t_in, self.img, self.x0 = kind, side, t_in, img, x0
        self.height, self.margin, self.pivot_x, self.t_out = height, margin, pivot_x, t_out

    def eff_h(self, t):
        h = (self.height + self.margin) * C.ease_out(C.prog(t, self.t_in, 0.22))
        if self.t_out is not None:
            h *= 1 - C.ease_in_out(C.prog(t, self.t_out, 0.18))
        return h


def make_bubble_item(text, person, first_of_run, t_in):
    side = person["side"]
    lines = rich_lines(text)
    bw, bh = bubble_box(lines)
    color = YELLOW_BUBBLE if person["who"] == "先輩" else WHITE_BUBBLE
    shape, m = draw_bubble_shape(bw, bh, color, side, first_of_run)
    name_h = 44 if first_of_run else 0
    full_w = bw + ICON + 22 + 2 * m
    img = Image.new("RGBA", (full_w + 20, name_h + bh + 2 * m), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    if side == "L":
        bx = ICON + 22                # 帯の中での吹き出しの左端
        x0 = L_ICON_X
        if first_of_run:
            img.alpha_composite(ICONS[person["who"]], (0, m))
            d.text((bx + 6, m + 1), person["who"], font=F_NAME, fill=WHITE, anchor="lt", stroke_width=3, stroke_fill=(0, 0, 0, 160))
        pivot = 0
    else:
        bx = m                        # 右の人は、帯の左に吹き出し、右に顔
        x0 = R_BUB_X1 - bw - m
        if first_of_run:
            img.alpha_composite(ICONS[person["who"]], (m + bw + 22, m))
            d.text((m + bw - 6, m + 1), person["who"], font=F_NAME, fill=WHITE, anchor="rt", stroke_width=3, stroke_fill=(0, 0, 0, 160))
        pivot = m + bw
    # 吹き出し本体（帯の座標）
    img.alpha_composite(shape, (bx - m if side == "L" else 0, name_h))
    d = ImageDraw.Draw(img)
    tx0 = (bx if side == "L" else m) + PAD_X
    ty = name_h + m + PAD_Y - 4
    for li, line in enumerate(lines):
        x = tx0
        for ch, r in line:
            f = F_BUB_RED if r else F_BUB
            d.text((x, ty + li * LINE_H), ch, font=f, fill=RED if r else INK)
            x += _md.textlength(ch, font=f)
    if side == "L":
        pivot = bx
    height = name_h + bh
    it = Item("bubble", side, t_in, img, x0, height, 30 if first_of_run else 14, pivot)
    it.body_top = name_h + m   # 帯の中で、名前の上の余白（影のぶん）を除いた見た目の上端
    it.top_pad = m
    return it


def make_typing_item(person, t_in, t_out):
    side = person["side"]
    color = YELLOW_BUBBLE if person["who"] == "先輩" else WHITE_BUBBLE
    bw, bh = 150, 74
    shape, m = draw_bubble_shape(bw, bh, color, side, False)
    x0 = (L_BUB_X - m) if side == "L" else (R_BUB_X1 - bw - m)
    it = Item("typing", side, t_in, shape, x0, bh, 30, m if side == "L" else m + bw, t_out=t_out)
    it.body_top = m
    it.top_pad = m
    it.color = color
    return it


def draw_typing_dots(img, t, t0):
    d = ImageDraw.Draw(img)
    m = 16
    for k in range(3):
        ph = (t - t0) * 5.5 - k * 0.7
        dy = -7 * max(0.0, np.sin(ph * np.pi)) if ph > 0 else 0
        cx, cy = m + 45 + k * 30, m + 37 + dy
        d.ellipse((cx - 8, cy - 8, cx + 8, cy + 8), fill=(120, 120, 120))


# ---------------- 背景（実写の空撮をぼかして暗く） ----------------
def pick_clips():
    """clips.json の tower・any → 手元の footage/clips → assets/clips にある他の素材 → 無し（暗い背景）の順"""
    ids = []
    cj = os.path.join(C.ROOT, "clips.json")
    if os.path.exists(cj):
        try:
            roles = json.load(open(cj, encoding="utf-8"))
            roles = roles if isinstance(roles, dict) else {}
            for role in ("tower", "any"):
                v = roles.get(role) or []
                for i in (v if isinstance(v, list) else [v]):
                    p = os.path.join(C.ASSETS, "clips", f"{i}.mp4")
                    if str(i).strip() and os.path.exists(p) and p not in ids:
                        ids.append(p)
        except Exception as ex:
            print("clips.json が読めない：", ex)
        if not ids:
            print("clips.json の tower・any に使える素材が無いので、代わりの素材を使います")
    if not ids:
        pref = ["41545", "100415", "28342", "41401", "51501", "529"]
        found = sorted(glob.glob(os.path.join(FOOTAGE_DIR, "*.mp4")))
        ids = sorted(found, key=lambda p: (pref.index(os.path.basename(p)[:-4]) if os.path.basename(p)[:-4] in pref else 99, p))
    if not ids:
        ids = sorted(glob.glob(os.path.join(C.ASSETS, "clips", "*.mp4")))
    return ids


def probe_dur(p):
    try:
        return float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", p],
                                    capture_output=True, text=True, check=True).stdout.strip())
    except Exception:
        return 10.0


class ClipReader:
    """1本の素材の [ss, ss+dur) を、ぼかして暗くした 1080x1920 の rawvideo で1こまずつ読む"""
    VF = ("scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
          "gblur=sigma=5,eq=saturation=0.85,scale=1080:1920:flags=bicubic,fps=30,format=rgb24")

    def __init__(self, path, ss, dur):
        self.path, self.ss, self.dur = path, ss, dur
        self.p, self.idx, self.last = None, -1, None

    def _open(self, start_idx):
        self.close()
        ss = self.ss + start_idx / FPS
        self.p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{ss:.3f}", "-i", self.path, "-t", f"{max(0.1, self.dur - start_idx / FPS + 0.5):.3f}",
                                   "-vf", self.VF, "-an", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        self.idx = start_idx - 1

    def frame(self, i):
        if self.p is None or i < self.idx or i > self.idx + 45:
            if not (self.last is not None and i == self.idx):
                self._open(i)
        n = W * H * 3
        while self.idx < i:
            b = self.p.stdout.read(n) if self.p else b""
            if len(b) < n:
                break      # 素材の終わり：最後のこまを使い続ける
            self.last = np.frombuffer(b, np.uint8).reshape(H, W, 3)
            self.idx += 1
        if self.last is None:
            self.last = np.zeros((H, W, 3), np.uint8)
        return self.last

    def close(self):
        if self.p:
            try:
                self.p.stdout.close(); self.p.kill(); self.p.wait()
            except Exception:
                pass
        self.p = None


class Background:
    def __init__(self, total):
        clips = pick_clips()
        self.segs = []
        self.xf = 0.6
        if clips:
            t, k = 0.0, 0
            while t < total:
                path = clips[k % len(clips)]
                cd = probe_dur(path)
                ss = 0.5 if cd > 6 else 0.0
                seg = max(3.0, min(13.0, cd - ss - self.xf - 0.2))
                self.segs.append((t, t + seg + self.xf, ClipReader(path, ss, seg + self.xf)))
                t += seg; k += 1
        self.has_footage = bool(self.segs)
        yy = np.linspace(0, 1, H)[:, None, None]
        # 暗くする（上と下を少し強く）
        self.dark = (0.42 - 0.10 * np.cos(yy * np.pi * 2) * 0.5).astype(np.float32)

    def get(self, t):
        if not self.segs:
            g = np.linspace(28, 12, H).astype(np.uint8)[:, None, None]
            return np.repeat(np.repeat(g, W, 1), 3, 2)
        act = [(a, b, r) for a, b, r in self.segs if a - 1e-6 <= t < b]
        if not act:
            act = [self.segs[-1]]
        a, b, r = act[-1]
        fr = r.frame(int(round((t - a) * FPS))).astype(np.float32)
        if len(act) > 1:   # 前の素材から、つなぎ目で溶かす
            a0, b0, r0 = act[0]
            prev = r0.frame(int(round((t - a0) * FPS))).astype(np.float32)
            k = C.ease_in_out((t - a) / self.xf)
            fr = prev * (1 - k) + fr * k
        return (fr * self.dark).clip(0, 255).astype(np.uint8)


# ---------------- 教則の紙とマーカー ----------------
NARROW = set("、。，．（）「」『』・：；")


def line_char_boxes(n, dpi=300):
    """ページの行ごとに、1字ずつの x の範囲（字の幅の割合で見積もる：句読点・かっこは半分）"""
    out = subprocess.run(["pdftotext", "-f", str(n), "-l", str(n), "-bbox-layout", C.pdf_path(), "-"],
                         capture_output=True, text=True, check=True).stdout
    k = dpi / 72.0
    lines = []
    for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', out, re.S):
        chars = []
        for wm in re.finditer(r'<word xMin="([\d.]+)" yMin="[\d.]+" xMax="([\d.]+)" yMax="[\d.]+">([^<]*)</word>', m.group(5)):
            x0, x1, s = float(wm.group(1)), float(wm.group(2)), html.unescape(wm.group(3))
            ws = [0.5 if ch in NARROW else (0.55 if ord(ch) < 128 else 1.0) for ch in s]
            tot, acc = sum(ws) or 1, 0.0
            for ch, w in zip(s, ws):
                chars.append((ch, (x0 + (x1 - x0) * acc / tot) * k, (x0 + (x1 - x0) * (acc + w) / tot) * k))
                acc += w
        lines.append(((float(m.group(2)) * k, float(m.group(4)) * k), chars))
    return lines


def marker_boxes(n, text, page_im):
    """common.pdf_find() で見つけた行に、字の位置で左右を詰めた枠を返す（ページ画像の座標）"""
    base = C.pdf_find(n, text)
    try:
        lines = line_char_boxes(n)
        flat, own = "", []
        for li, (_, chars) in enumerate(lines):
            for ci, (ch, _, _) in enumerate(chars):
                for nc in C._norm(ch):
                    flat += nc; own.append((li, ci))
        tgt = C._norm(text)
        at = flat.find(tgt)
        if at < 0:
            return base
        span = own[at:at + len(tgt)]
        by_line = {}
        for li, ci in span:
            by_line.setdefault(li, []).append(ci)
        gray = np.asarray(page_im.convert("L"))
        boxes = []
        for (li, cis), b in zip(sorted(by_line.items()), base):
            chars = lines[li][1]
            x0, x1 = chars[min(cis)][1], chars[max(cis)][2]
            cw = (x1 - x0) / max(1, len(cis))
            x0, x1 = snap(gray, b[1], b[3], x0, cw, True), snap(gray, b[1], b[3], x1, cw, False)
            boxes.append((x0, b[1], x1, b[3]))
        return boxes
    except Exception as ex:
        print("字の位置の見積もりをやめ、pdf_find の枠を使う：", ex)
        return base


def snap(gray, y0, y1, x, cw, is_start):
    """字と字のすき間に合わせる（始まりは次の字の手前、終わりは前の字のすぐ後）"""
    band = gray[int(y0):int(y1), :]
    ink = (band < 150).any(axis=0)
    lo, hi = int(x - cw * 0.45), int(x + cw * 0.45)
    lo, hi = max(0, lo), min(len(ink) - 1, hi)
    best, bd = None, 1e9
    i = lo
    while i <= hi:
        if not ink[i]:
            j = i
            while j + 1 <= hi and not ink[j + 1]:
                j += 1
            edge = j + 1 if is_start else i - 1
            dd = abs(edge - x)
            if dd < bd:
                best, bd = edge, dd
            i = j + 1
        else:
            i += 1
    if best is None:
        return x
    return best - 4 if is_start else best + 4


class Paper:
    def __init__(self):
        self.page = C.pdf_page(PDF_N)
        self.boxes = []
        for q in QUOTES:
            self.boxes += marker_boxes(PDF_N, q, self.page)
        xs = [b[0] for b in self.boxes] + [b[2] for b in self.boxes]
        ys = [b[1] for b in self.boxes] + [b[3] for b in self.boxes]
        self.focus = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)   # 見せたい所（ページの座標）
        self.cache = {}
        PW, PH = self.page.size
        sh = Image.new("L", (PW // 8 + 40, PH // 8 + 40), 0)
        ImageDraw.Draw(sh).rectangle((20, 22, 20 + PW // 8, 22 + PH // 8), fill=150)
        self.shadow = sh.filter(ImageFilter.GaussianBlur(6))

    def render(self, s, fx, fy, marks):
        """縮尺 s、ページの self.focus を画面 (fx, fy) に置く。marks=[(枠, 0..1)]。(RGBA 画像, 画面の x, y) を返す"""
        PW, PH = self.page.size
        left = fx - self.focus[0] * s
        top = fy - self.focus[1] * s
        # 画面に入る所だけ切り出して縮める
        sx0, sy0 = max(0, int(np.ceil(left))), max(0, int(np.ceil(top)))
        sx1, sy1 = min(W, int(np.floor(left + PW * s))), min(H, int(np.floor(top + PH * s)))
        if sx1 <= sx0 or sy1 <= sy0:
            return None
        key = (round(s, 4), int(left), int(top))
        if key not in self.cache:
            px0, py0 = max(0.0, (sx0 - left) / s), max(0.0, (sy0 - top) / s)
            px1, py1 = min(PW, (sx1 - left) / s), min(PH, (sy1 - top) / s)
            crop = self.page.resize((sx1 - sx0, sy1 - sy0), Image.BOX, box=(px0, py0, px1, py1))
            self.cache = {key: np.asarray(crop).astype(np.float32)}
        arr = self.cache[key].copy()
        for (bx0, by0, bx1, by1), p in marks:
            if p <= 0:
                continue
            pad_y = (by1 - by0) * 0.12
            X0 = left + (bx0 - 6) * s - sx0
            X1 = left + (bx0 - 6 + (bx1 - bx0 + 12) * p) * s - sx0
            Y0 = top + (by0 - pad_y) * s - sy0
            Y1 = top + (by1 + pad_y * 1.2) * s - sy0
            a, b = int(max(0, Y0)), int(min(arr.shape[0], Y1))
            c, e = int(max(0, X0)), int(min(arr.shape[1], np.ceil(X1)))
            if b <= a or e <= c:
                continue
            xs = np.arange(c, e, dtype=np.float32)
            alpha = np.clip(X1 - xs, 0, 1)[None, :, None] * 0.9    # 先の1pxをなめらかに
            mul = np.array([1.0, 0.89, 0.12], np.float32)[None, None, :]
            reg = arr[a:b, c:e]
            arr[a:b, c:e] = reg * (1 - alpha * (1 - mul))
        im = Image.fromarray(arr.clip(0, 255).astype(np.uint8)).convert("RGBA")
        return im, sx0, sy0, left, top

    def shadow_for(self, s, left, top):
        PW, PH = self.page.size
        w, h = int(PW * s) + int(40 * s * 8), int(PH * s) + int(40 * s * 8)
        sh = self.shadow.resize((max(1, w), max(1, h)), Image.BILINEAR)
        return sh, int(left - 20 * s * 8), int(top - 20 * s * 8)


def comp(dst, im, x, y):
    """はみ出してもよい alpha_composite"""
    W2, H2 = dst.size
    cx0, cy0 = max(0, -x), max(0, -y)
    cx1, cy1 = min(im.size[0], W2 - x), min(im.size[1], H2 - y)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    dst.alpha_composite(im.crop((cx0, cy0, cx1, cy1)) if (cx0 or cy0 or cx1 < im.size[0] or cy1 < im.size[1]) else im, (x + cx0, y + cy0))


def text_a(base, xy, s, f, alpha, fill=WHITE, stroke=3):
    """白い字（黒いふち）を、うすさ alpha で重ねる"""
    l, tp, r, b = _md.textbbox((0, 0), s, font=f, stroke_width=stroke)
    lay = Image.new("RGBA", (int(r - l) + 4, int(b - tp) + 4), (0, 0, 0, 0))
    ImageDraw.Draw(lay).text((2 - l, 2 - tp), s, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0))
    if alpha < 1:
        a = np.asarray(lay).copy(); a[:, :, 3] = (a[:, :, 3] * alpha).astype(np.uint8)
        lay = Image.fromarray(a)
    comp(base, lay, int(xy[0] + l - 2), int(xy[1] + tp - 2))


# ---------------- 字幕（白い字に黒いふち） ----------------
def outlined(d, xy, s, f, fill=WHITE, stroke=9, anchor="mm"):
    d.text(xy, s, font=f, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0), anchor=anchor)


def build():
    # ---- 声と時刻 ----
    track = C.Track()
    items, bubbles = [], []
    t = 0.0
    prev = None
    voice_names = []
    for n, person, full, parts in SCRIPT:
        if n == 7:
            break
        for k, part in enumerate(parts):
            first = prev is not person
            gap = 0.45 if prev is None else (0.5 if first else 0.22)
            if gap >= 0.4:
                items.append(make_typing_item(person, t + 0.05, t + gap))
            t_in = t + gap
            wav, dur = C.tts(yomi(plain(part)), speaker=person["speaker"], style=person["style"], speed=person["speed"])
            it = make_bubble_item(part, person, first, t_in)
            items.append(it); bubbles.append((n, it))
            track.add(t_in, C.sfx("pop", seed=len(bubbles)), gain=0.45)
            track.add(t_in + 0.06, wav)
            t = t_in + 0.06 + dur
            prev = person
            if person["speaker"] not in voice_names:
                voice_names.append(person["speaker"])
    # ---- 教則の紙 ----
    t_paper = t + 0.45
    PAPER_SLIDE = 0.85
    track.add(t_paper, C.sfx("paper", seed=3), gain=0.9)
    t_land = t_paper + PAPER_SLIDE
    n7, p7, full7, parts7 = SCRIPT[-1]
    t7 = t_land - 0.1
    wav7, dur7 = C.tts(yomi(plain(parts7[0])), speaker=p7["speaker"], style=p7["style"], speed=p7["speed"])
    it7 = make_bubble_item(parts7[0], p7, prev is not p7, t7)
    items.append(it7); bubbles.append((7, it7))
    track.add(t7, C.sfx("pop", seed=9), gain=0.45)
    track.add(t7 + 0.06, wav7)
    paper = Paper()
    t_mark = t7 + 0.06 + min(dur7, 0.6)
    marks = []
    tm = t_mark
    for b in paper.boxes:
        d = 0.25 + (b[2] - b[0]) / 1700.0
        marks.append((b, tm, d))
        track.add(tm, C.sfx("marker", seed=int(b[1]) % 97), gain=1.0)
        tm += d + 0.15
    t_mark_end = tm
    t_end = max(t_mark_end + 1.4, t7 + 0.06 + dur7 + 0.8)
    END_HOLD = 3.6
    total = t_end + END_HOLD
    track.add(t_end + 0.35, C.sfx("ding"), gain=0.6)

    bg = Background(total)
    print(f"長さ {total:.1f} 秒／素材 {'あり' if bg.has_footage else 'なし（暗い背景）'}")
    credit_lines = [C.voice_credit("青山龍星", "白上虎太郎")] + (["映像：Mixkit"] if bg.has_footage else [])

    # ---- 紙の位置 ----
    S0, S1 = 0.46, 0.48
    FX = 492                 # 見せたい所の画面の x
    FY_LAND = 820            # 着いたときの、見せたい所の画面の y
    def paper_state(t):
        p = C.ease_out(C.prog(t, t_paper, PAPER_SLIDE))
        s = S0 + (S1 - S0) * C.ease_in_out(C.prog(t, t_mark_end - 0.2, t_end - t_mark_end + 0.2))
        fy = FY_LAND + (1 - p) * (H + 200 - (FY_LAND - paper.focus[1] * S0))
        return s, fy

    def paper_top(t):
        s, fy = paper_state(t)
        return fy - paper.focus[1] * s

    def anchor(t):
        """スタックの下の端（画面の y）"""
        base = SAFE_BOTTOM - 46
        if t < t_paper:
            return base
        return min(base, paper_top(t) - 56)

    FADE_TOP, FADE_BOT = 250, 360   # この間でスタックの上を消す
    fade = np.ones(H, np.float32)
    fade[:FADE_TOP] = 0
    fade[FADE_TOP:FADE_BOT] = np.linspace(0, 1, FADE_BOT - FADE_TOP) ** 1.5

    cap_lines = CAPTION

    def frame(t):
        base = Image.fromarray(bg.get(t)).convert("RGBA")
        end_k = C.ease_in_out(C.prog(t, t_end, 0.45))
        # ---- 会話のスタック ----
        layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        y = anchor(t)
        live = [it for it in items if t >= it.t_in and not (it.t_out is not None and t >= it.t_out + 0.18)]
        for it in reversed(live):
            eh = it.eff_h(t)
            bottom = y
            y -= eh
            if bottom < FADE_TOP - 40:
                continue
            img = it.img
            if it.kind == "typing":
                img = img.copy(); draw_typing_dots(img, t, it.t_in)
                a_out = 1 - C.prog(t, it.t_out - 0.05, 0.07)
                a_in = C.prog(t, it.t_in, 0.12)
                alpha = a_in * a_out
            else:
                alpha = C.prog(t, it.t_in, 0.1)
            pop = C.prog(t, it.t_in, 0.28)
            sc = 1.0
            if pop < 1:
                x = pop
                c1, c3 = 1.70158, 2.70158
                sc = 0.72 + 0.28 * (1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2)   # 少し行き過ぎて戻る
            ih = img.size[1]
            top = int(round(bottom - (ih - it.top_pad) ))   # 帯の下の余白（影）は下の端に重ねる
            if sc != 1.0 or alpha < 1:
                w2, h2 = max(1, int(img.size[0] * sc)), max(1, int(ih * sc))
                im2 = img.resize((w2, h2), Image.BILINEAR)
                if alpha < 1:
                    a = np.asarray(im2.split()[3]).astype(np.float32) * alpha
                    im2.putalpha(Image.fromarray(a.astype(np.uint8)))
                px = it.x0 + it.pivot_x - int(it.pivot_x * sc)
                py = top + ih - h2
                comp(layer, im2, int(px), int(py))
            else:
                comp(layer, img, int(it.x0), top)
        arr = np.asarray(layer).copy()
        arr[:, :, 3] = (arr[:, :, 3].astype(np.float32) * fade[:, None] * (1 - end_k)).astype(np.uint8)
        base.alpha_composite(Image.fromarray(arr))
        # ---- 教則の紙 ----
        if t >= t_paper and end_k < 1:
            s, fy = paper_state(t)
            mk = [(b, C.ease_in_out(C.prog(t, t0, d))) for b, t0, d in marks]
            r = paper.render(s, FX, fy, mk)
            if r is not None:
                im, sx0, sy0, left, top = r
                sh, shx, shy = paper.shadow_for(s, left, top)
                shl = Image.new("RGBA", sh.size, (0, 0, 0, 0)); shl.putalpha(sh)
                pl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                pl.paste(shl, (shx, shy), shl)
                pl.alpha_composite(im, (sx0, sy0))
                if end_k > 0:
                    a = np.asarray(pl).copy(); a[:, :, 3] = (a[:, :, 3] * (1 - end_k)).astype(np.uint8)
                    pl = Image.fromarray(a)
                base.alpha_composite(pl)
                # 出典（紙の上の端のすぐ上。紙には重ねない）
                cred_a = int(235 * C.prog(t, t_land - 0.2, 0.4) * (1 - end_k))
                if cred_a > 0:
                    src = C.KYOSOKU_CREDIT + PAPER_PAGE
                    yy = top - 40
                    for ln in C.wrap(_md, src, F_CREDIT, SAFE_RIGHT - 40)[::-1]:
                        text_a(base, (40, yy), ln, F_CREDIT, cred_a / 255)
                        yy -= 34
        # ---- 声・映像のクレジット（上の左に小さく） ----
        ca = 0.8 * (1 - end_k)
        if ca > 0.01:
            yy = 150
            for ln in credit_lines:
                text_a(base, (40, yy), ln, F_CREDIT, ca)
                yy += 34
        # ---- 最後の字幕 ----
        if end_k > 0:
            ov = Image.new("RGBA", (W, H), (0, 0, 0, int(80 * end_k)))
            base.alpha_composite(ov)
            d = ImageDraw.Draw(base)
            for i, ln in enumerate(cap_lines):
                p = C.prog(t, t_end + 0.3 + i * 0.35, 0.3)
                if p <= 0:
                    continue
                layer2 = Image.new("RGBA", (W, 240), (0, 0, 0, 0))
                d2 = ImageDraw.Draw(layer2)
                outlined(d2, (SAFE_RIGHT // 2 + 30, 120), ln, F_CAP, fill=(255, 226, 60) if i == 1 else WHITE, stroke=10)
                sc = 0.8 + 0.2 * C.ease_out(p)
                l2 = layer2.resize((int(W * sc), int(240 * sc)), Image.BILINEAR)
                a = np.asarray(l2).copy(); a[:, :, 3] = (a[:, :, 3] * min(1, p * 2)).astype(np.uint8)
                cx, cy = (SAFE_RIGHT // 2 + 30), 760 + i * 130
                base.alpha_composite(Image.fromarray(a), (int(cx - (SAFE_RIGHT // 2 + 30) * sc), int(cy - 120 * sc)))
            ea = 0.92 * C.prog(t, t_end + 1.1, 0.4)
            if ea > 0.01:
                yy = 1140
                end_lines = C.wrap(_md, C.KYOSOKU_CREDIT, F_END, SAFE_RIGHT - 80) + C.wrap(_md, PAPER_PAGE + "／" + SECTIONS, F_END, SAFE_RIGHT - 80) + credit_lines
                for ln in end_lines:
                    text_a(base, (60, yy), ln, F_END, ea)
                    yy += 44
        return base.convert("RGB")

    return frame, total, track, dict(bubbles=bubbles, t_paper=t_paper, t7=t7, t_mark=t_mark, marks=marks,
                                     t_mark_end=t_mark_end, t_end=t_end, total=total, bg=bg)


def main():
    frame, total, track, info = build()
    v = os.path.join(C.OUT, NAME + "_video.mp4")
    a = os.path.join(C.OUT, NAME + "_audio.wav")
    out = os.path.join(C.OUT, NAME + ".mp4")
    for n, it in info["bubbles"]:
        print(f"  {it.t_in:5.2f}s  {n}  {it.side}")
    print(f"  紙 {info['t_paper']:.2f}s／7 {info['t7']:.2f}s／マーカー {info['t_mark']:.2f}〜{info['t_mark_end']:.2f}s／字幕 {info['t_end']:.2f}s／終わり {total:.2f}s")
    C.encode(frame, total, (W, H), v)
    track.render(total, a)
    C.mux(v, a, out)
    os.remove(v); os.remove(a)
    bs = {n: it.t_in for n, it in reversed(info["bubbles"])}
    last_b = {}
    for n, it in info["bubbles"]:
        last_b[n] = it.t_in
    times = [(bs[1] + 1.0, "新人の問い"), (last_b[3] + 1.5, "先輩の答え"), (last_b[5] + 1.0, "ⅡA"),
             (bs[6] + 1.5, "通報と日誌"), (info["t_mark"] + 0.4, "紙とマーカー"), (info["t_mark_end"] + 0.5, "マーカー済み"),
             (info["t_end"] + 2.5, "まとめ")]
    C.contact_sheet(frame, times, os.path.join(C.OUT, NAME + "_sheet.jpg"))
    for _, _, r in info["bg"].segs:
        r.close()
    print("できた：", out)


if __name__ == "__main__":
    main()
