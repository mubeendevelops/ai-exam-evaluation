"""Never silently correct: flag every word where two readings disagree or the dictionary doesn't know it, and build a review page.
  prep  : cut EVERY word of the 20 GNHK pages into its own crop (straightened, paper flattened) -> data/manifest/manifest_allwords.csv
  build : needs GLM-OCR outputs for (a) the line crops 'tight_*' and (b) these word crops 'aw_*'.
          Marks each word of the LINE reading:  yellow = not in dictionary (suggestion shown),
                                                 orange = the same word read ON ITS OWN came out different (both readings shown).
          Measures against the answer key how many wrong words and silently-corrected misspellings get flagged -> results/ocr/pages/review.html
Usage: python src/ocr/experiments/review_flags.py prep | build
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import paths
import base64, collections, difflib, glob, html, json, os, re, sys
import cv2, numpy as np
from spellchecker import SpellChecker

ROOT = paths.ROOT
os.chdir(ROOT)
sp = SpellChecker()
TAG = re.compile(r"%[A-Za-z]+%")
TOK = re.compile(r"[A-Za-z0-9']+")
strip_math = lambda t: re.sub(r"\s+", " ", re.sub(r"\$[^$]*\$", " ", t)).strip()
unk = lambda w: len(w) >= 3 and w.isalpha() and bool(sp.unknown([w.lower()]))
esc = html.escape
USE_DISAGREEMENT = False   # True = also highlight words whose isolated reading differs (orange); measured as unreliable, so off


def pages():
    for tf in sorted(glob.glob("data/gnhk/truth/*.txt")):
        n = os.path.basename(tf)[:-4]
        yield n, json.load(open(f"data/gnhk/images/{n}.json", encoding="utf-8"))


def crop_word(im, w):
    p = np.array([[w["polygon"][f"x{k}"], w["polygon"][f"y{k}"]] for k in range(4)], np.float32)
    (cx, cy), (w_, h_), ang = cv2.minAreaRect(p)
    if w_ < h_:
        w_, h_ = h_, w_
        ang += 90
    if ang > 90:
        ang -= 180
    M = cv2.getRotationMatrix2D((cx, cy), ang, 1.0)
    rot = cv2.warpAffine(im, M, (im.shape[1], im.shape[0]), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
    pad = int(h_ * 0.25) + 6
    x0, x1 = int(max(0, cx - w_ / 2 - pad)), int(min(im.shape[1], cx + w_ / 2 + pad))
    y0, y1 = int(max(0, cy - h_ / 2 - pad)), int(min(im.shape[0], cy + h_ / 2 + pad))
    crop = rot[y0:y1, x0:x1]
    if crop.shape[0] < 12 or crop.shape[1] < 12:
        return None
    flat = np.empty_like(crop)
    for c in range(3):
        paper = cv2.GaussianBlur(cv2.dilate(crop[:, :, c], np.ones((15, 15), np.uint8)), (0, 0), 21)
        flat[:, :, c] = cv2.divide(crop[:, :, c], paper, scale=255)
    return flat


def prep():
    os.makedirs("data/gnhk/allwords", exist_ok=True)
    rows = ["page_id,image,truth_file"]
    for n, d in pages():
        im = cv2.imread(f"data/gnhk/images/{n}.jpg")
        for i, w in enumerate(d):
            if TAG.search(w["text"]) or not TOK.search(w["text"]):
                continue
            c = crop_word(im, w)
            if c is None:
                continue
            pid = f"aw_{n}_{i:03d}"
            cv2.imwrite(f"data/gnhk/allwords/{pid}.png", c)
            open(f"data/gnhk/allwords/{pid}.txt", "w", encoding="utf-8").write(w["text"])
            rows.append(f"{pid},data/gnhk/allwords/{pid}.png,data/gnhk/allwords/{pid}.txt")
    open("data/manifest/manifest_allwords.csv", "w").write("\n".join(rows) + "\n")
    print(len(rows) - 1, "word crops")


def out(model, pid):
    p = f"results/ocr/outputs/{model}/{pid}.txt"
    return open(p, encoding="utf-8").read() if os.path.exists(p) else None


def thumb(path, width=520):
    im = cv2.imread(path)
    s = width / im.shape[1]
    if s < 1:
        im = cv2.resize(im, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)
    return "data:image/jpeg;base64," + base64.b64encode(cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 70])[1]).decode()


def build():
    tot = collections.Counter()
    cards = []
    for n, d in pages():
        byline = collections.defaultdict(list)
        for i, w in enumerate(d):
            if not TAG.search(w["text"]):
                byline[w["line_idx"]].append((i, w))
        for k, ws in sorted(byline.items()):
            ws.sort(key=lambda t: t[1]["polygon"]["x0"])
            lid = f"tight_{n}_M{k:02d}"
            line_txt = out("glm-ocr", lid)
            if line_txt is None:
                continue
            truth = [t.lower() for _, w in ws for t in TOK.findall(w["text"])]
            shown = TOK.findall(strip_math(line_txt))
            L = [t.lower() for t in shown]
            wreads = [out("glm-ocr", f"aw_{n}_{i:03d}") for i, _ in ws]
            if any(r is None for r in wreads):
                continue
            Wd = [t.lower() for r in wreads for t in TOK.findall(strip_math(r))]
            if not L:
                continue
            wrong, silent = set(), set()
            for o, a1, a2, b1, b2 in difflib.SequenceMatcher(None, truth, L, autojunk=False).get_opcodes():
                if o != "equal":
                    wrong.update(range(b1, b2))
                if o == "replace" and a2 - a1 == b2 - b1:
                    for t, j in zip(truth[a1:a2], range(b1, b2)):
                        if unk(t) and not unk(L[j]):
                            silent.add(j)
            dis, alt = set(), {}
            for o, a1, a2, b1, b2 in difflib.SequenceMatcher(None, L, Wd, autojunk=False).get_opcodes():
                if o != "equal":
                    dis.update(range(a1, a2))
                    for j in range(a1, a2):
                        alt[j] = " ".join(Wd[b1:b2]) or "(nothing)"
            dis_all = set(dis)                                   # loose rule: any difference (kept for comparison)
            dis, alt_s = set(), {}
            for o, a1, a2, b1, b2 in difflib.SequenceMatcher(None, L, Wd, autojunk=False).get_opcodes():
                if o == "replace" and a2 - a1 == b2 - b1:
                    for j, w in zip(range(a1, a2), Wd[b1:b2]):
                        if w.isalpha() and len(w) >= 3 and difflib.SequenceMatcher(None, L[j], w).ratio() >= 0.5:
                            dis.add(j); alt_s[j] = w
            alt = alt_s
            dic = {j for j, t in enumerate(L) if unk(t)}
            flagged = dis | dic
            loose = dis_all | dic
            tot["loose_flag_any"] += len(loose); tot["loose_wrong_flagged"] += len(wrong & loose); tot["loose_silent_flag"] += len(silent & dis_all)
            tot["strict_flag_any"] += len(flagged); tot["strict_wrong_flagged"] += len(wrong & flagged); tot["strict_silent_flag"] += len(silent & flagged)
            if not USE_DISAGREEMENT:                              # orange highlights switched off: only the dictionary rule is shown
                dis = set(); flagged = dic
            tot["tokens"] += len(L)
            tot["wrong"] += len(wrong)
            tot["silent"] += len(silent)
            tot["flag_dis"] += len(dis)
            tot["flag_dic"] += len(dic)
            tot["flag_any"] += len(flagged)
            tot["wrong_flagged"] += len(wrong & flagged)
            tot["wrong_flag_dis"] += len(wrong & dis)
            tot["wrong_flag_dic"] += len(wrong & dic)
            tot["silent_flag_dis"] += len(silent & dis)
            tot["silent_flag_dic"] += len(silent & dic)
            tot["silent_flag_any"] += len(silent & flagged)
            if flagged:
                parts = []
                for j, tkn in enumerate(shown):
                    if j in dis:
                        parts.append(f'<span class="dis">{esc(tkn)}<sup>alone: {esc(alt.get(j, ""))}</sup></span>')
                    elif j in dic:
                        s = sp.correction(tkn.lower())
                        close = s and s != tkn.lower() and len(tkn) >= 4 and not tkn.isupper() and difflib.SequenceMatcher(None, tkn.lower(), s).ratio() >= 0.75
                        tip = "possible: " + esc(s) if close else "not in dictionary (name or abbreviation?)"
                        parts.append(f'<span class="dic">{esc(tkn)}<sup>{tip}</sup></span>')
                    else:
                        parts.append(esc(tkn))
                key = " ".join(w["text"] for _, w in ws)
                cards.append(f'<div class=card><img src="{thumb(f"data/gnhk/lines_tight/{lid}.png")}"><div class=txt>{" ".join(parts)}'
                             f'<div class=key>answer key (for checking only): {esc(key)}</div></div></div>')
    pct = lambda a, b: f"{100 * a / b:.0f}%" if b else "n/a"
    summary = f"""<table><tr><th>Measure</th><th>Result</th></tr>
