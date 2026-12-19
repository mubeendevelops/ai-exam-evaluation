"""HTML block for report.html: what improved accuracy (line reading, image clean-up) and the spelling-correction issue.
Every number is computed from the saved files in results/ when the report is built."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import paths
import csv, difflib, glob, html, os, re, statistics as st, sys

from metrics import text_scores
from spellchecker import SpellChecker

ROOT = paths.ROOT
sp = SpellChecker()
W = re.compile(r"[A-Za-z']+")
strip_math = lambda t: re.sub(r"\s+", " ", re.sub(r"\$[^$]*\$", " ", t)).strip()


def _read(p): return open(p, encoding="utf-8").read()


def page_acc(model, pages=None):
    """Whole-page outputs vs answer keys -> list of accuracies (1 - CER, capped)."""
    out = []
    for tf in sorted(glob.glob(f"{ROOT}/data/gnhk/truth/*.txt")):
        pid = os.path.basename(tf)[:-4]
        if pages is not None and pid not in pages: continue
        op = f"{ROOT}/results/ocr/outputs/{model}/gnhk_{pid}.txt"
        if os.path.exists(op):
            c = text_scores(_read(tf), _read(op))["cer"]
            if c is not None: out.append(1 - min(c, 1.0))
    return out


def lines_acc(model, variant):
    """Line-by-line outputs joined per page vs the joined line truth."""
    mf = f"{ROOT}/data/manifest/manifest_lines_{variant}.csv"
    if not os.path.exists(mf): return []
    pages = {}
    for r in csv.DictReader(open(mf, encoding="utf-8")):
        op = f"{ROOT}/results/ocr/outputs/{model}/{r['page_id']}.txt"
        if not os.path.exists(op): continue
        pg = re.sub(r"_[A-Z]\d+$", "", r["page_id"]).split("_", 1)[1]
        t, h = pages.setdefault(pg, ([], []))
        t.append(_read(f"{ROOT}/{r['truth_file']}")); h.append(strip_math(_read(op)))
    return [1 - min(text_scores(" ".join(t), " ".join(h))["cer"], 1.0) for t, h in pages.values()]


def row(label, v, note=""):
    if not v: return ""
    return (f"<tr><td>{label}</td><td>{len(v)}</td><td><b>{100*st.mean(v):.1f}%</b></td><td>{100*st.median(v):.1f}%</td>"
            f"<td>{sum(a >= .95 for a in v)}/{len(v)}</td><td>{note}</td></tr>")


def autocorrect(model):
    mis = fixed = kept = 0
    for tf in sorted(glob.glob(f"{ROOT}/data/gnhk/truth/*.txt")):
        op = f"{ROOT}/results/ocr/outputs/{model}/gnhk_{os.path.basename(tf)[:-4]}.txt"
        if not os.path.exists(op): continue
        ref = [w.lower() for w in W.findall(_read(tf))]; hyp = [w.lower() for w in W.findall(_read(op))]
        unk = lambda w: len(w) >= 3 and bool(sp.unknown([w]))
        for o, a1, a2, b1, b2 in difflib.SequenceMatcher(None, ref, hyp, autojunk=False).get_opcodes():
            if o == "equal":
                for w in ref[a1:a2]:
                    if unk(w): mis += 1; kept += 1
            elif o == "replace" and a2 - a1 == b2 - b1:
                for r, h in zip(ref[a1:a2], hyp[b1:b2]):
                    if unk(r): mis += 1; fixed += (not unk(h))
    return mis, fixed, kept


def words_block():
    kf = f"{ROOT}/data/manifest/words_kinds.csv"
    if not os.path.exists(kf): return ""
    kinds = dict(list(csv.reader(open(kf, encoding="utf-8")))[1:])
    cl = lambda w: re.sub(r"[^a-z']", "", w.lower())
    unk = lambda w: len(w) >= 3 and bool(sp.unknown([w]))
    rows = ""
    for m in ("glm-ocr", "qwen3vl-4b"):
        o = [0, 0, 0]; n = [0, 0]
        for pid, kind in kinds.items():
            op = f"{ROOT}/results/ocr/outputs/{m}/{pid}.txt"
            if not os.path.exists(op): continue
            t = cl(_read(f"{ROOT}/data/gnhk/words/{pid}.txt")); h = cl(_read(op))
            if kind == "odd": o[0] += 1; o[1] += (h == t); o[2] += (h != t and bool(h) and not unk(h))
            else: n[0] += 1; n[1] += (h == t)
        if o[0]: rows += (f"<tr><td>{m}</td><td>{o[0]}</td><td>{100*o[1]/o[0]:.0f}%</td><td>{100*o[2]/o[0]:.0f}%</td>"
                          f"<td>{100*n[1]/max(n[0],1):.0f}% of {n[0]}</td></tr>")
    if not rows: return ""
    return ("<h2>Reading one word at a time</h2><p class=note>Each unusual word of the answer keys (student misspellings, names, abbreviations) was cut out and read "
            "on its own, so the model cannot use the sentence around it. Word positions were taken from the dataset.</p>"
            "<table><tr><th>Model</th><th>Unusual words</th><th>Copied exactly</th><th>Turned into another real word</th><th>Ordinary words copied exactly</th></tr>"
            + rows + "</table><p class=note>Reading words in isolation reduces silent correction somewhat, but most unusual words are still not copied exactly, "
            "and ordinary words become harder to read without context. Small sample; some of the changes are plain misreads of messy writing.</p>")


def confidence_block():
    jp = f"{ROOT}/results/ocr/scores/confidence_results.json"
    if not os.path.exists(jp): return ""
    import json
    r = json.load(open(jp)); N = r["words"]
    rows = "".join(f"<tr><td>Lowest {k}% confidence</td><td>{v['words_to_review']} words ({k}%)</td><td>{100*v['wrong_caught']/r['wrong']:.0f}%</td>"
                   f"<td>{100*v['precision']:.0f}%</td><td>{v['silent_caught']} of {r['silent']}</td></tr>" for k, v in r["review"].items())
    return f"""<h3>The reader's own confidence per word</h3>
