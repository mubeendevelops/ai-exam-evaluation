# Transcription faithfulness of VLM / LLM-based OCR ("nothing altered"): rates, causes, measurement, detection and mitigation

Context: graded handwritten exam answers, where a silent correction of a student's misspelling or error can unfairly change marks.
Research date: 2026-11-23. Source tags: **[full text]** means the arXiv HTML full text was read (via an automated extraction, so check numbers against the PDF before quoting them in a final report). **[abstract]** means only the abs page was read. **[snippet]** means only search-result snippets were seen.

---

## Q1. How often do VLM readers change what is written, and why? (named papers plus others)

### Takeaway
Every recent benchmark that separates "what is written" from "what is plausible" finds that VLM readers rewrite non-canonical text often. On perturbed or erroneous input the rates are 13-59% for many OCR-specialised and open VLMs, 42-66% of handwritten math solutions contain at least one over-correction, and 63-91% of handwriting-OCR errors are prior-driven. Classical OCR (Tesseract, docTR, PaddleOCR pipelines) barely rewrites. Low CER/WER on natural text hides this failure mode. The cause is the decoder's language prior overriding weak visual evidence. The probing evidence says the model does see the perturbation but fails to act on it.

### Cited Findings

**"Do VLMs Read or Rewrite? On Transcription Faithfulness in VLMs" (Lee, Ak, Mohta, Xu, Dimitriadis; arXiv 2607.21617, v2 Sep 2026) [full text]** — [PDF](https://arxiv.org/pdf/2607.21617) / [abs](https://arxiv.org/abs/2607.21617)
- Benchmark: FaithC4, 1,455 single-page documents in English, Chinese and Korean, with three perturbation families (scramble, random substitution, visually similar substitution). It evaluates 15 systems: general VLMs, OCR-specialised VLMs and traditional OCR.
- English WER degradation under perturbation: general-purpose VLMs up to 6.9 points, OCR-specialised VLMs 0.1-3.4 points, traditional OCR under 0.8 points.
- Per-model rewriting rate on English scramble (Table 5): olmOCR-2-7B 58.63%, LightOnOCR-2-1B 53.69%, InternVL3.5-4B 46.37%, Gemma4-E2B 35.45%, Qwen3-VL-4B 31.33%, Gemma4-E4B 30.25%, Qwen3.5-4B 27.35%, GPT-5.4-mini 23.99%, MinerU2.5-Pro 16.16%, DeepSeek-OCR-2 13.52%, PaddleOCR-VL-1.5 7.87%, Gemini-2.5-Flash 1.65%, and 0.00% for Gemini-3-Flash, docTR and Tesseract.
- Word length (Qwen3-VL-4B, scramble): 4 chars 7.6% rewritten, 5 chars 8.3%, 6 chars 10.0% (peak), 7 chars 3.2%, 8+ chars 0.0%. This is a step function with the cutoff between 7 and 8 characters. Short, common words are the most at risk, and that matches typical student misspellings.
- Mechanism (probing, Qwen3-VL-4B): rewriting occurs when the perturbed word's final-layer FFN representation stays close to the original word's encoding. Layer-35 similarity minimum is 0.602 for scramble, 0.469 for visual and 0.321 for random. The model still attends more to the perturbed word (attention ratio 2.14x at layer 4 for scramble), so rewriting is "a failure to act on the perturbation, not a failure to notice it." Attention to the word does not track rewriting.
- The paper tests no fine-tuning or decoding-time mitigation and lists these as unexplored. See Q2 for the prompt results.

**"When VLMs 'Fix' Students: Identifying and Penalizing Over-Correction in the Evaluation of Multi-line Handwritten Math OCR" (Seong, Liermann, Kim, Shin, Lim; arXiv 2604.22774, Apr 2026; listed as EMNLP 2026 Main per the `pink-eval` PyPI page [snippet]) [full text]** — [PDF](https://arxiv.org/pdf/2604.22774) / [abs](https://arxiv.org/abs/2604.22774)
- Data: FERMAT, 2,244 handwritten multi-line math solutions with deliberately introduced student errors (computational, conceptual, notational, presentation, superficial), written by 43 annotators from 609 problems. Oracle grade averages 71.3 for perturbed solutions versus 95.1 for 500 clean ones.
- Over-correction is defined operationally as follows. An LLM grader (GPT-5) scores the VLM transcription against a 5-component rubric (20 points each). An over-correction event is any component where the score on the VLM transcription is higher than the score on the ground-truth transcription (ΔS_r > 0). In other words, the transcription made the student look better.
- Result: 42.1% (Llama-3.2 11B) to 66.2% (Qwen2.5-VL 32B) of test cases contain over-correction across 15 VLMs. These include Qwen2.5-VL 7/32/72B, InternVL3 8/38/78B, Ovis2 8/34B, Pixtral 12B/124B, Llama-3.2 11B/90B, Gemini 2.5 Flash, GPT-4o and GPT-4o-mini. The authors report a "strong positive correlation between model scale and over-correction frequency" (no coefficient given).
- PINK metric: a component that changes by 1-10 points reverts to the oracle score, and one that changes by more than 10 points is set to 0. S_PINK = Σ penalised / Σ oracle, where 1.0 means faithful. Gemini 2.5 Flash ranks first (PINK 0.935, BLEU 0.614). GPT-4o drops to 0.907 from BLEU 0.735, so BLEU rankings mislead.
- Human study: 3 expert graders on 200 samples. Weighted kappa between graders 0.69, Pearson r = 0.78 between expert and LLM scores, and PINK preferred over BLEU 55.0% vs 39.5%. The authors note the study is small.
- 60.9% of BLEU-flagged discrepancies were formatting-only or included formatting differences, so string metrics conflate harmless formatting with grade-changing edits.

**"Visual Merit or Linguistic Crutch? A Close Look at DeepSeek-OCR" (Liang et al.; arXiv 2601.03714) [full text]** — [PDF](https://arxiv.org/pdf/2601.03714) / [abs](https://arxiv.org/abs/2601.03714)
- Tests: sentence-level semantic corruption (e.g. "butterfly" → "breadflutter"), word-level Swap/Shuffle of 5% or 10% of words, and Zero-Prior (random 2-10 letter strings). Data: 112 Fox benchmark pages.
- DeepSeek-OCR precision, clean → Zero-Prior: Tiny 88.00 → 19.84, Small 95.23 → 42.12, Base 97.93 → 61.70. Shuffle 10%: Tiny 76.70, Small 86.55, Base 93.99. The abstract states that performance drops "from ~90% to ~20%" without linguistic support.
- Across 13 baselines, end-to-end VLM OCR collapses by 40-60 points on Zero-Prior (HunyuanOCR −59.79, Nougat −58.88, Qwen2.5-VL-7B −51.24). The pipeline OCR PaddleOCR-v5 drops only 4.9 points (94.44 → 89.53).
- Qualitative errors: "Square" for "Squeaker", "rebroadcast" for "rebound". Swapped or shuffled words were auto-corrected into real English words, and the authors conclude that "the model prioritizes linguistic probability over visual evidence."
- Fewer visual tokens (higher compression) correlate with more reliance on priors. Context collapse occurs at roughly 8,000-10,500 tokens.

**"Error Patterns in Historical OCR: A Comparative Analysis of TrOCR and a VLM" (Vesalainen, Mäkelä, Ruotsalainen, Tolonen; arXiv 2602.14524) [full text]** — [PDF](https://arxiv.org/pdf/2602.14524) / [abs](https://arxiv.org/abs/2602.14524)
- Setup: line-level 18th-century English print. Fine-tuned Qwen2.5-VL-7B-Instruct (PEFT, frozen vision encoder) is compared with TrOCR-large, both trained on about 195k lines.
- Qwen has lower error overall: CER 0.60% vs 1.05%, WER 2.48% vs 3.89%. On short lines it is 3.93 vs 5.79 CER.
- Edit distance 1-2 accounts for 82.0% of Qwen errors and 77.5% of TrOCR errors.
- Qwen "shows selective linguistic regularization and orthographic normalization that may silently alter historically meaningful forms." TrOCR preserves orthography more consistently but suffers cascading errors. The paper reports no numeric rate of silent alteration; Table 6 gives examples only. The lesson is that a lower CER model can still be the less faithful one.

**"When Low CER Is Not Enough: Hallucinations in VLM OCR on Historical Uruguayan Documents" (Gardella, Mariño, Belzarena, Ramírez, Randall, Morel; arXiv 2607.24077) [full text]** — [PDF](https://arxiv.org/pdf/2607.24077) / [abs](https://arxiv.org/abs/2607.24077)
- 18 systems were run on the Berrutti dictatorship-era microfilm dataset.
- Qwen 3.6 (reasoning) has the best median CER (1.72%) and median WER (5.01%) but a mean CER of 11.17%. Surya-OCR has the best mean CER (8.87%).
- The large mean/median gap means that VLMs fail occasionally and badly. The traditional systems DocTR (mean CER 10.23%) and PP-OCRv5 (10.87%) beat several VLMs on mean CER.
- Four failure modes: incomplete transcription, orthographic normalization, spurious additions, and semantic substitutions/insertions. Hallucination is defined as "text lacking direct visual evidence … even when linguistically plausible."
- The analysis is qualitative only (no hallucination rates). The authors propose but do not test token-probability uncertainty and multi-OCR hybrids.
- The abstract claims VLMs "consistently outperform" traditional OCR on CER/WER. The full-text table partly contradicts this on mean CER.

**"Vision Language Models Are Not (Yet) Spelling Correctors" (Liang, Zhang; arXiv 2509.17418) [full text]** — [PDF](https://arxiv.org/pdf/2509.17418) / [abs](https://arxiv.org/abs/2509.17418)
- Introduces ReViCo, a benchmark of real-world visual text containing naturally occurring errors (Chinese and English), with image- and token-level detection and correction tasks.
- Direct-prompt F1, in the order image-detect / token-detect / image-correct / token-correct: GPT-4o 64.7/44.0/41.6/38.8, Claude-Sonnet-4 68.8/27.4/29.4/28.9, Qwen2.5-VL-72B 64.7/41.0/37.5/33.1, InternVL3.5-14B 58.4/15.3/15.4/14.2.
- Humans detect with 92% success and correct 41 of 50 erroneous images, against 16 of 50 for GPT-4o.
- Joint OCR-then-correct raises Qwen-72B token-correction F1 33.1 → 45.0. Background information raises it 33.1 → 45.8.
- Relevance: low token-level detection F1 means VLMs often fail to perceive that a written word is misspelled. That is the same perceptual gap that lets them transcribe the canonical form. The paper itself does not measure silent correction during transcription.
- Text and table disagree slightly on some numbers (GPT-4o I-C 41.3 vs 41.6).

**ReViCo: "Unveiling the Limitations of VLMs in Visual Text Understanding via Error Correction" (Zhang, Liang, Zhai, Ji, Zhou; arXiv 2608.27154) [abstract]** — [PDF](https://arxiv.org/pdf/2608.27154) / [abs](https://arxiv.org/abs/2608.27154)
- This appears to be the extended or companion version of 2509.17418, with the same authors and benchmark name; that is an inference from the overlap.
- The abstract reports "a striking performance gap between even the best VLMs and human[s]," and states that most models "struggle to accurately perceive visual text," which leads to correction errors. It evaluates prompt-based strategies and targeted training. No numbers appear in the abstract.

**"WildHandBench" (Zhang et al.; arXiv 2608.22959) [full text]** — [PDF](https://arxiv.org/pdf/2608.22959) / [abs](https://arxiv.org/abs/2608.22959)
- 500 handwritten documents (free text, tables, formulas; 4 languages; 9 scenarios) and 18 models. The best model reaches 71.85% overall versus 77.09% for calibrated humans. The best OmniDocBench (print) model scores 96.34%.
- **Prior-Driven Error (PDE) definition:** align the prediction to ground truth and take each mismatched segment. The segment counts as prior-driven if a reference LM (Qwen3-8B-Base) gives the model's segment lower perplexity than the ground-truth segment. Insertions are always prior-driven. PDE(s) = Σ 1[ppl(m_i) < ppl(g_i)]·|m_i| / Σ |m_i|, and the overall score averages the text, table and formula rates.
- Overall PDE: DeepSeek-OCR2 90.80%, Gemini 3.5 Flash 79.21%, Qwen3.5-Plus 77.82%, Gemini 3.1 Pro 77.51%, InternVL3.5 76.34%, Claude Opus 4.8 74.59%, Qwen3-VL 74.51%, PaddleOCR-VL-1.6 64.48%, GLM-OCR 63.28% (lowest). Humans score 49.27%.
- Text-only PDE: 52.6-84.1% for models versus 66.96% for humans.
- The paper is internally inconsistent: it reports "63-91%" in the abstract and "63% to 79%" in one section.
- General VLMs were run with a prompt that says not to guess or infer, yet PDE stayed high. No prompt ablation was done (see Q2).

**"OmniHandwritingOCR" (Guo, Zhang, Jiang; arXiv 2608.18586) [abstract]** — [PDF](https://arxiv.org/pdf/2608.18586) / [abs](https://arxiv.org/abs/2608.18586)
- 77.57K labelled images in 6 subtasks and 12 subsets (handwritten text and math), including newly collected **student writings**. 13 systems were scored with 5 metrics.
- "Several generative models produce plausible but visually unsupported corrections." Performance drops sharply on multi-line formulas, and rankings vary by language. The abstract gives no rates.

**Other papers found**
- **"When VLMs Trust Context: Evaluating Scene Text Recognition under Misleading Context" (Cheng, Wu, Chang; arXiv 2609.34781) [full text]** — [PDF](https://arxiv.org/pdf/2609.34781) / [abs](https://arxiv.org/abs/2609.34781)
  - SceneFaith: 781 images, 15 model aliases, 11,715 outputs labelled Literal/Canonical/Other.
  - Rewriting rate (RR) on clear images ranges from 8.45% (Gemini 3.1 Flash) to 58.51% (InternVL3-38B), with a mean of 26.35%. Closed models average 14.94% RR, open models 33.96%.
  - Blur raises RR for all models (GPT-5.2: 29.58% → 45.33% → 60.69%).
  - "Thinking" variants rewrite more: +18.44 points at 8B, +16.90 at 32B.
  - Lowercase l↔i substitutions are rewritten 59.78% of the time.
  - RR rises with string length (14.27% for 4-5 characters vs 45.02% for 10+; adjusted OR 1.230 per character). **This contradicts FaithC4's finding** that rewriting vanishes above 8 characters; the two benchmarks use different stimuli (scene text vs document words).
  - A language-model preference gap correlates with RR (ρ = 0.255).
- **"Teaching VLMs to Admit Uncertainty in OCR from Lossy Visual Inputs" (Guan, Lin, Xu, Zhao, Greene; ICLR 2026) [abstract]** — [PDF](https://openreview.net/pdf/6c52ffb6bb3adce3693d5581b4ec096d81eadef8.pdf) / [abs](https://openreview.net/forum?id=zyCjizqOxB)
  - Attributes fluent-but-wrong OCR on degraded images partly to post-training that rewards accuracy and so encourages guessing.

### Inferences
- The user's own result (about half of student misspellings silently corrected) is in line with published rates. FERMAT finds 42-66% of solutions with over-correction, SceneFaith a mean RR of 26% on clear images, and FaithC4 13-59% for many OCR-VLMs on scrambled words.
- Exam answers combine the riskiest conditions: handwriting (weaker visual evidence, as with blur), short common words, and a strong subject-context prior.
- Larger models and reasoning modes can rewrite more (FERMAT scale correlation; SceneFaith Thinking +17-18 points). "Use a bigger model" is therefore not a fix for faithfulness.
- CER/WER and BLEU on natural text do not measure faithfulness. An evaluation needs inputs with known, deliberately preserved errors, scored by literal accuracy, rewrite rate or a grade-impact metric such as PINK.

### Gaps
- None of the papers report per-word silent-correction rates specifically for prose misspellings in handwritten student answers. FERMAT is math; OmniHandwritingOCR includes student writing but only abstract-level claims were seen.
- Full-text numbers for 2608.27154 and 2608.18586 were not read.
- The FaithC4 and SceneFaith word-length findings conflict and remain unresolved.

---

## Q2. Do prompts like "transcribe exactly, keep misspellings" reduce rewriting?

### Takeaway
Only partially. The best measured effect is a 30-50% relative reduction in WER degradation on perturbed text (FaithC4). On handwritten math, average over-correction fell only 51% → 47%, with no net PINK gain and lower faithfulness scores for some strong models. Chain-of-thought or thinking does not help and can make things worse. No study shows a prompt eliminating rewriting, which is consistent with the user's finding that a strict prompt did not work.

### Cited Findings
- FaithC4, Appendix F.2: adding a "transcribe exactly as it appears / do not fix words" clause gave the following. [full text] — [PDF](https://arxiv.org/pdf/2607.21617) / [abs](https://arxiv.org/abs/2607.21617)
  - Qwen3-VL-4B degradation: scramble 2.04 → 1.07 pp, visual 2.05 → 1.33, random 1.69 → 1.13. Baseline WER rose 0.29% → 0.66%.
  - Qwen3.5-4B degradation: scramble 1.48 → 1.04, visual 1.63 → 1.10, random 0.74 → 0.50.
  - The clause reduced degradation by roughly 30-50% but did not eliminate it, and clean-text WER got worse.
- FaithC4, Appendix F.3: enabling thinking changed little (Qwen3-VL-4B scramble 1.07 → 1.21 pp). — [PDF](https://arxiv.org/pdf/2607.21617) / [abs](https://arxiv.org/abs/2607.21617)
- FERMAT, Appendix F, exact-transcription prompt on 2,207 samples. [full text] — [PDF](https://arxiv.org/pdf/2604.22774) / [abs](https://arxiv.org/abs/2604.22774)
  - Average over-correction frequency fell 51% → 47%. Average PINK stayed 0.75 → 0.75 (+0.01).
  - PINK fell for some models: Qwen2.5-32B .88 → .85, Qwen2.5-72B .87 → .84.
  - Llama-3.2-11B's PINK rose .57 → .64 while its over-correction rate rose 39% → 42%.
  - The authors conclude that "prompting alone is insufficient without sacrificing transcription quality."
- WildHandBench used an instruction not to guess or infer and still measured 63-91% prior-driven errors. The paper has no ablation, so this is not a causal test. [full text] — [PDF](https://arxiv.org/pdf/2608.22959) / [abs](https://arxiv.org/abs/2608.22959)
- SceneFaith: Qwen "Thinking" variants rewrite 16.9-18.4 points more than Instruct variants at 8B and 32B. At 235B the difference is −0.13 points. [full text] — [PDF](https://arxiv.org/pdf/2609.34781) / [abs](https://arxiv.org/abs/2609.34781)
- SceneFaith: changing the input, rather than the prompt, works better. Masking the surrounding scene reduces RR by 6.5-20.1 points, and crop-only input reduces RR to 2.18-7.55% across four models. [full text] — [PDF](https://arxiv.org/pdf/2609.34781) / [abs](https://arxiv.org/abs/2609.34781)

### Inferences
- Removing context may be more effective than instructions. For exams, that suggests word- or line-level crops instead of whole pages, and not giving the model the question or rubric during transcription. Only SceneFaith (scene text) measures this, so it needs verification on handwriting.

### Gaps
- No study tested a prompt that explicitly says "keep misspellings" on handwritten student prose.

---

## Q3. Confidence and uncertainty for OCR/HTR: calibration, selective prediction, and whether confidence flags corrected or hallucinated words

### Takeaway
Token or word confidence detects ordinary misreads moderately well and is reasonably calibrated in commercial OCR (ECE 1-4%). Multi-model agreement and hidden-state probes do better than raw token probability. No study found here shows that token confidence flags over-corrections. The mechanism evidence (rewriting happens when the representation stays close to the canonical word) and the PDE evidence (rewrites are lower-perplexity, i.e. "fluent") both point to rewrites being produced with high confidence. That fits the user's result: AUROC 0.81 for wrong words, but a median confidence of 0.98 on silently corrected misspellings.

### Cited Findings
- **Confidence-Aware Document OCR Error Detection (Hemmer, Coustaty, Bartolo, Ogier; arXiv 2409.04117, 2024) [full text]** — [PDF](https://arxiv.org/pdf/2409.04117) / [abs](https://arxiv.org/abs/2409.04117)
  - Six classical OCR engines on CORD, SROIE, FUNSD and a private set.
  - Word-confidence ECE (bin size 0.1) is 1.1-3.6 for AWS, Azure and Google, but 10.3-22.6 for EasyOCR and PaddleOCR. Open-source engines are much worse calibrated.
  - Error-detection F1 is low for good engines. Examples: confidence-only baseline 0.45 for AWS on CORD; ConfBERT (confidence injected into BERT embeddings) 0.34-0.56 for commercial engines, versus 0.85-0.92 for EasyOCR, which simply makes many errors.
  - The confidence-only baseline sometimes beats ConfBERT. Only F1 is reported (no AUROC).
- **Confidence Prediction for Lexicon-Free OCR (Mor, Wolf; arXiv 1805.11161, WACV 2018) [abstract]** — [PDF](https://arxiv.org/pdf/1805.11161) / [abs](https://arxiv.org/abs/1805.11161)
  - Presents two explicit confidence-measurement techniques for CTC/seq OCR. Reports a "significant reduction in misreads" at given operating points; no numbers in the abstract.
- **Seq-UPS (Patel, Allebach, Qiu; arXiv 2209.00641, WACV 2023) [abstract]** — [PDF](https://arxiv.org/pdf/2209.00641) / [abs](https://arxiv.org/abs/2209.00641)
  - Dropout ensembles give character- and word-level uncertainty for pseudo-label selection on handwriting and scene text.
  - Motivated explicitly by poorly calibrated models producing erroneous high-confidence pseudo-labels. No calibration numbers in the abstract.
- **Reading Between the Lines: Abstaining from VLM-Generated OCR Errors via Latent Representation Probes (Yao et al., UW/Google; arXiv 2511.19806, Nov 2025) [full text]** — [PDF](https://arxiv.org/pdf/2511.19806) / [abs](https://arxiv.org/abs/2511.19806)
  - Qwen2.5-VL-7B and Gemma3-12B on OCRBench v2, SEED-Bench-2-Plus, HierText and EgoTextVQA.
  - Abstention accuracy, averaged from Table 1 by the extraction: average-token-probability baseline 0.669 (Qwen) and 0.660 (Gemma). The best hidden-state probe ensemble reaches 0.750 and 0.727.
  - The abstract claims "+7.6% over best baselines," which is hard to reproduce from the table (my extraction gives about +2-4% relative over VLM-Judge or self-consistency).
  - The paper notes that self-consistency and semantic entropy fit poorly with OCR because OCR needs character-level precision.
- **Consensus Entropy (Zhang et al.; arXiv 2504.11101; CVPR 2026) [full text]** — [PDF](https://arxiv.org/pdf/2504.11101) / [abs](https://arxiv.org/abs/2504.11101) / [CVPR PDF](https://openaccess.thecvf.com/content/CVPR2026/papers/Zhang_Consensus_Entropy_Harnessing_Multi-VLM_Agreement_for_Self-Verifying_and_Self-Improving_OCR_CVPR_2026_paper.pdf)
  - Uses the entropy of pairwise similarity among several VLMs' OCR outputs as a label-free reliability score.
  - Error-detection F1 versus VLM-as-judge: 48.0 vs 40.0 (GPT-4o), 51.3 vs 36.1 (Qwen2-VL-7B), 51.0 vs 39.8 (Qwen2-VL-72B).
  - AUC 0.9226 versus 0.7727 for Judge (Qwen2.5-VL-72B, appendix).
- **Teaching VLMs to Admit Uncertainty in OCR (Guan et al., ICLR 2026) [abstract]** — [PDF](https://openreview.net/pdf/6c52ffb6bb3adce3693d5581b4ec096d81eadef8.pdf) / [abs](https://openreview.net/forum?id=zyCjizqOxB)
  - Uses GRPO to train the VLM to wrap unreliable spans in uncertainty tags (Blur-OCR benchmark). Uncertainty-tag F1 is 0.685, and transcription accuracy is reportedly maintained.
- **Mechanism evidence for high-confidence rewrites**
  - FaithC4: rewrites occur when internal representations stay close to the canonical word. [full text] — [PDF](https://arxiv.org/pdf/2607.21617) / [abs](https://arxiv.org/abs/2607.21617)
  - WildHandBench: model errors are mostly lower-perplexity than the truth, and the paper calls for models that "express uncertainty rather than confidently generating plausible transcriptions" (a proposal, not tested). [full text] — [PDF](https://arxiv.org/pdf/2608.22959) / [abs](https://arxiv.org/abs/2608.22959)
- **Gray-box token signals** (AvgProb, MaxProb, entropy) are standard hallucination-detection baselines for VLMs. Generative VLMs are noted for poor probability calibration. [snippet]
  - [VL-Uncertainty arXiv 2411.11919 PDF](https://arxiv.org/pdf/2411.11919) / [abs](https://arxiv.org/abs/2411.11919)
  - [SpanCalib-VLM arXiv 2608.29974 PDF](https://arxiv.org/pdf/2608.29974) / [abs](https://arxiv.org/abs/2608.29974)

### Inferences
- Use confidence for misreads and something else for rewrites. Token confidence is a reasonable triage signal for genuine misreads (the user's AUROC of 0.81 is plausible).
- It structurally cannot catch fluent rewrites, because the model is confident in the canonical spelling. Detecting over-correction needs a second, prior-free view of the same ink: a character-level/CTC reader, crops without context, or scoring alternative spellings against the image.

### Gaps
- No paper found reports ECE or AUROC of VLM token confidence specifically on over-corrected words, or on handwriting.
- No HTR-specific risk-coverage curves for VLM readers were found.

---

## Q4. Mitigations: contrastive and constrained decoding, CTC cross-checks, ROVER, alternative-spelling scoring, fine-tuning

### Takeaway
Measured OCR-specific mitigation evidence is thin:
- Small-data SFT/GRPO for literal transcription improves exact match by about 14 points (SceneFaith pilot).
- Context removal or cropping cuts rewriting sharply.
- Multi-VLM agreement routes about 7% of inputs and improves detection. ROVER voting fails on VLM outputs.
- Uncertainty-tag training reaches F1 0.685.
- Pipeline or character-level OCR is far less prior-driven (PaddleOCR-v5 −4.9 points vs −40 to −60 for VLMs on Zero-Prior; Tesseract/docTR rewrite 0%), which supports using it as a cross-check.

No study found applies visual contrastive decoding (VCD), OPERA or lexicon-constrained decoding to OCR faithfulness.

### Cited Findings
- **Fine-tuning for literal output.** SceneFaith pilot on Qwen3-VL-4B with 300 training pairs. [full text] — [PDF](https://arxiv.org/pdf/2609.34781) / [abs](https://arxiv.org/abs/2609.34781)
  - Base: EM 67.93%, pair accuracy 42.25%, CER 7.77%.
  - SFT: EM 81.90 ± 0.50%, pair accuracy 66.58%, CER 5.80%.
  - SFT+GRPO: EM 82.44 ± 0.33%, pair accuracy 67.65%, CER 5.64%.
- **Input-side mitigation.** Crop-only input gives RR 2.18-7.55%, and scene masking reduces RR by 6.5-20.1 points. [full text] — [PDF](https://arxiv.org/pdf/2609.34781) / [abs](https://arxiv.org/abs/2609.34781)
- **Traditional / character-level OCR as a cross-check**
  - FaithC4: Tesseract and docTR show 0.00% rewriting and under 0.8 WER-point degradation. [full text] — [PDF](https://arxiv.org/pdf/2607.21617) / [abs](https://arxiv.org/abs/2607.21617)
  - DeepSeek-OCR study: PaddleOCR-v5 drops only 4.9 points on Zero-Prior. [full text] — [PDF](https://arxiv.org/pdf/2601.03714) / [abs](https://arxiv.org/abs/2601.03714)
  - Historical OCR: TrOCR preserves orthography more consistently than Qwen but has a higher CER (1.05 vs 0.60). [full text] — [PDF](https://arxiv.org/pdf/2602.14524) / [abs](https://arxiv.org/abs/2602.14524)
- **ROVER versus consensus.** In a 3-VLM setup, ROVER word voting scores 57.5 on OCR, below the best single model's 61.2. CE-Ensemble scores 67.2, and CE routing sends 7.3% of inputs to a stronger VLM, raising OCRBench from 888 (best single) to 922. [full text] — [PDF](https://arxiv.org/pdf/2504.11101) / [abs](https://arxiv.org/abs/2504.11101)
- **Uncertainty-tag training (GRPO).** Tag F1 0.685. [abstract] — [PDF](https://openreview.net/pdf/6c52ffb6bb3adce3693d5581b4ec096d81eadef8.pdf) / [abs](https://openreview.net/forum?id=zyCjizqOxB)
- **Visual contrastive decoding.** VCD (Leng et al., CVPR 2024) contrasts logits from the original and a noise-distorted image to reduce object hallucination. Its MME table includes an OCR column, but no OCR-faithfulness result was confirmed. [snippet] — [PDF](https://arxiv.org/pdf/2311.16922) / [abs](https://arxiv.org/abs/2311.16922)
  - The gains are contested by "The Mirage of Performance Gains: Why Contrastive Decoding Fails to Mitigate Object Hallucinations in MLLMs?" [snippet] — [PDF](https://arxiv.org/pdf/2504.10020) / [abs](https://arxiv.org/abs/2504.10020)
- **Test-time image augmentation ensembles** for LLM extraction from noisy historical records. Seen in a snippet only; numbers not verified. [snippet] — [PDF](https://arxiv.org/pdf/2509.09722) / [abs](https://arxiv.org/abs/2509.09722)
- **LLM self-correction.** A benchmarking paper reports that self-correction gives gains in OCR but not comparable gains in handwritten text recognition. [snippet] — [PDF](https://arxiv.org/pdf/2503.15195) / [abs](https://arxiv.org/abs/2503.15195)

### Inferences
- **Recommended cross-check:** a prior-light reader (CTC/TrOCR-style or classical engine) run on the same line or word crops, with words flagged wherever it disagrees with the VLM. Where the VLM's word is a dictionary "correction" of the cross-checker's string, treat it as a likely over-correction. This combines the strongest pieces of evidence: classical OCR rewrites about 0%, and agreement beats single-model confidence. It has not been validated as a pipeline in any paper found.
- **Scoring alternative spellings against the image** (forced-decoding likelihood of the literal versus the canonical spelling) is logically suited to over-correction. No published OCR result for it was found.

### Gaps
- No measured results were found for VCD or OPERA on OCR or HTR faithfulness, for lexicon- or character-constrained decoding against over-correction, or for fine-tuning on student data with preserved errors. A search for "preserve student spelling errors" returned only general post-correction work.
- Search snippets: [ResearchGate post-correction of HTR with LLMs](https://www.researchgate.net/publication/391187661_Post-correction_of_Handwriting_Recognition_Using_Large_Language_Models); a Twente thesis finding fine-tuned ByT5 beats Llama for OCR post-correction ([PDF](https://essay.utwente.nl/102117/1/Veninga_MA_EEMCS.pdf)).

---

## Q5. Human-in-the-loop review designs (risk-coverage, review needed for a target error rate)

### Takeaway
The selective-prediction framing is well established: accept when confidence c(x) ≥ t, report coverage together with selective risk, and set t on a held-out calibration set. No empirical HTR/VLM study was found that gives the review fraction needed for a target word-error rate. The closest empirical figures are CE-OCR routing 7.3% of inputs, and an industrial HTR case where about 27% of complete values were wrong and continuous human supervision was required.

### Cited Findings
- **Risk-constrained evaluation framework for financial document recognition (Lonkar; arXiv 2611.02775) [full text]** — [PDF](https://arxiv.org/pdf/2611.02775) / [abs](https://arxiv.org/abs/2611.02775)
  - Selective prediction is the operational form of routing to human review. The paper defines coverage, selective risk, ECE and Brier score.
  - Recommendations: pick the threshold on a calibration set and evaluate once on held-out data; report coverage with selective accuracy.
  - To certify a critical-error rate below 10⁻³ with 95% one-sided confidence and zero observed errors (Clopper-Pearson, U = 1 − α^(1/n)), about 2,995 critical instances are needed.
  - States that "high token confidence does not imply a high probability that a debit/credit relation is correct."
  - Framework only, with no empirical results.
- **CE-OCR** routes 7.3% of inputs to a stronger model for a +8.2% OCRBench gain. This is model-to-model routing, not human review. [full text] — [PDF](https://arxiv.org/pdf/2504.11101) / [abs](https://arxiv.org/abs/2504.11101)
- **Industrial HTR acceptance-sampling case study (Springer, 2026).** Digit accuracy was satisfactory, but about 27% of complete values were wrong, so "continuous human supervision" was required. [snippet] — [article](https://link.springer.com/article/10.1007/s12008-026-02513-9)
- **"Risk Is Not Review Value: Wrong-Answer Exposure Under Bounded Review Budgets" (arXiv 2609.07095)** concerns review-budget allocation in general. [snippet] — [PDF](https://arxiv.org/pdf/2609.07095) / [abs](https://arxiv.org/abs/2609.07095)
- **FERMAT/PINK** shows that the right unit of review risk is grade impact. Over-corrections that move a rubric component by more than 10 points are treated as major. [full text] — [PDF](https://arxiv.org/pdf/2604.22774) / [abs](https://arxiv.org/abs/2604.22774)

### Inferences
- For exams, a confidence-only review queue will miss most over-corrections (see Q3). The review trigger should be the union of three signals:
  - low token or word confidence (misreads);
  - disagreement with a prior-light reader (rewrites);
  - grade sensitivity, i.e. whether the word or step affects a rubric item (PINK-style).
- The zero-failure arithmetic means that certifying a very low silent-correction rate requires thousands of labelled, deliberately misspelled instances.

### Gaps
- No published risk-coverage curve for VLM handwriting transcription was found.
- No published measurement of reviewer effectiveness at spotting silent corrections in OCR output was found.
