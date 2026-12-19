"""Does reading ONE WORD at a time stop the model from fixing misspellings?
prep : crop every non-dictionary word of the GNHK answer keys (student misspellings, names, abbreviations)
       plus a sample of ordinary words as a control, one image per word (straightened, paper flattened, neighbours masked).
score: compare what the reader wrote for each crop with the word in the key.
Usage: python src/ocr/experiments/word_experiment.py prep | score <model_dir_name> [<model_dir_name> ...]
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import paths
import glob, json, os, random, re, sys
import cv2, numpy as np
from spellchecker import SpellChecker

ROOT = paths.ROOT; os.chdir(ROOT)
sp = SpellChecker(); clean = lambda w: re.sub(r"[^a-z']", "", w.lower())
unk = lambda w: len(w) >= 3 and bool(sp.unknown([w]))

if sys.argv[1] == "prep":
    random.seed(7); odd, norm = [], []
    for jf in sorted(glob.glob("data/gnhk/images/*.json")):
        n = os.path.basename(jf)[:-5]
        if not os.path.exists(f"data/gnhk/truth/{n}.txt"): continue
        for i, w in enumerate(json.load(open(jf, encoding="utf-8"))):
            t = w["text"]
            if "%" in t or not re.fullmatch(r"[A-Za-z']{3,}", t): continue
            (odd if unk(clean(t)) else norm).append((n, i, w))
    pick = odd + random.sample(norm, min(len(norm), 150))
    os.makedirs("data/gnhk/words", exist_ok=True); rows = ["page_id,image,truth_file"]; kinds = []
    cache = {}
    for n, i, w in pick:
        im = cache.setdefault(n, cv2.imread(f"data/gnhk/images/{n}.jpg"))
        p = np.array([[w["polygon"][f"x{k}"], w["polygon"][f"y{k}"]] for k in range(4)], np.float32)
        (cx, cy), (w_, h_), ang = cv2.minAreaRect(p)
        if w_ < h_: w_, h_ = h_, w_; ang += 90
        if ang > 90: ang -= 180
        M = cv2.getRotationMatrix2D((cx, cy), ang, 1.0)
        rot = cv2.warpAffine(im, M, (im.shape[1], im.shape[0]), flags=cv2.INTER_CUBIC, borderValue=(255, 255, 255))
        pad = int(h_ * 0.25) + 6
        x0, x1 = int(max(0, cx - w_ / 2 - pad)), int(min(im.shape[1], cx + w_ / 2 + pad))
        y0, y1 = int(max(0, cy - h_ / 2 - pad)), int(min(im.shape[0], cy + h_ / 2 + pad))
        crop = rot[y0:y1, x0:x1]
        if crop.shape[0] < 12 or crop.shape[1] < 12: continue
        flat = np.empty_like(crop)
        for c in range(3):
            paper = cv2.GaussianBlur(cv2.dilate(crop[:, :, c], np.ones((15, 15), np.uint8)), (0, 0), 21)
            flat[:, :, c] = cv2.divide(crop[:, :, c], paper, scale=255)
        pid = f"w_{n}_{i:03d}"
        cv2.imwrite(f"data/gnhk/words/{pid}.png", flat); open(f"data/gnhk/words/{pid}.txt", "w", encoding="utf-8").write(w["text"])
        rows.append(f"{pid},data/gnhk/words/{pid}.png,data/gnhk/words/{pid}.txt"); kinds.append((pid, "odd" if unk(clean(w["text"])) else "normal"))
    open("data/manifest/manifest_words.csv", "w").write("\n".join(rows) + "\n")
    open("data/manifest/words_kinds.csv", "w").write("page_id,kind\n" + "\n".join(f"{a},{b}" for a, b in kinds) + "\n")
    print(len(rows) - 1, "word crops:", sum(k == "odd" for _, k in kinds), "non-dictionary,", sum(k == "normal" for _, k in kinds), "ordinary")
else:
    import csv
    kinds = dict(csv.reader(open("data/manifest/words_kinds.csv", encoding="utf-8")))
    for model in sys.argv[2:]:
        r = {"odd": [0, 0, 0], "normal": [0, 0, 0]}          # total, copied exactly, turned into a different dictionary word
        for pid, kind in kinds.items():
            op = f"results/ocr/outputs/{model}/{pid}.txt"
            if kind not in r or not os.path.exists(op): continue
            t = clean(open(f"data/gnhk/words/{pid}.txt", encoding="utf-8").read()); h = clean(open(op, encoding="utf-8").read())
            r[kind][0] += 1; r[kind][1] += (h == t); r[kind][2] += (h != t and bool(h) and not unk(h))
        o, nrm = r["odd"], r["normal"]
        print(f"{model:14s} unusual words: {o[0]:3d} | copied exactly {100*o[1]/max(o[0],1):4.0f}% | turned into another real word {100*o[2]/max(o[0],1):4.0f}%"
              f"   ||  ordinary words: {nrm[0]:3d} copied exactly {100*nrm[1]/max(nrm[0],1):4.0f}%")
