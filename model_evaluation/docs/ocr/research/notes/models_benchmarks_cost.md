# Which models read handwritten text best: benchmarks, licences, hardware, and cost of ownership (research notes, compiled 2026-11-23)

Method note: I read the full text of arXiv papers by downloading the PDF and running `pdftotext -layout` on it. Some multi-column tables came out with rows shifted in the extracted text. Where that happened, I report only values that the paper's own prose confirms, or I flag the value as "alignment inferred". Every price comes from the vendor pricing page as fetched on 2026-11-23.

## Q1. Handwriting benchmark results (CER/WER/accuracy, dataset, conditions) by model family

### Takeaway
On every independent 2026 handwriting benchmark found, frontier closed models lead. Gemini 3.x Pro is first on both WildHandBench and METATR, and Claude Opus is second on METATR handwritten pages. Among open models, large general VLMs (Qwen3-VL 235B, Kimi-K3, Qwen3.5-Plus) come next. Small OCR-specialised models (GLM-OCR, PaddleOCR-VL, MinerU, DeepSeek-OCR/OCR-2, LightOnOCR) are strong on printed documents but degrade sharply on real handwriting. Some of them loop or hallucinate, which pushes CER above 100%. Specialised HTR models (DAN family, Transkribus/PyLaia, TrOCR) still win on in-domain line or paragraph benchmarks, but they need in-domain training. TrOCR is a line-level model.

### Cited Findings