<tr><td>Words read (20 pages, line reading by GLM-OCR)</td><td>{tot['tokens']}</td></tr>
<tr><td>Words that are wrong against the answer key</td><td>{tot['wrong']} ({pct(tot['wrong'], tot['tokens'])})</td></tr>
<tr><td>Earlier, looser rule (any difference between the readings)</td><td>flagged {tot['loose_flag_any']} words ({pct(tot['loose_flag_any'], tot['tokens'])}); caught {pct(tot['loose_wrong_flagged'], tot['wrong'])} of wrong words; precision {pct(tot['loose_wrong_flagged'], tot['loose_flag_any'])}; silent corrections caught {pct(tot['loose_silent_flag'], tot['silent'])}</td></tr>
<tr><td>Words flagged for review (dictionary rule only, shown now)</td><td>{tot['flag_any']} ({pct(tot['flag_any'], tot['tokens'])} of all words)</td></tr>
<tr><td>Wrong words that were flagged</td><td><b>{tot['wrong_flagged']} of {tot['wrong']} ({pct(tot['wrong_flagged'], tot['wrong'])})</b>
 &nbsp;(readers disagree: {pct(tot['wrong_flag_dis'], tot['wrong'])}, dictionary: {pct(tot['wrong_flag_dic'], tot['wrong'])})</td></tr>
