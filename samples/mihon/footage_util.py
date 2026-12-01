# -*- coding: utf-8 -*-
"""見本 B（make_b_teaser.py）と C（make_c_long_pilot.py）で使う道具。common.py は直さず、足りない分をここに書く。

- ClipPicker：clips.json（{"役": [id, ...]}）と assets/clips/<id>.mp4 から素材を選ぶ。無いときは手元の仮の空撮。
- Footage：素材を時刻に並べ、ffmpeg の rawvideo パイプで1こまずつ読む（全部はメモリに読まない）。
  画面いっぱいに切り抜き（cover）、ゆっくり寄る（push-in）・少し揺れる・前後をクロスフェード。ぼかし・暗くするのは ffmpeg 側で。
- Paper：教則のページ（pdf_page）を、拡大・移動して描く。黄色のマーカーは pdf_find の行の枠に、左から引く。
  原文の画像そのものは加工しない（マーカーを重ねた版を別に作り、引いた所だけ見せる）。
- text_img：白い字に黒いふちの字幕（【】で囲んだ所は黄色）。
- 効果音の足し（マーカーを長く引く音・赤ペン・風の音）と、preset を選べる encode。
"""
import json, math, os, subprocess

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import common as C

ROOT = C.ROOT
FPS = C.FPS
LOCAL_CLIPS = os.path.normpath(os.path.join(ROOT, "..", "..", "footage", "clips"))
# 手元の仮の素材（縦 720x1280）。明るく、字幕が読みやすい順
PLACEHOLDER_ORDER = [41545, 100415, 41401, 28342, 51501, 36615, 5008, 1082, 51502, 529, 4266, 2168, 4999]
PRESET = os.environ.get("MIHON_PRESET", "veryfast")

_dur_cache = {}


def probe_dur(path):
    if path not in _dur_cache:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                           capture_output=True, text=True)
        try:
            _dur_cache[path] = float(r.stdout.strip())
        except ValueError:
            _dur_cache[path] = 10.0
    return _dur_cache[path]


# ---------------- 素材を選ぶ ----------------
class ClipPicker:
    def __init__(self):
        self.real = {}
        self.all_real = []
        p = os.path.join(ROOT, "clips.json")
        if os.path.exists(p):
            try:
                m = json.load(open(p, encoding="utf-8"))
                for role, ids in (m.items() if isinstance(m, dict) else []):
                    if isinstance(ids, (str, int)):
                        ids = [ids]
                    if not isinstance(ids, list):
                        continue
                    paths = [os.path.join(C.ASSETS, "clips", f"{i}.mp4") for i in ids if isinstance(i, (str, int))]
                    paths = [q for q in paths if os.path.exists(q)]
                    if paths:
                        self.real[role] = paths
                        self.all_real += [q for q in paths if q not in self.all_real]
            except Exception as ex:
                print("clips.json が読めない：", ex)
        local = []
        if os.path.isdir(LOCAL_CLIPS):
            have = {os.path.splitext(f)[0]: os.path.join(LOCAL_CLIPS, f) for f in sorted(os.listdir(LOCAL_CLIPS)) if f.endswith(".mp4")}
            local = [have.pop(str(i)) for i in PLACEHOLDER_ORDER if str(i) in have] + list(have.values())
        self.local = local
        self.k_local = 0
        self.k_role = {}
        self.uses = {}
        print("素材：", "clips.json の素材 " + ", ".join(f"{r}={len(v)}" for r, v in self.real.items()) if self.real
              else "clips.json が無い（または素材が無い）ので手元の仮の空撮", )

    def pick(self, role):
        """(path, 何回目に使うか) を返す"""
        cands = list(self.real.get(role, []))
        for q in self.real.get("any", []):
            if q not in cands:
                cands.append(q)
        if not cands:   # その役も any も空 → ほかの役の素材を使う
            cands = list(self.all_real)
            if cands:
                print(f"素材：役 {role} が空なので、ほかの役の素材を使う")
        if cands:
            k = self.k_role.get(role, 0)
            self.k_role[role] = k + 1
            path = cands[k % len(cands)]
        else:
            if not self.local:
                raise FileNotFoundError("空撮の素材がありません")
            path = self.local[self.k_local % len(self.local)]
            self.k_local += 1
        n = self.uses.get(path, 0)
        self.uses[path] = n + 1
        return path, n