**WildHandBench (arXiv 2608.22959, 24 Aug 2026; independent academic benchmark)**
- Dataset: 500 handwritten documents in three structures (free text, tables, formulas), four languages and nine real-world scenarios. 18 models were evaluated against calibrated human baselines. The best model scores 71.85% overall and humans score 77.09%. 63-91% of model errors are "prior-driven" (driven by language priors, not visual evidence), against 49% for humans. For contrast, the top OmniDocBench model reaches 96.34% on printed-document parsing — [abstract](https://arxiv.org/abs/2608.22959), [PDF](https://arxiv.org/pdf/2608.22959)
- Table 2 results. Overall is higher-is-better, Text is normalised edit distance (lower is better), Table is TEDS, Formula is CDM — [HTML full text](https://arxiv.org/html/2608.22959), [PDF](https://arxiv.org/pdf/2608.22959):

  | Model | Type | Overall | Text edit (lower is better) | Table TEDS | Formula CDM |
  |---|---|---|---|---|---|
  | Gemini 3.1 Pro (gemini-3.1-pro-preview) | closed | 71.85 | 24.32 | 60.44 | 79.42 |
  | Gemini 3.5 Flash | closed | 68.25 | 27.10 | 53.63 | 78.22 |
  | Kimi-K3 | open general | 67.81 | 26.07 | 58.99 | 70.50 |
  | Qwen3.5-Plus | open general | 65.55 | 34.80 | 57.68 | 73.77 |
  | Qwen3-VL-235B-A22B-Thinking | open general | 62.19 | 34.30 | 51.81 | 69.06 |
  | Claude Opus 4.8 | closed | 57.70 | 53.30 | 52.27 | 74.11 |
  | PaddleOCR-VL-1.6 | open OCR | 54.21 | 41.52 | 52.41 | 51.75 |
  | GLM-OCR | open OCR | 54.06 | 54.20 | 57.38 | 59.01 |
  | FireRed-OCR | open OCR | 52.82 | 49.00 | 44.30 | 63.11 |
  | InternVL3.5-241B-A28B | open general | 52.80 | 46.80 | 41.22 | 64.00 |
  | Qianfan-OCR | open OCR | 52.07 | 50.40 | 45.22 | 61.40 |
  | MinerU2.5-Pro | open OCR | 51.73 | 59.80 | 53.16 | 61.79 |
  | HunyuanOCR | open OCR | 51.44 | 38.50 | 47.02 | 45.81 |
  | Dots.mocr | open OCR | 49.97 | 49.54 | 36.60 | 62.85 |
  | Dots.ocr | open OCR | 43.73 | 56.68 | 34.70 | 53.17 |
  | Unlimited-OCR | open OCR | 40.38 | 64.90 | 34.41 | 51.62 |
  | MinerU-2.5 (1.2B) | open OCR | 31.33 | 83.80 | 41.19 | 36.56 |
  | DeepSeek-OCR2 | open OCR | 9.46 | 91.70 | 1.77 | 18.33 |
  | Human baseline | – | 77.09 | 30.08 | 74.78 | 86.56 |
- WildHandBench lists GPT-5.4 in its model table (Table 5) but reports no GPT-5.4 result in Table 2. The paper names the DeepSeek model inconsistently ("DeepSeek-OCR" in Table 5, "DeepSeek-OCR-V2" in the text) — [HTML](https://arxiv.org/html/2608.22959)

**METATR (arXiv 2605.26712, 26 May 2026; TEKLIA, independent of the model vendors)**
- 29 languages, 63% handwritten and 37% printed documents. Conditions: one generic prompt ("Extract the text from this image. Do not add any context."), default hyperparameters, open models limited to a single A100 — [PDF](https://arxiv.org/pdf/2605.26712), [abstract](https://arxiv.org/abs/2605.26712)
- Table 4, CER (%) on printed vs handwritten documents: Gemini 3 Pro 17.6 / **28.5**; Claude Opus 4.5 53.5 / **31.2**; Mistral OCR 56.1 / 43.6; Azure Layout 30.8 / 49.1; Qwen3-VL-8B 31.6 / 54.9; Churro-3B 41.0 / 58.1; GPT-5.1 58.9 / 59.5; Mistral medium 57.9 / 60.0; Mistral large 56.6 / 64.3; PeroOCR 53.2 / 73.9; RolmOCR-8B 51.1 / 89.6; olmOCR-2-8B 38.6 / 95.3; DeepSeek-OCR-2 (3B) 67.5 / 104.4; DeepSeek-OCR (3B) 72.3 / 234.5; LightOnOCR-2 (1B) 65.2 / 255.7; Mistral small 66.1 / 280.7 — [PDF](https://arxiv.org/pdf/2605.26712)
- The authors' reading of these results: "Gemini 3 Pro outperforms all other models in both settings… Claude Opus 4.5 ranks second on handwritten documents (31.2%)". Small open models such as LightOnOCR-2 and DeepSeek-OCR "show substantial degradation" on handwriting. Qwen3-VL "remain[s] competitive but still lag[s] behind top proprietary systems" — [PDF](https://arxiv.org/pdf/2605.26712)
- Hallucination count over the five efficiency-test documents (Table 6): DeepSeek-OCR 2/5, DeepSeek-OCR-2 2/5, LightOnOCR-2 1/5, GPT-5.1 1/5. Qwen3-VL-8B, olmOCR-2, Claude Opus 4.5 and Gemini 3 Pro each scored 0/5 — [PDF](https://arxiv.org/pdf/2605.26712)

**OmniHandwritingOCR (arXiv 2608.18586, Aug 2026, accepted to CIKM 2026; independent)**
- 77.57K labelled images, drawn from public datasets plus newly collected student handwriting. Covers HTR and handwritten math, with 6 subtasks, 12 subsets and 13 systems — [abstract](https://arxiv.org/abs/2608.18586), [PDF](https://arxiv.org/pdf/2608.18586)
- Table 5, HTR CER (%) en / zh: Qwen2.5-VL-72B 16.01 / 10.42; Qwen3-VL-8B 16.44 / 11.89; Nanonets-OCR2-3B 19.41 / 22.73; GPT-4o 20.05 / 43.90; InternVL3-78B 20.36 / 22.53; MonkeyOCR-pro-1.2B 23.64 / 78.67; Gemma-3-27B-it 26.12 / 95.18; DeepSeek-VL2-27B 27.89 / 133.85; Kimi-VL-A3B 37.96 / 40.34; DeepSeek-OCR 39.83 / 76.06; GOT-OCR2 43.17 / 62.40; PaddleOCR-VL 47.48 / 32.5; MinerU2.5-1.2B 93.43 / 150.71. English WER: Qwen2.5-VL-72B 28.21, Qwen3-VL-8B 28.43, GPT-4o 31.93, PaddleOCR-VL 72.05 — [HTML](https://arxiv.org/html/2608.18586)
- Qualitative findings: several generative models produce "corrected but visually unsupported transcriptions". They correct the writer's mistakes, insert plausible intermediate steps, drop hard-to-read symbols, and drift into Markdown. This is directly relevant to exam grading, where student errors must be preserved — [HTML](https://arxiv.org/html/2608.18586)
- The benchmark contains no Gemini 3.x, Claude 4.x or GPT-5 models. The newest closed model tested is GPT-4o, and the paper gives no dated snapshot for it — [HTML](https://arxiv.org/html/2608.18586)

**"Benchmarking LLMs for HTR" (Crosilla, Klic, Colavizza; arXiv 2503.15195, v3 June 2025; independent)**
- Zero-shot, on modern and historical handwriting. On IAM, "GPT-4o-mini attains 1.71% CER and 3.34% WER". On RIMES, "GPT-4o reaches 1.69% CER and 3.66% WER, outperforming Transkribus' supermodel" (The Text Titan I: IAM 9.13% CER, RIMES 10.71% CER). Claude-3.5-Sonnet scores 1.75% CER on IAM and 1.63% on RIMES — [PDF](https://arxiv.org/pdf/2503.15195), [abstract](https://arxiv.org/abs/2503.15195)
- Historical and non-English results: The Text Titan wins on Bentham (7.07% CER), READ2016 (40.63% CER) and ICDAR2017 (14.40% CER). Claude 3.5 Sonnet is best on the Italian sets but still poor (LAM 20.55% CER, Leopardi 26.43% CER). LLM self-correction "cannot guarantee a substantial improvement" — [PDF](https://arxiv.org/pdf/2503.15195)
- Caveat: the open-model rows in the extracted tables (MiniCPM-V-2.6, Qwen2-VL-7B, Pixtral-12B, InternVL2-8B, Phi-3) are misaligned in the text extraction, so I don't quote them per model. The authors' summary is that proprietary models lead and "open-source models like Qwen are narrowing the gap" — [PDF](https://arxiv.org/pdf/2503.15195)

**ExpertHTR (arXiv 2609.12705, 11 Sep 2026; academic)**
- Fine-tuned from Qwen3.5-0.8B-Base into a sparse MoE with 1117.79M parameters. A single jointly trained checkpoint reaches 2.92% CER and 7.37% WER at IAM paragraph level, which the authors claim is state of the art. Zero-shot Qwen3.5 Base scores 11.55% CER on IAM — [PDF](https://arxiv.org/pdf/2609.12705), [abstract](https://arxiv.org/abs/2609.12705)
- Off-the-shelf OCR VLMs on the same test sets (IAM CER, column alignment inferred): LightOnOCR 3.71, PaddleOCR-VL 6.25, CHURRO 7.80, DeepSeek-OCR 9.54. On Bentham, LightOnOCR's 7.24% CER beats Sparse MoE's 17.57% (confirmed in the text). Several OCR/VLM checkpoints "enter repetitive generation patterns, causing insertion errors to accumulate and CER to exceed 100%" (e.g., READ-2016) — [PDF](https://arxiv.org/pdf/2609.12705)
- Specialised HTR (DAN, Faster DAN, Meta-DAN, about 23M parameters) remains stronger on BRESSAY, READ-2016, RIMES and ScribbleLens. For example, Meta-DAN scores 3.25% CER on RIMES against Sparse MoE's 5.59% — [PDF](https://arxiv.org/pdf/2609.12705)

**Classic HTR baselines (self-reported, line-level IAM)**
- TrOCR: TrOCR-Large (558M parameters) reaches "a new state-of-the-art CER of 2.89" on IAM line-level. TrOCR-Small has 62M parameters and TrOCR-Base 334M. Per-size CERs of 4.22 (Small) and 3.42 (Base) are alignment inferred from Table 4 — [PDF](https://arxiv.org/pdf/2109.10282), [abstract](https://arxiv.org/abs/2109.10282)
- DTrOCR: 2.38% CER on IAM (Synthetic + IAM training, no external LM), compared in the same table with TrOCR-Large at 2.89% — [PDF](https://arxiv.org/pdf/2308.15996), [abstract](https://arxiv.org/abs/2308.15996)

**JaWildText (arXiv 2603.27942, Mar 2026; Japanese, open-weight models only)**
- Handwriting OCR task: 1,065 page-level instances from 51 writers, scored as 1-CER. Results: Qwen3-VL-8B 0.79, Qwen3-VL-4B 0.77, Qwen3-VL-2B 0.76, InternVL3.5-8B 0.72, InternVL3.5-38B 0.71, InternVL3.5-4B 0.70, InternVL3.5-2B 0.66, Gemma3-27B 0.53, Gemma3-12B 0.51, Gemma3-4B 0.20, Phi-4-Multimodal 0.29. The authors note that "a ceiling around 0.80 persists even for the strongest models", and that Qwen3-VL beats InternVL3.5 at similar sizes while Gemma3 trails both — [PDF](https://arxiv.org/pdf/2603.27942), [abstract](https://arxiv.org/abs/2603.27942)

**Vendor self-reported handwriting numbers**
- GLM-OCR technical report (Zhipu AI, arXiv 2603.10910): on the authors' in-house "Handwritten Text" scenario, the text says "PaddleOCR-VL-1.5 holds a marginal lead in Handwritten Text (87.4 vs. GLM-OCR's 87.0)". On Handwritten-KIE, GLM-OCR scores 86.1, Gemini-3-Pro 94.5 and GPT-5.2-2025-12-11 78.2. The Gemini and GPT values are shown in grey "for reference only" — [PDF](https://arxiv.org/pdf/2603.10910), [abstract](https://arxiv.org/abs/2603.10910)
- GLM-OCR also self-reports OmniDocBench v1.5 = 94.6, against PaddleOCR-VL-1.5 94.5, DeepSeek-OCR2 91.1, MinerU2.5 90.7, Gemini-3-Pro 90.3, dots.ocr 88.4 and GPT-5.2 85.4. OmniDocBench is mostly printed documents — [PDF](https://arxiv.org/pdf/2603.10910)
- The Chandra / Chandra 2 model cards claim "Good" / "Excellent handwriting support" but give no handwriting number. Chandra 2 self-reports 85.8 ± 0.8 on olmOCR-bench, a printed-PDF benchmark — [Chandra card](https://huggingface.co/datalab-to/chandra), [Chandra 2 card](https://huggingface.co/datalab-to/chandra-ocr-2)
- The PaddleOCR-VL model card says it handles "handwritten text and historical documents" but gives no handwriting score — [HF card](https://huggingface.co/PaddlePaddle/PaddleOCR-VL)
- olmOCR-2-7B-1025 self-reports olmOCR-Bench 82.4 (FP8) and 82.3 ± 1.1 (BF16). This benchmark is printed PDFs, not handwriting — [HF card](https://huggingface.co/allenai/olmOCR-2-7B-1025)

### Inferences
- Consistent independent ranking for handwriting: Gemini 3.x Pro first, then other frontier models and very large open VLMs, then small OCR-specialised VLMs. The position of Claude Opus varies with task shape. It is second on METATR handwritten pages (CER 31.2) but sixth on WildHandBench. There its text edit distance of 53.30 is much worse than Gemini's 24.32, while its formula score of 74.11 is strong.
- Small OCR specialists' printed-document scores (OmniDocBench above 90) do not transfer to real handwriting. On WildHandBench, GLM-OCR and PaddleOCR-VL-1.6 score about 54 overall, against 96.34 for the top model on printed OmniDocBench.
- Our 6 GB GPU results on 20 GNHK pages are consistent with the literature. GLM-OCR at 87.6% average character accuracy beats Qwen3-VL-4B 4-bit (81.4%) and 2B (74.0%). On WildHandBench, GLM-OCR roughly ties PaddleOCR-VL-1.6. On JaWildText, Qwen3-VL-2B/4B are within 0.03 of 8B on handwriting 1-CER. TrOCR-base at about 10% on full pages is expected because TrOCR is trained and evaluated on single text lines; a line segmenter would be needed. PaddleOCR-VL failing to finish full pages on 6 GB is consistent with the looping and repetition failures reported in ExpertHTR and with its memory footprint.
- The hallucinated "corrections" found in OmniHandwritingOCR, and the 63-91% prior-driven errors in WildHandBench, are a specific risk for exam marking, because a model may silently fix a student's error.

### Gaps
- I found no published GNHK CER for any modern VLM, LLM, GLM-OCR or Qwen3-VL (search returned none). Our GNHK measurement appears to have no direct literature comparator.
- I found no independent handwriting results for GPT-5 or GPT-5.x except GPT-5.1 on METATR (handwritten CER 59.5). WildHandBench lists GPT-5.4 but reports no score for it.
- Not fetched or not found: Claude Sonnet 4.x/5.x handwriting results, Gemini 2.5 results on these 2026 benchmarks, OCRBench v2 and CC-OCR handwriting subsets, the OmniDocBench handwriting subset, DeepSeek-OCR 2's own reported numbers (the abstract page has none), PyLaia/Kraken numbers beyond the Transkribus models, Llama-vision handwriting results, MinerU2.5 and dots.ocr numbers beyond the benchmarks above.

## Q2. Which results are vendor self-reported vs independent, and printed vs handwritten?

### Takeaway
Every number that puts small OCR models at or above frontier models is either self-reported, comes from printed-document benchmarks (OmniDocBench, olmOCR-bench, OCRBench), or both. The independent handwriting benchmarks (WildHandBench, METATR, OmniHandwritingOCR, Crosilla et al., JaWildText) all show handwriting as the hardest condition and put frontier closed models on top.

### Cited Findings
- Independent and handwriting-focused: WildHandBench, with 500 handwritten documents and 18 models — [abstract](https://arxiv.org/abs/2608.22959). METATR, by TEKLIA, a company not among the model vendors, reports CER split into printed and handwritten — [PDF](https://arxiv.org/pdf/2605.26712). OmniHandwritingOCR, an academic paper accepted to CIKM 2026 — [abstract](https://arxiv.org/abs/2608.18586). Crosilla et al., academic — [abstract](https://arxiv.org/abs/2503.15195). JaWildText, academic, covering open models only — [abstract](https://arxiv.org/abs/2603.27942).
- The METATR authors note that most benchmarks use "modern, printed texts mostly written in English", and that on clean printed or neatly handwritten text, accuracy "now exceeds 99%", which drives claims that OCR is "solved" — [PDF](https://arxiv.org/pdf/2605.26712)
- Printed and self-reported: GLM-OCR's OmniDocBench 94.6 and OCRBench(Text) 94.0. Its "Handwritten Text" scenario (87.0) is an in-house, unreleased test set — [PDF](https://arxiv.org/pdf/2603.10910). Chandra 2's olmOCR-bench 85.8 — [HF](https://huggingface.co/datalab-to/chandra-ocr-2). olmOCR-2's olmOCR-Bench 82.4 — [HF](https://huggingface.co/allenai/olmOCR-2-7B-1025). DeepSeek-OCR's OmniDocBench claims — [abstract](https://arxiv.org/abs/2510.18234).
- The same model swings widely between the two settings. olmOCR-2 has CER 38.6 on printed and 95.3 on handwritten documents. LightOnOCR-2 goes from 65.2 to 255.7. Claude Opus 4.5 does the opposite, at 53.5 printed and 31.2 handwritten — [METATR PDF](https://arxiv.org/pdf/2605.26712)

### Inferences
- Model choice for exam scripts should rest on WildHandBench, METATR (handwritten column), OmniHandwritingOCR and our own GNHK and exam-sheet tests. Vendor OmniDocBench and olmOCR-bench scores should not be used.

### Gaps
- None of the independent benchmarks is specifically about exam answer sheets. OmniHandwritingOCR includes "newly collected student handwriting" but reports results only per subset.

## Q3. Licences and hardware for self-hosting

### Takeaway
GLM-OCR (MIT), PaddleOCR-VL (Apache-2.0), Qwen3-VL (Apache-2.0) and olmOCR-2 (Apache-2.0) are permissive. Chandra/Chandra 2 weights are under a modified OpenRAIL-M licence that limits free commercial use to organisations under $2M in funding or revenue and forbids competing with Datalab's API. Sub-1B OCR models fit on a 6 GB GPU. 8B VLMs need about 17-20 GiB at bf16 on an A100.

### Cited Findings
- GLM-OCR: "released under the MIT License". The pipeline's PP-DocLayoutV3 is Apache-2.0. The model has 0.9B parameters (0.4B CogViT encoder + 0.5B GLM decoder); the HF card lists "1B params" in BF16 — [HF card](https://huggingface.co/zai-org/GLM-OCR), [PDF](https://arxiv.org/pdf/2603.10910)
- PaddleOCR-VL: Apache-2.0. The model is 0.9B (NaViT-style encoder + ERNIE-4.5-0.3B) and supports 109 languages. A newer PaddleOCR-VL-1.6 exists — [HF card](https://huggingface.co/PaddlePaddle/PaddleOCR-VL), [abstract](https://arxiv.org/abs/2510.14528)
- Qwen3-VL-8B-Instruct: Apache-2.0, with "9B params" in BF16. The card claims OCR in 32 languages, "robust in low light, blur, and tilt", and lists many community quantisations — [HF card](https://huggingface.co/Qwen/Qwen3-VL-8B-Instruct)
- olmOCR-2-7B-1025: "licensed under Apache 2.0", 8B parameters — [HF card](https://huggingface.co/allenai/olmOCR-2-7B-1025). The olmOCR 2 paper says it releases "model, data and code under permissive open licenses" — [abstract](https://arxiv.org/abs/2510.19817)
- Chandra 2: "Code is Apache 2.0". The weights are under a modified OpenRAIL-M licence, free for research, personal use and startups under $2M funding/revenue, and "Cannot be used competitively with our API". Broader commercial use needs a paid licence. The model has 5B parameters (BF16) — [HF card](https://huggingface.co/datalab-to/chandra-ocr-2). Chandra v1 is 9B and is listed as "openrail" — [HF card](https://huggingface.co/datalab-to/chandra)
- Measured GPU memory (METATR, A100, HF transformers with Flash-Attention 2, batch size 1, mean GiB): LightOnOCR-2-1B 2.41; QARI-2B 6.63; DeepSeek-OCR-3B 7.32; DeepSeek-OCR-2-3B 7.53; Churro-3B 8.08; olmOCR-2-8B 17.54; Qwen3-VL-8B 18.11 (max 20.18); RolmOCR-8B 18.51; PeroOCR 0.52 — [PDF](https://arxiv.org/pdf/2605.26712)
- TrOCR model sizes: Small 62M, Base 334M, Large 558M — [PDF](https://arxiv.org/pdf/2109.10282). DAN-family specialised HTR models have about 23M parameters — [ExpertHTR PDF](https://arxiv.org/pdf/2609.12705)

### Inferences
- A rough weights-only memory estimate is 2 bytes per parameter at fp16/bf16 and about 0.5-0.6 bytes at 4-bit. That gives about 1.8 GB (fp16) for GLM-OCR and PaddleOCR-VL at 0.9B, about 8-9 GB (fp16) or 2.5-3 GB (4-bit) for Qwen3-VL-4B, and about 18 GB (fp16) or 5-6 GB (4-bit) for Qwen3-VL-8B, plus KV cache and activations. This is an estimate, not a cited figure. The METATR measurement of about 18 GiB for Qwen3-VL-8B is consistent with it. On 6 GB, GLM-OCR at fp16 and Qwen3-VL-4B at 4-bit are realistic; Qwen3-VL-8B 4-bit is marginal.
- PaddleOCR-VL failing on full pages on 6 GB, despite 0.9B weights, suggests that memory grows with long or looping generations at high image resolution, not with weight size. ExpertHTR's reports of repetitive generation support this.
- Chandra's licence probably rules it out for a commercial exam product at an organisation above $2M revenue unless a paid licence is bought.

### Gaps
- No official VRAM requirement is published for GLM-OCR, PaddleOCR-VL, Chandra 2 or olmOCR-2 on their model cards.
- Not checked: licences for dots.ocr, MinerU2.5, LightOnOCR, DeepSeek-OCR/OCR-2, InternVL3.5, Gemma 3 (Gemma terms) and Llama vision (Llama community licence).

## Q4. Cost of ownership: API prices, tokens per page, open-model throughput, cost comparisons

### Takeaway
At list prices on 2026-11-23, one handwritten page costs roughly $0.001-0.05 through frontier APIs, depending on model, resolution and output and thinking tokens; batch APIs halve that. Self-hosted small OCR models process about 0.1-2 pages/s per GPU. olmOCR claims $176 per million PDF pages against $6,240 for GPT-4o. The cost difference is real, but on handwriting the cheaper models lose substantial accuracy.

### Cited Findings

**Cloud prices (USD per 1M tokens, standard / batch; fetched 2026-11-23)**
- Google Gemini, paid tier — [pricing page](https://aistudio.google.com/docs/pricing), redirected from [ai.google.dev/gemini-api/docs/pricing](https://ai.google.dev/gemini-api/docs/pricing):
  - Gemini 3.1 Pro Preview: $2.00 input / $12.00 output up to 200k tokens; $4.00 / $18.00 above 200k. Batch $1.00 / $6.00.
  - Gemini 3.6 Flash and 3.8 Flash: $0.75 / $3.75 through 31 Dec 2026, rising to $1.50 / $7.50 from 1 Jan 2027. Batch is half.
  - Gemini 3.5 Flash-Lite: $0.30 / $2.50.
  - Gemini 3.1 Flash-Lite: $0.25 / $1.50.
  - Gemini 3 Flash Preview: $0.50 / $3.00.
  - Gemini 2.5 Pro: $1.25 / $10.00 (up to 200k).
  - Gemini 2.5 Flash: $0.30 / $2.50.
  - Gemini 2.5 Flash-Lite: $0.10 / $0.40.
  - Output prices include thinking tokens.
  - From 1 Dec 2026, requests to `gemini-2.5-pro` route to Gemini 3.8 Flash, and `gemini-2.5-flash` routes to Gemini 3.5 Flash-Lite.
- Anthropic Claude, base input / output; batch is 50% off — [pricing page](https://platform.claude.com/docs/en/about-claude/pricing):
  - Opus 5.5: $4 / $20.
  - Opus 5, 4.8, 4.7, 4.6 and 4.5: $5 / $25.
  - Sonnet 5.5 and Sonnet 5: $2 / $10.
  - Sonnet 4.6 and 4.5: $3 / $15.
  - Haiku 5.5: $0.10 / $0.50 for prompts up to 100k tokens.
  - Haiku 4.5: $1 / $5.
  - Claude 4.7 and later use a tokenizer that produces "approximately 30% more tokens for the same text".
- OpenAI, short-context rates, standard and batch — [pricing page](https://developers.openai.com/api/docs/pricing), redirected from platform.openai.com/docs/pricing:

  | Model | Standard input / output | Batch input / output |
  |---|---|---|
  | gpt-5.6-sol | $4.00 / $20.00 | $2.00 / $10.00 |
  | gpt-5.6-terra | $2.00 / $12.00 | $1.00 / $6.00 |
  | gpt-5.6-luna | $0.20 / $1.20 | $0.10 / $0.60 |
  | gpt-5.5 | $5.00 / $30.00 | $2.50 / $15.00 |
  | gpt-5.4 | $2.50 / $15.00 | $1.25 / $7.50 |
  | gpt-5.4-mini | $0.75 / $4.50 | $0.375 / $2.25 |
  | gpt-5.4-nano | $0.20 / $1.25 | $0.10 / $0.625 |
  | gpt-5.2 | $1.75 / $14.00 | $0.875 / $7.00 |
  | gpt-5.1 | $1.25 / $10.00 | $0.625 / $5.00 |
  | gpt-5 | $1.25 / $10.00 | $0.625 / $5.00 |
  | gpt-5-mini | $0.25 / $2.00 | $0.125 / $1.00 |
  | gpt-5-nano | $0.05 / $0.40 | $0.025 / $0.20 |
  | gpt-4.1 | $2.00 / $8.00 | $1.00 / $4.00 |
  | gpt-4.1-mini | $0.40 / $1.60 | $0.20 / $0.80 |
- Zhipu's GLM-OCR hosted API costs 0.2 RMB per million tokens (input and output). Zhipu says 1 RMB processes "approximately 2,000 A4-sized scanned images or 200 simple-layout PDFs (10 pages each)" — [GLM-OCR PDF](https://arxiv.org/pdf/2603.10910)

**Image tokens per page**
- Claude: an image costs ⌈width/28⌉ × ⌈height/28⌉ visual tokens. Claude 4.7 and later run at "high-resolution" (max long edge 2,576 px, max 4,784 tokens); other models cap at 1,568 px and 1,568 tokens. A 1000×1000 image is 1,296 tokens and a 2000×1500 image is 3,888 tokens on high-res. Anthropic's own worked example: the 1000×1000 image costs "about $5.18 USD per thousand" on Opus 5.5 — [vision docs](https://platform.claude.com/docs/en/build-with-claude/vision)
- Gemini 3: `media_resolution` low = 280, medium = 560, high = 1120, ultra_high = 2240 tokens per image. The default for images is 1120 and for PDFs 560 — [media resolution docs](https://aistudio.google.com/docs/media-resolution)
- DeepSeek-OCR: beats GOT-OCR2.0 (256 tokens/page) "using only 100 vision tokens", and beats MinerU2.0 (6000+ tokens/page) with "fewer than 800 vision tokens". It reaches about 97% OCR precision below 10× compression and about 60% at 20× (self-reported, printed documents) — [abstract](https://arxiv.org/abs/2510.18234)

**Self-hosted throughput and published cost claims**
- olmOCR (v1 paper): "convert a million PDF pages for only 176 USD", against "over 6,240 USD per million PDF pages for GPT-4o" (printed PDFs; self-reported) — [abstract](https://arxiv.org/abs/2502.18443), [PDF](https://arxiv.org/pdf/2502.18443)
- DeepSeek-OCR: "200k+ pages per day (a single A100-40G)" (self-reported, for generating training data) — [abstract](https://arxiv.org/abs/2510.18234)
- GLM-OCR: 0.67 images/s and 1.86 PDF pages/s at single replica and single concurrency, on hardware the report does not specify. The report compares GLM-OCR with PaddleOCR-VL-1.5, DeepSeek-OCR2, MinerU2.5 and dots.ocr. Alignment inferred: PaddleOCR-VL-1.5 0.39 / 1.22, DeepSeek-OCR2 0.32 / –, MinerU2.5 0.18 / 0.48, dots.ocr 0.10 / – (images/s / PDF pages/s) — [PDF](https://arxiv.org/pdf/2603.10910)
- Chandra 2: 1.44 pages/s on one H100 80GB with vLLM at 96 concurrent sequences (60 s average latency); the vendor estimates about 2 pages/s in real use — [HF card](https://huggingface.co/datalab-to/chandra-ocr-2)
- METATR (independent; A100 at batch size 1, or paid API accounts), mean seconds per 100 words:
  - Self-hosted: PeroOCR 0.25; DeepSeek-OCR-2 4.56; DeepSeek-OCR 4.72; RolmOCR 4.78; LightOnOCR-2 4.85; Qwen3-VL-8B 5.40; Churro 8.46; olmOCR-2 49.49. olmOCR-2 and Churro are slow because they also emit YAML/XML markup.
  - API: Mistral OCR 0.61; Azure Layout 0.76; GPT-5.1 3.67; Claude Opus 4.5 7.26; Gemini 3 Pro 10.31 (with thinking mode).
  - The authors describe "a clear trade-off between performance and deployment cost" — [PDF](https://arxiv.org/pdf/2605.26712)
- TrOCR inference on IAM (2,915 lines): Small 8.37 lines/s, Base 4.60 lines/s, Large 4.37 lines/s (alignment inferred from Table 5) — [PDF](https://arxiv.org/pdf/2109.10282)

### Inferences (my calculations from the cited prices and token rules, not published figures)
- These per-page estimates assume one image of about 1,100-1,900 input tokens plus about 800 output tokens of transcription, before thinking tokens and prompt overhead:
  - Gemini 3.1 Pro (1120 image tokens): about $0.0022 input + $0.0096 output ≈ **$0.012/page** standard, about $0.006 batch. Thinking tokens are billed as output and could dominate.
  - Claude Opus 4.8 / 4.5 ($5/$25): an A4 scan of about 1000×1414 px is 36×51 = 1,836 tokens ≈ $0.009 input + $0.020 output ≈ **$0.03/page**. A 200 dpi A4 scan is capped near 4,784 tokens (about $0.024 input), giving about $0.044/page. Batch halves these.
  - Gemini 3.x Flash / Flash-Lite tiers: about $0.001-0.004/page.
  - 10,000 exam pages: roughly $120 on Gemini 3.1 Pro and $300-440 on Opus at standard rates.
- Self-hosting GLM-OCR at about 0.67 images/s is about 2,400 pages per hour per GPU replica at single concurrency. At a hypothetical $1-2/hour GPU rental, that is well under $0.001/page. This is my calculation; the hardware for the published throughput is not stated.
- The olmOCR $176/M-page and DeepSeek-OCR 200k pages/day figures are printed-PDF numbers. Handwriting pages produce longer, looping outputs on these models (ExpertHTR; METATR's olmOCR-2 at 49 s per 100 words), so they understate handwriting cost.
- For exam marking, accuracy errors probably cost more than API spend. Gemini 3 Pro's METATR handwritten CER of 28.5 against Qwen3-VL-8B's 54.9 means far less human correction per page, at a price difference of cents per page.

### Gaps
- I didn't fetch OpenAI's image-token rules for the GPT-5.x series, so I give no per-page GPT estimate.
- The Gemini pricing page as fetched lists no price for "Gemini 3.5 Flash", the model evaluated in WildHandBench. Only 3.6/3.8 Flash and 3.5 Flash-Lite appear. The page content was also truncated at 100k characters.
- I found no paper that compares total cost of ownership (hardware, energy, operations and accuracy-adjusted human review) for handwriting OCR specifically. METATR gives latency and memory but no dollar figures.
- No published throughput for Qwen3-VL-2B/4B, PaddleOCR-VL-1.6 or GLM-OCR on consumer 6 GB GPUs.
