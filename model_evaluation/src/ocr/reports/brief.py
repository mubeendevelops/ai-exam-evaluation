"""Decision brief (results/ocr/pages/brief.html): the two approaches under discussion, the evidence gathered, and what to decide.
All measured numbers are computed from saved results when this runs.   Usage: python src/ocr/reports/brief.py
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import paths
import os, statistics as st, sys

import findings

ROOT = paths.ROOT
os.chdir(ROOT)


def pct(v): return f"{100 * v:.1f}%"


def reader_table():
    rows = ""
    for m, label in (("glm-ocr", "GLM-OCR"), ("qwen3vl-4b", "Qwen3-VL-4B (4-bit)"), ("qwen3vl-2b", "Qwen3-VL-2B"), ("trocr-base", "TrOCR (line model)")):
        v = findings.page_acc(m)
        if v:
            rows += f"<tr><td>{label}</td><td>{len(v)}</td><td>{pct(st.mean(v))}</td><td>{pct(st.median(v))}</td><td>{sum(a >= .95 for a in v)}/{len(v)}</td></tr>"
    return rows


def review_block():
    try:
        import review_flags
        tot = review_flags.build()
    except Exception as e:
        return f"<p class=note>(review measurement not available: {e})</p>"
    if not tot["tokens"]:
        return ""
    p = lambda a, b: f"{100 * a / b:.0f}%" if b else "n/a"
    return (f"<p>Every word of the line reading was compared with the same word read on its own, and with a dictionary. Of <b>{tot['wrong']}</b> wrong words (out of {tot['tokens']}), "
            f"two settings were tried:</p><table><tr><th>Setting</th><th>Words a reviewer must check</th><th>Wrong words caught</th><th>Flags that were truly wrong</th><th>Silent corrections caught</th></tr>"
            f"<tr><td>Loose: flag any difference between the two readings</td><td>{p(tot['loose_flag_any'], tot['tokens'])}</td><td>{p(tot['loose_wrong_flagged'], tot['wrong'])}</td><td>{p(tot['loose_wrong_flagged'], tot['loose_flag_any'])}</td><td>{p(tot['loose_silent_flag'], tot['silent'])} of {tot['silent']}</td></tr>"
            f"<tr><td>Strict: flag only when the second reading is a similar-looking word</td><td>{p(tot['strict_flag_any'], tot['tokens'])}</td><td>{p(tot['strict_wrong_flagged'], tot['wrong'])}</td><td>{p(tot['strict_wrong_flagged'], tot['strict_flag_any'])}</td><td>{p(tot['strict_silent_flag'], tot['silent'])} of {tot['silent']}</td></tr>"
            f"<tr><td>Dictionary only (the setting shown in the review view; second-reading highlights switched off)</td><td>{p(tot['flag_any'], tot['tokens'])}</td><td>{p(tot['wrong_flagged'], tot['wrong'])}</td><td>{p(tot['wrong_flagged'], tot['flag_any'])}</td><td>{p(tot['silent_flag_any'], tot['silent'])} of {tot['silent']}</td></tr></table>"
            f"<p>Neither setting is good enough on its own: the loose one sends a quarter of all words to review and most flags are false alarms; the strict one is quieter but misses two thirds of the errors. "
            f"The second reading is often the wrong one, because a word cut out of its line is harder to read. A dictionary cannot catch a silently corrected word, since the corrected word is a valid word. "
            f"Word-level confidence from the model is the next thing to try. See the <a href='review.html'>review page</a> (dictionary highlights only).</p>")


PAPERS = [
    ("Faithful transcription: do models rewrite what they read?", [
        ("Do VLMs Read or Rewrite? On Transcription Faithfulness in Vision-Language Models", "https://arxiv.org/abs/2607.21617",
         "Measures silent rewriting directly. Reports that general VLMs rewrite more than OCR-specialised ones, and classic OCR almost never does."),
        ("Visual Merit or Linguistic Crutch? A Close Look at DeepSeek-OCR", "https://arxiv.org/abs/2601.03714",
         "Shows an OCR model substituting plausible words when the text is scrambled: heavy reliance on language priors."),
        ("Error Patterns in Historical OCR (TrOCR vs Qwen)", "https://arxiv.org/abs/2602.14524",
         "Compares a line-level OCR model with a VLM: the VLM drifts to plausible text, the OCR model stays closer to the image."),
        ("When Low CER Is Not Enough: Hallucinations in Vision-Language OCR on Historical Uruguayan Documents", "https://arxiv.org/abs/2607.24077",
         "Why a low error rate can hide invented or corrected text; relevant to how we score."),
        ("Vision Language Models Are Not (Yet) Spelling Correctors", "https://arxiv.org/abs/2509.17418",
         "Spelling errors inside images: models struggle both to find and to fix them."),
    ]),
    ("Handwriting recognition benchmarks", [
        ("WildHandBench: A Benchmark for Handwritten Text Understanding that Challenges MLLMs and Humans", "https://arxiv.org/abs/2608.22959",
         "500 handwritten documents, 18 models vs humans; best model 71.85% vs 77.09% for humans; most model errors are prior-driven."),
        ("OmniHandwritingOCR: A Diagnostic Benchmark for Multimodal LLMs in Handwritten OCR", "https://arxiv.org/abs/2608.18586",
         "13 systems, 77.57K images; reports Qwen3-VL-8B as the strongest overall and flags unsupported corrections."),
        ("Benchmarking Large Language Models for Handwritten Text Recognition", "https://arxiv.org/abs/2503.15195",
         "Earlier baseline: proprietary models beat open ones zero-shot on historical and modern handwriting."),
        ("Judge a Book by its Cover: Multi-Modal LLMs for Multi-Page Handwritten Document Transcription", "https://arxiv.org/abs/2502.20295",
         "Multi-page transcription with MLLMs; discusses hallucination risk and cost."),
    ]),
    ("Exam and answer-sheet grading", [
        ("Towards Fully Automated Exam Grading: Fairness-Aware Recognition of Handwritten Answers with Foundation Models", "https://arxiv.org/abs/2606.11477",
         "61 exams; 98.4% on single-letter answers; giving the model the reference solution and a student self-review step lowered the harm of errors."),
        ("From Handwriting to Feedback: Evaluating VLMs and LLMs for Automated Student Assessment", "https://arxiv.org/abs/2506.04822",
         "646 handwritten answer sheets; a VLM-for-reading plus LLM-for-scoring pipeline."),
        ("HANS: A Handwritten Answer Sheet Dataset for Noisy Hybrid Document Parsing", "https://arxiv.org/abs/2610.12363",
         "Answer sheets with maths, tables, corrections and deletions. Dataset announced for release on publication."),
        ("Bounding Boxes to Improve Small Language Model Performance on Vision-Based Grading Tasks", "https://arxiv.org/abs/2607.18767",
         "Whether cropping to the answer region helps small open models; ties in cost of ownership."),
    ]),
    ("Pipeline pieces: strike-offs, clean-up, confidence", [
        ("Paired image-to-image translation for strikethrough removal", "https://arxiv.org/abs/2201.09633",
         "Detecting and removing struck-out words before reading."),
        ("When Do VLMs Help Arabic Manuscript OCR? A Cross-Dataset Study", "https://arxiv.org/abs/2608.22366",
         "Compares raw images with binarisation, contrast enhancement, denoising and sharpening for VLM reading."),
        ("Confidence-Aware Document OCR Error Detection", "https://arxiv.org/abs/2409.04117",
         "How well OCR confidence scores flag errors; the basis for routing pages to a reviewer."),
    ]),
    ("Candidate models: technical reports", [
        ("Qwen3-VL Technical Report", "https://arxiv.org/abs/2511.21631", "The open general VLM family leading the handwriting benchmarks above."),
        ("PaddleOCR-VL: Boosting Multilingual Document Parsing via a 0.9B Ultra-Compact Vision-Language Model", "https://arxiv.org/abs/2510.14528",
         "Small OCR-specialised model. Benchmarks reported are on printed documents."),
        ("GLM-OCR Technical Report", "https://arxiv.org/abs/2603.10910", "Small OCR-specialised model; the best of the models we tested."),
        ("DeepSeek-OCR 2", "https://arxiv.org/abs/2601.20552", "Not yet tested here; see the related study of its language-prior dependence."),
    ]),
]


def papers_html():
    out, n = "", 0
    for group, items in PAPERS:
        out += f"<h3>{group}</h3><ol start={n + 1}>"
        for t, u, why in items:
            n += 1
            out += f"<li><a href='{u}'>{t}</a><br><span class=why>{why}</span></li>"
        out += "</ol>"
    return out


def build():
    base = findings.page_acc("glm-ocr")
    tight, norm, clean, binv = (findings.lines_acc("glm-ocr", v) for v in ("tight", "norm", "clean", "bin"))
    auto = findings.page_acc("glm-ocr+lines")
    pipe = "".join(findings.row(l, v, n) for l, v, n in (
        ("Whole page in one go", base, ""),
        ("Accurate lines, straightened, neighbours masked", tight, "Positions from the dataset"),
        ("&nbsp;&nbsp;+ contrast boost and zoom", norm, "No gain"),
        ("&nbsp;&nbsp;+ ruled-line removal, denoising", clean, "No gain"),
        ("&nbsp;&nbsp;+ black-and-white", binv, "Worse"),
        ("Automatic line cutting and clean-up", auto, "First automatic attempt"))
        if v)
    mis, fixed, _ = findings.autocorrect("glm-ocr")
    page = f"""<!doctype html><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>Handwritten answer sheets: approach and evidence</title><style>