# ---------------- 素材を流す ----------------
LOOK_SHARP = "eq=contrast=1.04:saturation=1.06"
LOOK_BG = "boxblur=luma_radius=22:luma_power=2:chroma_radius=10:chroma_power=1,eq=brightness=-0.10:saturation=0.75"


class Seg:
    def __init__(self, t0, t1, path, src=0.0, speed=1.0, zoom=(1.0, 1.07), drift=(0.0, 0.0), look=LOOK_SHARP, shake=1.5):
        self.t0, self.t1, self.path, self.src, self.speed = t0, t1, path, src, speed
        self.zoom, self.drift, self.look, self.shake = zoom, drift, look, shake


class _Reader:
    def __init__(self, seg, size, k0):
        W, H = size
        self.n = W * H * 3
        vf = []
        if abs(seg.speed - 1) > 1e-3:
            vf.append(f"setpts=(PTS-STARTPTS)/{seg.speed:.4f}")
        vf += [f"fps={FPS}", f"scale={W}:{H}:force_original_aspect_ratio=increase:flags=bicubic", f"crop={W}:{H}"]
        if seg.look:
            vf.append(seg.look)
        ss = seg.src + k0 / FPS * seg.speed
        self.p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", f"{ss:.3f}", "-i", seg.path, "-an",
                                   "-vf", ",".join(vf), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                  stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=self.n * 2)
        self.k = k0
        self.last = None

    def read(self):
        b = self.p.stdout.read(self.n) if self.p else b""
        if len(b) == self.n:
            self.last = b
        self.k += 1
        return self.last

    def close(self):
        if self.p:
            try:
                self.p.stdout.close()
                self.p.kill()
                self.p.wait()
            except Exception:
                pass
            self.p = None


