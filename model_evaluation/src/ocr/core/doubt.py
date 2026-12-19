"""Doubtful-word marking for GLM-OCR output, used by the upload app.
  red    = the reader's own confidence in this word is low (below the 10th-percentile value measured on the test lines)
  yellow = the word is not in the English dictionary (could be a misspelling, a name or an abbreviation)
The text itself is never changed. Measured limits: confidence flags many wrong words but NOT most silently corrected
misspellings (those are written with high confidence); the dictionary only sees misspellings that survived the reader.
"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
import paths
import csv, html, os, re, time
import numpy as np
import torch
from spellchecker import SpellChecker

ROOT = paths.ROOT
TOK = re.compile(r"[A-Za-z0-9']+")
MATH = re.compile(r"\$[^$]*\$")
sp = SpellChecker()


def threshold(default=0.85):
    """Confidence value below which 10% of words fell on the test lines (results/ocr/scores/confidence_words.csv)."""
    p = f"{ROOT}/results/ocr/scores/confidence_words.csv"
    try:
        c = [float(r["conf"]) for r in csv.DictReader(open(p, encoding="utf-8"))]
        return float(np.quantile(c, 0.10)) if c else default
    except Exception:
        return default


def read_page(reader, image_path):
    """Read one image with a loaded GLMOCR reader; returns (text, word_spans, seconds, peak_vram_mb).
    word_spans = [(start, end, confidence)] over `text`, math-markup spans excluded."""
    from readers import load_image
    im = load_image(image_path)
    msgs = [{"role": "user", "content": [{"type": "image", "image": im}, {"type": "text", "text": "Text Recognition:"}]}]
    inp = reader.processor.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt").to("cuda")
    inp.pop("token_type_ids", None)
    torch.cuda.reset_peak_memory_stats(); torch.cuda.synchronize(); t0 = time.perf_counter()
    with torch.inference_mode():
        out = reader.model.generate(**inp, max_new_tokens=1500, do_sample=False, output_scores=True, return_dict_in_generate=True, max_time=240)
    torch.cuda.synchronize(); sec = time.perf_counter() - t0
    seq = out.sequences[0][inp["input_ids"].shape[1]:]
    tok = reader.processor.tokenizer
    spans, prev = [], ""
    for i in range(len(seq)):
        cur = tok.decode(seq[: i + 1], skip_special_tokens=True)
        spans.append((len(prev), len(cur), torch.softmax(out.scores[i][0].float(), -1)[seq[i]].item()))
        prev = cur
    text = prev
    math = [m.span() for m in MATH.finditer(text)]
    words = []
    for m in TOK.finditer(text):
        if any(a <= m.start() < b for a, b in math):
            continue
        ps = [p for a, b, p in spans if a < m.end() and b > m.start()]
        words.append((m.start(), m.end(), min(ps) if ps else 1.0))
    return text, words, sec, torch.cuda.max_memory_allocated() / 2**20


def page_html(label, text, words, thr):
    """The page text with doubtful words highlighted; returns (html, n_red, n_yellow, n_words)."""
    out, pos, red, yellow = [], 0, 0, 0
    for s, e, c in words:
        w = text[s:e]
        out.append(html.escape(text[pos:s]))
        low = c < thr
        unk = len(w) >= 3 and w.isalpha() and bool(sp.unknown([w.lower()]))
        style = []
        if low: style.append("background:#ffc9c9"); red += 1
        if unk: style.append("box-shadow:inset 0 -3px #e6b800"); yellow += 1
        tip = f"confidence {c:.2f}" + (" · not in dictionary" if unk else "")
        out.append(f'<span title="{tip}" style="{";".join(style)};border-radius:3px;padding:0 2px">{html.escape(w)}</span>' if style else html.escape(w))
        pos = e
    out.append(html.escape(text[pos:]))
    body = "".join(out).replace("\n", "<br>")
    head = f"<b>{html.escape(label)}</b> &nbsp;<small>{red} low-confidence, {yellow} not in dictionary, of {len(words)} words</small>"
    return f'<div style="margin:0 0 14px;line-height:1.9">{head}<br>{body}</div>', red, yellow, len(words)
