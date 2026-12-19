# Strategy 1: Canonicalisation of handwriting before recognition (restore / normalise / re-render, then OCR)

Context: scanned or photographed student exam answer sheets that will be graded, where changing what the student wrote is unacceptable. In the user's own small test, contrast boosting and zoom gave no gain for a VLM reader, and binarisation made it worse.

Verification levels used below:
- **[full]**: checked on the paper's abstract page or full text.
- **[abstract]**: checked on the abstract page only.
- **[snippet]**: seen only in search-result snippets or summaries and not checked against the paper. Re-check before quoting.

Unless marked otherwise, every number is self-reported by the authors of the method.

---

## Q1. What methods exist to normalise or rewrite how handwriting looks?

### Takeaway
There are four families of methods:
- **Classical geometric normalisation**: slant, slope and size correction.
- **Learned normalisers**: image-to-image models that output a "normalised" handwriting image (Pix2Pix), or convert handwriting into something like machine print (HW2MP-GAN).
- **Document enhancement and binarisation models**: DE-GAN, DocEnTr, DocDiff, NAF-DPM, and recognition-aware GAN or diffusion enhancers.
- **Generative restoration and synthesis**: styled handwriting generators (VATr, DiffusionPen, One-DM, DiffBrush) and text-aware diffusion restoration or super-resolution (TeReDiff, UniT, TextSR, TEXTS-Diff, TGSR, DocRevive).

The generative families re-draw the strokes, so they can create content. The classical and enhancement families mostly do not.