class Footage:
    """時刻 t の背景のこま（PIL RGB）を返す。重なった区間はクロスフェード"""

    def __init__(self, size, picker):
        self.size = size
        self.picker = picker
        self.segs = []
        self.readers = {}
        self.black = Image.new("RGB", size, (0, 0, 0))

    # 区間を足す
    def add(self, seg):
        self.segs.append(seg)
        return seg

    def fill(self, role, t0, t1, xin=0.0, look=LOOK_SHARP, speed=1.0, zoom=(1.0, 1.07), max_len=9.0, xfade=0.6,
             cont=None, drift=None, shake=1.5):
        """役 role の素材で [t0-xin, t1) を埋める（長いときは素材を替えてクロスフェード）。最後の区間を返す。
        cont=前の区間：同じ素材の続きから始める（ぼかしへの切り替えなど）"""
        t = t0 - xin
        last = None
        first = True
        k = 0
        while t < t1 - 1e-3:
            if first and cont is not None:
                path = cont.path
                src = cont.src + (t - cont.t0) * cont.speed
            else:
                path, n = self.picker.pick(role)
                d = probe_dur(path)
                src = min(0.3 + 5.0 * n, max(0.0, d - 6.0)) % max(0.5, d - 4.0)
            d = probe_dur(path)
            room = (d - src - 0.25) / speed
            if room < 2.0:   # 続きの尺が足りない → 新しい素材
                path, n = self.picker.pick(role)
                d = probe_dur(path)
                src = 0.3
                room = (d - src - 0.25) / speed
            seg_len = min(room, max_len, t1 - t)
            if t1 - (t + seg_len) < 2.0 and t1 - t <= room:   # 残りが短いならまとめる
                seg_len = t1 - t
            dr = drift if drift is not None else ((0.05, -0.03), (-0.05, 0.02), (0.03, 0.04), (-0.03, -0.04))[(len(self.segs)) % 4]
            last = self.add(Seg(t, t + seg_len, path, src, speed, zoom, dr, look, shake))
            first = False
            k += 1
            t = t + seg_len
            if t < t1 - 1e-3:
                last.t1 = t + xfade   # 次の区間と重ねる
        return last

    def _frame_of(self, seg, t):
        key = id(seg)
        k = int(round((t - seg.t0) * FPS))
        r = self.readers.get(key)
        if r is not None and r.k > k:
            r.close(); r = None
        if r is not None and k - r.k > 12:
            r.close(); r = None
        if r is None:
            r = _Reader(seg, self.size, max(0, k))
            self.readers[key] = r
        b = None
        while r.k <= k:
            b = r.read()
        if b is None:
            return self.black.copy()
        W, H = self.size
        im = Image.frombuffer("RGB", (W, H), b, "raw", "RGB", 0, 1)
        u = C.clamp((t - seg.t0) / max(1e-3, seg.t1 - seg.t0))
        z = seg.zoom[0] + (seg.zoom[1] - seg.zoom[0]) * u
        if z <= 1.0005 and seg.shake <= 0:
            return im.copy()
        z = max(z, 1.0 + 2 * seg.shake / min(W, H) + 0.004)
        bw, bh = W / z, H / z
        cx = W / 2 + seg.drift[0] * W * (u - 0.5) * (1 - 1 / z) * 2
        cy = H / 2 + seg.drift[1] * H * (u - 0.5) * (1 - 1 / z) * 2
        tt = seg.t0 + t
        cx += seg.shake * (math.sin(tt * 1.3) + 0.5 * math.sin(tt * 2.9 + 1))
        cy += seg.shake * (math.sin(tt * 1.1 + 2) + 0.5 * math.sin(tt * 2.3))
        x0 = C.clamp(cx - bw / 2, 0, W - bw)
        y0 = C.clamp(cy - bh / 2, 0, H - bh)
        return im.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + bw, y0 + bh))

    def frame(self, t):
        act = [s for s in self.segs if s.t0 - 1e-6 <= t < s.t1]
        # 終わった区間の読み手を閉じる
        for s in self.segs:
            if (t >= s.t1 or t < s.t0 - 1.0) and id(s) in self.readers:
                self.readers.pop(id(s)).close()
        if not act:
            return self.black.copy()
        act.sort(key=lambda s: s.t0)
        if len(act) == 1:
            return self._frame_of(act[0], t)
        a, b = act[-2], act[-1]
        al = C.ease_in_out((t - b.t0) / max(1e-3, a.t1 - b.t0))
        fa = self._frame_of(a, t)
        fb = self._frame_of(b, t)
        return Image.blend(fa, fb, al)

    def close(self):
        for r in self.readers.values():
            r.close()
        self.readers = {}


# ---------------- 書き出し（preset を選べる版） ----------------
def encode(frame_fn, dur, size, path, preset=None, crf=20, progress=True):
    W, H = size
    tmp = path[:-4] + ".part.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", preset or PRESET, "-crf", str(crf),
                          "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    nf = int(round(dur * FPS))
    import time
    t_start = time.time()
    for i in range(nf):
        im = frame_fn(i / FPS)
        if im.size != (W, H):
            im = im.resize((W, H))
        p.stdin.write(im.convert("RGB").tobytes())
        if progress and i % 300 == 0:
            print(f"  こま {i}/{nf}（{time.time() - t_start:.0f}秒）", flush=True)
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg が失敗しました")
    os.replace(tmp, path)
    return path


# ---------------- 教則の紙 ----------------
MARK_RGB = np.array([255, 226, 48], np.float32) / 255.0


