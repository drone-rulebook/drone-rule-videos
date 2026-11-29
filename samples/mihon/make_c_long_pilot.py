# -*- coding: utf-8 -*-
"""見本 C：長尺「仕事編」の試作（横 1920x1080・約2分半〜3分）。出力 out/c_long_pilot.mp4

ドキュメンタリーのように、実写の空撮の上にナレーションと下の字幕。
問題の場面は、映像を少し暗くぼかして、左に問題と選択肢、右に教則のページ（紙）。カウントのあと正解（赤ペンの丸）。
解説では右の紙に寄って、pdf_find で見つけた行に黄色のマーカーを左から引く。章の区切りに「Q1」「Q2」「Q3」の大きな字。
時刻はすべて tts() の秒数から組む。
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw

import common as C
import footage_util as F

W, H = 1920, 1080
NAME = "c_long_pilot"
SPK = dict(speaker="玄野武宏", style="ノーマル", speed=1.05)
SUB_Y = 962
CREDIT_SMALL = C.voice_credit("玄野武宏") + "　映像：Mixkit"
LOOK_CARD = "eq=brightness=-0.13:contrast=1.04:saturation=0.9"
LOOK_TITLE = "eq=brightness=-0.16:contrast=1.04:saturation=0.85"

COLD_WORDS = [("橋、", "bridge"), ("ダム、", "dam"), ("工事現場、", "tower"), ("そして畑。", "farm")]
COLD_S2 = ("点検や作業の現場でドローンを飛ばす人が、学科試験で迷いやすいルールがあります。",
           ["点検や作業の現場でドローンを飛ばす人が、\n学科試験で迷いやすいルールがあります"])
TITLE1 = "インフラ点検で飛ばす人のひっかけ"
TITLE2 = "二等学科・教則第5版"
TITLE_V = [("インフラ点検で飛ばす人のひっかけ。", None),
           ("教則の原文で、確かめていきます。", ["教則の原文で、確かめていきます"])]

QS = [
    dict(label="Q1", role="tower", page=22, pno=16,
         q_lines=["30メートルの距離を保つ『物件』。", "当たらないのはどれ？"],
         q_voice=[("30メートルの距離を保つ『物件』。", [0]), ("当たらないのは、どれでしょう。", [1])],
         choices=[("A", "電線"), ("B", "樹木"), ("C", "橋梁")],
         choice_voice=["エー、電線。", "ビー、樹木。", "シー、橋梁。"],
         answer=1,
         ans_voice=("正解は、ビー、樹木です。", ["正解は、B、樹木です"]),
         expl=[("教則では、物件の例として、橋梁、高架、鉄塔、電柱、電線などが挙げられています。",
                ["教則では、物件の例として、\n橋梁、高架、鉄塔、電柱、電線などが挙げられています"]),
               ("一方で、土地や、樹木、雑草などの自然物は、物件に当たりません。",
                ["一方で、土地や、樹木、雑草などの自然物は、\n物件に当たりません"])],
         marks=[("工作物：ビル、住居、工場、倉庫、橋梁、高架、水門、変電所、鉄塔、電柱、電線、信号機、街灯 等", 0),
                ("土地や自然物（樹木、雑草等）などは、「物件」に該当しない。", 1)]),
    dict(label="Q2", role="chimney", page=24, pno=18,
         q_lines=["高さ150m以上の空域。", "飛行禁止空域から外れるのは？"],
         q_voice=[("高さ150メートル以上の空域。", [0]), ("飛行禁止空域から外れるのは、どれでしょう。", [1])],
         choices=[("A", "煙突や鉄塔から30m以内"), ("B", "煙突や鉄塔から100m以内"), ("C", "高さ300m未満ならどこでも")],
         choice_voice=["エー、煙突や鉄塔から30メートル以内。", "ビー、煙突や鉄塔から100メートル以内。",
                       "シー、高さ300メートル未満ならどこでも。"],
         answer=0,
         ans_voice=("正解は、エー。煙突や鉄塔から30メートル以内です。", ["正解は、A。\n煙突や鉄塔から30メートル以内です"]),
         expl=[("煙突や鉄塔などの高い構造物の周りは、航空機の飛行が想定されないため、構造物から30メートル以内の空域は、飛行禁止空域から除かれています。",
                ["煙突や鉄塔などの高い構造物の周りは、\n航空機の飛行が想定されないため、",
                 "構造物から30メートル以内の空域は、\n飛行禁止空域から除かれています"]),
               ("ただし、構造物の関係者による飛行でなければ、第三者の物件から30メートル以内の飛行になるので、その手続きは必要です。",
                ["ただし、構造物の関係者による飛行でなければ、\n第三者の物件から30メートル以内の飛行になるので、",
                 "その手続きは必要です"])],
         marks=[("当該構造物から３０メートル以内の空域については、無人航空機の飛行禁止空域から除外されている。", 0),
                ("第三者又は第三者の物件から３０メートル以内の飛行に該当することから、当該飛行の方法に関する手続き等は必要となる。", 1)]),
    dict(label="Q3", role="any", page=22, pno=16,
         q_lines=["自分の会社の業務で、", "会社が管理する倉庫に10mまで近づく", "（まわりに第三者はいない）。",
                  "『人又は物件から30m未満の飛行』に", "当たる？"],
         q_voice=[("飛ばす人の会社の業務で、会社が管理する倉庫に、10メートルまで近づいて飛ばします。", [0, 1]),
                  ("まわりに第三者はいません。", [2]),
                  ("人又は物件から30メートル未満の飛行に、当たるでしょうか。", [3, 4])],
         choices=[("A", "当たる"), ("B", "当たらない")],
         choice_voice=None,
         answer=1,
         ans_voice=("正解は、ビー、当たりません。", ["正解は、B、当たりません"]),
         expl=[("人又は物件とは、第三者、または第三者の物件のこと。", ["人又は物件とは、第三者、または第三者の物件のこと"]),
               ("飛ばす人やその関係者、そして、その人たちが所有、または管理する物件は、当たりません。",
                ["飛ばす人やその関係者、そして、その人たちが所有、\nまたは管理する物件は、当たりません"])],
         marks=[("「人又は物件」とは、第三者又は第三者の物件を指し、", 0),
                ("無人航空機を飛行させる者及びその関係者並びにこれらの者が所有又は管理する物件は該当しない。", 1)]),
]

OUTRO_V = [("教則の原文で確かめる、仕事で飛ばす人の学科。", ["教則の原文で確かめる、仕事で飛ばす人の学科"]),
           ("次の回も、チャンネル登録で届きます。", ["次の回も、チャンネル登録で届きます"])]
END_CREDITS = (C.KYOSOKU_CREDIT + "p.16・p.18\n" + C.voice_credit("玄野武宏") + "\n映像：Mixkit")

# 問題の場面の紙（右）と、解説の寄り
S_Q = 920 / 3508
PAGE_Q_RIGHT, PAGE_Q_TOP = 1840, 78
S_Z0, S_Z1 = 0.90, 0.95
FOCUS_SCREEN = (960, 452)
TEXT_CX = 1306   # 教則の本文の段の中央（ページの座標）
PANEL_X = 110
ANS_CX = 610


class Ctx:
    pass


def build():
    cx = Ctx()
    picker = F.ClipPicker()
    fg = F.Footage((W, H), picker)
    tr = C.Track()
    caps = []
    sent_ends = []
    dips = []

    def voice(t, text):
        a, d = C.tts(text, **SPK)
        tr.add(t, a)
        sent_ends.append(t + d)
        return d

    def say(t, text, chunks, cxpos=W / 2):
        d = voice(t, text)
        if chunks:
            for c, tc in zip(chunks, F.chunk_times(t, d, chunks)):
                caps.append([tc, None, c, False, cxpos])
        return d

    # ---- 0. 冒頭（映像を4つつなぐ）----
    t = 1.5
    acc = ""
    cuts = [0.0]
    word_t = []
    for i, (w, role) in enumerate(COLD_WORDS):
        if i > 0:
            cuts.append(t - 0.12)
            tr.add(t - 0.3, C.sfx("whoosh", seed=60 + i), 0.22)
        d = voice(t, w)
        acc += w
        caps.append([t + 0.04, None, acc.rstrip("。"), True, W / 2])
        word_t.append((t, d))
        t = max(t + d + 0.55, t + 2.3)
    s2 = t + 0.1
    d = say(s2, *COLD_S2)
    cold_end = s2 + d + 0.9
    cuts.append(cold_end)
    for i, (w, role) in enumerate(COLD_WORDS):
        last = fg.fill(role, cuts[i], cuts[i + 1], xin=0.0, max_len=10, zoom=(1.02, 1.10))
    cx.cold = dict(end=cold_end, cuts=cuts)

    # ---- 1. 題名 ----
    tt = cold_end
    tr.add(tt + 0.3, F.boom(seed=3), 1.0)
    d1 = voice(tt + 0.7, TITLE_V[0][0])
    t2 = tt + 0.7 + d1 + 0.45
    d2 = say(t2, TITLE_V[1][0], TITLE_V[1][1])
    title_end = t2 + d2 + 1.3
    fg.fill("bridge", tt, title_end, xin=0.9, look=LOOK_TITLE, max_len=12, zoom=(1.0, 1.06))
    cx.title = dict(t=tt, end=title_end)
    dips.append(title_end)

    # ---- 2〜4. Q1〜Q3 ----
    pages = {}
    for Q in QS:
        Q["boxes_raw"] = [F.find_boxes(Q["page"], mt) for mt, _ in Q["marks"]]
        for b in Q["boxes_raw"]:
            pages.setdefault(Q["page"], []).extend(b)
    papers = {n: F.Paper(n, bx) for n, bx in pages.items()}

    t = title_end
    cx.qs = []
    for qi, Q in enumerate(QS):
        sc = dict(Q=Q, t0=t, paper=papers[Q["page"]])
        tr.add(t + 0.15, F.boom(seed=10 + qi), 0.9)
        tr.add(t + 0.05, C.sfx("whoosh", seed=70 + qi), 0.3)
        tq = t + 1.7
        sc["tq"] = tq
        card = fg.fill(Q["role"], t, tq, xin=0.0, look=LOOK_CARD, max_len=10, zoom=(1.0, 1.05))
        tr.add(tq + 0.2, C.sfx("paper", seed=80 + qi), 0.9)
        tv = tq + 0.55
        line_t = {}
        for text, lines in Q["q_voice"]:
            d = voice(tv, text)
            for li in lines:
                line_t[li] = tv - 0.05
            tv += d + 0.35
        choice_t = []
        if Q["choice_voice"]:
            tv += 0.1
            for text in Q["choice_voice"]:
                choice_t.append(tv - 0.05)
                tr.add(tv - 0.05, C.sfx("pop", seed=90 + len(choice_t)), 0.45)
                d = voice(tv, text)
                tv += d + 0.3
        else:
            for k in range(len(Q["choices"])):
                choice_t.append(tv - 0.2 + 0.35 * k)
                tr.add(tv - 0.2 + 0.35 * k, C.sfx("pop", seed=95 + k), 0.45)
            tv += 0.35 * len(Q["choices"])
        tc = tv + 0.3
        for k in range(5):
            tr.add(tc + k, C.sfx("tick", seed=100 + k), 1.0)
        ta = tc + 5.0
        tr.add(ta, C.sfx("ding"), 0.8)
        tr.add(ta + 0.05, F.pen_sfx(0.42, seed=110 + qi), 1.0)
        da = say(ta + 0.3, *Q["ans_voice"], cxpos=ANS_CX)   # 問題の配置のあいだは、左の欄の下に
        tz = ta + 0.3 + da + 0.8
        tr.add(tz + 0.1, C.sfx("whoosh", seed=120 + qi), 0.25)
        te = tz + 1.6
        st = []
        for text, chunks in Q["expl"]:
            d = say(te, text, chunks)
            st.append((te, d))
            te += d + 0.45
        pp = papers[Q["page"]]
        groups = []
        for (mt, si), bxs in zip(Q["marks"], Q["boxes_raw"]):
            s_t, s_d = st[si]
            idx = [pp.box_index(b) for b in bxs]
            groups.append([idx, [pp.boxes[i][2] - pp.boxes[i][0] for i in idx], s_t + 0.25, s_t + s_d - 0.15])
        for ts, dd, i in F.sweep_times(groups):
            tr.add(ts, F.marker_sfx(dd, seed=int(ts * 7)), 1.0)
        q_end = te - 0.45 + 1.6
        ys = [pp.boxes[i][1] for g in groups for i in g[0]] + [pp.boxes[i][3] for g in groups for i in g[0]]
        sc.update(line_t=line_t, choice_t=choice_t, tc=tc, ta=ta, tz=tz, groups=groups, end=q_end,
                  focus=(TEXT_CX, (min(ys) + max(ys)) / 2))
        fg.fill(Q["role"], tq, q_end, xin=0.6, look=F.LOOK_BG, speed=0.7, zoom=(1.0, 1.0), cont=card, max_len=11,
                shake=0)
        cx.qs.append(sc)
        dips.append(q_end)
        t = q_end

    # ---- 5. 終わり ----
    to = t
    tv = to + 0.7
    for text, chunks in OUTRO_V:
        d = say(tv, text, chunks)
        tv += d + 0.5
    t_cred = tv
    total = t_cred + 4.6
    fg.fill("farm", to, total + 0.1, xin=0.0, max_len=12, zoom=(1.0, 1.07))
    cx.outro = dict(t=to, cred=t_cred, total=total)

    caps.sort(key=lambda c: c[0])
    for i, c in enumerate(caps):
        nxt = caps[i + 1][0] if i + 1 < len(caps) else 1e9
        own_end = min([e for e in sent_ends if e >= c[0] - 1e-6] or [c[0] + 2]) + 0.3
        c[1] = min(nxt, nxt if nxt - own_end < 0.6 else own_end)
        if c[3]:   # 冒頭の言葉の字幕は、次の字幕まで残す
            c[1] = nxt
    tr.add(0, F.wind_bed(total + 0.2, gain=0.032))
    cx.fg, cx.tr, cx.caps, cx.dips, cx.total = fg, tr, caps, dips, total
    return cx


def q_camera(sc, t):
    """問題の場面の紙のカメラ (s, ox, oy) と、寄りの重み w（0=問題の配置、1=解説の寄り）"""
    pp = sc["paper"]
    ox_q = PAGE_Q_RIGHT - S_Q * pp.W
    oy_q = PAGE_Q_TOP
    slide = (1 - C.ease_out(C.prog(t, sc["tq"] + 0.15, 0.65))) * 820
    ox_q += slide
    w = C.ease_in_out(C.prog(t, sc["tz"], 1.4))
    fx, fy = sc["focus"]
    # 解説のあいだ、ゆっくり寄り続ける
    sz = S_Z0 + (S_Z1 - S_Z0) * C.clamp((t - sc["tz"] - 1.4) / max(1, sc["end"] - sc["tz"] - 1.4))
    q_scr = (ox_q + S_Q * fx, oy_q + S_Q * fy)
    sx = q_scr[0] * (1 - w) + FOCUS_SCREEN[0] * w
    sy = q_scr[1] * (1 - w) + FOCUS_SCREEN[1] * w
    s = math.exp(math.log(S_Q) * (1 - w) + math.log(sz) * w)
    return s, sx - s * fx, sy - s * fy, w


def make_frame_fn(cx):
    fg = cx.fg
    cred = F.text_img(CREDIT_SMALL, 22, weight="Bold", stroke=3, align="left")
    title1 = F.text_img(TITLE1, 92, weight="SerifBold", stroke=0, shadow=8)
    title2 = F.text_img(TITLE2, 44, weight="Bold", stroke=0, shadow=6, tracking=6)
    end_cred = F.text_img(END_CREDITS, 32, weight="Bold", stroke=0, shadow=4, line_h=1.7)
    big_q = {Q["label"]: F.text_img(Q["label"], 300, weight="Black", stroke=0, shadow=14) for Q in QS}
    small_q = {Q["label"]: F.text_img(Q["label"], 84, weight="Black", stroke=7) for Q in QS}
    src_img = {p: F.text_img(C.KYOSOKU_CREDIT + "p.%d" % p, 22, weight="Bold", stroke=3, align="left") for p in (16, 18)}
    q_line_img = {}
    choice_img = {}
    for Q in QS:
        for li, l in enumerate(Q["q_lines"]):
            q_line_img[(Q["label"], li)] = F.text_img(l, 56, weight="Black", stroke=7, align="left")
        for k, (L, txt) in enumerate(Q["choices"]):
            choice_img[(Q["label"], k)] = (F.text_img(L, 66, weight="Black", stroke=7), F.text_img(txt, 54, weight="Bold", stroke=7, align="left"))
    digits = {k: F.text_img(str(k), 96, weight="Black", stroke=8) for k in range(1, 6)}
    shade = Image.new("RGBA", (W, 300), (0, 0, 0, 0))
    sa = (np.clip(np.linspace(0, 1.25, 300), 0, 1) ** 1.3 * 205).astype(np.uint8)
    shade.putalpha(Image.fromarray(np.repeat(sa[:, None], W, axis=1)))
    black = Image.new("RGB", (W, H), (0, 0, 0))

    def q_layout(Q):
        """問題の文・選択肢・カウントの位置"""
        n = len(Q["q_lines"])
        y0 = 248
        lh = 80 if n <= 4 else 72
        ys = [y0 + i * lh for i in range(n)]
        cy0 = ys[-1] + 125
        cys = [cy0 + k * 108 for k in range(len(Q["choices"]))]
        return ys, cys, cys[-1] + 120

    def frame(t):
        # どの場面か
        sc = None
        for s in cx.qs:
            if s["t0"] <= t < s["end"]:
                sc = s
        cover = False
        if sc is not None and t >= sc["tz"]:
            s_, ox_, oy_, w_ = q_camera(sc, t)
            pp = sc["paper"]
            cover = ox_ <= 0 and oy_ <= 0 and ox_ + s_ * pp.W >= W and oy_ + s_ * pp.H >= H
        im = black.copy() if cover else fg.frame(t)
        d = ImageDraw.Draw(im)
        sub_on = True
        # ---- 題名 ----
        T = cx.title
        if T["t"] <= t < T["end"] + 0.3:
            a1 = C.ease_out(C.prog(t, T["t"] + 0.3, 0.9))
            F.paste(im, title1, W / 2, 440 + 16 * (1 - a1), alpha=a1)
            lw = int(760 * C.ease_in_out(C.prog(t, T["t"] + 0.8, 0.8)))
            if lw > 2:
                d.rectangle((W / 2 - lw / 2, 532, W / 2 + lw / 2, 534), fill=(235, 235, 235))
            a2 = C.ease_out(C.prog(t, T["t"] + 1.2, 0.8))
            F.paste(im, title2, W / 2, 600, alpha=a2)
        # ---- Q ----
        if sc is not None:
            Q = sc["Q"]
            L = Q["label"]
            pp = sc["paper"]
            # 大きな Q の字 → 左上へ
            if t < sc["tq"] + 0.55:
                a = C.ease_out(C.prog(t, sc["t0"] + 0.1, 0.4))
                m = C.ease_in_out(C.prog(t, sc["tq"], 0.55))
                sc_big = 1.12 - 0.12 * a
                if m <= 0:
                    F.paste(im, big_q[L], W / 2, H / 2 - 20, alpha=a, scale=sc_big)
                else:
                    k = 1 + (84 / 300 - 1) * m
                    F.paste(im, big_q[L], W / 2 + (PANEL_X + 70 - W / 2) * m, H / 2 - 20 + (130 - H / 2 + 20) * m, scale=k)
            if t >= sc["tq"]:
                s, ox, oy, w = q_camera(sc, t)
                prog = F.sweep_progress(sc["groups"], t)
                pp.draw(im, s, ox, oy, prog=prog)
                pa = 1 - C.ease_in_out(C.prog(t, sc["tz"], 0.5))   # 左の問題は寄るときに消える
                if t >= sc["tq"] + 0.55 and pa > 0:
                    F.paste(im, small_q[L], PANEL_X - 8, 130, anchor="lm", alpha=pa)
                ys, cys, ycount = q_layout(Q)
                for li, y in enumerate(ys):
                    lt = sc["line_t"].get(li, sc["tq"])
                    a = C.ease_out(C.prog(t, lt, 0.35)) * pa
                    F.paste(im, q_line_img[(L, li)], PANEL_X - 10 + 30 * (1 - C.ease_out(C.prog(t, lt, 0.35))), y,
                            anchor="lm", alpha=a)
                revealed = t >= sc["ta"]
                for k, cy in enumerate(cys):
                    ct = sc["choice_t"][k]
                    a = C.ease_out(C.prog(t, ct, 0.25)) * pa
                    if revealed and k != Q["answer"]:
                        a *= 1 - 0.62 * C.prog(t, sc["ta"], 0.3)
                    li_img, tx_img = choice_img[(L, k)]
                    dx = 24 * (1 - C.ease_out(C.prog(t, ct, 0.25)))
                    F.paste(im, li_img, PANEL_X + 34 + dx, cy, alpha=a)
                    F.paste(im, tx_img, PANEL_X + 86 + dx, cy, anchor="lm", alpha=a)
                    if revealed and k == Q["answer"] and pa > 0.5:
                        x1 = PANEL_X + 86 + tx_img.width - 10
                        F.red_circle(d, (PANEL_X - 26, cy - 62, x1 + 34, cy + 60), C.prog(t, sc["ta"] + 0.05, 0.45),
                                     width=8, seed=k + 3)
                # カウント
                if sc["tc"] <= t < sc["ta"]:
                    k = 5 - int(t - sc["tc"])
                    pk = (t - sc["tc"]) % 1.0
                    F.paste(im, digits[max(1, k)], PANEL_X + 34, ycount, scale=1.0 + 0.18 * (1 - C.ease_out(pk / 0.25)))
                    frac = 1 - (t - sc["tc"]) / 5.0
                    x0, x1 = PANEL_X + 110, PANEL_X + 110 + 860 * frac
                    d.rectangle((x0, ycount - 5, x1, ycount + 5), fill=(255, 255, 255))
                    d.rectangle((x0 - 2, ycount - 7, PANEL_X + 970, ycount + 7), outline=(0, 0, 0), width=2)
                # 字幕の下に薄い影（紙に寄っているとき）
                if w > 0.01:
                    F.paste(im, shade, 0, H, anchor="lb", alpha=w)
                F.paste(im, src_img[Q["pno"]], 30, 1054, anchor="lm", alpha=C.ease_out(C.prog(t, sc["tq"] + 0.6, 0.5)))
        # ---- 終わり ----
        O = cx.outro
        if t >= O["cred"] - 0.2:
            a = C.ease_in_out(C.prog(t, O["cred"], 1.0))
            im = Image.blend(im, black, 0.45 * a)
            d = ImageDraw.Draw(im)
            F.paste(im, end_cred, W / 2, H / 2 - 30, alpha=a)
        # ---- 字幕 ----
        for c0, c1, text, _, ccx in cx.caps:
            if c0 <= t < c1:
                F.paste(im, F.text_img(text, 50, weight="Black", stroke=6, line_h=1.3), ccx, SUB_Y)
        # ---- 小さなクレジット ----
        if t < O["cred"]:
            F.paste(im, cred, W - 30, 36, anchor="rm", alpha=0.9)
        # ---- 暗転 ----
        a = 0.0
        for tdip in cx.dips:
            a = max(a, 1 - abs(t - tdip) / 0.32)
        a = max(a, 1 - C.prog(t, 0.0, 0.6))
        a = max(a, C.prog(t, cx.total - 0.8, 0.8))
        im = F.fade_black(im, C.clamp(a))
        return im
    return frame


def preview_frame_fn():
    return make_frame_fn(build())


def main():
    cx = build()
    print(f"長さ {cx.total:.1f}秒")
    print(f"  冒頭：0.0〜{cx.cold['end']:.1f}秒（切り替え {', '.join(f'{c:.1f}' for c in cx.cold['cuts'][1:-1])}）")
    print(f"  題名：{cx.title['t']:.1f}〜{cx.title['end']:.1f}秒")
    for sc in cx.qs:
        print(f"  {sc['Q']['label']}：{sc['t0']:.1f}〜{sc['end']:.1f}秒（問い {sc['tq']:.1f}／カウント {sc['tc']:.1f}／正解 {sc['ta']:.1f}／解説 {sc['tz']:.1f}）")
    print(f"  終わり：{cx.outro['t']:.1f}〜{cx.total:.1f}秒")
    frame = make_frame_fn(cx)
    v = os.path.join(C.OUT, NAME + "_v.mp4")
    wav = os.path.join(C.OUT, NAME + ".wav")
    out = os.path.join(C.OUT, NAME + ".mp4")
    if os.environ.get("ONLY_SHEET") != "1":
        F.encode(frame, cx.total, (W, H), v)
        cx.tr.render(cx.total, wav)
        C.mux(v, wav, out)
        for p in (v, wav):
            if os.path.exists(p):
                os.remove(p)
    cx.fg.close()
    times = [(cx.cold["cuts"][2] + 0.6, "冒頭"), (cx.title["t"] + 2.5, "題名")]
    for sc in cx.qs:
        L = sc["Q"]["label"]
        times.append((sc["t0"] + 0.9, L))
        times.append((sc["ta"] + 0.8, L + " 正解"))
        g = sc["groups"][-1]
        times.append(((g[2] + g[3]) / 2, L + " 原文"))
    times.append((cx.outro["cred"] + 1.5, "終わり"))
    C.contact_sheet(frame, times, os.path.join(C.OUT, NAME + "_sheet.jpg"), thumb_w=300)
    cx.fg.close()
    print("できた：", out)


if __name__ == "__main__":
    main()
