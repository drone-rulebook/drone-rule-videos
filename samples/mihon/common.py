# -*- coding: utf-8 -*-
"""見本動画（2026-11-29「いろんな動画を試す」）の共通の道具。

- 声：VOICEVOX（環境変数 VOICEVOX_URL、既定 http://127.0.0.1:50021）。話者は名前とスタイルで指定する。
  エンジンが無い所（手元の試し）では、字数から長さを見積もった無音を返す（絵の確かめだけできる）。
- 教則：assets/002010810.pdf（Actions が国土交通省のサイトから取る。手元では環境変数 KYOSOKU_PDF でも指定できる）。
  pdf_page() でページの画像、pdf_find() で文のある行の枠（画像の座標）を返す。
- 文字：Noto Sans CJK JP（fonts-noto-cjk）。
- 書き出し：encode() で絵を ffmpeg に流し、mux() で音を付ける。H.264（yuv420p）＋AAC・faststart。
"""
import hashlib, io, json, os, re, subprocess, unicodedata, urllib.parse, urllib.request, wave

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(ROOT, "out")
CACHE = os.path.join(ROOT, ".cache")
ASSETS = os.path.join(ROOT, "assets")
SR = 48000
FPS = 30
VOICEVOX_URL = os.environ.get("VOICEVOX_URL", "http://127.0.0.1:50021")
for d in (OUT, CACHE, ASSETS):
    os.makedirs(d, exist_ok=True)

# ---------------- 文字 ----------------
_FONT_FILES = {
    "Black": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Black.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"],
    "Bold": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"],
    "Medium": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc", "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"],
    "Regular": ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"],
    "SerifBold": ["/usr/share/fonts/opentype/noto/NotoSerifCJK-Bold.ttc"],
}
_font_cache = {}


def font(weight="Bold", size=60):
    """Noto Sans CJK JP（.ttc の中の JP を選ぶ）"""
    key = (weight, int(size))
    if key in _font_cache:
        return _font_cache[key]
    for path in _FONT_FILES.get(weight, _FONT_FILES["Bold"]):
        if os.path.exists(path):
            for idx in range(6):
                try:
                    f = ImageFont.truetype(path, int(size), index=idx)
                except Exception:
                    break
                if "JP" in f.getname()[0]:
                    _font_cache[key] = f
                    return f
    raise RuntimeError("日本語のフォントがありません（fonts-noto-cjk を入れる）：" + weight)


def text_w(draw, s, f):
    return draw.textlength(s, font=f)


def wrap(draw, s, f, max_w):
    """日本語を1字ずつ折り返す（行頭に句読点を置かない程度の簡単な禁則）"""
    lines, cur = [], ""
    for ch in s:
        if ch == "\n":
            lines.append(cur); cur = ""; continue
        if text_w(draw, cur + ch, f) > max_w and cur:
            if ch in "、。」）！？":
                cur += ch; lines.append(cur); cur = ""; continue
            lines.append(cur); cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines


# ---------------- 声 ----------------
_engine_ok = None


def _vv(path, params=None, body=None, timeout=120, raw=False):
    url = VOICEVOX_URL + path + ("?" + urllib.parse.urlencode(params) if params else "")
    data = json.dumps(body).encode("utf-8") if body is not None else (b"" if path not in ("/speakers", "/version", "/speaker_info") else None)
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"} if data is not None else {})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read()
    return b if raw else json.loads(b.decode("utf-8"))


def engine_ok():
    global _engine_ok
    if _engine_ok is None:
        try:
            _vv("/version", timeout=5)
            _engine_ok = True
        except Exception:
            _engine_ok = False
            print("注意：VOICEVOX が無いので、声は無音で長さだけ見積もります")
    return _engine_ok


def speaker_id(name, style="ノーマル"):
    for sp in _vv("/speakers"):
        if sp["name"] == name:
            for st in sp["styles"]:
                if st["name"] == style:
                    return st["id"]
            return sp["styles"][0]["id"]
    raise KeyError("話者が見つかりません：" + name)


