# -*- coding: utf-8 -*-
"""見本づくりの素材をとる（GitHub Actions で動く。手元からは外のサイトに届かないため）。

  python fetch_assets.py pdf              教則（第5版）のPDFを assets/ に取る
  python fetch_assets.py voices           VOICEVOX の話者と、候補の話者の利用規約を scan/voices.json に書く
  python fetch_assets.py scan             Mixkit の分類ページから、点検・インフラ・農業の空撮の候補を探し、
                                          許諾の表示を確かめて scan/manifest.json と scan/check/<id>.jpg（3こま）を書く
  python fetch_assets.py get ID ID ...    scan で使えると分かった素材を assets/clips/<id>.mp4（1920x1080・14秒・音なし）に取る
"""
import html, json, os, re, subprocess, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "footage"))
from fetch_footage import get, license_label, probe  # noqa: E402  （版7の素材とりと同じ確かめ方）

ASSETS = os.path.join(HERE, "assets")
SCAN = os.path.join(HERE, "scan")
PDF_URL = "https://www.mlit.go.jp/common/002010810.pdf"
CATS = ["bridge", "solar-panel", "power-lines", "electricity", "tower", "chimney", "industry", "factory",
        "construction", "farm", "agriculture", "rice", "greenhouse", "tractor", "dam", "highway"]
EXTRA = [("agriculture", "a-road-between-a-big-green-agriculture-field", "827"),
         ("agriculture", "top-aerial-view-of-a-lot-of-greenhouses", "824")]
ROLES = {"bridge": ["bridge", "highway", "dam"], "tower": ["power-lines", "electricity", "tower"],
         "chimney": ["chimney", "industry", "factory"], "solar": ["solar-panel"],
         "farm": ["farm", "agriculture", "rice", "greenhouse", "tractor"], "any": ["construction", "dam", "highway", "factory"]}
AERIAL = re.compile(r"aerial|drone|above|top-view|overhead|bird|flying-over|from-the-sky|view-of", re.I)
MALE = ["青山龍星", "玄野武宏", "白上虎太郎", "剣崎雌雄", "雀松朱司", "麒ヶ島宗麟", "ちび式じい", "ずんだもん"]


def cmd_pdf():
    os.makedirs(ASSETS, exist_ok=True)
    data = get(PDF_URL, binary=True, timeout=120)
    open(os.path.join(ASSETS, "002010810.pdf"), "wb").write(data)
    print("教則のPDF：", len(data), "bytes")


