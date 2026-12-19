"""One page with everything stacked in order (results/ocr/pages/index.html): decision, work log, results, experiments, spelling, next steps, reading list.
Numbers are computed from saved results each time.   Usage: python src/ocr/reports/hub.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import paths
import csv, glob, os, statistics as st, sys

import brief, findings
from metrics import text_scores

ROOT = paths.ROOT
os.chdir(ROOT)
MODELS = (("glm-ocr", "GLM-OCR"), ("qwen3vl-4b", "Qwen3-VL-4B (4-bit)"), ("qwen3vl-2b", "Qwen3-VL-2B"), ("paddleocr-vl", "PaddleOCR-VL"), ("trocr-base", "TrOCR (line model)"))


def typed_table():
    ids = [r["page_id"] for r in csv.DictReader(open("data/manifest/manifest_typed.csv", encoding="utf-8"))]
    rows = ""
    for m, label in MODELS:
        v = []
        for pid in ids:
            op, tp = f"results/ocr/outputs/{m}/{pid}.txt", f"data/ocr_typed_images/truth/{pid}.txt"
            if os.path.exists(op) and os.path.exists(tp):
                c = text_scores(open(tp, encoding="utf-8").read(), open(op, encoding="utf-8").read())["cer"]
                if c is not None: v.append(1 - min(c, 1.0))
        if len(v) == len(ids):
            rows += f"<tr><td>{label}</td><td>{len(v)}</td><td>{100 * st.mean(v):.1f}%</td><td>{100 * min(v):.0f}%</td></tr>"
    return rows


def section(sid, title, body, open_=True):
    return f'<details id="{sid}" {"open" if open_ else ""}><summary>{title}</summary><div class=body>{body}</div></details>'


LOG = [
    ("23 Nov", "Deep literature review and evidence mind map", "Six research streams (canonicalisation, pipeline steps, faithfulness, models and cost, fine-tuning, exam systems) summarised into a cited report and a mind map with direct PDF links. Verdict: optimise the pipeline around the reader; never redraw the handwriting."),
    ("23 Nov", "Word-level confidence tested; doubtful-word marking added to the upload app", "The reader's own probability for each word flags wrong words reasonably (lowest 10% of words catches 33% of wrong words) but does not expose silently corrected misspellings, which it writes with high confidence (median 0.98)."),
    ("23 Nov", "Word-level second reading, flagging and review view", "Every word of the 20 handwritten pages was read on its own and compared with the line reading and a dictionary. A loose rule caught 72% of wrong words but sent 27% of all words to review (most flags false alarms); a strict rule sent 10% but caught only 33%. Silently corrected misspellings were mostly missed (32% / 21%)."),
    ("23 Nov", "Decision brief and reading list", "Wrote the comparison of the two approaches under discussion and chose 20 papers to read."),
    ("18 Nov", "Line cutting and image clean-up experiments", "Accurate line cutting added about 5 points of accuracy; contrast, zoom and denoising added nothing; black-and-white was worse. The first automatic line cutter performed far worse than reading whole pages."),
    ("18 Nov", "Measured silent spelling correction", "About half of unusual or misspelled words were changed into normal words, and a strict prompt did not stop it."),
    ("17 Nov", "TrOCR tested on pages and on straightened lines", "Poor on phone photos of mixed handwriting; my first line crops were unfair to it, and straightening halved its error, but it stayed far behind."),
    ("17 Nov", "Public handwriting set added (GNHK, 20 pages)", "Real phone photos with human transcriptions; five readers scored. PaddleOCR-VL could not complete full pages on the 6 GB GPU."),
    ("17 Nov", "Comparison report, upload app and command-line demo built", "Report with accuracy tables and page-by-page text; web app accepts PDFs and images."),
    ("17 Nov", "Seven typed-style images scored", "Answer keys were typed from the images (to be verified); GLM-OCR copied all of them exactly."),
    ("10-11 Nov", "Model shortlist, licence check, first smoke runs", "Candidate models and licences listed; three booklet pages run for speed and memory only."),
]

NEXT = [
    ("Typed copies of 30-50 of our own answer pages", "Everything so far is public data. This is the single biggest gap, and it also tests the automatic line cutter on our sheets."),
    ("Cost comparison on the same 100 pages", "Cloud model against a self-hosted open model. Not done; no cost figures exist yet."),
    ("Qwen3-VL-8B (and InternVL3.5-8B) on a 16-24 GB GPU", "Literature points to Qwen3-VL-8B as the strongest open model. Needs a larger GPU; also test diagrams."),
    ("Automatic line and word cutting that works on our sheets", "Every best result so far used positions from the dataset."),
    ("A way to detect silent corrections", "Neither the dictionary nor word confidence finds them. Candidates: compare with a reader that has little language knowledge, score the written word against look-alike spellings using the image, or fine-tune on handwriting with misspellings kept."),
    ("Strike-off detection", "Detect struck regions and skip or flag them instead of reading them."),
    ("Fine-tune the best open model on our pages", "With misspellings kept as written, to reduce silent correction."),
]


def build():
    log = "".join(f"<li><span class=d>{d}</span><div><b>{t}</b><br><span class=why>{x}</span></div></li>" for d, t, x in LOG)
    nxt = "".join(f"<li><b>{t}</b><br><span class=why>{x}</span></li>" for t, x in NEXT)
    secs = [
        ("decision", "1. Recommendation", """<div class=box><ol>