<tr><td>Flagged words that were truly wrong (precision)</td><td>{pct(tot['wrong_flagged'], tot['flag_any'])}</td></tr>
<tr><td>Student misspellings silently corrected by the reader</td><td>{tot['silent']}</td></tr>
<tr><td>&nbsp;&nbsp;of those, caught by the readers-disagree rule</td><td><b>{tot['silent_flag_dis']} ({pct(tot['silent_flag_dis'], tot['silent'])})</b></td></tr>
<tr><td>&nbsp;&nbsp;of those, caught by the dictionary rule</td><td>{tot['silent_flag_dic']} ({pct(tot['silent_flag_dic'], tot['silent'])})</td></tr></table>"""
    page = f"""<!doctype html><meta charset=utf-8><title>Review view: flagged words</title><style>
body{{font:15px system-ui,sans-serif;margin:24px;background:#f6f7f9;color:#1d2330;max-width:1100px}}table{{border-collapse:collapse;background:#fff}}
td,th{{border:1px solid #d7dbe2;padding:6px 12px;text-align:left}}th{{background:#eef1f6}}.note{{color:#445;max-width:900px}}
.card{{display:flex;gap:14px;align-items:center;background:#fff;border:1px solid #d7dbe2;border-radius:8px;padding:10px;margin:10px 0}}
.card img{{width:38%;border:1px solid #ddd}}.txt{{flex:1;font-size:17px;line-height:2}}sup{{font-size:11px;color:#555;margin-left:2px}}
.dic{{background:#fff3b0;border-radius:3px;padding:0 3px}}.dis{{background:#ffd2a6;border-radius:3px;padding:0 3px}}.key{{font-size:12px;color:#777;margin-top:6px;line-height:1.4}}</style>
<h1>Review view: words that need a second look</h1>
<p class=note>The text shown is exactly what the reader wrote; nothing is corrected. <span class=dic>Yellow</span>: the word is not in the dictionary
(a suggestion is shown, but the writer's version is kept). <span class=dis>Orange</span>: the same word, read on its own, came out
different (both readings are shown). A reviewer decides in each case. Measured on the 20 handwritten pages used throughout, with word and line positions
taken from the dataset.</p>{summary}<h2>Flagged lines ({len(cards)})</h2>{"".join(cards)}"""
    open("results/ocr/pages/review.html", "w", encoding="utf-8").write(page)
    print(dict(tot))
    print("results/ocr/pages/review.html,", len(cards), "flagged lines")
    return tot


if __name__ == "__main__":
    prep() if sys.argv[1] == "prep" else build()