def _marker_mask(w, h, seed):
    """横長のマーカー1本ぶんのマスク（0..1）。上下のふちが少し揺れ、両端が丸い"""
    rng = np.random.default_rng(seed)
    xs = np.arange(w)
    def edge(amp):
        n = rng.standard_normal(w // 40 + 3)
        e = np.interp(xs, np.linspace(0, w, len(n)), n)
        return amp * e + 0.8 * np.sin(xs / 37.0 + rng.uniform(0, 6))
    top = 3 + edge(1.6)
    bot = h - 3 + edge(1.6)
    ys = np.arange(h)[:, None]
    m = np.clip(ys - top[None, :] + 0.5, 0, 1) * np.clip(bot[None, :] - ys + 0.5, 0, 1)
    # 丸い端
    r = h * 0.45
    for x0, sgn in ((0, 1), (w - 1, -1)):
        for dx in range(int(r)):
            x = x0 + sgn * dx
            if 0 <= x < w:
                k = math.sqrt(max(0.0, 1 - ((r - dx) / r) ** 2))
                cy = h / 2
                hh = (h / 2) * k
                m[:, x] *= np.clip(hh - np.abs(np.arange(h) - cy) + 0.5, 0, 1)
    # 濃さのむら
    m *= 0.86 + 0.08 * np.interp(xs, np.linspace(0, w, w // 60 + 2), rng.uniform(-1, 1, w // 60 + 2))[None, :]
    return m


def _char_w(ch):
    """紙面での字の幅の目安（全角=1、半角の英数字=0.55）"""
    if ch.isascii() or "\uff10" <= ch <= "\uff5a":   # 教則の紙面では、全角の数字・英字も細く組まれている
        return 0.55
    return 1.0


def find_boxes(n, text, dpi=300):
    """C.pdf_find で行を見つけ、行の一部だけのときの左右の端を、半角の字を細く数えて見積もり直す"""
    import re as _re
    import unicodedata as _ud
    boxes = C.pdf_find(n, text, dpi)
    k = dpi / 72.0
    # 1) pdfplumber があれば、1字ずつの位置で左右の端を決める（行は pdf_find のまま）
    try:
        import pdfplumber
        with pdfplumber.open(C.pdf_path()) as pdf:
            chars = pdf.pages[n - 1].chars
        seq = []
        for ch in chars:
            for c2 in C._norm(ch["text"]):
                seq.append((c2, ch))
        flat = "".join(c for c, _ in seq)
        target = C._norm(text)
        at = flat.find(target)
        if at >= 0:
            hit = [ch for _, ch in seq[at:at + len(target)]]
            out = []
            for b in boxes:
                on = [ch for ch in hit if abs((ch["top"] + ch["bottom"]) / 2 * k - (b[1] + b[3]) / 2) < (b[3] - b[1]) * 0.7]
                if not on:
                    raise ValueError("行が合わない")
                out.append((min(ch["x0"] for ch in on) * k, b[1], max(ch["x1"] for ch in on) * k, b[3]))
            return out
    except ImportError:
        pass
    except Exception as ex:
        print("find_boxes（pdfplumber）：", ex)
    # 2) 無ければ、半角の字を細く数えて見積もる
    try:
        html = subprocess.run(["pdftotext", "-f", str(n), "-l", str(n), "-bbox-layout", C.pdf_path(), "-"],
                              capture_output=True, text=True, check=True).stdout
        lines = []
        for m in _re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', html, _re.S):
            words = _re.findall(r">([^<]*)</word>", m.group(5))
            lines.append(([float(m.group(i)) for i in range(1, 5)], "".join(words)))
        chars, wts, owner = [], [], []
        for i, (_, s) in enumerate(lines):
            for ch in s:
                nn = _re.sub(r"\s+", "", _ud.normalize("NFKC", ch))
                for c2 in nn:
                    chars.append(c2); wts.append(_char_w(ch) / len(nn)); owner.append(i)
        flat = "".join(chars)
        target = C._norm(text)
        at = flat.find(target)
        if at < 0:
            return boxes
        out = []
        for i in sorted(set(owner[at:at + len(target)])):
            x0, y0, x1, y1 = lines[i][0]
            js = [j for j in range(len(owner)) if owner[j] == i]
            tot = sum(wts[j] for j in js)
            a = sum(wts[j] for j in js if j < at)
            b = sum(wts[j] for j in js if j < at + len(target))
            out.append(((x0 + (x1 - x0) * a / tot) * k, y0 * k, (x0 + (x1 - x0) * b / tot) * k, y1 * k))
        if len(out) == len(boxes) and all(abs(o[1] - q[1]) < 1 for o, q in zip(out, boxes)):
            return out
    except Exception as ex:
        print("find_boxes：見積もり直しをやめて pdf_find の枠を使う", ex)
    return boxes


class Paper:
    """教則のページ n（300dpi）。boxes：そのページで使うマーカーの行の枠（pdf_find の戻り値をつないだもの）"""
    PAD = (8, 4, 8, 7)   # マーカーを行の枠より広げる（左, 上, 右, 下）

    def __init__(self, n, boxes):
        self.n = n
        P = C.pdf_page(n)
        self.W, self.H = P.size
        a = np.asarray(P).astype(np.float32)
        out = a.copy()
        self.boxes = []
        for i, (x0, y0, x1, y1) in enumerate(boxes):
            bx0, by0 = int(x0 - self.PAD[0]), int(y0 - self.PAD[1])
            bx1, by1 = int(math.ceil(x1 + self.PAD[2])), int(math.ceil(y1 + self.PAD[3]))
            m = _marker_mask(bx1 - bx0, by1 - by0, seed=n * 100 + i)[:, :, None]
            reg = out[by0:by1, bx0:bx1]
            out[by0:by1, bx0:bx1] = reg * (1 - m * (1 - MARK_RGB[None, None, :]))
            self.boxes.append((bx0, by0, bx1, by1))
        Hm = Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))
        self.levels = [(1.0, P, Hm)]
        for l in (0.5, 0.25):
            sz = (int(self.W * l), int(self.H * l))
            self.levels.append((l, P.resize(sz, Image.LANCZOS), Hm.resize(sz, Image.LANCZOS)))
        self._shadow_cache = {}

    def box_index(self, box):
        """pdf_find の枠 → self.boxes の番号"""
        x0, y0 = int(box[0] - self.PAD[0]), int(box[1] - self.PAD[1])
        for i, b in enumerate(self.boxes):
            if b[0] == x0 and b[1] == y0:
                return i
        raise KeyError(box)

    def _level(self, s):
        for l, P, Hm in reversed(self.levels):
            if l >= s * 0.98:
                return l, P, Hm
        return self.levels[0]

    def _shadow(self, canvas, rect, s, opacity=110):
        x0, y0, x1, y1 = rect
        CW, CH = canvas.size
        if x0 <= 0 and y0 <= 0 and x1 >= CW and y1 >= CH:
            return
        rad = max(6.0, 40 * s)
        off = max(3.0, 14 * s)
        q = 4
        pad = rad * 2.2
        sx0, sy0, sx1, sy1 = x0 - pad, y0 - pad + off, x1 + pad, y1 + pad + off
        # 見える所だけ
        vx0, vy0 = max(0, int(sx0)), max(0, int(sy0))
        vx1, vy1 = min(CW, int(sx1) + 1), min(CH, int(sy1) + 1)
        if vx1 <= vx0 or vy1 <= vy0:
            return
        key = (int((x1 - x0) / q), int((y1 - y0) / q), int(rad / q))
        sm = self._shadow_cache.get(key)
        if sm is None:
            w, h, r = key
            pq = int(pad / q)
            sm = Image.new("L", (w + 2 * pq, h + 2 * pq), 0)
            ImageDraw.Draw(sm).rectangle((pq, pq, pq + w, pq + h), fill=opacity)
            sm = sm.filter(ImageFilter.GaussianBlur(max(1, r)))
            if len(self._shadow_cache) > 64:
                self._shadow_cache.clear()
            self._shadow_cache[key] = sm
        fw, fh = sx1 - sx0, sy1 - sy0
        kx, ky = sm.size[0] / fw, sm.size[1] / fh
        box = (max(0.0, (vx0 - sx0) * kx), max(0.0, (vy0 - sy0) * ky),
               min(sm.size[0], (vx1 - sx0) * kx), min(sm.size[1], (vy1 - sy0) * ky))
        m = sm.resize((vx1 - vx0, vy1 - vy0), Image.BILINEAR, box=box)
        canvas.paste((0, 0, 0), (vx0, vy0), m)

    def draw(self, canvas, s, ox, oy, R=None, prog=None, shadow=True, clip=None):
        """画面の座標 = (ox, oy) + s × ページの座標。R=見せる範囲（ページの座標）。prog={枠の番号: 0..1}"""
        R = R or (0, 0, self.W, self.H)
        CW, CH = canvas.size
        cx0, cy0, cx1, cy1 = clip or (0, 0, CW, CH)
        sx0, sy0, sx1, sy1 = ox + s * R[0], oy + s * R[1], ox + s * R[2], oy + s * R[3]
        if shadow:
            self._shadow(canvas, (sx0, sy0, sx1, sy1), s)
        vx0, vy0 = max(cx0, int(round(sx0))), max(cy0, int(round(sy0)))
        vx1, vy1 = min(cx1, int(round(sx1))), min(cy1, int(round(sy1)))
        if vx1 <= vx0 or vy1 <= vy0:
            return (sx0, sy0, sx1, sy1)
        l, P, Hm = self._level(s)
        k = l / s

        LW, LH = P.size

        def src(x0, y0, x1, y1):
            return (min(LW, max(0.0, (x0 - ox) * k)), min(LH, max(0.0, (y0 - oy) * k)),
                    min(LW, max(0.0, (x1 - ox) * k)), min(LH, max(0.0, (y1 - oy) * k)))
        canvas.paste(P.resize((vx1 - vx0, vy1 - vy0), Image.BILINEAR, box=src(vx0, vy0, vx1, vy1)), (vx0, vy0))
        for i, p in (prog or {}).items():
            if p <= 0:
                continue
            bx0, by0, bx1, by1 = self.boxes[i]
            hx1 = bx0 + (bx1 - bx0) * C.clamp(p)
            X0, Y0 = int(round(ox + s * bx0)), int(round(oy + s * by0))
            X1, Y1 = int(round(ox + s * hx1)), int(round(oy + s * by1))
            X0, Y0, X1, Y1 = max(X0, vx0), max(Y0, vy0), min(X1, vx1), min(Y1, vy1)
            if X1 - X0 < 1 or Y1 - Y0 < 1:
                continue
            canvas.paste(Hm.resize((X1 - X0, Y1 - Y0), Image.BILINEAR, box=src(X0, Y0, X1, Y1)), (X0, Y0))
        return (sx0, sy0, sx1, sy1)


def sweep_progress(groups, t):
    """groups=[(枠の番号のリスト, 幅のリスト, t0, t1)] → {枠の番号: 0..1}。1つのグループの中は左上の行から順に引く"""
    out = {}
    for idx, widths, t0, t1 in groups:
        tot = sum(widths)
        gap = 0.12
        span = max(0.2, (t1 - t0) - gap * (len(idx) - 1))
        tt = t0
        for i, w in zip(idx, widths):
            d = span * w / tot
            out[i] = max(out.get(i, 0.0), C.clamp((t - tt) / d))
            tt += d + gap
    return out


def sweep_times(groups):
    """各行の (始まり, 長さ, 枠の番号)：マーカーの音を置くのに使う"""
    res = []
    for idx, widths, t0, t1 in groups:
        tot = sum(widths)
        gap = 0.12
        span = max(0.2, (t1 - t0) - gap * (len(idx) - 1))
        tt = t0
        for i, w in zip(idx, widths):
            d = span * w / tot
            res.append((tt, d, i))
            tt += d + gap
    return res


# ---------------- 字幕 ----------------
_text_cache = {}
YELLOW = (255, 222, 40)
RED = (226, 38, 38)


def _runs(line, fill, emph):
    out, cur, on = [], "", False
    for ch in line:
        if ch in "【】":
            if cur:
                out.append((cur, emph if on else fill))
            cur = ""
            on = ch == "【"
            continue
        cur += ch
    if cur:
        out.append((cur, emph if on else fill))
    return out


def text_img(text, size, weight="Black", fill=(255, 255, 255), stroke=None, stroke_fill=(0, 0, 0), align="center",
             line_h=1.28, emph=YELLOW, shadow=0, tracking=0):
    """複数行（\n 区切り）の字を RGBA で返す。【】の中は emph の色"""
    key = (text, size, weight, fill, stroke, stroke_fill, align, line_h, emph, shadow, tracking)
    if key in _text_cache:
        return _text_cache[key]
    f = C.font(weight, size)
    sw = int(round(size * 0.13)) if stroke is None else stroke
    lines = text.split("\n")
    tmp = ImageDraw.Draw(Image.new("L", (4, 4)))

    def run_w(s):
        return tmp.textlength(s, font=f) + tracking * len(s)
    runs = [_runs(l, fill, emph) for l in lines]
    widths = [sum(run_w(s) for s, _ in r) for r in runs]
    lh = int(size * line_h)
    pad = sw + 6 + shadow * 2
    asc, desc = f.getmetrics()
    top_gap = int(asc - size * 0.95)   # ascender の上の空き（字の上を詰める）
    Wd = int(max(widths) + 2 * pad) + 2
    Hd = int(lh * (len(lines) - 1) + asc + desc - top_gap + 2 * pad)
    im = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)

    def positions():
        for li, (r, w) in enumerate(zip(runs, widths)):
            x = pad + (0 if align == "left" else (max(widths) - w) / (2 if align == "center" else 1))
            y = pad + li * lh - top_gap
            for s, col in r:
                if tracking:
                    for ch in s:
                        yield x, y, ch, col
                        x += tmp.textlength(ch, font=f) + tracking
                else:
                    yield x, y, s, col
                    x += run_w(s)
    if shadow:
        sh = Image.new("RGBA", (Wd, Hd), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        for x, y, s, col in positions():
            sd.text((x + shadow * 0.6, y + shadow), s, font=f, fill=(0, 0, 0, 170), stroke_width=sw, stroke_fill=(0, 0, 0, 170))
        sh = sh.filter(ImageFilter.GaussianBlur(shadow))
        im = Image.alpha_composite(im, sh)
        d = ImageDraw.Draw(im)
    if sw > 0:
        for x, y, s, col in positions():
            d.text((x, y), s, font=f, fill=stroke_fill, stroke_width=sw, stroke_fill=stroke_fill)
    for x, y, s, col in positions():
        d.text((x, y), s, font=f, fill=col)
    im.info["pad"] = pad
    _text_cache[key] = im
    return im


def paste(canvas, im, x, y, anchor="mm", alpha=1.0, scale=1.0):
    """RGBA を (x, y) に置く。anchor：l/m/r × t/m/b"""
    if alpha <= 0.003:
        return
    if abs(scale - 1) > 1e-3:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BILINEAR)
    w, h = im.size
    ax = {"l": 0, "m": w / 2, "r": w}[anchor[0]]
    ay = {"t": 0, "m": h / 2, "b": h}[anchor[1]]
    m = im.getchannel("A")
    if alpha < 0.997:
        m = m.point(lambda v: int(v * alpha))
    canvas.paste(im.convert("RGB"), (int(round(x - ax)), int(round(y - ay))), m)


