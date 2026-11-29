# -*- coding: utf-8 -*-
"""見本 B：ショート「現場の映像」×「長尺の予告（概要版）」（縦 1080x1920・約40秒）。出力 out/b_teaser.mp4

実写の空撮が全面に流れ、太い字幕（白い字に黒いふち）。①②③の番号を大きく。
各項目で、画面の下半分（YouTube の下の帯より上）に教則のページの切り抜きが紙のまま滑り込み、
カメラが寄って、黄色のマーカーが該当の行を左から引く（マーカーの先をカメラが追う）。
時刻はすべて tts() の秒数から組む。
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw

import common as C
import footage_util as F

W, H = 1080, 1920
NAME = "b_teaser"
SPK = dict(speaker="玄野武宏", style="ノーマル", speed=1.1)
# 縦の安全な範囲：下 380px・右 140px はボタンや題名が重なる
SAFE_L, SAFE_R, SAFE_B = 56, 940, 1540
SUB_CX = (SAFE_L + SAFE_R) / 2          # 字幕の中心（右のボタンを避けて少し左）
SUB_Y_PAPER = 830                       # 紙があるときの字幕の中心
SUB_Y_FREE = 1190                       # 紙が無いときの字幕の中心
PAPER_CY = 1262                         # 紙の中心の高さ
PAPER_TOP, PAPER_BOT = 1010, 1528       # 紙を置いてよい高さ
CREDIT_SMALL = C.voice_credit("玄野武宏") + "　映像：Mixkit"

INTRO = [
    ("橋や鉄塔の点検でドローンを飛ばす人へ。", ["橋や鉄塔の点検で\nドローンを飛ばす人へ"]),
    ("教則の『30メートル』のルールを、3つだけ確かめます。", ["教則の【『30メートル』】の\nルールを、3つだけ確かめます"]),
]

POINTS = [
    dict(num="1", head="橋梁も鉄塔も電線も\n『物件』", role="tower", page=22, pno=16,
         crop=(330, 958, 2290, 1340),
         sents=[("ひとつめ。30メートルの距離を保つ相手の『物件』には、橋梁、鉄塔、電柱、電線も入ります。",
                 ["ひとつめ", "30メートルの距離を保つ\n相手の【『物件』】には、", "【橋梁、鉄塔、電柱、電線】も\n入ります"]),
                ("樹木や雑草は、物件に当たりません。", ["【樹木や雑草】は、\n物件に当たりません"])],
         marks=[("工作物：ビル、住居、工場、倉庫、橋梁、高架、水門、変電所、鉄塔、電柱、電線、信号機、街灯 等", 0, "橋梁"),
                ("土地や自然物（樹木、雑草等）などは、「物件」に該当しない。", 1, None)]),
    dict(num="2", head="自分や関係者が\n所有・管理する\n物件は対象外", role="bridge", page=22, pno=16,
         crop=(330, 505, 2290, 968),
         sents=[("ふたつめ。飛ばす人や、その関係者が所有、または管理する物件は、この『人又は物件』に当たりません。",
                 ["ふたつめ", "飛ばす人や、その関係者が\n所有、または管理する物件は、", "この【『人又は物件』】に\n当たりません"])],
         marks=[("無人航空機を飛行させる者及びその関係者並びにこれらの者が所有又は管理する物件は該当しない。", 0, "飛ばす人や")]),
    dict(num="3", head="150m以上でも、煙突・\n鉄塔から30m以内は\n禁止空域の外", role="chimney", page=24, pno=18,
         crop=(330, 338, 2290, 722),
         sents=[("みっつめ。高さ150メートル以上でも、煙突や鉄塔など高い構造物から30メートル以内の空域は、飛行禁止空域から外れます。",
                 ["みっつめ", "高さ150メートル以上でも、", "煙突や鉄塔など高い構造物から\n【30メートル以内】の空域は、", "飛行禁止空域から【外れます】"]),
                ("ただし、その構造物の関係者でなければ、第三者の物件から30メートル以内の飛行になるので、その飛行の方法の手続きは必要です。",
                 ["ただし、その構造物の\n関係者でなければ、", "第三者の物件から30メートル\n以内の飛行になるので、",
                  "その飛行の方法の手続きは\n【必要です】"])],
         marks=[("当該構造物から３０メートル以内の空域については、無人航空機の飛行禁止空域から除外されている。", 0, "構造物から"),
                ("第三者又は第三者の物件から３０メートル以内の飛行に該当することから、当該飛行の方法に関する手続き等は必要となる。", 1, "第三者の物件")]),
]

OUTRO_VOICE = "問題と解説は、長尺の本編で。"
OUTRO_CAP1 = "くわしくは長尺の本編で"
OUTRO_CAP2 = "インフラ点検で飛ばす人の学科"
SOURCE = C.KYOSOKU_CREDIT + "p.16・p.18"


def build():
    picker = F.ClipPicker()
    fg = F.Footage((W, H), picker)
    tr = C.Track()
    caps = []          # [t0, t1, text, y]
    sent_ends = []

    def say(t, text, chunks, y):
        a, d = C.tts(text, **SPK)
        tr.add(t, a)
        for c, tc in zip(chunks, F.chunk_times(t, d, chunks)):
            caps.append([tc, None, c, y])
        sent_ends.append(t + d)
        return d

    # ---- 0. 入り ----
    t = 0.12
    for text, chunks in INTRO:
        d = say(t, text, chunks, SUB_Y_FREE)
        t += d + 0.28
    intro_end = t + 0.1
    fg.fill("bridge", 0, intro_end, max_len=12)

    # ---- ①②③ ----
    pages = {}
    for P in POINTS:
        boxes = []
        for mt, _, _ in P["marks"]:
            boxes += F.find_boxes(P["page"], mt)
        P["boxes_raw"] = [F.find_boxes(P["page"], mt) for mt, _, _ in P["marks"]]
        pages.setdefault(P["page"], []).extend(boxes)
    papers = {n: F.Paper(n, bx) for n, bx in pages.items()}

    t = intro_end
    sections = []
    for k, P in enumerate(POINTS):
        tp = t
        tr.add(tp - 0.15, C.sfx("whoosh", seed=10 + k), 0.55)
        tr.add(tp + 0.02, F.pen_sfx(0.4, seed=20 + k), 1.0)
        tv = tp + 0.62
        st = []
        for text, chunks in P["sents"]:
            d = say(tv, text, chunks, SUB_Y_PAPER)
            st.append((tv, d, text))
            tv += d + 0.32
        end = tv + 0.75
        # 紙の出入り
        t_in = tp + 0.4
        t_in_end = t_in + 0.5
        tr.add(t_in, C.sfx("paper", seed=30 + k), 0.9)
        pp = papers[P["page"]]
        groups = []
        for (mt, si, word), bxs in zip(P["marks"], P["boxes_raw"]):
            s_t, s_d, s_text = st[si]
            a = s_t + (s_d * F.frac_of(s_text, word) if word else 0.15)
            b = s_t + s_d - 0.12
            idx = [pp.box_index(bx) for bx in bxs]
            widths = [pp.boxes[i][2] - pp.boxes[i][0] for i in idx]
            groups.append([idx, widths, a, b])
        z_in = max(t_in_end, groups[0][2] - 0.75)
        z_in_end = z_in + 0.65
        if groups[0][2] < z_in_end + 0.1:   # 寄りきってから引く
            sh = z_in_end + 0.1 - groups[0][2]
            groups[0][2] += sh
            groups[0][3] = max(groups[0][3], groups[0][2] + 1.2)
        for g in groups[1:]:
            g[3] = max(g[3], g[2] + 1.0)
        last = max(g[3] for g in groups)
        voice_end = st[-1][0] + st[-1][1]
        z_out = max(last + 0.3, voice_end - 0.1)
        # マーカーを引き終えてから声が続くときは、引いた行をもう一度ゆっくりなぞる（カメラだけ）
        reread = []
        if z_out - (last + 0.6) >= 2.0:
            idx = [i for g in groups for i in g[0]]
            reread = [[idx, [pp.boxes[i][2] - pp.boxes[i][0] for i in idx], last + 0.6, z_out - 0.15]]
        z_out_end = z_out + 0.6
        end = max(end, z_out_end + 0.9)
        for ts, dd, i in F.sweep_times(groups):
            tr.add(ts, F.marker_sfx(dd, seed=int(ts * 10)), 1.0)
        sec = dict(P=P, tp=tp, end=end, t_in=t_in, t_in_end=t_in_end, z_in=z_in, z_in_end=z_in_end,
                   z_out=z_out, z_out_end=z_out_end, groups=groups, reread=reread, paper=pp)
        sec["cam"] = camera_path(sec)
        sections.append(sec)
        fg.fill(P["role"], tp, end, xin=0.0, max_len=10)
        t = end

    # ---- 4. 終わり ----
    to = t
    tr.add(to - 0.15, C.sfx("whoosh", seed=50), 0.5)
    tr.add(to + 0.15, C.sfx("pop", seed=51), 0.8)
    tr.add(to + 0.75, C.sfx("pop", seed=52), 0.7)
    a, d = C.tts(OUTRO_VOICE, **SPK)
    tr.add(to + 0.35, a)
    total = to + 0.35 + d + 2.4
    fg.fill("any", to, total + 0.1, xin=0.0, max_len=12)
    outro = dict(to=to, total=total)

    # 字幕の終わり
    caps.sort(key=lambda c: c[0])
    for i, c in enumerate(caps):
        nxt = caps[i + 1][0] if i + 1 < len(caps) else 1e9
        own_end = min([e for e in sent_ends if e >= c[0] - 1e-6] or [c[0] + 2]) + 0.25
        c[1] = nxt if nxt - own_end < 0.5 else own_end
        c[1] = min(c[1], nxt)
    tr.add(0, F.wind_bed(total + 0.2, gain=0.03))
    return fg, tr, caps, sections, outro, total


def camera_path(sec):
    """紙のカメラ（s, ox, oy）を、こまごとに先に計算しておく（マーカーの先を追い、なめらかにする）"""
    P, pp = sec["P"], sec["paper"]
    R = P["crop"]
    s0 = (SAFE_R - SAFE_L - 20) / (R[2] - R[0])
    s1 = 0.88
    AX = 455.0
    ox0 = SAFE_L + 10 - s0 * R[0]
    oy0 = PAPER_CY - s0 * (R[1] + R[3]) / 2
    f0, f1 = int(sec["tp"] * C.FPS), int(math.ceil(sec["end"] * C.FPS)) + 1
    times = np.arange(f0, f1) / C.FPS
    sw = F.sweep_times(sec["groups"]) + F.sweep_times(sec["reread"])
    hx, hy = [], []
    for t in times:
        cur = None
        for ts, dd, i in sw:
            if t >= ts:
                cur = (ts, dd, i)
        if cur is None:
            i = sw[0][2]
            b = pp.boxes[i]
            x, y = b[0], (b[1] + b[3]) / 2
        else:
            ts, dd, i = cur
            b = pp.boxes[i]
            p = C.clamp((t - ts) / dd)
            x, y = b[0] + (b[2] - b[0]) * p, (b[1] + b[3]) / 2
        hx.append(x); hy.append(y)
    hx, hy = np.array(hx), np.array(hy)
    oxf = AX - s1 * hx
    oxf = np.clip(oxf, SAFE_R - s1 * R[2], SAFE_L - 16 - s1 * R[0])
    oyf = PAPER_CY - s1 * hy
    oyf = np.clip(oyf, PAPER_BOT - s1 * R[3], PAPER_TOP - s1 * R[1])
    k = 17
    ker = np.hanning(k) / np.hanning(k).sum()
    oxf = np.convolve(np.pad(oxf, k // 2, mode="edge"), ker, "valid")
    oyf = np.convolve(np.pad(oyf, k // 2, mode="edge"), ker, "valid")
    cam = []
    for j, t in enumerate(times):
        w = C.ease_in_out(C.prog(t, sec["z_in"], sec["z_in_end"] - sec["z_in"])) * (1 - C.ease_in_out(C.prog(t, sec["z_out"], sec["z_out_end"] - sec["z_out"])))
        s = math.exp(math.log(s0) * (1 - w) + math.log(s1) * w)
        # 画面の (AX, PAPER_CY) に来るページの点を補間
        pf = ((AX - ox0) / s0, (PAPER_CY - oy0) / s0)
        pz = ((AX - oxf[j]) / s1, (PAPER_CY - oyf[j]) / s1)
        px, py = pf[0] * (1 - w) + pz[0] * w, pf[1] * (1 - w) + pz[1] * w
        ox, oy = AX - s * px, PAPER_CY - s * py
        # 滑り込み・抜け
        dy = 0.0
        if t < sec["t_in_end"]:
            dy += (1 - C.ease_out(C.prog(t, sec["t_in"], sec["t_in_end"] - sec["t_in"]))) * 900
        dy += (C.prog(t, sec["end"] - 0.32, 0.32) ** 2) * 900
        cam.append((s, ox, oy + dy))
    return dict(f0=f0, cam=cam)


def make_frame_fn(fg, caps, sections, outro):
    cred = F.text_img(CREDIT_SMALL, 24, weight="Bold", stroke=3, align="left")
    outro1 = F.text_img(OUTRO_CAP1, 78)
    outro2 = F.text_img("【" + OUTRO_CAP2 + "】", 62)
    src_lines = {}
    for sec in sections:
        pno = sec["P"]["pno"]
        if pno not in src_lines:
            src_lines[pno] = F.text_img("出典：国土交通省「無人航空機の飛行の安全に関する\n教則」（第5版）p.%d" % pno, 23,
                                        weight="Bold", stroke=3, align="left", line_h=1.3)
    end_credit = F.text_img("出典：国土交通省「無人航空機の飛行の安全に関する\n教則」（第5版）p.16・p.18\n"
                            + C.voice_credit("玄野武宏") + "\n映像：Mixkit", 27, weight="Bold", stroke=4, align="left", line_h=1.4)
    heads = {}
    digits = {}
    for sec in sections:
        P = sec["P"]
        heads[P["num"]] = F.text_img(P["head"], 56, align="left", line_h=1.22)
        digits[P["num"]] = F.text_img(P["num"], 170)

    def frame(t):
        im = fg.frame(t)
        d = ImageDraw.Draw(im)
        # ---- ①②③ と紙 ----
        for sec in sections:
            if not (sec["tp"] - 0.01 <= t < sec["end"]):
                continue
            P = sec["P"]
            u_out = C.prog(t, sec["end"] - 0.3, 0.3)
            # 番号（赤ペンの丸）と見出し
            pin = C.prog(t, sec["tp"], 0.22)
            sc = 1.0 + 0.35 * (1 - C.ease_out(pin))
            al = C.ease_out(pin) * (1 - u_out)
            NX, NY = SAFE_L + 105, 318
            F.paste(im, digits[P["num"]], NX, NY + 4, alpha=al, scale=sc)
            if al > 0.5:
                F.red_circle(d, (NX - 96, NY - 98, NX + 96, NY + 98), C.prog(t, sec["tp"] + 0.02, 0.38), width=13,
                             seed=int(P["num"]))
            hin = C.ease_out(C.prog(t, sec["tp"] + 0.12, 0.3))
            F.paste(im, heads[P["num"]], NX + 120 - 40 * (1 - hin), NY, anchor="lm", alpha=hin * (1 - u_out))
            # 紙
            j = int(round(t * C.FPS)) - sec["cam"]["f0"]
            if t >= sec["t_in"] and 0 <= j < len(sec["cam"]["cam"]):
                s, ox, oy = sec["cam"]["cam"][j]
                prog = F.sweep_progress(sec["groups"], t)
                sec["paper"].draw(im, s, ox, oy, R=P["crop"], prog=prog, clip=(0, 0, W, SAFE_B))
                a_src = C.ease_out(C.prog(t, sec["t_in_end"], 0.4)) * (1 - u_out)
                F.paste(im, src_lines[P["pno"]], SAFE_L - 8, 944, anchor="lm", alpha=a_src)
        # ---- 終わり ----
        if t >= outro["to"]:
            to = outro["to"]
            p1 = C.prog(t, to + 0.15, 0.22)
            F.paste(im, outro1, SUB_CX, 640, alpha=C.ease_out(p1), scale=1 + 0.25 * (1 - C.ease_out(p1)))
            p2 = C.prog(t, to + 0.75, 0.25)
            F.paste(im, outro2, SUB_CX, 780 + 30 * (1 - C.ease_out(p2)), alpha=C.ease_out(p2))
            F.paste(im, end_credit, SAFE_L - 8, 1330, anchor="lm", alpha=C.ease_out(C.prog(t, to + 1.1, 0.5)))
        # ---- 字幕 ----
        for c0, c1, text, y in caps:
            if c0 <= t < c1:
                F.paste(im, F.text_img(text, 62, line_h=1.24), SUB_CX, y)
        # ---- 声と映像のクレジット（小さく）----
        if t < outro["to"] + 1.0:
            F.paste(im, cred, SAFE_L - 8, 168, anchor="lm", alpha=0.92)
        # 終わりの暗転
        im = F.fade_black(im, C.prog(t, outro["total"] - 0.5, 0.5))
        return im
    return frame


def main():
    fg, tr, caps, sections, outro, total = build()
    print(f"長さ {total:.1f}秒")
    for sec in sections:
        print(f"  {sec['P']['num']}：{sec['tp']:.1f}〜{sec['end']:.1f}秒")
    print(f"  終わり：{outro['to']:.1f}〜{total:.1f}秒")
    frame = make_frame_fn(fg, caps, sections, outro)
    v = os.path.join(C.OUT, NAME + "_v.mp4")
    wav = os.path.join(C.OUT, NAME + ".wav")
    out = os.path.join(C.OUT, NAME + ".mp4")
    if os.environ.get("ONLY_SHEET") != "1":
        F.encode(frame, total, (W, H), v)
        tr.render(total, wav)
        C.mux(v, wav, out)
        for p in (v, wav):
            if os.path.exists(p):
                os.remove(p)
    fg.close()
    times = [(1.0, "入り")]
    for sec in sections:
        g = sec["groups"]
        times.append(((g[0][2] + g[0][3]) / 2, sec["P"]["num"] + " マーカー"))
        times.append((sec["z_out_end"] + 0.2, sec["P"]["num"] + " 引き"))
    times.append((outro["to"] + 1.8, "終わり"))
    C.contact_sheet(frame, times, os.path.join(C.OUT, NAME + "_sheet.jpg"), thumb_w=300)
    fg.close()
    print("できた：", out)


if __name__ == "__main__":
    main()