<li><b>Solve it with pipeline controls, not by rewriting the handwriting.</b> Turning every handwriting into new, legible handwriting is a generative step that can change or invent content, the same failure measured in the readers, and it would need its own verification.</li>
<li><b>Define the goal as "nothing lost, nothing altered".</b> That means checking that every region was read (completeness) and that the text is what the student wrote (faithfulness), not only a high accuracy score.</li>
<li><b>Use two independent readings and a review step.</b> Where they disagree, or a word is unknown, highlight it with both readings; never fix silently.</li>
<li><b>Choose the model on measured cost and accuracy on our own sheets.</b> Open models are the candidates for self-hosting and fine-tuning; cloud models set the accuracy ceiling and help label data.</li></ol></div>
<p class=note>Full reasoning: <a href="brief.html">decision brief</a>. Evidence from the literature, with a direct link to every paper: <a href="mindmap.html"><b>evidence mind map</b></a>.</p>"""),
        ("log", "2. Work log (newest first)", f"<ul class=log>{log}</ul>"),
        ("results", "3. Reader comparison", f"""<h3>Seven clean typed-style images</h3>
<table><tr><th>Reader</th><th>Pages</th><th>Average accuracy</th><th>Worst page</th></tr>{typed_table()}</table>
<h3>Twenty real handwritten phone photos (public set, GNHK)</h3>
<table><tr><th>Reader (whole page)</th><th>Pages</th><th>Average accuracy</th><th>Typical page</th><th>Pages at 95%+</th></tr>{brief.reader_table()}</table>
<p class=note>Accuracy = 100% minus the character error rate. PaddleOCR-VL did not finish full handwritten pages on the 6 GB GPU, so it is not scored on this set. Averages are pulled down by pages where a model repeated text until it ran out of room. Page-by-page text: <a href="report.html">comparison report</a>.</p>"""),
        ("experiments", "4. What improves accuracy, and what spelling does", findings.build()),
        ("review", "5. Flagging for review", brief.review_block() + findings.confidence_block() + '<p class=note>Open the <a href="review.html">review view</a> to see the lines with dictionary-flagged words highlighted.</p>'),
        ("next", "6. What is open", f"<ol class=next>{nxt}</ol>"),
        ("papers", "7. Reading list (20 papers)", '<p class=note>Summarised from abstracts and excerpts; verify against the full papers before quoting.</p>' + brief.papers_html()),
        ("files", "8. Files and how to run", """<table><tr><th>What</th><th>Where</th></tr>