def tts(text, speaker="青山龍星", style="ノーマル", speed=1.0, pitch=0.0, intonation=1.0, volume=1.0, pause=0.0):
    """読み上げ。(float32 の波形 SR=48000, 秒) を返す。結果は .cache に残す"""
    key = hashlib.sha1(json.dumps([text, speaker, style, speed, pitch, intonation, volume, pause], ensure_ascii=False).encode()).hexdigest()[:16]
    path = os.path.join(CACHE, key + ".wav")
    if not os.path.exists(path):
        if not engine_ok():
            n = int(SR * max(0.8, len(re.sub(r"[、。！？\s]", "", text)) / (7.5 * speed)))
            return np.zeros(n, np.float32), n / SR
        sid = speaker_id(speaker, style)
        q = _vv("/audio_query", {"text": text, "speaker": sid})
        q.update(speedScale=speed, pitchScale=pitch, intonationScale=intonation, volumeScale=volume,
                 outputSamplingRate=SR, outputStereo=False, prePhonemeLength=0.05, postPhonemeLength=0.1 + pause)
        wav = _vv("/synthesis", {"speaker": sid}, body=q, raw=True)
        open(path, "wb").write(wav)
    with wave.open(path) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
        if w.getframerate() != SR:
            idx = np.linspace(0, len(a) - 1, int(len(a) * SR / w.getframerate()))
            a = np.interp(idx, np.arange(len(a)), a).astype(np.float32)
    return a, len(a) / SR


def voice_credit(*names):
    return "音声：" + "・".join("VOICEVOX:" + n for n in names)


# ---------------- 効果音（合成） ----------------
def _env(n, a=0.005, r=0.08):
    t = np.arange(n) / SR
    e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4))
    return e.astype(np.float32)


_rec_cache = {}


def recorded(kind, gain=0.5, max_sec=None):
    """assets/audio/<kind>.wav（録音した効果音。Mixkit の無料素材を fetch_assets.py audio で取る）があれば波形を返す。無ければ None"""
    path = os.path.join(ASSETS, "audio", kind + ".wav")
    if not os.path.exists(path):
        return None
    if path not in _rec_cache:
        with wave.open(path) as w:
            a = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
            if w.getnchannels() == 2:
                a = a.reshape(-1, 2).mean(axis=1)
        _rec_cache[path] = a
    a = _rec_cache[path]
    if max_sec:
        a = a[:int(SR * max_sec)].copy()
        k = min(len(a), int(SR * 0.08))
        if k > 0:
            a[-k:] *= np.linspace(1, 0, k, dtype=np.float32)
    return (a * gain).astype(np.float32)


_REC_GAIN = {"pop": 0.35, "tick": 0.45, "whoosh": 0.45, "ding": 0.45, "marker": 0.35, "paper": 0.45, "impact": 0.5}
_REC_MAX = {"marker": 0.6}


def sfx(kind, seed=1):
    r = recorded(kind, _REC_GAIN.get(kind, 0.45), _REC_MAX.get(kind))
    if r is not None:
        return r
    rng = np.random.default_rng(seed)
    if kind == "pop":
        n = int(SR * 0.12); t = np.arange(n) / SR
        return (0.35 * np.sin(2 * np.pi * (880 - 2400 * t) * t) * _env(n, 0.002, 0.04)).astype(np.float32)
    if kind == "tick":
        n = int(SR * 0.05)
        return (0.25 * rng.standard_normal(n) * _env(n, 0.001, 0.006)).astype(np.float32)
    if kind == "whoosh":
        n = int(SR * 0.35); x = rng.standard_normal(n)
        x = np.convolve(x, np.ones(30) / 30, "same")
        w = np.sin(np.linspace(0, np.pi, n)) ** 2
        return (0.5 * x * w).astype(np.float32)
    if kind == "ding":
        n = int(SR * 0.9); t = np.arange(n) / SR
        x = np.sin(2 * np.pi * 1318.5 * t) + 0.5 * np.sin(2 * np.pi * 1975.5 * t)
        return (0.22 * x * _env(n, 0.003, 0.35)).astype(np.float32)
    if kind == "marker":   # マーカーを引く音
        n = int(SR * 0.45); x = rng.standard_normal(n)
        x = np.convolve(x, np.ones(6) / 6, "same") * (0.6 + 0.4 * np.sin(np.linspace(0, 30, n)))
        return (0.12 * x * np.sin(np.linspace(0, np.pi, n))).astype(np.float32)
    if kind == "paper":
        n = int(SR * 0.4); x = rng.standard_normal(n)
        x = np.convolve(x, np.ones(3) / 3, "same")
        return (0.18 * x * _env(n, 0.01, 0.12)).astype(np.float32)
    raise KeyError(kind)


