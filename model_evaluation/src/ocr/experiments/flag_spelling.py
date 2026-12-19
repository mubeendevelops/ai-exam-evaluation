"""Mark suspicious words in a transcription WITHOUT changing them:   frerd -> frerd [friend?]
Step 1 (the reader) transcribes; step 2 (this) only ANNOTATES words that are not in an English dictionary.
It cannot see mistakes the reader already silently fixed, so the evaluation below measures that limit too.
Usage: python src/ocr/experiments/flag_spelling.py <model_dir_name>     (reads results/ocr/outputs/<name>/gnhk_*.txt, truth in data/gnhk/truth)
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import paths
import difflib, glob, os, re, sys
from spellchecker import SpellChecker

ROOT = paths.ROOT
sp = SpellChecker()
WORD = re.compile(r"[A-Za-z']+")


def flag(text):
    def mark(m):
        w = m.group(0)
        if len(w) < 3 or not sp.unknown([w.lower()]): return w
        s = sp.correction(w.lower())
        return f"{w} [{s}?]" if s and s != w.lower() else f"{w} [?]"
    return WORD.sub(mark, text)


if __name__ == "__main__":
    name = sys.argv[1]
    key_mis = kept = caught = silently_fixed = flagged = flagged_ok = 0
    shown = []
    for tf in sorted(glob.glob(f"{ROOT}/data/gnhk/truth/*.txt")):
        op = f"{ROOT}/results/ocr/outputs/{name}/gnhk_{os.path.basename(tf)[:-4]}.txt"
        if not os.path.exists(op): continue
        ref = [w.lower() for w in WORD.findall(open(tf, encoding="utf-8").read())]
        hyp_txt = open(op, encoding="utf-8").read(); hyp = [w.lower() for w in WORD.findall(hyp_txt)]
        unk = lambda w: len(w) >= 3 and bool(sp.unknown([w]))
        flagged_set = {w for w in hyp if unk(w)}
        flagged += len(flagged_set)
        for o, a1, a2, b1, b2 in difflib.SequenceMatcher(None, ref, hyp, autojunk=False).get_opcodes():
            if o == "equal":
                for w in ref[a1:a2]:
                    if unk(w): key_mis += 1; kept += 1; caught += (w in flagged_set)
            elif o == "replace" and a2 - a1 == b2 - b1:
                for r, h in zip(ref[a1:a2], hyp[b1:b2]):
                    if unk(r): key_mis += 1; silently_fixed += (not unk(h))
        if len(shown) < 3 and "[" in flag(hyp_txt): shown.append(flag(hyp_txt)[:230].replace("\n", " / "))
    print(f"{name}: words in the key that are not dictionary words: {key_mis}")
    print(f"  already changed silently by the reader (flagger cannot see these): {silently_fixed} ({100*silently_fixed/max(key_mis,1):.0f}%)")
    print(f"  kept as written by the reader: {kept}, of which the flagger marked: {caught} ({100*caught/max(kept,1):.0f}%)")
    print(f"  total words flagged on the 20 pages: {flagged} (includes names, slang, abbreviations that a person must dismiss)")
    print("Examples:"); [print("  ", s) for s in shown]