### Cited Findings
- **Classical HTR normalisation pipeline.** It covers noise reduction, binarisation, inversion, slant correction, baseline detection, slope correction, ascender/descender normalisation and resizing. The same paper states that normalisation is "common practice for most HTR algorithms" because variability between writers limits recognition. [full] — Barreiro-Garrido et al., "A Pix2Pix Architecture for Complete Offline Handwritten Text Normalization", Sensors 24(12):3892, 2024 — [PMC full text](https://pmc.ncbi.nlm.nih.gov/articles/PMC11207351) (no arXiv version found; MDPI is open access, doi:10.3390/s24123892)
- **Learned normaliser.** A Pix2Pix cGAN maps raw handwriting to a normalised text image and replaces the heuristic step in front of a CNN + Seq2Seq attention HTR. [full] — [Barreiro-Garrido et al. 2024 (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11207351)
- **Handwriting to machine print (HW2MP-GAN).** This conditional sliced-Wasserstein GAN with a U-Net turns a handwritten text image into a machine-print-like image. It frames recognition as text-image-to-text-image translation. [abstract] — Karimi, Veni, Yu, "Illegible Text to Readable Text: An Image-to-Image Transformation using Conditional Sliced Wasserstein Adversarial Networks", CVPRW 2020 — [PDF](https://arxiv.org/pdf/1910.05425) · [abs](https://arxiv.org/abs/1910.05425) · [CVF PDF](https://openaccess.thecvf.com/content_CVPRW_2020/papers/w34/Karimi_Illegible_Text_to_Readable_Text_An_Image-to-Image_Transformation_Using_Conditional_CVPRW_2020_paper.pdf)
  - A related patent (CA3153146A1) describes training a GAN on handwritten/machine-recognisable pairs for this purpose. [snippet] — [Google Patents](https://patents.google.com/patent/CA3153146A1/en)
- **Document enhancement and binarisation models.**
  - DE-GAN (conditional GAN, TPAMI 2020): [PDF](https://arxiv.org/pdf/2010.08764) · [abs](https://arxiv.org/abs/2010.08764)
  - DocEnTr (transformer; state of the art on DIBCO binarisation for printed and handwritten documents, per its authors) [snippet]: [PDF](https://arxiv.org/pdf/2201.10252) · [abs](https://arxiv.org/abs/2201.10252)
  - DocDiff (residual diffusion): [PDF](https://arxiv.org/pdf/2305.03892) · [abs](https://arxiv.org/abs/2305.03892)
  - NAF-DPM (diffusion): [PDF](https://arxiv.org/pdf/2404.05669) · [abs](https://arxiv.org/abs/2404.05669)
- **Recognition-aware enhancers.** These build a handwriting recogniser into the enhancement model so the output stays readable.
  - Jemni, Souibgui, Kessentini, Fornés, "Enhance to Read Better: A Multi-Task Adversarial Network for Handwritten Document Image Enhancement", Pattern Recognition (doi:10.1016/j.patcog.2021.108370). Generator + discriminator + HTR; tested on Arabic and Latin handwriting and H-DIBCO. [abstract] — [PDF](https://arxiv.org/pdf/2105.12710) · [abs](https://arxiv.org/abs/2105.12710)
  - "Recognition-aware diffusion models for handwritten document enhancement", Multimedia Tools and Applications 85 (2026). A diffusion restorer guided by a handwriting recogniser. [snippet] — [Springer](https://link.springer.com/article/10.1007/s11042-026-21772-y) (no arXiv version found)
- **Styled handwriting generators** (imitation and style transfer). These are the tools a "re-write it in canonical handwriting" approach would use.
  - DiffusionPen: [PDF](https://arxiv.org/pdf/2409.06065) · [abs](https://arxiv.org/abs/2409.06065)
  - One-DM: [PDF](https://arxiv.org/pdf/2409.04004) · [abs](https://arxiv.org/abs/2409.04004)
  - DiffBrush (text lines): [PDF](https://arxiv.org/pdf/2508.03256) · [abs](https://arxiv.org/abs/2508.03256) · [ICCV 2025 supplementary](https://openaccess.thecvf.com/content/ICCV2025/supplemental/Dai_Beyond_Isolated_Words_ICCV_2025_supplemental.pdf)
  - Dual Orthogonal Guidance for diffusion HTG: [PDF](https://arxiv.org/pdf/2508.17017) · [abs](https://arxiv.org/abs/2508.17017)
  - Semi-supervised adaptation of diffusion HTG: [PDF](https://arxiv.org/pdf/2412.15853) · [abs](https://arxiv.org/abs/2412.15853)
  - SpiS-GAN (2026): [PDF](https://arxiv.org/pdf/2607.06949) · [abs](https://arxiv.org/abs/2607.06949)
- **Text-aware generative restoration and super-resolution.**
  - TeReDiff / TAIR (SA-Text benchmark, 100K scene images; ICLR 2026 per the project page) [abstract]: [PDF](https://arxiv.org/pdf/2506.09993) · [abs](https://arxiv.org/abs/2506.09993) · [project](https://cvlab-kaist.github.io/TAIR/)
  - UniT (DiT + VLM + text spotter, iterative): [PDF](https://arxiv.org/pdf/2512.08922) · [abs](https://arxiv.org/abs/2512.08922)
  - TextSR (multilingual OCR guidance): [PDF](https://arxiv.org/pdf/2505.23119) · [abs](https://arxiv.org/abs/2505.23119)
  - TEXTS-Diff: [PDF](https://arxiv.org/pdf/2601.17340) · [abs](https://arxiv.org/abs/2601.17340)
  - TADiSR: [PDF](https://arxiv.org/pdf/2506.04641) · [abs](https://arxiv.org/abs/2506.04641)
  - DiffTSR: [PDF](https://arxiv.org/pdf/2312.08886) · [abs](https://arxiv.org/abs/2312.08886)
  - TGSR: [PDF](https://arxiv.org/pdf/2610.14281) · [abs](https://arxiv.org/abs/2610.14281)
- **DocRevive** (Purkayastha, Banerjee, Lladós, Pal; v1 11 Apr 2026, v2 21 May 2026). It detects and recognises text, flags degraded regions with an occlusion detector, inpaints them, and then uses a diffusion module to re-insert text matching the original font, size and alignment. Released with OPRB (30,078 synthetic degraded document images) and a new metric (UCSM). The abstract page does not say whether it handles handwriting. [abstract] — [PDF](https://arxiv.org/pdf/2604.10077) · [abs](https://arxiv.org/abs/2604.10077)
- **Other 2026 document restorers** [snippet titles only; methods and metrics not checked]:
  - DocPure (prompt-free unified restoration: deblurring, denoising, deshadowing): [PDF](https://arxiv.org/pdf/2608.09536) · [abs](https://arxiv.org/abs/2608.09536)
  - DDVR-Net (restoration guided by visibility, for recognising historical documents): [PDF](https://arxiv.org/pdf/2610.16956) · [abs](https://arxiv.org/abs/2610.16956)

### Inferences
- Only the classical geometric operations and the discriminative enhancers keep the original strokes as the source of truth. They warp, filter or threshold pixels.
- Learned normalisers, HW2MP-GAN, styled generators and diffusion restorers synthesise new strokes. In those, what gets drawn depends on what the model *thinks* is written. That is the fidelity risk covered in Q3.

### Gaps
- I found no published system that renders *arbitrary* handwriting into a single canonical handwriting and then reports OCR gains on real (not synthetic) data. The closest are HW2MP-GAN (2019) and Pix2Pix normalisation (2024).
- I did not check which specific enhancement models were trained or evaluated on photographed student pages with shadows. DIBCO-style benchmarks are mostly scanned historical documents.

---

## Q2. Does a canonical version improve recognition (CER/WER) compared with reading the original?

### Takeaway
The evidence is thin, old or self-reported, and almost all of it comes from **classical HTR trained on IAM**, not from VLM readers:
- **Learned normalisation:** beats *heuristic* normalisation (IAM CER 5.7% vs 8.8%), with no un-normalised baseline reported.
- **Handwriting to print:** a +1.3% word-accuracy gain on IAM (2019).
- **Enhancement models:** large CER drops on synthetically degraded documents.

I found no independent replication, and no evidence of gains for modern VLM OCR on clean exam-style scans.

### Cited Findings
- **Pix2Pix learned normalisation (IAM test).**
  - Pix2Pix (λ=5000) + HTR: WER 18.1%, CER 5.7%.
  - Heuristic normalisation (Sueiras et al.) + the same HTR: WER 23.8%, CER 8.8%.
  - The paper reports no "no normalisation" baseline, no run-to-run variance and no significance tests. The authors call the result "preliminary".
  
  [full] — [Barreiro-Garrido et al. 2024 (PMC)](https://pmc.ncbi.nlm.nih.gov/articles/PMC11207351)
- **HW2MP-GAN (IAM).** It "improves handwritten recognition word accuracy by 1.3%" over baseline recognisers. On the image-translation task it beats baseline cGANs by about 30 FHD, 0.6 average Levenshtein distance and 39% word accuracy. Those two kinds of comparison are different and should not be merged. A snippet suggests the best recogniser uses *both* the original and the generated image, which would make canonicalisation complementary rather than a replacement. [abstract; dual-input detail snippet only] — [PDF](https://arxiv.org/pdf/1910.05425) · [abs](https://arxiv.org/abs/1910.05425)
- **DE-GAN.** OCR CER fell from 0.37 on degraded documents to 0.01 on enhanced ones. Self-reported, probably on synthetically degraded printed text. [snippet] — [PDF](https://arxiv.org/pdf/2010.08764) · [abs](https://arxiv.org/abs/2010.08764)
- **DocDiff deblurring.** OCR CER after enhancement was DE-GAN 13.7%, DE-GAN with HRR 7.6%, and DocDiff 4.4%. On H-DIBCO 2018, DocDiff F-measure was 88.11 vs DE-GAN 77.59, but the authors concede DocDiff is not state of the art on H-DIBCO 2018. [snippet] — [PDF](https://arxiv.org/pdf/2305.03892) · [abs](https://arxiv.org/abs/2305.03892)
- **NAF-DPM.** Claims to halve OCR CER compared with DocDiff and to set a new state of the art on DIBCO 2019. [snippet] — [PDF](https://arxiv.org/pdf/2404.05669) · [abs](https://arxiv.org/abs/2404.05669)
- **Recognition-aware diffusion enhancement (2026).** Reports better word recognition rates on restored handwritten documents. No numbers were seen. [snippet] — [Springer](https://link.springer.com/article/10.1007/s11042-026-21772-y)
- **Enhance to Read Better.** Reports better readability on degraded Arabic and Latin handwriting. The abstract gives no CER/WER numbers. [abstract] — [abs](https://arxiv.org/abs/2105.12710)
- **Text super-resolution (scene text, not handwriting).** On Real-Text (Table 2 of TGSR; OCR end-to-end precision/recall/F1, %):

  | Method | Precision | Recall | F1 |
  |---|---|---|---|
  | Bicubic input | 68.84 | 22.13 | 33.50 |
  | StableSR | 58.10 | 36.30 | 44.68 |
  | PASD | 59.81 | 39.90 | 47.87 |
  | DiT4SR | 53.99 | 43.35 | 48.09 |
  | SUPIR | 44.94 | 36.56 | 40.32 |
  | TeReDiff | 53.24 | 42.43 | 47.23 |
  | TeReDiff + TGSR | 70.92 | 42.16 | 52.89 |

  Restoration raises F1 on *low-resolution* inputs, but every diffusion super-resolver except the TGSR-gated one has **lower precision than the unrestored input**. [full, Table 2] — Hu et al., "TGSR: Text-Grounded Diffusion for Faithful Image Super-Resolution", 9 Oct 2026 — [PDF](https://arxiv.org/pdf/2610.14281) · [abs](https://arxiv.org/abs/2610.14281)
- **TEXTS-Diff.** OCR-A 0.4631 on Real-CE vs StableSR 0.3938 (+17.6%). [snippet] — [PDF](https://arxiv.org/pdf/2601.17340) · [abs](https://arxiv.org/abs/2601.17340)
- **Classical preprocessing on fine-tuned lightweight VLM OCR.** Classical image preprocessing had a "mixed, model- and dataset-dependent effect". It was clearly harmful in several pairings: Phi-3.5-Vision on one dataset, and Gemma-3-4B and Qwen2.5-VL-7B on two datasets. The preprocessing steps used, and whether any data was handwritten, were not checked (the PDF did not parse). [snippet] — Basu Bir, Christlein, Maier, Zinnen, "From Pixels to Structure: Lightweight Vision-Language Models for Document OCR and Structured JSON Extraction", 2026 — [PDF](https://arxiv.org/pdf/2610.11818) · [abs](https://arxiv.org/abs/2610.11818)
- **Binarisation for classical OCR (older, non-handwriting).**
  - Typewritten cultural documents: "no significant improvements" in OCR from binarisation. [snippet] — [ACM DL](https://dl.acm.org/doi/10.1145/3606705)
  - IC-label OCR: removing binarisation caused a drop of about 40%, so binarisation helped there. [snippet] — [MDPI Electronics 12(11):2449](https://www.mdpi.com/2079-9292/12/11/2449)
  
  Whether binarisation helps depends on the task and engine.
- **Fine-tuned VLM OCR (Manchu).** Results were "noticeably sensitive to deviations from its standardized preprocessing workflow". This shows sensitivity to mismatch between training and test preprocessing; it is not evidence that preprocessing helps. [snippet] — [PDF](https://arxiv.org/pdf/2507.06761) · [abs](https://arxiv.org/abs/2507.06761)

### Inferences
- The documented gains come from (a) degraded inputs (blur, low resolution, stains) and (b) recognisers trained to match the preprocessing. Neither describes a strong zero-shot VLM reading reasonably clean scans.
- That fits the user's own result: contrast and zoom gave no gain, and binarisation made things worse. VLMs are trained on natural RGB images, so binarisation removes grayscale stroke cues and creates a distribution shift.
- The TGSR table is the clearest warning. Restoration recovers *more* text (recall up) but makes *more wrong* text (precision down). For grading, a wrong reading that looks confident is worse than a missing one.

### Gaps
- I found no study that measures CER for a frontier VLM (GPT, Gemini, Claude, Qwen-VL) on handwritten pages before and after canonicalisation or generative restoration.
- I found no independent replication of any of the self-reported enhancement-to-OCR gains.
- The DE-GAN, DocDiff and NAF-DPM CER figures were not checked in the PDFs (snippet level only).

---

## Q3. Evidence of fidelity loss: hallucinated characters, changed words, missing characters

### Takeaway
There is direct, quantified evidence that generative restoration and handwriting generators produce text that "looks plausible but reads wrong":
- In one audit, **76.71%** of text crops restored by a diffusion super-resolver (PASD) were labelled hallucinated.
- Diffusion handwriting generators measurably drop or swap characters. HTR-trained-on-generated CER on IAM ranges from 8.6% to 54.8% depending on the model.

Image-quality metrics such as FID, PSNR and SSIM do not capture content errors. HTR-based CER is the standard proxy for content preservation.

### Cited Findings
- **Text-image hallucination.** Diffusion restorers "frequently generat[e] plausible but incorrect text-like patterns" in degraded text regions; the authors name this "text-image hallucination". [abstract] — Min et al., TAIR/TeReDiff — [PDF](https://arxiv.org/pdf/2506.09993) · [abs](https://arxiv.org/abs/2506.09993)
- **Quantified hallucination rate.**
  - "diffusion-based SR models often generate text that does not exist in the ground truth image."
  - "hallucinated text is, by construction, text that looks plausible but reads wrong."
  - In their audit, 208,058 of 271,226 cropped text regions (76.71%) restored by PASD were labelled hallucinated.
  - A VLM (Qwen2.5-VL-72B) correctly read 85.3% of the disputed crops vs 14.6% for PaddleOCRv5. Model choice changes how faithfulness gets judged.
  
  [full] — [TGSR, arXiv 2610.14281](https://arxiv.org/pdf/2610.14281)
- **OCR-guided restoration compounds errors.** If the guiding OCR misreads a blurred character, the super-resolver renders the *wrong character clearly*. OCR on low-resolution input is itself unreliable. [snippet] — TextSR — [PDF](https://arxiv.org/pdf/2505.23119) · [abs](https://arxiv.org/abs/2505.23119). The same snippet reports TextVQA OCR accuracy of 40.6% for bicubic, 35.6% for StableSR and 34.6% for SUPIR: generic diffusion super-resolution was *less* legible than plain upsampling. These are snippet figures; the PDF exceeded the fetch size limit.
- **UniT.** Claims fewer hallucinations through iterative OCR feedback from a VLM and a text spotter. This is self-reported and does not claim zero hallucinations. [snippet] — [PDF](https://arxiv.org/pdf/2512.08922) · [abs](https://arxiv.org/abs/2512.08922)
- **Diffusion handwriting generators drop or alter characters** (DiffBrush paper, Aug 2025):
  - "One-DM occasionally generates text lines with missing or incorrect characters."
  - DiffusionPen "struggles to ensure the content readability".
  - Figure 6 marks "missing characters or structural errors" across methods.
  - Ablations show "word repetitions and shifts" and an "incorrect repetitive word".
  
  Content-preservation metric (IAM text lines; DCER = CER of an HTR trained on generated lines and tested on real lines):

  | Method | DCER | DWER | HWD | FID |
  |---|---|---|---|---|
  | VATr | 28.80 | 71.77 | 1.87 | 12.51 |
  | DiffusionPen | 54.75 | 84.70 | 1.72 | 10.24 |
  | One-DM | 20.91 | 54.27 | 1.80 | 10.60 |
  | DiffBrush | 8.59 | 28.60 | 1.41 | 8.69 |

  [full] — Dai et al., "Beyond Isolated Words: Diffusion Brush for Handwritten Text-Line Generation" (ICCV 2025 supplementary on CVF) — [PDF](https://arxiv.org/pdf/2508.03256) · [abs](https://arxiv.org/abs/2508.03256)
- **FID and image metrics can disagree with content.** DiffusionPen has the second-best FID (10.24) but the worst DCER (54.75) in the table above. [full; inference drawn from that table] — [DiffBrush](https://arxiv.org/pdf/2508.03256)
  - DiffusionPen's own paper reports a much better HTR CER (about 6.94 vs 21.74 for VATr) under its own word-level protocol. [snippet] — [PDF](https://arxiv.org/pdf/2409.06065) · [abs](https://arxiv.org/abs/2409.06065)
  - **Conflict:** the DiffusionPen and DiffBrush numbers disagree. Results depend heavily on the evaluation protocol (word vs line level, training regime), and self-reported results favour each paper's own method.
- **FID is a poor content metric for handwriting.** FID is computed with features trained on natural images and "the correctness of the content is not considered". The field therefore uses HTR-based CER, either by training on generated data or by reading generated data with a fixed HTR. [snippet] — One-DM — [PDF](https://arxiv.org/pdf/2409.04004) · [abs](https://arxiv.org/abs/2409.04004)
- **Spelling errors (independent comparison).** A 2026 paper by a different group reports that One-DM produces "severe spelling errors", for example scrambling characters in "Imagination", and that DiffusionPen shows "noticeable ink bleeding". [snippet] — SpiS-GAN — [PDF](https://arxiv.org/pdf/2607.06949) · [abs](https://arxiv.org/abs/2607.06949)
- **Over-smoothing by enhancement.** DocDiff's authors note that DE-GAN outputs score higher on PSNR/SSIM, but "the character pixel-level edges are notably blurred, causing difficulty in reading for humans and recognition for OCR systems". [snippet] — [DocDiff](https://arxiv.org/pdf/2305.03892)
- **Pix2Pix normaliser.** Fidelity was measured only at image level (DPP 0.042, SSIM 0.740 against heuristic outputs on IAM), not as character content errors. Performance "drops significantly" when the input text size differs noticeably. [full] — [Barreiro-Garrido et al. 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11207351)

### Inferences
- No published method guarantees content preservation. Even the best generator (DiffBrush) yields an HTR CER of about 8.6% on its own output. Restorers re-draw characters from a language-and-shape prior.
- **Exam-specific risks** (inferred; not directly measured in the literature):
  - misspellings "corrected" toward common words;
  - struck-through or overwritten text dropped or re-inked;
  - digits and units changed (for example 1↔7, 0↔6);
  - ambiguous answers "resolved".
  
  All of these follow from the mechanism (prior-driven re-synthesis guided by a possibly wrong OCR) documented in TAIR, TGSR and TextSR.
- A canonicalised image is a derived artefact. Grading from it would mean grading the model's reading of the script, rendered to look authoritative, while losing the visual signs of uncertainty a human checker would see.

### Gaps
- I found no paper that specifically measures preservation of misspellings, strike-throughs, insertions (carets) or digits through generative restoration.
- I found no metric designed for "semantic edits introduced". UCSM in DocRevive measures similarity to ground-truth text, not edits, and was not checked in detail.

---

## Q4. Classical normalisation (slant, slope, size) on modern HTR and VLM OCR

### Takeaway
On IAM with deep CNN/RNN HTR, normalisation gives roughly a 1–1.5 point CER gain. The gain is larger on strongly slanted historical script (Osborne), and data augmentation gives a similar gain on its own. I found no evidence on zero-shot VLM OCR.

### Cited Findings
- **Deep HTR thesis (IAM).**
  - Normalisation without augmentation improved CER by 1.5 points.
  - Augmentation without normalisation improved CER by 1.7 points and WER by 4.2 points.
  - Normalisation mattered more on the strongly slanted Osborne historical set.
  - "Normalisation" there also includes ascender/descender correction, not just deslanting.
  
  [snippet] — [arXiv 2112.13328](https://arxiv.org/pdf/2112.13328) · [abs](https://arxiv.org/abs/2112.13328)
- **Slant correction (secondary report).** A CER gain of about 0.94–1.3% from slant correction on IAM and RIMES, attributed to a cited paper that I did not check. [snippet, secondary] — [same thesis](https://arxiv.org/pdf/2112.13328)
- **ASR-style OCR paper.** Deslanting/deskewing together with bounding-box expansion and random scaling gave about 7–12% relative improvement, with deslanting not isolated. Deslanting test images alone also helped on IAM, but no number was given in the snippet. [snippet] — [Using ASR Methods for OCR (academia.edu)](https://www.academia.edu/95765631/Using_ASR_Methods_for_OCR)
- **Lexicon + depthwise-separable-convolution HTR.** Applies slant and slope removal and reaches 3.84% CER on IAM; no with/without ablation was seen. [snippet] — [PDF](https://arxiv.org/pdf/2207.04651) · [abs](https://arxiv.org/abs/2207.04651)
- **Normalisation in common practice.** It remains a standard HTR step. [full] — [Barreiro-Garrido et al. 2024](https://pmc.ncbi.nlm.nih.gov/articles/PMC11207351)

### Inferences
- Geometric normalisation does not invent content, so its fidelity risk is low. Its benefit for modern models trained with augmentation is small.
- For VLMs, which see diverse handwriting in pre-training, the expected gain is smaller still. This is consistent with the user's null result for contrast and zoom.
- Deskewing whole photographed pages or rotating crops is the low-risk member of this family.

### Gaps
- I found no controlled study of slant, slope or size normalisation feeding a zero-shot VLM.
- The TrOCR medieval ablation (arXiv [2606.24302](https://arxiv.org/abs/2606.24302)) appeared in search results but was not checked for preprocessing ablations.

---

## Q5. Very recent (2025–2026) inventions and what they claim to prove

### Takeaway
The 2025–2026 work treats hallucination as the central problem. It adds OCR or VLM feedback (TeReDiff, UniT, TextSR), or restricts generation to regions where the text can be reliably recovered (TGSR). These papers report better OCR F1 or accuracy on scene-text benchmarks, all self-reported. Handwriting-specific restoration with HTR guidance exists (2026 MTAP), but I found no faithfulness guarantee and no exam-like evaluation.

### Cited Findings
- **TeReDiff** (Jun 2025; ICLR 2026 per the project page). Joint text-spotting with diffusion restoration; claims it "consistently outperforms" restorers on SA-Text, with significant gains in recognition. Scene text only. [abstract] — [PDF](https://arxiv.org/pdf/2506.09993) · [project](https://cvlab-kaist.github.io/TAIR/)
- **UniT** (Dec 2025). DiT + VLM + text-spotting module; intermediate OCR at each denoising step guides the VLM. Claims fewer hallucinations and state-of-the-art end-to-end F1 on SA-Text and Real-Text. [snippet] — [PDF](https://arxiv.org/pdf/2512.08922)
- **TGSR** (Oct 2026). Constrains only the hallucinated text regions with a reference from a non-generative super-resolver. Raises TeReDiff OCR precision from 53.24 to 70.92 and F1 from 47.23 to 52.89 on Real-Text, with recall flat (42.43 → 42.16). [full] — [PDF](https://arxiv.org/pdf/2610.14281)
- **TextSR** (May 2025). Diffusion super-resolution with multilingual OCR guidance. [snippet] — [PDF](https://arxiv.org/pdf/2505.23119)
- **TEXTS-Diff** (Jan 2026). One-step diffusion text super-resolution, claims hallucination suppression, OCR-A 0.4631 on Real-CE. [snippet] — [PDF](https://arxiv.org/pdf/2601.17340)
- **TADiSR** (Jun 2025). Text-aware diffusion super-resolution with joint segmentation decoders; shows qualitative handwritten examples only, with no handwriting CER. [snippet] — [PDF](https://arxiv.org/pdf/2506.04641)
- **DocRevive** (Apr/May 2026). Text detection → occlusion detection → inpainting → diffusion re-insertion of text in the original font. It deliberately *writes new text into documents*, which is the opposite of what exam grading needs. No CER or hallucination metric on the abstract page. [abstract] — [PDF](https://arxiv.org/pdf/2604.10077)
- **Recognition-aware diffusion enhancement of handwritten documents** (MTAP 2026). HTR-guided diffusion; reports better word recognition. [snippet] — [Springer](https://link.springer.com/article/10.1007/s11042-026-21772-y)
- **Palimpsest under-text extraction** with diffusion + language-guided HTR (Oct 2026). Uses a generative text model, so its output depends on the language prior. [snippet, title/summary only] — [PDF](https://arxiv.org/pdf/2610.24060) · [abs](https://arxiv.org/abs/2610.24060)
- **Handwriting trajectory recovery with diffusion models** (2026). Recovers the pen trajectory from an image, a possible route to normalising strokes. [snippet, title only] — [arXiv 2607.03422](https://arxiv.org/abs/2607.03422)
- **Diffusion handwritten-text generators, 2025–2026** (DiffBrush, Dual Orthogonal Guidance, SpiS-GAN). The proof they offer is HTR-CER on generated data plus HWD/FID. None claims zero content errors (see Q3). — [DiffBrush](https://arxiv.org/pdf/2508.03256), [DOG](https://arxiv.org/pdf/2508.17017), [SpiS-GAN](https://arxiv.org/pdf/2607.06949)

### Inferences
- The "state of the art" fix for hallucination is to feed an OCR or VLM reading back into the generator. That makes the canonical image a *rendering of a recogniser's output*. The final OCR is then circular: it largely re-reads what the guiding recogniser already decided, and can be no more faithful than reading the original with that recogniser directly.
- **Overall for Strategy 1 in exam grading:**
  - Low-risk geometric steps (deskew, crop, rotation, maybe mild illumination flattening) are defensible but add little for a VLM.
  - Generative canonicalisation has documented, quantified hallucination and character-dropping. It has no faithfulness guarantee, and its OCR gains are shown mostly on degraded scene text or synthetic degradations, not on reasonably captured handwriting.
  - It should not be the source of truth for grading. At most it could be a secondary view, with any reading cross-checked against the original image.

### Gaps
- I found no 2025–2026 paper that turns handwriting into typed text *as an image* for OCR and reports a faithfulness audit on real handwriting.
- I found no study of these restorers on student or exam handwriting, on mathematical notation, or on crossed-out content.
- The quantitative results of DDVR-Net, DocPure and the MTAP 2026 paper were not checked.