def chunk_times(t0, dur, chunks):
    """読み上げ1文の中で、字幕の各かたまりが出る時刻（字数の割合で配る）"""
    def n(s):
        return max(1, len(s.replace("\n", "").replace("【", "").replace("】", "")))
    tot = sum(n(c) for c in chunks)
    a, b = t0 + 0.05, t0 + max(0.2, dur - 0.12)
    res, acc = [], 0
    for c in chunks:
        res.append(a + (b - a) * acc / tot)
        acc += n(c)
    return res


def frac_of(sentence, word):
    """文の中で word が始まる位置（0..1）"""
    i = sentence.find(word)
    return max(0, i) / max(1, len(sentence))


def red_circle(draw, box, p, width=7, seed=0, color=RED):
    """手書きの赤ペンの丸（p=0..1 で描きかけ）"""
    if p <= 0:
        return
    x0, y0, x1, y1 = box
    cx, cy, rx, ry = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    rng = np.random.default_rng(seed)
    ph = rng.uniform(0, 6)
    a0 = -2.4
    total = 2 * math.pi * 1.12
    n = 90
    pts = []
    for i in range(int(n * C.clamp(p)) + 1):
        a = a0 + total * i / n
        wob = 1 + 0.025 * math.sin(a * 3 + ph) + 0.05 * (i / n)
        pts.append((cx + rx * wob * math.cos(a), cy + ry * wob * math.sin(a) - 4 * (i / n)))
    if len(pts) > 1:
        draw.line(pts, fill=color, width=width, joint="curve")
        r = width / 2
        for q in (pts[0], pts[-1]):
            draw.ellipse((q[0] - r, q[1] - r, q[0] + r, q[1] + r), fill=color)


