# Fine-tuning and Data Strategies for Handwritten Text Recognition (VLM PEFT, synthetic data, few-shot, active learning, over-correction, Indic)

Method note: Every number below comes from the full text of the cited paper. I downloaded each PDF and extracted its text locally, except where a finding is marked "[snippet-only]". Each citation gives the direct PDF link and the abstract page. Date of research: 2026-11-23.

---

## 1. Measured before/after CER/WER when fine-tuning VLMs or HTR models on in-domain handwriting; data size, GPU, hours

### Takeaway
In-domain fine-tuning of 2–4B VLMs on about 16k handwritten lines roughly halves CER in the best-documented 2026 cases. For Arabic manuscripts, one paper went from 20.2% to 8.6% CER with full fine-tuning of Qwen3-VL-4B on one H100. Another reached 10% CER with LoRA r=16 on Qwen2-VL-2B on a single 16 GB T4 in 4 epochs. Off-the-shelf VLMs remain far worse on handwriting than on print. Two training details had large measured effects: 4-bit quantization (in one paper) and the inference backend.

### Cited Findings

**NAKBA-NLP 2026, paper 1.42 ("Not Gemma" / Mubsir OCR), Arabic historical handwriting, line level** — [PDF](https://aclanthology.org/2026.nakbanlp-1.42.pdf) · [abstract](https://aclanthology.org/2026.nakbanlp-1.42/)
- Data: 15,962 training line crops and 2,095 validation lines with ground truth. A separate blind test set has 2,671 images. In-house models were trained on the merged train and val splits.
- Baseline: an external community checkpoint (Sherif, Qwen2.5-VL-3B 4-bit, fine-tuned on general Arabic/English handwriting) scored **20.20% CER / 51.52% WER** on the NAKBA val set. This is the "domain-mismatch" baseline.
- After in-domain fine-tuning of Qwen3-VL-4B-Instruct:
  - 16 epochs: **12.34% CER / 30.66% WER**
  - 32 epochs: 11.43% CER (Exp. 4) and **10.49% / 29.02%** (Exp. 6, vLLM)
  - Same 32-epoch checkpoint with HuggingFace sequential bf16 inference: **8.59% CER / 25.87% WER**, an 11.61 pp absolute CER gain over the external checkpoint
  - Blind test: **11.00% CER / 31.26% WER**
- Gemma3 fine-tuned the same way scored 11.10% CER / 29.80% WER and ran about 2.6× slower.
- Compute: **full-parameter fine-tuning (no LoRA/PEFT)**. AdamW, lr 2e-5, cosine schedule, effective batch 8, max sequence length 512, bf16 with gradient checkpointing, on **a single NVIDIA H100**. The paper does not report wall-clock training time.
- Inference on the 2,095 lines took about 830 s with vLLM (≈0.4 s/line) and about 6,846 s with HF (≈3.3 s/line). The batched vLLM path was 1.9 pp CER worse. The authors attribute this to padding and batching artefacts.
- Training prompt variants changed CER by only 0.26 pp. The authors conclude "prompt engineering is not a bottleneck".
- The model had not converged at 16 epochs, and the authors say gains beyond 32 epochs may be possible.
- Test-time CLAHE+unsharp preprocessing without train-time augmentation: the aggressive v1 version made 848 images worse and 466 better. The conservative v2 improved CER from 11.15% to 10.18% only marginally. The authors say it is "not recommended without train-time augmentation".

**NAKBA-NLP 2026, paper 1.43 (Latent Narratives / Historic-Arabic-OCR)** — [PDF](https://aclanthology.org/2026.nakbanlp-1.43.pdf) · [abstract](https://aclanthology.org/2026.nakbanlp-1.43/)
- Base model: Qari-OCR, which is itself Qwen2-VL-2B-Instruct. The authors fine-tuned it further with **LoRA r=16, α=16, no dropout**, on q/k/v/o plus feed-forward projections, with the base model frozen.
- Data: about 15,962 training, 1,774 development and 2,671 test lines.
- Compute: **a single NVIDIA Tesla T4 (16 GB)**. 4 epochs in total: 2 epochs on raw images, then 2 on CLAHE-enhanced images. AdamW, lr 1e-5, effective batch 16.
- Results:
  - Fine-tuned model alone: **CER 0.12**
  - With beam search + dictionary correction + normalization: CER rose to **0.14**
  - With CLAHE + greedy decoding: **CER 0.10, WER 0.28**
- The paper does not report CER for Qari-OCR before NAKBA fine-tuning.
- Unlike paper 1.42, this paper did use CLAHE during training, and preprocessing helped (0.12 → 0.10).

**Qari-OCR, Arabic (mostly printed; trained on synthetic data)** — [PDF](https://arxiv.org/pdf/2506.02295) · [abstract](https://arxiv.org/abs/2506.02295)
- Setup: Qwen2-VL-2B-Instruct, Unsloth, **optionally 4-bit QLoRA, LoRA rank 16** on both the vision and language modules. One epoch, lr 2e-4, effective batch 8, on a **single A6000 (48 GB)**.
- Training data:
  - v0.2: 50,000 synthetic samples, about **55 hours** of training (9.4 kg CO2)
  - v0.3: 10,000 samples, about **11 hours** (1.88 kg CO2)
- Results on a 200-page test set:
  - QARI v0.2: **CER 0.061 / WER 0.160**
  - Base Qwen2-7B: CER 0.740
  - Qwen2.5-7B-Instruct: CER 0.550
  - Mistral OCR: CER 0.210
  - QARI v0.1: CER 1.915, i.e. worse than useless. This shows a fine-tune on narrow synthetic data can fail badly.
- Quantization: v0.2 at **8-bit scored CER 0.091; at 4-bit it collapsed to CER 3.452**. The paper says the comparison covers models "fine-tuned or inferred using 8-bit precision" against 4-bit.
- The paper shows handwritten Arabic only qualitatively and reports no handwriting CER.

**MIRAGE, Indian handwritten prescriptions (arXiv 2410.09729)** — [PDF](https://arxiv.org/pdf/2410.09729) · [abstract](https://arxiv.org/abs/2410.09729)
- Data: 743,118 *simulated* high-resolution medical-record images from 1,133 doctors across India.
- Models fine-tuned: Qwen-VL, LLaVA 1.6 (Mistral-7B with CLIP), and Idefics2-8B (SigLIP).
- LLaVA 1.6:
  - Setup: LoRA **r=128, α=256**, lr 2e-5, DeepSpeed ZeRO-3, **7× A6000 for 3.5 days**
  - Without fine-tuning: F1 **2%**
  - After fine-tuning: **79.8% F1** on medicine names and dosages
- Idefics2:
  - Setup: **QLoRA** with the same rank and alpha, DDP, on **6× A6000**, 13 days in total including ablations
  - Result: **82% F1** after the first epoch
- The broader "extract all fields" attempt took 9 days on 7 A6000s.
  - Qwen-VL reached only 7% F1 after 5 epochs.
  - LLaVA reached 40% F1 at best.
- Data-size ablation for LLaVA (5 epochs), average F1:
  - 10k records: 7%
  - 100k records: 28%
  - 528k records: 40%
- The authors note the vision encoder is critical. If CLIP cannot read handwriting, "the LLM has limited capacity to rectify these deficiencies during fine-tuning". They chose Idefics2 for its better zero-shot score on IAM lines.
- Metric caveat: MIRAGE reports F1/accuracy on extracted entities, not CER, and the data is simulated, not real prescriptions.

**Manchu (low-resource script), synthetic-to-real** — [PDF](https://arxiv.org/pdf/2507.06761) · [abstract](https://arxiv.org/abs/2507.06761)
- Setup: LoRA (rank 64) fine-tuning of Llama-3.2-11B-Vision, Qwen2.5-VL-7B and Qwen2.5-VL-3B on **60,000 synthetic word images**, on **a single RTX A6000**. Epochs: 15 for the 3B, 10 for the 7B, 5 for Llama-11B.
- Llama-3.2-11B:
  - Synthetic val: **98.3% word accuracy, CER 0.0024**
  - 218 real handwritten words: **93.1% word accuracy, CER 0.0219**
- Qwen models on real handwriting:
  - Qwen2.5-VL-7B fell to 43.1% word accuracy.
  - Qwen2.5-VL-3B fell to 23.9%.
  - This was despite strong synthetic scores (87.5% and 84.4%).
- Inference speed: about 1.2–1.3 s per sample for Qwen and about 14.7 s for Llama.
- The abstract says a CRNN baseline reached 99.8% synthetic accuracy but dropped to 72.5% on real documents.

**Off-the-shelf VLMs vs specialised HTR on IAM** — MIRAGE Fig. 6 compares GPT-4o-mini, Gemini 1.5 Flash, InternVL2-26B, LLaVA 1.6 and Idefics2 with OrigamiNet on IAM lines. The authors state there is "a far more substantial performance gap in HWR" than in printed OCR. The figure's exact values could not be read from the text extraction. — [PDF](https://arxiv.org/pdf/2410.09729) · [abstract](https://arxiv.org/abs/2410.09729)

### Inferences
- Measured gains from domain fine-tuning are large:
  - About 2.3× lower CER for 1.42 (20.2 → 8.6).
  - From essentially non-functional to over 80% F1 in MIRAGE.
  - In-domain gains are much larger than gains from prompts or preprocessing.
- Line counts on the order of 15k–16k annotated lines were enough to reach about 10% CER on hard historical Arabic.
- A 2B VLM with LoRA r=16 on a **16 GB T4** was competitive with a full fine-tune of a 4B model on an H100 on the same NAKBA data (CER 0.10 vs 0.086; the val sets differ slightly). So a rented 16–24 GB GPU is evidently sufficient for 2–4B VLM LoRA on line crops.
- A 6 GB laptop GPU was not tested in any paper found. Assuming it is feasible would mean 4-bit QLoRA on a ≤2B model. Qari's 8-bit vs 4-bit result is a warning to validate any 4-bit model carefully.
- Synthetic-only fine-tuning can transfer poorly to real handwriting, depending on the base model (Manchu: Qwen 3B/7B collapsed on real data while Llama-11B held up). Real in-domain handwritten lines should be in the training mix.

### Gaps
- None of the papers found reported English or Indic handwriting VLM LoRA before/after CER, such as Qwen2.5-VL, PaliGemma, Florence-2 or GOT-OCR fine-tuned on IAM or student scripts. One search for an IAM LoRA Qwen2.5-VL paper returned nothing peer-reviewed.
- A Vietnamese Qwen2-VL LoRA model card reportedly gave CER 0.6077 → 0.2177 **[snippet-only; the source URL was not verified and should not be cited]**.
- Azra, doctor-handwriting LoRAs (Hugging Face cards), DTrOCR, and TrOCR fine-tunes on Indian handwriting were not researched in full text. No figures are given for them.
- Neither 1.42 nor 1.43 reports wall-clock training hours. Qari is the only VLM source here with training hours (11–55 h on an A6000).

---

## 2. Few-shot / writer adaptation: how many lines are needed?

### Takeaway
For a strong pretrained HTR model, fine-tuning on as few as **16 lines** gives a reliable 10–25% relative CER reduction. **256 lines** gives 40–50%. Gains continue but diminish with more data. Overfitting and choosing when to stop are the main practical issues at small sizes.

### Cited Findings

**Kohút & Hradiš (ICDAR 2023), "Fine-tuning Is a Surprisingly Effective Domain Adaptation Baseline in Handwriting Recognition"** — [PDF](https://arxiv.org/pdf/2302.06308) · [abstract](https://arxiv.org/abs/2302.06308)
- Setup: a CRNN-style model trained on CzechHWR (379k training lines, about 4.5k writers), then fine-tuned on 1–256 lines from 19 new writers.
- Result: "average relative CER improvement of **25% for 16 text lines and 50% for 256 text lines**".
- Augmentation combinations reduced CER by about 10% more in the 64-line setting.
- A fixed ratio of fine-tuning iterations to adaptation lines works as a stopping rule. Cross-validation is unreliable below 16 lines.

**Kohút & Hradiš (2025), "Practical Fine-Tuning of Autoregressive Models on Limited Handwritten Texts"** — [PDF](https://arxiv.org/pdf/2503.19546) · [abstract](https://arxiv.org/abs/2503.19546)
- Setup: transformer seq2seq HTR models (BASE 33M, LARGE 100M parameters), pretrained on over 1M lines, adapted to 27 writers using 1–256 lines.
- Result: "fine-tuning can reliably start with just **16 lines, yielding a 10% relative improvement in CER, and scale up to 40% with 256 lines**".
- Fine-tuning *all* parameters was most reliable. The encoder was always essential. Fine-tuning the decoder mattered for "foreign languages or unfamiliar transcription styles". With 8–16 lines the decoder played a crucial role.
- They propose the TRNCER stopping criterion: stop when CER on the non-augmented fine-tuning lines reaches zero. It needs no held-out data.
- The 2023 paper warns that models "tend to overfit to the adaptation text lines … due to the autoregressive decoder which learns the text of the adaptation lines".

### Inferences
- A practical rule of thumb for adapting a strong base model to a new hand or style: 16 lines to see a gain, roughly 100–250 lines for most of the achievable gain. Exam booklets typically have about 20–30 lines per page, so this corresponds to a few pages per writer style.
- For whole-cohort adaptation, as opposed to per-writer, the NAKBA results (§1) suggest thousands to tens of thousands of lines.

### Gaps
- No peer-reviewed source for Transkribus/PyLaia rules of thumb (for example, "5,000–10,000 words for a model") was retrieved. Treat such figures as vendor guidance unless sourced.
- A 2026 in-context-learning HTR paper exists (VLM ICL with a few examples, no weight updates; IAM and Washington). Its numerical results were not extracted. — [PDF](https://arxiv.org/pdf/2609.37195) · [abstract](https://arxiv.org/abs/2609.37195)
- A 2026 in-context writer-adaptation paper (arXiv 2603.29450) appeared in search results only and was not read **[snippet-only]**.

---

## 3. Synthetic handwriting for training: measured gains and risks

### Takeaway
Synthetic data works best as *pretraining* followed by fine-tuning on real lines. With fewer than about 130 real lines, style-faithful synthesis helps most. With more real data, style *diversity* matters more. Synthetic-only training can collapse on real handwriting, and a narrow synthetic set can make a VLM worse.

### Cited Findings
- **"Quo Vadis HTG for HTR?" (Pippi et al., 2025)** — [PDF](https://arxiv.org/pdf/2508.09936) · [abstract](https://arxiv.org/abs/2508.09936)
  - Compared three styled HTG models (GAN VATr++, diffusion DiffPen, autoregressive Emuru) as pretraining sources for a CRNN, fine-tuned on small historical collections (for example, Leopardi with 1,303 training lines).
  - Finding: "When only a small number of real images (**fewer than 130**) are available for fine-tuning, pretraining on data that closely matches the target handwriting style leads to better recognition results. However, if more real samples are available, diversity in the pretraining set becomes more important than style similarity."
  - Emuru gave the best zero-shot transfer (CER 18.1 on Saint Gall and 15.3 on Washington, direct transfer).
  - Filtering synthetic samples by an HTR-measured CER threshold (for example, CER<0.30) had a more direct effect than filtering by style distance (HWD).
- **Qari-OCR** — [PDF](https://arxiv.org/pdf/2506.02295) · [abstract](https://arxiv.org/abs/2506.02295)
  - The same pipeline gave CER 1.915 (v0.1, five fonts, no diacritics), 0.061 (v0.2, 50k samples, ten fonts, diacritics) and 0.300 (v0.3, 10k samples, layout-focused).
  - The composition of synthetic data dominates the outcome.
- **Manchu VLM study** — [PDF](https://arxiv.org/pdf/2507.06761) · [abstract](https://arxiv.org/abs/2507.06761)
  - 60k synthetic word images.
  - Llama-3.2-11B kept 93.1% word accuracy on real handwriting.
  - Qwen2.5-VL-7B and 3B dropped to 43.1% and 23.9%. The risk of synthetic-to-real domain gap depends on the base model.
- **PLATTER (Indic)** — [PDF](https://arxiv.org/pdf/2502.06172) · [abstract](https://arxiv.org/abs/2502.06172)
  - Builds CHIPS, synthetic *page-level* Indic data, by pasting IIIT-INDIC-HW-WORDS word images onto 1024×1024 pages. Pages have random word heights of 32–64 px, with ruling-line removal.
  - Hindi CHIPS has 1,123 train, 187 val and 209 test pages. Kannada CHIPS has 1,969, 372 and 424.
- **[snippet-only]** FW-GAN (arXiv 2508.21040) and WriteViT (arXiv 2505.13235) evaluate 5,000 real IAM lines plus 25,000 synthetic images and report lower WER than real-only training. The full texts were not read, so no numbers are given. — [FW-GAN PDF](https://arxiv.org/pdf/2508.21040) · [abstract](https://arxiv.org/abs/2508.21040); [WriteViT PDF](https://arxiv.org/pdf/2505.13235) · [abstract](https://arxiv.org/abs/2505.13235)

### Inferences
- For student booklets: synthetic English or Indic handwriting is a reasonable *pretraining* step, but the evidence says it cannot replace a few hundred real, in-domain lines.
- Synthetic text is typically correctly spelled. That likely *reinforces* the language prior, which is the opposite of what is needed to preserve misspellings (see §5). This is an inference, not a measured result.

### Gaps
- No measured study was found of synthetic handwriting augmentation for *VLM* HTR on English student handwriting.

---

## 4. Active learning / human-in-the-loop labelling for HTR

### Takeaway
Selecting the lines the model is least confident about for annotation **halves the number of annotated lines** needed for the same fine-tuning gain. The advantage shrinks as the labelled set grows.

### Cited Findings
- **Kohút & Hradiš 2025** — [PDF](https://arxiv.org/pdf/2503.19546) · [abstract](https://arxiv.org/abs/2503.19546)
  - Method: lines are ranked by cumulative character confidence (least confident first). Averaging confidence per character was rejected because it favours short erroneous lines.
  - Result: "the number of required annotated samples can be **halved** while maintaining the same level of improvement".
  - "Improvements diminish as the number of annotated lines increases."
- **[snippet-only, not arXiv]** A DFKI master's thesis (Wolf) reports uncertainty sampling cut annotator time by more than half. A Cambridge MLMI dissertation (Tsakalis) reports annotation cost savings of up to 18%. Neither was read in full. — [DFKI thesis PDF](https://www.dfki.de/fileadmin/user_upload/import/14600_Master_thesis.pdf); [Cambridge dissertation PDF](https://www.mlmi.eng.cam.ac.uk/files/konstantinos_tsakalis_8224911_assignsubmission_file_dissertation_signed.pdf)

### Inferences
- A practical loop: run the current model over booklets, have staff correct the lowest-confidence lines, fine-tune, and repeat. This maps directly onto Kohút & Hradiš's setup.
- For VLMs, token log-probabilities can serve as the confidence signal. This is an inference; it was not tested for VLMs in the sources found.

### Gaps
- No peer-reviewed active-learning study for *VLM-based* HTR was found.

---

## 5. Does fine-tuning reduce language-prior "autocorrection" / rewriting of misspellings?

### Takeaway
Rewriting is well documented. General VLMs "fix" student errors in **42–66%** of math transcriptions, and larger models over-correct more. Generic document-OCR fine-tuning does **not** reliably remove it: some OCR-specialised VLMs rewrite as much as or more than general VLMs. No paper found directly measures whether fine-tuning on error-preserving handwriting data reduces rewriting. The best indirect evidence is mixed, and points to literal-transcription prompts, greedy decoding and no lexicon correction.

### Cited Findings
- **"When VLMs 'Fix' Students" (EMNLP 2026)** — [PDF](https://aclanthology.org/2026.emnlp-main.476.pdf) · [abstract](https://aclanthology.org/2026.emnlp-main.476/)
  - Tested 15 VLMs on multi-line handwritten student math (FERMAT).
  - Over-correction affected **42.1% (Llama3.2 11B) to 66.2% (Qwen2.5-VL 32B)** of transcriptions.
  - "Larger models within the same family consistently exhibit higher over-correction rates."
  - GPT-4o was heavily penalised; Gemini 2.5 Flash was the most faithful.
  - The paper proposes the PINK metric, which penalises transcription differences that *raise* the grade.
- **"Do VLMs Read or Rewrite?" (FaithC4, 2026)** — [PDF](https://arxiv.org/pdf/2607.21617) · [abstract](https://arxiv.org/abs/2607.21617)
  - Benchmark: 1,455 perturbed documents (scramble, random and visually-similar substitutions) in English, Chinese and Korean.
  - WER degradation under perturbation:
    - General VLMs: up to 6.9 pts (InternVL3.5-4B)
    - OCR-specialised VLMs: 0.1–3.4 pts
    - Traditional OCR: under 0.8 pts (English)
  - The authors say OCR-specialised VLMs "retain weaker priors after document-focused fine-tuning".
  - However, rewrite rates of perturbed words ranged from **0.00% (Gemini-3-Flash) to 27.35% (Qwen3.5-4B) and 58.63% (olmOCR-2-7B)**. olmOCR is an OCR-fine-tuned model. Fine-tuning on clean documents does not eliminate rewriting.
  - Short words (4–6 characters) are rewritten up to 10% of the time. Above 8 characters, rewriting drops to 0%.
  - Perturbations also cause collateral errors on neighbouring unperturbed words.
- **"When Low CER is Not Enough" (Uruguayan archives, 2026)** — [PDF](https://arxiv.org/pdf/2607.24077) · [abstract](https://arxiv.org/abs/2607.24077)
  - VLMs beat traditional OCR on CER/WER but show "orthographic normalization, spurious content generation, and semantic substitutions" that are invisible to CER.
  - Example: Qwen 3.6 (reasoning mode) had a median CER of 1.72% but a mean CER of 11.17%, because occasional catastrophic failures such as repetition loops inflate the mean.
- **NAKBA 1.43** — [PDF](https://aclanthology.org/2026.nakbanlp-1.43.pdf) · [abstract](https://aclanthology.org/2026.nakbanlp-1.43/)
  - Even after LoRA fine-tuning, the authors used the prompt "Return the plain text in this image. Do not add anything" because "the model previously attempted to 'correct' missing details".
  - Lexicon/dictionary correction plus beam search *raised* CER from 0.12 to 0.14.
  - Greedy decoding was best.
- **MIRAGE** — [PDF](https://arxiv.org/pdf/2410.09729) · [abstract](https://arxiv.org/abs/2410.09729)
  - Trained with character-*spaced* targets (e.g. "M O N T A I R F X") "to reduce semantic reliance".
  - Spacing improved results when training from scratch on 10k samples (average F1 7% → 14%), and was then used to further fine-tune the 528k-sample model.
- **Kohút & Hradiš 2023** — [PDF](https://arxiv.org/pdf/2302.06308) · [abstract](https://arxiv.org/abs/2302.06308)
  - The autoregressive decoder "learns the text of the adaptation lines", which is evidence of a learned language prior that fine-tuning can shift.
- **Student handwriting in the wild** — [PDF](https://arxiv.org/pdf/2506.04822) · [abstract](https://arxiv.org/abs/2506.04822)
  - More than 14K grade-4 handwritten answers from Indonesia (Math and English).
  - "The VLM struggles with handwriting recognition, causing error propagation in LLM grading."

### Inferences
- Fine-tuning on transcriptions that *keep* students' misspellings and errors verbatim is the logical mitigation, because the training objective then rewards literal copying. No source found tests this directly, so it is a hypothesis to validate.
- Since document-OCR fine-tunes such as olmOCR still rewrite heavily, in-domain labels must be error-preserving. Generic OCR fine-tuning is not enough.
- Faithfulness evaluation needs more than CER: for example, inject known misspellings or use a PINK-style grade-delta check.
- Greedy decoding, no lexicon or post-correction, and a literal-transcription prompt are low-cost mitigations, supported by NAKBA 1.43.
- Exam answers often contain short words (4–6 characters), and the FaithC4 data shows these are rewritten most.

### Gaps
- No paper found measures rewrite or over-correction rates before vs after fine-tuning on error-preserving handwriting data.
- No dataset of misspelled English student handwriting with verbatim labels was found.

---

## 6. Indic-script and Indian English student handwriting datasets and models

### Takeaway
Hindi and Kannada word-level handwriting data exists at scale (IIIT-INDIC-HW-WORDS), along with a page-level benchmark (PLATTER/CHIPS). Page-level Indic HTR is still weak: Hindi word recognition rates are below 35% end-to-end with the best model. No public dataset of Indian university English answer-booklet handwriting was found.

### Cited Findings
- **PLATTER (2025)** — [PDF](https://arxiv.org/pdf/2502.06172) · [abstract](https://arxiv.org/abs/2502.06172)
  - Uses IIIT-INDIC-HW-WORDS (10 languages) with train/val/test word splits: Hindi 69,853 / 12,708 / 12,869 and Kannada 73,517 / 13,752 / 15,730 (from the search snippet; consistent with the paper).
  - Also introduces PhDIndic11, real pages: Hindi has 220 pages and 25,264 words, Kannada 46 pages and 1,794 words.
  - Isolated CHIPS test words (best model per script):
    - Hindi: CRNN 91.14% CRR; PARSeq 98.06% CRR and 90.23% WRR
    - Kannada: CRNN 98.42% CRR and 85.55% WRR
  - **End-to-end page level** (detection plus recognition):
    - Hindi: CRNN 77.42% CRR, 17.35% WRR; MASTER 76.65% CRR, 34.03% WRR
    - Kannada: CRNN 94.62% CRR, 59.01% WRR
  - Experiments were run on an RTX A6000.
- **IIIT-INDIC-HW-WORDS (ICDAR 2021)**: about 872K word instances from 135 writers in 8 scripts. Together with IIIT-HW-Dev and IIIT-HW-Telugu it covers 10 scripts. — [paper PDF](https://cdn.iiit.ac.in/cdn/cvit.iiit.ac.in/images/ConferencePapers/2021/iiit-indic-hw-words.pdf) · [project page](https://cvit.iiit.ac.in/research/projects/cvit-projects/iiit-indic-hw-words). This is a non-arXiv source; the figures come from the search snippet and project page.
- **Global Semantic Information for Indic HTR** uses IIIT-INDIC-HW-WORDS as its benchmark **[snippet-only]**. — [PDF](https://arxiv.org/pdf/2212.07776) · [abstract](https://arxiv.org/abs/2212.07776)
- **MIRAGE** (§1): the only Indian-handwriting VLM fine-tune found, covering doctors' prescriptions written by 1,133 Indian doctors (simulated records). — [PDF](https://arxiv.org/pdf/2410.09729)
- **IIT Roorkee (2025)** used TrOCR on scanned real student exam answer scripts for a stress-estimation study. It reports no HTR accuracy relevant here. — [PDF](https://arxiv.org/pdf/2511.11633) · [abstract](https://arxiv.org/abs/2511.11633)

### Inferences
- For Hindi or Kannada answers, the realistic path is a word or line recognizer (CRNN or PARSeq) fine-tuned on IIIT-INDIC-HW-WORDS plus local samples, combined with a separate text detector. Page-level end-to-end accuracy is the bottleneck (Hindi WRR 17–34%).
- For Indian English handwriting, there is no public in-domain set. The institution would need to label its own lines. §2 and §4 suggest a few hundred actively selected lines per style or cohort gives most of the adaptation gain on a strong base model.

### Gaps
- IndicSTR12 is scene text, not handwriting, and was not researched.
- No VLM (Qwen-VL, PaliGemma and so on) fine-tuning results on Hindi or Kannada handwriting were found.
- No Indian English student-handwriting dataset or benchmark was found.