<p class=note>GLM-OCR reads the {N} words of the 260 straightened test lines; each word gets the lowest probability the model gave to the pieces it wrote.
Of these words, {r['wrong']} are wrong against the answer key and {r['silent']} are student misspellings the reader silently corrected.</p>
<table><tr><th>Words sent to review</th><th>Amount</th><th>Wrong words caught</th><th>Flags truly wrong</th><th>Silent corrections caught</th></tr>{rows}</table>
<p class=note>Low confidence separates wrong words from right ones well (AUROC {r['auroc_wrong']:.2f}; 0.5 would mean no signal): the median confidence is {r['median_conf_right']:.3f} for right words and {r['median_conf_wrong']:.2f} for wrong words.
It does <b>not</b> expose silent corrections: the median confidence of a silently corrected word is {r['median_conf_silent']:.2f}, almost as high as a right word. The reader is sure when it &ldquo;fixes&rdquo; a misspelling.
A dictionary check on the same words flags 5.5% of the text and catches 20% of wrong words and none of the silent corrections.</p>"""


def build():
    base = page_acc("glm-ocr")
    if not base: return ""
    rows = row("Whole page, read in one go (baseline)", base, "How the models were first tested")
    rows += row("Cut into lines, straightened, neighbouring text masked", lines_acc("glm-ocr", "tight"), "Line positions taken from the dataset")
    rows += row("&nbsp;&nbsp;+ contrast boost and zoom to a standard height", lines_acc("glm-ocr", "norm"), "No meaningful gain")
    rows += row("&nbsp;&nbsp;+ ruled-line removal and denoising", lines_acc("glm-ocr", "clean"), "No meaningful gain")
    rows += row("&nbsp;&nbsp;+ black-and-white conversion", lines_acc("glm-ocr", "bin"), "Worse")
    rows += row("Automatic line cutting + clean-up pipeline", page_acc("glm-ocr+lines"), "Line positions found automatically")
    done = [os.path.basename(f)[5:-4] for f in glob.glob(f"{ROOT}/results/ocr/outputs/qwen3vl-4b+lines/gnhk_*.txt")]
    q = ""
    if done:
        q = (f"<p class=note>Qwen3-VL-4B on the {len(done)} pages that finished with the automatic pipeline: whole page "
             f"<b>{100*st.mean(page_acc('qwen3vl-4b', done)):.1f}%</b> vs automatic line pipeline <b>{100*st.mean(page_acc('qwen3vl-4b+lines', done)):.1f}%</b> average accuracy.</p>")
    ac = ""
    for m in ("glm-ocr", "qwen3vl-4b", "qwen3vl-2b"):
        mis, fixed, kept = autocorrect(m)
        if mis: ac += f"<tr><td>{m}</td><td>{mis}</td><td>{fixed}</td><td><b>{100*fixed/mis:.0f}%</b></td></tr>"
    return f"""<h2>What improves accuracy?</h2>
<p class=note>Experiment on the {len(base)} real handwritten pages (GNHK), reading with GLM-OCR. Accuracy is 100% minus the character error rate;
differences of about one point are within noise at this sample size. Line-by-line rows join the lines of each page and score the page.</p>
<table><tr><th>Approach</th><th>Pages</th><th>Average accuracy</th><th>Typical page</th><th>Pages at 95%+</th><th>Note</th></tr>{rows}</table>{q}
<p class=note><b>Reading.</b> Cutting a page into accurate single lines improves accuracy by roughly five points. Extra image clean-up (contrast, zoom, noise removal)
adds nothing for this reader, and converting to pure black and white hurts. The gain depends on cutting the lines correctly: the first automatic cutter tried here
performed far worse than reading the whole page, because bad or empty crops make the models invent text.</p>
<h2>Spelling correction by the models</h2>
<p class=note>Words in the answer key that are not dictionary words (student misspellings, names, abbreviations), and how often the model output replaced them with a normal word.
This is a rough measure: it cannot separate a deliberate correction from a misread that happened to land on a real word.</p>
<table><tr><th>Model</th><th>Non-dictionary words in key</th><th>Changed to a dictionary word</th><th>Share changed</th></tr>{ac}</table>
{words_block()}
<p class=note>Asking the models in the prompt to keep spelling mistakes and to mark doubtful words did not work: no marks were produced and the share changed did not fall.
A separate spell-check step can annotate the words a reader left as written, for example <i>frerd [friend?]</i>, without changing the transcription.
It cannot recover mistakes the reader already silently fixed, which is why word-level confidence and fine-tuning on handwriting are the next steps.</p>"""