<tr><td>This page</td><td><code>results/ocr/pages/index.html</code> (rebuild: <code>python src/ocr/reports/hub.py</code>)</td></tr>
<tr><td>Evidence mind map (literature, with PDF links)</td><td><a href="mindmap.html">mindmap.html</a></td></tr>
<tr><td>Full literature report</td><td><code>docs/ocr/research/Handwritten exam OCR approach evidence.md</code></td></tr>
<tr><td>Decision brief</td><td><a href="brief.html">brief.html</a></td></tr>
<tr><td>Page-by-page comparison</td><td><a href="report.html">report.html</a></td></tr>
<tr><td>Review view</td><td><a href="review.html">review.html</a></td></tr>
<tr><td>Upload app</td><td><code>python src/ocr/app/app.py</code>, then open http://127.0.0.1:7860</td></tr>
<tr><td>Saved model outputs</td><td><code>results/ocr/outputs/&lt;model&gt;/</code></td></tr></table>"""),
    ]
    nav = "".join(f'<a href="#{i}">{t.split(". ", 1)[1]}</a>' for i, t, _ in secs)
    body = "".join(section(i, t, b, open_=i in ("decision", "results")) for i, t, b in secs)
    page = f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Handwritten answer sheets: evaluation</title><style>
:root{{--bg:#f6f7f9;--card:#fff;--ink:#1d2330;--mute:#556;--line:#d7dbe2;--acc:#3b6fd4}}
@media(prefers-color-scheme:dark){{:root{{--bg:#15181e;--card:#1e222a;--ink:#e6e9ef;--mute:#9aa3b2;--line:#323843;--acc:#7da2ff}}}}
body{{font:16px/1.55 system-ui,sans-serif;margin:0;background:var(--bg);color:var(--ink)}}
header{{position:sticky;top:0;background:var(--card);border-bottom:1px solid var(--line);padding:10px 18px;z-index:5}}
header h1{{font-size:18px;margin:0 0 6px}}nav{{display:flex;flex-wrap:wrap;gap:6px 14px;font-size:14px}}nav a{{color:var(--acc);text-decoration:none}}
main{{max-width:980px;margin:0 auto;padding:18px}}
details{{background:var(--card);border:1px solid var(--line);border-radius:8px;margin:14px 0}}summary{{cursor:pointer;font-weight:600;font-size:18px;padding:12px 16px}}
.body{{padding:2px 16px 16px;overflow-x:auto}}h2{{font-size:17px;margin:20px 0 6px}}h3{{font-size:16px;margin:16px 0 4px}}
table{{border-collapse:collapse;margin:8px 0;background:var(--card)}}td,th{{border:1px solid var(--line);padding:6px 12px;text-align:left;vertical-align:top}}th{{background:rgba(120,140,180,.14)}}
.note,.why{{color:var(--mute)}}.why{{font-size:14px}}.box{{border-left:5px solid var(--acc);padding:4px 16px;background:rgba(120,140,180,.08);border-radius:4px}}
.log{{list-style:none;padding:0}}.log li{{display:flex;gap:14px;padding:8px 0;border-top:1px solid var(--line)}}.log li:first-child{{border-top:0}}.d{{min-width:76px;color:var(--mute);font-size:14px}}
a{{color:var(--acc)}}code{{background:rgba(120,140,180,.18);padding:1px 5px;border-radius:4px}}li{{margin:6px 0}}</style>
<header><h1>Handwritten answer sheets: evaluation so far</h1><nav>{nav}</nav></header><main>{body}</main>"""
    open("results/ocr/pages/index.html", "w", encoding="utf-8").write(page)
    print("results/ocr/pages/index.html")


if __name__ == "__main__":
    build()