# ---------------- 効果音の足し ----------------
SR = C.SR


def _bandnoise(n, lo, hi, seed):
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(n)
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(n, 1 / SR)
    X *= ((f > lo) & (f < hi)).astype(float) * 1.0
    y = np.fft.irfft(X, n)
    return (y / (np.max(np.abs(y)) + 1e-9)).astype(np.float32)


def marker_sfx(dur, seed=1, gain=0.11):
    r = C.recorded("marker", 0.35, dur)
    if r is not None:
        return r
    n = max(1, int(SR * dur))
    x = _bandnoise(n, 1800, 7000, seed)
    t = np.arange(n) / SR
    am = 0.55 + 0.45 * np.abs(np.sin(2 * np.pi * 5.5 * t + seed))
    env = np.minimum(1, t / 0.03) * np.minimum(1, (dur - t) / 0.06).clip(0, 1)
    return (gain * x * am * env).astype(np.float32)


def pen_sfx(dur=0.42, seed=7, gain=0.13):
    r = C.recorded("marker", 0.35, dur)
    if r is not None:
        return r
    n = int(SR * dur)
    x = _bandnoise(n, 900, 5000, seed)
    t = np.arange(n) / SR
    am = 0.5 + 0.5 * np.abs(np.sin(2 * np.pi * 3.2 * t))
    env = np.minimum(1, t / 0.02) * np.clip((dur - t) / 0.08, 0, 1)
    return (gain * x * am * env).astype(np.float32)


