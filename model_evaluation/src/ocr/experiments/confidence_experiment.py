"""Does the reader's own confidence in each word predict wrong words and silently corrected misspellings?
GLM-OCR reads the 260 straightened line crops (data/gnhk/lines_tight, positions from the dataset). For every word we keep the
probability the model gave to the pieces it wrote (word confidence = lowest piece probability). Then, against the answer key:
  - AUROC: how well low confidence separates wrong words from right ones (0.5 = no signal, 1.0 = perfect)
  - if the 5/10/20% least-confident words are sent to review: share of wrong words and silent corrections caught
Writes results/ocr/scores/confidence_words.csv and results/ocr/scores/confidence_results.json.   Usage: python src/ocr/experiments/confidence_experiment.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import paths
import csv, difflib, json, os, re, sys
import numpy as np
import torch
from PIL import Image
from sklearn.metrics import roc_auc_score
from spellchecker import SpellChecker

ROOT = paths.ROOT
os.chdir(ROOT)
sys.path.insert(0, "src")
from readers import GLMOCR

TOK = re.compile(r"[A-Za-z0-9']+")
MATH = re.compile(r"\$[^$]*\$")
sp = SpellChecker()
unk = lambda w: len(w) >= 3 and w.isalpha() and bool(sp.unknown([w.lower()]))


def read_with_conf(reader, path):
    im = Image.open(path).convert("RGB")
    msgs = [{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": "Text Recognition:"}]}]
    inp = reader.processor.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt").to("cuda")
    inp.pop("token_type_ids", None)
    with torch.inference_mode():
        out = reader.model.generate(**inp, max_new_tokens=120, do_sample=False, output_scores=True, return_dict_in_generate=True)
    seq = out.sequences[0][inp["input_ids"].shape[1]:]
    probs = [torch.softmax(s[0].float(), -1)[t].item() for s, t in zip(out.scores, seq)]
    tok = reader.processor.tokenizer
    spans, prev = [], ""
    for i in range(len(seq)):
        cur = tok.decode(seq[: i + 1], skip_special_tokens=True)
        spans.append((len(prev), len(cur), probs[i]))
        prev = cur
    text = prev
    math = [m.span() for m in MATH.finditer(text)]
    words = []
    for m in TOK.finditer(text):
        if any(a <= m.start() < b for a, b in math):
            continue
        ps = [p for a, b, p in spans if a < m.end() and b > m.start()]
        words.append((m.group(0), min(ps) if ps else 1.0))
    return text, words


def main():
    reader = GLMOCR()
    reader.load()
    rows = []
    for r in csv.DictReader(open("data/manifest/manifest_lines_tight.csv", encoding="utf-8")):
        truth = [t.lower() for t in TOK.findall(open(r["truth_file"], encoding="utf-8").read())]
        text, words = read_with_conf(reader, r["image"])
        L = [w.lower() for w, _ in words]
        wrong, silent = set(), set()
        for o, a1, a2, b1, b2 in difflib.SequenceMatcher(None, truth, L, autojunk=False).get_opcodes():
            if o != "equal":
                wrong.update(range(b1, b2))
            if o == "replace" and a2 - a1 == b2 - b1:
                for t, j in zip(truth[a1:a2], range(b1, b2)):
                    if unk(t) and not unk(L[j]):
                        silent.add(j)
        for j, (w, c) in enumerate(words):
            rows.append(dict(line=r["page_id"], word=w, conf=round(c, 4), wrong=int(j in wrong), silent=int(j in silent)))
    reader.unload()
    with open("results/ocr/scores/confidence_words.csv", "w", newline="", encoding="utf-8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)

    conf = np.array([x["conf"] for x in rows])
    wrong = np.array([x["wrong"] for x in rows])
    silent = np.array([x["silent"] for x in rows])
    res = dict(words=len(rows), wrong=int(wrong.sum()), silent=int(silent.sum()),
               auroc_wrong=float(roc_auc_score(wrong, -conf)),
               median_conf_right=float(np.median(conf[wrong == 0])), median_conf_wrong=float(np.median(conf[wrong == 1])),
               median_conf_silent=float(np.median(conf[silent == 1])) if silent.sum() else None)
    # silent corrections against all words that are right (the question: do corrected words look less sure than honest ones?)
    keep = (wrong == 0) | (silent == 1)
    res["auroc_silent_vs_right"] = float(roc_auc_score(silent[keep], -conf[keep])) if silent.sum() else None
    order = np.argsort(conf)
    res["review"] = {}
    for k in (5, 10, 20):
        n = int(len(rows) * k / 100)
        sel = np.zeros(len(rows), bool)
        sel[order[:n]] = True
        res["review"][k] = dict(words_to_review=n, wrong_caught=int((sel & (wrong == 1)).sum()), silent_caught=int((sel & (silent == 1)).sum()),
                                precision=float((sel & (wrong == 1)).sum() / max(n, 1)))
    json.dump(res, open("results/ocr/scores/confidence_results.json", "w"), indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