def cmd_voices():
    import common
    os.makedirs(SCAN, exist_ok=True)
    sps = common._vv("/speakers")
    out = {"話者": [{"name": s["name"], "uuid": s["speaker_uuid"], "styles": [(st["name"], st["id"]) for st in s["styles"]]} for s in sps],
           "規約": {}}
    for s in sps:
        if s["name"] in MALE:
            try:
                info = common._vv("/speaker_info", {"speaker_uuid": s["speaker_uuid"]})
                out["規約"][s["name"]] = info.get("policy", "")[:6000]
            except Exception as ex:
                out["規約"][s["name"]] = "読めない：" + str(ex)
    json.dump(out, open(os.path.join(SCAN, "voices.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("話者：", len(sps), "／規約：", list(out["規約"]))


def cmd_scan(per_cat=6):
    os.makedirs(os.path.join(SCAN, "check"), exist_ok=True)
    tmp = os.path.join(HERE, "_tmp"); os.makedirs(tmp, exist_ok=True)
    seen, out = set(), []
    todo = {c: [] for c in CATS}
    for cat, slug, cid in EXTRA:
        todo.setdefault(cat, []).append((slug, cid)); seen.add(cid)
    for cat in CATS:
        time.sleep(3)
        try:
            h = get(f"https://mixkit.co/free-stock-video/{cat}/")
        except Exception as ex:
            print(cat, "一覧が読めない", ex); continue
        pages = todo.get(cat, [])
        for slug, cid in re.findall(r'href="/free-stock-video/([a-z0-9-]+)-(\d+)/"', h):
            if cid in seen or not AERIAL.search(slug):
                continue
            seen.add(cid); pages.append((slug, cid))
        todo[cat] = pages[:per_cat]
    for cat in todo:
        for slug, cid in todo[cat]:
            time.sleep(2)
            page = f"https://mixkit.co/free-stock-video/{slug}-{cid}/"
            rec = {"id": int(cid), "cat": cat, "slug": slug, "page": page, "使える": False}
            try:
                ph = get(page)
                labels, restricted, t = license_label(ph)
                rec["許諾の表示"] = labels
                m = re.search(r"<title>(.*?)</title>", ph, re.S)
                rec["title"] = html.unescape(m.group(1)).strip()[:120] if m else ""
                if restricted or not labels:
                    rec["理由"] = "Restricted" if restricted else "許諾の表示が読めない"; out.append(rec); continue
                raw = os.path.join(tmp, f"{cid}.mp4")
                for u in (f"https://assets.mixkit.co/videos/{cid}/{cid}-360.mp4", f"https://assets.mixkit.co/videos/{cid}/{cid}-720.mp4"):
                    try:
                        data = get(u, binary=True, timeout=120)
                        if len(data) > 50000:
                            open(raw, "wb").write(data); break
                    except Exception:
                        continue
                if not os.path.exists(raw):
                    rec["理由"] = "mp4 が落とせない"; out.append(rec); continue
                w, hh, dur = probe(raw)
                rec.update({"幅": w, "高さ": hh, "長さ": round(dur, 1), "使える": True})
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-vf",
                                f"fps=3/{max(dur, 3):.2f},scale=320:-2,tile=3x1", "-frames:v", "1",
                                os.path.join(SCAN, "check", f"{cid}.jpg")], check=False)
                print(cat, cid, slug, labels, w, hh, round(dur, 1))
            except Exception as ex:
                rec["理由"] = "エラー：" + str(ex)[:200]
            out.append(rec)
    json.dump({"source": "Mixkit", "clips": out}, open(os.path.join(SCAN, "manifest.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("候補：", sum(r["使える"] for r in out), "/", len(out))


def cmd_auto():
    """clips.json が無ければ、scan の結果から役ごとに素材を選んで書き、取る（昼の横長を先に）"""
    man = json.load(open(os.path.join(SCAN, "manifest.json"), encoding="utf-8"))
    path = os.path.join(HERE, "clips.json")
    if os.path.exists(path):
        roles = json.load(open(path, encoding="utf-8"))
    else:
        ok = [r for r in man["clips"] if r.get("使える")]
        ok.sort(key=lambda r: ("night" in r["slug"], (r.get("幅") or 0) < (r.get("高さ") or 0)))
        roles, used = {}, set()
        for role, cats in ROLES.items():
            pick = [r["id"] for r in ok if r["cat"] in cats and r["id"] not in used][:2]
            used.update(pick)
            roles[role] = pick
        json.dump(roles, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("役：", roles)
    cmd_get(sorted({i for v in roles.values() for i in v}))


def cmd_get(ids):
    man = json.load(open(os.path.join(SCAN, "manifest.json"), encoding="utf-8"))
    by = {str(r["id"]): r for r in man["clips"]}
    os.makedirs(os.path.join(ASSETS, "clips"), exist_ok=True)
    tmp = os.path.join(HERE, "_tmp"); os.makedirs(tmp, exist_ok=True)
    for cid in ids:
        r = by.get(str(cid))
        if not r or not r.get("使える"):
            print(cid, "使える素材として確かめられていない"); continue
        dst = os.path.join(ASSETS, "clips", f"{cid}.mp4")
        if os.path.exists(dst):
            continue
        raw = os.path.join(tmp, f"{cid}_hd.mp4")
        for u in (f"https://assets.mixkit.co/videos/{cid}/{cid}-1080.mp4", f"https://assets.mixkit.co/videos/{cid}/{cid}-720.mp4"):
            try:
                data = get(u, binary=True, timeout=180)
                if len(data) > 200000:
                    open(raw, "wb").write(data); break
            except Exception:
                continue
        if not os.path.exists(raw):
            print(cid, "落とせない"); continue
        time.sleep(2)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-t", "14", "-an", "-vf",
                        "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps=30",
                        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p", dst], check=True)
        print(cid, "OK")


# ---------------- 効果音と BGM（Mixkit。許諾の表示を確かめ、assets/audio/ に置く） ----------------
SFX_KINDS = {   # 種類: (一覧のページ, 題名に含んでほしい言葉, 最長の秒数)
    "whoosh": (["whoosh", "swoosh", "transition"], r"whoosh|swoosh|fast|quick", 1.2),
    "pop": (["pop", "bubble", "notification", "interface"], r"pop|bubble|notification|message|soft", 0.6),
    "ding": (["game-show", "tones"], r"correct|win|bell|success|right|positive", 2.0),
    "tick": (["clock"], r"tick", 1.0),
    "marker": (["write", "school", "office"], r"marker|pen|pencil|writ|scribbl", 3.0),
    "paper": (["paper", "office"], r"page|paper|flip|turn", 1.2),
    "impact": (["cinematic", "transition"], r"impact|boom|hit|drum|thud", 2.5),
}
MUSIC_TAGS = ["tag/documentary", "corporate", "tag/background"]


def _audio_urls(h):
    return list(dict.fromkeys(re.findall(r"https://assets\.mixkit\.co/[^\"'\s<>]+?\.(?:mp3|wav)", h)))


def _title_near(h, url):
    i = h.find(url)
    seg = h[max(0, i - 2500): i + 2500] if i >= 0 else ""
    ts = re.findall(r">\s*([A-Z][A-Za-z0-9 ,'&-]{3,60})\s*<", seg)
    return ts[0].strip() if ts else ""


def _to_wav(src, dst, max_sec):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-t", str(max_sec), "-ac", "1", "-ar", "48000",
                    "-af", f"silenceremove=start_periods=1:start_threshold=-50dB,afade=t=out:st={max(0.05, max_sec - 0.15)}:d=0.15,loudnorm=I=-18:TP=-3",
                    dst], check=True)


def cmd_audio():
    out_dir = os.path.join(ASSETS, "audio"); os.makedirs(out_dir, exist_ok=True)
    os.makedirs(SCAN, exist_ok=True)
    tmp = os.path.join(HERE, "_tmp"); os.makedirs(tmp, exist_ok=True)
    rec = {"sfx": {}, "music": []}
    try:
        lic = text_of_page("https://mixkit.co/license/")
        rec["許諾ページの抜き書き"] = [m for m in re.findall(r"[^.]*(?:Sound Effects|Stock Music)[^.]*Free License[^.]*\.", lic)][:8]
    except Exception as ex:
        rec["許諾ページ"] = "読めない：" + str(ex)
    for kind, (cats, want, max_sec) in SFX_KINDS.items():
        chosen = None
        for cat in cats:
            time.sleep(2)
            try:
                h = get(f"https://mixkit.co/free-sound-effects/{cat}/")
            except Exception as ex:
                print(kind, cat, "一覧が読めない", ex); continue
            labels, restricted, _ = license_label(h)
            urls = [u for u in _audio_urls(h) if "/sfx/" in u]
            items = [(u, _title_near(h, u)) for u in urls]
            hit = [it for it in items if re.search(want, it[1], re.I)] or items
            if hit and not restricted:
                chosen = (cat, hit[0][0], hit[0][1], labels); break
        if not chosen:
            print(kind, "見つからない"); continue
        cat, url, title, labels = chosen
        raw = os.path.join(tmp, f"sfx_{kind}" + os.path.splitext(url)[1])
        open(raw, "wb").write(get(url, binary=True, timeout=60))
        _to_wav(raw, os.path.join(out_dir, f"{kind}.wav"), max_sec)
        rec["sfx"][kind] = {"一覧": f"https://mixkit.co/free-sound-effects/{cat}/", "url": url, "title": title, "許諾の表示": labels}
        print(kind, cat, title, url)
    for tag in MUSIC_TAGS:
        if len(rec["music"]) >= 3:
            break
        time.sleep(2)
        try:
            h = get(f"https://mixkit.co/free-stock-music/{tag}/")
        except Exception as ex:
            print(tag, "一覧が読めない", ex); continue
        urls = [u for u in _audio_urls(h) if "/music/" in u]
        print(tag, "曲の候補", len(urls), "／制限つきの表示", h.count("musicRestricted"))
        for u in urls:
            if len(rec["music"]) >= 3:
                break
            if u in [m["url"] for m in rec["music"]]:
                continue
            at = h.find(u)
            near = h[max(0, at - 1500): at + 1500]
            if "musicRestricted" in near or "Restricted License" in near:
                continue                      # 制限つき（収益化に使えない）かもしれない曲は使わない
            name = f"bgm{len(rec['music']) + 1}"
            raw = os.path.join(tmp, name + os.path.splitext(u)[1])
            try:
                open(raw, "wb").write(get(u, binary=True, timeout=120))
            except Exception as ex:
                print(u, "落とせない", ex); continue
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", raw, "-ac", "2", "-ar", "48000",
                            "-af", "loudnorm=I=-20:TP=-3", os.path.join(out_dir, name + ".wav")], check=True)
            rec["music"].append({"name": name, "一覧": f"https://mixkit.co/free-stock-music/{tag}/", "url": u,
                                 "title": _title_near(h, u), "許諾の表示": "Stock Music Free License（一覧の表示）"})
            print(name, u)
    json.dump(rec, open(os.path.join(SCAN, "audio.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def text_of_page(url):
    from fetch_footage import text_of
    return text_of(get(url))


if __name__ == "__main__":
    c = sys.argv[1] if len(sys.argv) > 1 else ""
    {"pdf": lambda: cmd_pdf(), "voices": lambda: cmd_voices(), "scan": lambda: cmd_scan(),
     "get": lambda: cmd_get(sys.argv[2:]), "auto": lambda: cmd_auto(), "audio": lambda: cmd_audio()}[c]()