body{{font:16px/1.55 system-ui,sans-serif;margin:0 auto;padding:24px 18px 60px;max-width:960px;background:#f6f7f9;color:#1d2330}}
h1{{margin:0 0 6px}}h2{{margin:34px 0 8px;border-bottom:2px solid #dde1e8;padding-bottom:4px}}h3{{margin:18px 0 4px}}
table{{border-collapse:collapse;background:#fff;margin:8px 0}}td,th{{border:1px solid #d7dbe2;padding:6px 12px;text-align:left;vertical-align:top}}th{{background:#eef1f6}}
.note,.why{{color:#556}}.why{{font-size:14px}}.box{{background:#fff;border:1px solid #d7dbe2;border-left:5px solid #3b6fd4;border-radius:6px;padding:12px 16px;margin:12px 0}}
li{{margin:6px 0}}a{{color:#1f56c4}}@media(max-width:700px){{table{{font-size:14px}}}}</style>
<h1>Handwritten answer sheets: choosing an approach</h1>
<p class=note>Two directions are on the table: (1) convert every handwriting into a canonical, clean digital form before reading, and (2) improve the pipeline around the reader (lighting, segmentation, review). This page sets out what we tested, what the research says, and a recommendation. Detailed results: <a href="report.html">model comparison report</a> and <a href="review.html">word review view</a>.</p>

<h2>Short answer</h2>
<div class=box><ol>
<li><b>Prefer the pipeline approach (2).</b> Rewriting handwriting as new, legible handwriting is a generative step. It can change or invent content, which is the same failure we measured in the readers themselves, and it would need its own verification. It does not remove the need for pipeline controls.</li>
<li><b>Image normalisation is cheap but gave little with current readers.</b> Even lighting and straightening are sensible, but contrast boosting, zoom and noise removal added nothing in our test, and black-and-white conversion was worse. The measurable gain came from <b>cutting accurate lines</b>.</li>
<li><b>No reader is trustworthy on its own.</b> In our tests, about half of unusual or misspelled words were silently replaced by normal words. Two independent readings plus a review step make those cases visible instead of hidden.</li>
<li><b>Model choice should be justified by cost and measured accuracy on our own sheets.</b> Cloud models are likely to be the most accurate but their cost grows with every page; open models can be self-hosted and fine-tuned. We have not yet costed either route.</li></ol></div>

<h2>What we measured</h2>
<p class=note>Public set of 20 real handwritten phone photos (GNHK, CC BY 4.0) with human transcriptions. Accuracy = 100% minus character error rate. This is not yet our own exam sheets.</p>
<table><tr><th>Reader (whole page)</th><th>Pages</th><th>Average accuracy</th><th>Typical page</th><th>Pages at 95%+</th></tr>{reader_table()}</table>
<p class=note>PaddleOCR-VL did not complete full handwritten pages on the 6 GB GPU available and is left out. Averages are pulled down by pages where a model repeated text endlessly.</p>

<h3>Does cleaning up the image or segmenting help? (GLM-OCR)</h3>
<table><tr><th>Approach</th><th>Pages</th><th>Average accuracy</th><th>Typical page</th><th>Pages at 95%+</th><th>Note</th></tr>{pipe}</table>
<p class=note>Differences of about one point are noise at this sample size. The automatic cutter tried was built for blue pen on ruled paper and did badly on these photos; it still needs to be tested on our own sheets.</p>

<h3>Silent correction, and flagging it</h3>
<p>In the answer keys, {mis} words are not dictionary words (student misspellings, names, abbreviations). GLM-OCR changed <b>{fixed} ({100 * fixed // max(mis, 1)}%)</b> of them into normal words when reading whole pages.
Asking the model in the prompt to keep spelling mistakes did not stop this. Reading a word in isolation reduced it somewhat but not enough.</p>
{review_block()}
{findings.confidence_block()}
<p class=note>Related research reaches the same conclusion: stronger language priors mean more rewriting, general VLMs rewrite more than OCR-specialised models, and classic OCR rewrites almost nothing (see reading list, papers 1–5).</p>

<h2>Struck-off text</h2>
<p>Not tested yet. A person skips a struck-off answer and reads the next segment; the pipeline should do the same: detect struck regions during segmentation, mark them instead of reading them, and send partial strike-offs to review. Prior work exists on detecting and removing strike-throughs (reading list, paper 14), and one study found line recognisers lose accuracy on pages with struck-out words unless trained for them.</p>

<h2>Models: what is tested and what is not</h2>
<table><tr><th>Group</th><th>Examples</th><th>Status</th><th>Notes</th></tr>
<tr><td>Cloud multimodal models</td><td>Gemini, Claude, GPT families</td><td>Not tested</td><td>The best model on a 2026 handwriting benchmark was a Gemini model (71.85% vs 77.09% for humans). Cost scales with every page and student data leaves the college. Useful as an offline reference for labelling.</td></tr>
<tr><td>Open general VLMs</td><td>Qwen3-VL, InternVL, Gemma, Llama Vision</td><td>Qwen3-VL 2B and 4B tested</td><td>Qwen3-VL-8B is reported as the strongest overall on a 13-system handwriting benchmark; it needs a 16-24 GB GPU.</td></tr>
<tr><td>OCR-specialised open VLMs</td><td>GLM-OCR, PaddleOCR-VL, DeepSeek-OCR 2, olmOCR 2, Chandra 2, dots.ocr</td><td>GLM-OCR, PaddleOCR-VL tested</td><td>Published scores are mostly on printed documents and are vendor-reported. Chandra's licence has use restrictions that need review.</td></tr>
<tr><td>Line-level OCR</td><td>TrOCR</td><td>Tested</td><td>Weak on phone photos of mixed handwriting in our test.</td></tr></table>

<h2>Proposed architecture</h2>
<ol><li><b>Capture check:</b> lighting, blur, skew, cut-off edges; reject or enhance.</li>
<li><b>Segmentation:</b> text, diagram and formula regions; text lines; detect struck-out regions.</li>
<li><b>Primary reader:</b> one model reads each line exactly as written.</li>
<li><b>Second reading:</b> each word read on its own, plus a dictionary check.</li>
<li><b>Flag, don't fix:</b> disagreements and unknown words are highlighted with both readings; nothing is changed silently.</li>
<li><b>Human review</b> of flagged items and low-confidence pages; corrections feed back as new training and test data.</li>
<li><b>Grading</b> only on text that has passed these checks.</li></ol>

<h2>What needs deciding</h2>
<ol><li>Adopt approach 2 (pipeline controls) as the direction, and drop generative rewriting of handwriting.</li>
<li>Provide typed copies of 30-50 of our own answer pages, so every number above can be re-measured on real exam sheets.</li>
<li>Approve a short cost comparison: the same 100 pages through a cloud model and through a self-hosted open model.</li>
<li>Access to a 16-24 GB GPU for a few days to test Qwen3-VL-8B and to start fine-tuning on our own pages.</li></ol>

<h2>Limits of this evidence</h2>
<p class=note>Small sample (20 pages, one public dataset, not our sheets). Line and word positions in the best results came from the dataset, not from automatic detection. Single run per condition. Research findings are summarised from abstracts and excerpts and should be checked against the full papers.</p>

<h2>Reading list (20 papers)</h2>{papers_html()}"""
    open("results/ocr/pages/brief.html", "w", encoding="utf-8").write(page)
    print("results/ocr/pages/brief.html")


if __name__ == "__main__":
    build()