class Track:
    """音を時刻に置いていき、最後に1本の wav にする"""

    def __init__(self):
        self.items = []

    def add(self, t, samples, gain=1.0):
        self.items.append((float(t), np.asarray(samples, np.float32) * gain))

    def render(self, dur, path):
        n = int(SR * dur) + 1
        a = np.zeros(n, np.float32)
        for t, s in self.items:
            i = int(t * SR)
            if i >= n:
                continue
            m = min(len(s), n - i)
            a[i:i + m] += s[:m]
        peak = float(np.max(np.abs(a))) if len(a) else 0
        if peak > 0.98:
            a *= 0.98 / peak
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((a * 32767).astype(np.int16).tobytes())
        return path


# ---------------- 書き出し ----------------
def encode(frame_fn, dur, size, path, fps=FPS, crf=20):
    """frame_fn(t) -> PIL.Image（RGB, size）。一時ファイルに書いてから名前を変える"""
    W, H = size
    tmp = path[:-4] + ".part.mp4"
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", str(crf),
                          "-pix_fmt", "yuv420p", "-movflags", "+faststart", tmp], stdin=subprocess.PIPE)
    nf = int(round(dur * fps))
    for i in range(nf):
        im = frame_fn(i / fps)
        if im.size != (W, H):
            im = im.resize((W, H))
        p.stdin.write(im.convert("RGB").tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError("ffmpeg が失敗しました")
    os.replace(tmp, path)
    return path


def bgm_for(out):
    """bgm.json（{"出力名": "bgm1", ...}）で決めた BGM の wav。無ければ None"""
    name = os.path.splitext(os.path.basename(out))[0]
    try:
        m = json.load(open(os.path.join(ROOT, "bgm.json"), encoding="utf-8"))
    except Exception:
        return None
    key = m.get(name)
    if not key:
        return None
    p = os.path.join(ASSETS, "audio", key + ".wav")
    return p if os.path.exists(p) else None


def mux(video, wav, out, bgm="auto", bgm_db=-21.0):
    """声と効果音の wav に、BGM（あれば）を声の下で下げながら（ダッキング）重ねて付ける"""
    tmp = out[:-4] + ".part.mp4"
    music = bgm_for(out) if bgm == "auto" else bgm
    if music:
        with wave.open(wav) as w:
            dur = w.getnframes() / w.getframerate()
        fc = (f"[2:a]aresample=48000,aformat=channel_layouts=mono,volume={bgm_db}dB,"
              f"afade=t=in:d=1.2,afade=t=out:st={max(0.1, dur - 2.0):.2f}:d=2.0[m];"
              "[1:a]aresample=48000,asplit=2[v1][v2];"
              "[m][v1]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=350[md];"
              "[v2][md]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[a]")
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", wav, "-stream_loop", "-1", "-i", music,
               "-filter_complex", fc, "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k",
               "-t", f"{dur:.3f}", "-movflags", "+faststart", tmp]
    else:
        cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", video, "-i", wav, "-map", "0:v", "-map", "1:a",
               "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp]
    subprocess.run(cmd, check=True)
    os.replace(tmp, out)
    return out