def wind_bed(dur, seed=5, gain=0.035, fade=1.5):
    n = int(SR * dur) + 1
    if os.path.exists(os.path.join(C.ASSETS, "audio", "bgm1.wav")):   # BGM があるときは風の音を入れない
        return np.zeros(n, np.float32)
    x = _bandnoise(n, 60, 700, seed)
    t = np.arange(n) / SR
    am = 0.65 + 0.25 * np.sin(2 * np.pi * t / 7.1 + 1) + 0.1 * np.sin(2 * np.pi * t / 2.9)
    env = np.clip(t / fade, 0, 1) * np.clip((dur - t) / fade, 0, 1)
    return (gain * x * am * env).astype(np.float32)


def boom(seed=2, gain=0.30):
    """題名やQの字が出るときの低い音"""
    r = C.recorded("impact", 0.5, 1.8)
    if r is not None:
        return r
    n = int(SR * 1.2)
    t = np.arange(n) / SR
    x = np.sin(2 * np.pi * (55 + 25 * np.exp(-t * 6)) * t) * np.exp(-t * 2.8)
    x += 0.25 * _bandnoise(n, 40, 300, seed) * np.exp(-t * 5)
    return (gain * x * np.minimum(1, t / 0.008)).astype(np.float32)


def fade_black(im, a):
    """a=0..1 で黒にする"""
    if a <= 0.003:
        return im
    if a >= 0.997:
        return Image.new("RGB", im.size, (0, 0, 0))
    return Image.blend(im, Image.new("RGB", im.size, (0, 0, 0)), a)