def contact_sheet(frame_fn, times, path, thumb_w=360):
    ims = [frame_fn(t) for t, _ in times]
    W, H = ims[0].size
    th = int(H * thumb_w / W)
    sheet = Image.new("RGB", (len(ims) * (thumb_w + 8) + 8, th + 56), (235, 236, 240))
    d = ImageDraw.Draw(sheet)
    f = font("Bold", 20)
    for k, (im, (t, label)) in enumerate(zip(ims, times)):
        x = 8 + k * (thumb_w + 8)
        sheet.paste(im.resize((thumb_w, th), Image.LANCZOS), (x, 8))
        d.text((x + thumb_w / 2, th + 32), f"{t:.1f}秒 {label}", font=f, fill=(40, 44, 60), anchor="mm")
    sheet.save(path, quality=88)
    return path


# ---------------- 動きの道具 ----------------
def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def ease_out(x):
    x = clamp(x)
    return 1 - (1 - x) ** 3


def ease_in_out(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def prog(t, t0, dur):
    return clamp((t - t0) / max(dur, 1e-6))


# ---------------- 教則（PDF） ----------------
def pdf_path():
    p = os.environ.get("KYOSOKU_PDF") or os.path.join(ASSETS, "002010810.pdf")
    if not os.path.exists(p):
        raise FileNotFoundError("教則のPDFがありません：" + p)
    return p


def pdf_page(n, dpi=300):
    """n はPDFのページ番号（1から）。白い紙の画像（RGB）"""
    out = os.path.join(CACHE, f"kyosoku_p{n}_{dpi}")
    png = out + ".png"
    if not os.path.exists(png):
        subprocess.run(["pdftoppm", "-f", str(n), "-l", str(n), "-r", str(dpi), "-png", "-singlefile", pdf_path(), out], check=True)
    return Image.open(png).convert("RGB")


def _norm(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))


def pdf_find(n, text, dpi=300):
    """ページ n で text を含む行（複数行にまたがってもよい）の枠を、画像の座標 [(x0,y0,x1,y1), ...] で返す"""
    html = subprocess.run(["pdftotext", "-f", str(n), "-l", str(n), "-bbox-layout", pdf_path(), "-"],
                          capture_output=True, text=True, check=True).stdout
    lines = []
    for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', html, re.S):
        words = re.findall(r">([^<]*)</word>", m.group(5))
        lines.append(([float(m.group(i)) for i in range(1, 5)], "".join(words)))
    k = dpi / 72.0
    target = _norm(text)
    flat, owners = "", []
    for i, (_, s) in enumerate(lines):
        ns = _norm(s)
        flat += ns
        owners += [i] * len(ns)
    at = flat.find(target)
    if at < 0:
        raise ValueError(f"ページ {n} に見つかりません：{text}")
    idx = sorted(set(owners[at:at + len(target)]))
    boxes = []
    for i in idx:
        x0, y0, x1, y1 = lines[i][0]
        # 行の中の一部だけのときは、字の位置を割合で見積もる（全角の等幅に近い前提）
        ns = _norm(lines[i][1])
        start = max(0, at - sum(len(_norm(lines[j][1])) for j in range(i)))
        end = min(len(ns), at + len(target) - sum(len(_norm(lines[j][1])) for j in range(i)))
        fx0 = x0 + (x1 - x0) * start / max(1, len(ns))
        fx1 = x0 + (x1 - x0) * end / max(1, len(ns))
        boxes.append((fx0 * k, y0 * k, fx1 * k, y1 * k))
    return boxes


def paper_shadow(im, radius=18, offset=(0, 10), opacity=90):
    """紙の画像に落ち影を付けた RGBA を返す"""
    W, H = im.size
    pad = radius * 3
    base = Image.new("RGBA", (W + pad * 2, H + pad * 2), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, opacity))
    base.paste(sh, (pad + offset[0], pad + offset[1]))
    base = base.filter(ImageFilter.GaussianBlur(radius))
    base.paste(im.convert("RGBA"), (pad, pad))
    return base, pad


KYOSOKU_CREDIT = "出典：国土交通省「無人航空機の飛行の安全に関する教則」（第5版）"
