# Strategy 2: Optimising the Pipeline Around the Reader (capture, dewarping, preprocessing, layout, segmentation, strike-through)

Scope: everything except model choice and spelling/faithfulness. Context: phone-photographed or scanned handwritten student exam booklets (ruled paper, blue/black pen), self-hosted, modest GPUs. Research date 2026-11-23. Where a figure comes only from an abstract or search snippet, it is marked **[abstract only]** or **[snippet only]**. "Read in full text" means the arXiv HTML was read for this session.

Local test results referred to below, as supplied by the user: contrast and zoom gave no gain; binarisation made the VLM reader worse; accurate (manual) line cutting raised VLM character accuracy from 87.6% to 92.9%; an automatic line cutter failed badly.

---

## Q1. Document image quality assessment (DIQA): can capture quality be scored automatically, and does rejecting or re-capturing bad scans improve OCR?

### Takeaway
Automatic document quality scoring exists and has benchmarks. These include SmartDoc-QA, where OCR accuracy is the quality label, DIQA-5000/DocIQ, and Q-Doc for MLLM-based rating. I found no published study that measures the end-to-end OCR gain from a reject-and-recapture loop. The gain has to be inferred from DIQA's correlation with OCR accuracy, or measured locally.

### Cited Findings
- SmartDoc-QA (L3i, La Rochelle; ICDAR 2015) is a public dataset of smartphone-captured document images with single and multiple distortions: lighting, blur and perspective angle. Each image comes with transcriptions, OCR results and capture parameters, which makes it suitable for predicting OCR accuracy from image quality. — [HAL record](https://hal.archives-ouvertes.fr/hal-01319900); data at [Zenodo 5293201](https://zenodo.org/records/5293201) (~13.7 GB) **[snippet only]**
- Sources give different SmartDoc-QA sizes. Q-Doc describes 30 documents in 3 categories (modern, historical administrative letters, receipts). DocIQ reports 2,130 images after cleaning, against 4,260 cited elsewhere. — [Q-Doc PDF](https://arxiv.org/pdf/2511.11410) / [abs](https://arxiv.org/abs/2511.11410); [DocIQ PDF](https://arxiv.org/pdf/2509.17012) / [abs](https://arxiv.org/abs/2509.17012) **[snippet only]**
- DocIQ (Ma et al., Sep 2025) introduces DIQA-5000: 5,000 images made by applying several enhancement methods to 500 real distorted images. Each image has 15 subjective ratings on overall quality, sharpness and colour fidelity. The model is a no-reference, layout-feature-based network that runs at reduced resolution. The authors report that it outperforms general-purpose IQA models (the MANIQA/MUSIQ family) on DIQA-5000 and on an OCR-accuracy-oriented document dataset. — [PDF](https://arxiv.org/pdf/2509.17012) / [abs](https://arxiv.org/abs/2509.17012) **[abstract only; PLCC/SRCC values not retrieved]**
- Q-Doc (Nov 2025) benchmarks MLLMs as document quality raters. It compares coarse MLLM quality ratings with SmartDoc-QA annotations using correlation scores. — [PDF](https://arxiv.org/pdf/2511.11410) / [abs](https://arxiv.org/abs/2511.11410) **[snippet only]**

### Inferences
- A cheap capture gate is feasible: blur via Laplacian variance, exposure and shadow via histogram or background-uniformity checks, plus a learned DIQA score. Because SmartDoc-QA uses OCR accuracy as its label, a gate can be calibrated to the reader's own error rate rather than to human aesthetic ratings. For a VLM reader, the gate threshold should be fitted on local data (gate score against CER).
- MANIQA/MUSIQ are trained on natural-image aesthetics. DocIQ's claim that a document-specific model beats them suggests not relying on generic IQA scores for documents.

### Gaps
- I found no study that quantifies the OCR or HTR accuracy gain from rejecting and re-capturing low-quality phone photos, and none for handwriting or VLM readers.
- DocIQ PLCC/SRCC numbers and the distortion list were not retrieved; the full PDF is needed.

---

## Q2. Shadow and illumination correction, and dewarping: reported OCR CER/ED improvements

### Takeaway
On the DocUNet benchmark, which is printed text read by an off-the-shelf OCR engine, dewarping roughly reduces CER from 0.595 on the distorted input to about 0.37–0.44 with modern methods. The strongest methods are DocGeoNet at 0.367, DvD at 0.366 and UVDoc at 0.384. Shadow-removal papers (BEDSR-Net, SD7K/FSENet) report image metrics, not OCR metrics. None of this evidence covers handwriting or VLM readers.

### Cited Findings
- DvD's Table 2 reports DocUNet benchmark results, read in full text. ED and CER come from "an off-the-shelf OCR engine" that is not named:

  | Method | MS-SSIM | LD | ED | CER |
  |---|---|---|---|---|
  | Distorted input | 0.246 | 20.51 | 1819.16 | 0.595 |
  | DewarpNet | 0.472 | 8.41 | 1158.66 | 0.441 |
  | DocTr | 0.511 | 7.77 | 1093.66 | 0.403 |
  | DocGeoNet | 0.504 | 7.69 | 993.08 | 0.367 |
  | UVDoc (trained on Doc3D+UVDoc) | 0.544 | 6.83 | 1026.91 | 0.384 |
  | DvD | 0.549 | 6.61 | 928.94 | 0.366 |

  — [DvD PDF](https://arxiv.org/pdf/2505.21975) / [abs](https://arxiv.org/abs/2505.21975)
- DocUNet has 130 real photos, and 50 of them have text labels for OCR evaluation. CER is (s+i+d)/N over the Levenshtein alignment. — [DvD HTML](https://arxiv.org/html/2505.21975v2) **[snippet only]**
- DvD also releases AnyPhotoDoc6300: 6,300 real photo pairs annotated by layout (8 categories), lighting (3 conditions) and capture angle (2 angles), covering curves, folds and crumples. — [DvD PDF](https://arxiv.org/pdf/2505.21975)
- UVDoc (neural grid-based unwarping) reports state-of-the-art MS-SSIM, LD, AD and ED on DocUNet with the second-best CER, and near-SOTA OCR on its own UVDoc benchmark. — [UVDoc PDF](https://arxiv.org/pdf/2302.02887) / [abs](https://arxiv.org/abs/2302.02887) **[snippet only]**
- D2Dewarp claims 3.2% better CER and 5.1% better ED than DocTLNet on DocUNet. MataDoc claims a 2.01% / 2.84% relative CER gain over DocTr. — [D2Dewarp PDF](https://arxiv.org/pdf/2507.08492); [MataDoc PDF](https://arxiv.org/pdf/2307.12571) **[snippet only]**
- The DocReal (WACV 2024) supplement says prior SOTA methods (DocTr, DocGeoNet, DocTr++) still suffer from residual background and reduced readability. — [DocReal supplement PDF](https://openaccess.thecvf.com/content/WACV2024/supplemental/Yu_DocReal_Robust_Document_WACV_2024_supplemental.pdf) **[snippet only]**
- TeleOCR (Aug 2026) argues that decoupled VLM pipelines depend on layout analysis, so geometric distortion in camera-captured pages compounds errors. It adds "deformation-aware learning" inside the VLM instead of a separate dewarper. It reports 96.87 on OmniDocBench v1.6, 88.53 on Wild-OmniDocBench and 78.41 on PureDocBench. — [PDF](https://arxiv.org/pdf/2608.12898) / [abs](https://arxiv.org/abs/2608.12898) **[abstract only; no ablation isolating preprocessing retrieved]**
- SD7K / FSENet (Li et al., ICCV 2023) is a dataset of over 7,000 high-resolution real-world triplets of shadowed, shadow-free and mask images under varied lighting. FSENet is a frequency-decoupled shadow eraser, and the authors report it performs favourably against SOTA. The supplement says BEDSR-Net gives blurry high-resolution results. — [PDF](https://arxiv.org/pdf/2308.14221) / [abs](https://arxiv.org/abs/2308.14221); [ICCV supplement](https://openaccess.thecvf.com/content/ICCV2023/supplemental/Li_High-Resolution_Document_Shadow_ICCV_2023_supplemental.pdf) **[snippet only]**
- BEDSR-Net (Lin, Chen, Chuang, CVPR 2020) was the first deep document shadow-removal network. BE-Net estimates the global background colour and SR-Net removes the shadow. It struggles when there is no single dominant background colour. — [author PDF](https://www.csie.ntu.edu.tw/~cyy/publications/papers/Lin2020BAD.pdf) **[snippet only]**
- A 2025 contrast-based shadow removal paper names OCR as a downstream motivation. — [arXiv HTML 2504.00385](https://arxiv.org/html/2504.00385v1) / [PDF](https://arxiv.org/pdf/2504.00385) **[snippet only]**

### Inferences
- Exam booklets photographed flat usually have mild curl at the spine and perspective distortion, not crumples. Perspective correction (4-corner) plus a lightweight dewarper (UVDoc is small) captures most of the gain. The roughly 20–35% relative CER reduction on DocUNet comes from heavily warped printed pages, so expect much less on flat-ish exam pages.
- Shadow removal has no OCR-measured evidence. Given the Arabic VLM result in Q3, where appearance-altering operations hurt, shadow and illumination correction should be A/B tested on the VLM, not assumed beneficial.

### Gaps
- No DocTr++ CER/ED figures were retrieved; DocTr++ was absent from DvD's DocUNet table. DIR300 numbers (in DvD Appendix C) were not retrieved.
- No paper found measures dewarping or shadow-removal gains for handwriting or for VLM readers.
- Licences of the DocTr, DocTr++, UVDoc and FSENet code were not checked.

---

## Q3. Effect of preprocessing (binarisation, CLAHE, denoising, sharpening) on VLM/LLM-based OCR

### Takeaway
The best controlled evidence, from the Arabic manuscript cross-dataset study, matches the user's local test. For a VLM (Qwen2.5-VL-7B), binarisation, CLAHE, denoising and combined pipelines all increased CER. Only sharpening helped, by 4.5% relative. Classical restoration helps classical OCR on degraded print (PreP-OCR), but that does not transfer to VLM readers.

### Cited Findings
- "When Do VLMs Help Arabic Manuscript OCR? A Cross-Dataset Study" (Farazi et al., Aug 2026), Table 14, read in full text. Qwen2.5-VL-7B on Muharaf handwritten line images, CER%: raw 70.4; sharpen **67.2 (−4.5% rel.)**; CLAHE 71.3 (+1.3%); full pipeline 72.3 (+2.7%); denoise 72.4 (+2.8%); **binarised 72.8 (+3.4%)**; contrast+sharpen 74.8 (+6.3%); denoise+contrast 75.0 (+6.5%). Sharpening on Tesseract gave 69.5% against a raw 69.2%. The authors attribute the losses to the removal of dots, diacritics and thin strokes; this is their interpretation, not something they tested. — [PDF](https://arxiv.org/pdf/2608.22366) / [abs](https://arxiv.org/abs/2608.22366)
- The same paper, Table 15, shows generation budget as a hidden pipeline variable. On SARD, Qwen CER was 36.3% with 512 max tokens and 3.8% with 2,048. Tesseract→Qwen correction went from 36.7% to 2.6%. — [PDF](https://arxiv.org/pdf/2608.22366)
- On realistic student handwriting (Students Essays, 200 essays, Table 17), the VLMs had median CER around 56%, but about 28% of outputs were catastrophic repetition loops (CER >200%). Setting `no_repeat_ngram_size=4` on the failed cases fixed 51/56 (Qwen) and 50/55 (Fanar-2) failures. Corpus CER fell from 199.0% to 66.6% (Qwen) and from 183.3% to 66.9% (Fanar-2). An OCR-prior corrector (Tesseract→VLM) made things worse on student handwriting: median 86.7–90.9% against 55.8–56.7% for the VLM alone. — [PDF](https://arxiv.org/pdf/2608.22366)
- PreP-OCR (Guan et al., May 2025) combines a synthetic-trained image restoration model with ByT5 post-OCR correction. On 13,831 real historical printed pages in English, French and Spanish it cut CER by 63.9–70.3% against OCR on raw images. This applies to classical OCR on degraded print, not to VLMs or handwriting. — [PDF](https://arxiv.org/pdf/2505.20429) / [abs](https://arxiv.org/abs/2505.20429) **[abstract only]**
- TeleOCR moves geometric robustness into the VLM ("deformation-aware learning") instead of preprocessing. — [PDF](https://arxiv.org/pdf/2608.12898) / [abs](https://arxiv.org/abs/2608.12898) **[abstract only]**

### Inferences
- Preprocessing should be geometry-only (crop, deskew, perspective/dewarp, resolution) plus at most mild sharpening for VLM readers. Photometric "clean-up" (binarise, CLAHE, denoise) is likely harmful because VLMs are pretrained on natural colour images and lose stroke cues. This matches the local result that binarisation was worse and contrast gave no gain.
- Decoding settings (max tokens, repetition penalty or n-gram blocking) and loop detection belong in Strategy 2. They had larger measured effects than any image operation in the Arabic study.

### Gaps
- No English or Latin-script handwriting study isolates preprocessing effects on VLMs. The Arabic study uses one 7B model on one line-level dataset.
- PreP-OCR's restoration-only ablation (without ByT5) was not retrieved.

---

## Q4. Layout analysis, line and word segmentation, and line-level vs page-level reading

### Takeaway
Layout detectors are mature and fast for printed documents, but they are not trained for handwritten answer regions. Line segmentation is the fragile step, which matches the local finding that an automatic cutter failed badly. The evidence on line-level vs page-level reading is mixed. Paragraph-level HTR can match or beat line-level (VAN). In the Arabic study VLMs did better on page images, but that comparison is confounded. The local result (87.6% → 92.9% with accurate lines) shows that good lines help, but only if segmentation is accurate.

### Cited Findings
- PP-DocLayout (Sun et al., Mar 2025) detects 23 layout classes. The L model (RT-DETR-L) reaches 90.4% mAP@0.5 at 13.4 ms/page on a T4. The M model reaches 75.2% mAP@0.5 at 12.7 ms. The S model runs at 8.1 ms on a T4 and 14.5 ms on CPU. Code is in PaddleX. The paper is CC BY 4.0; PaddleX/PaddleOCR are Apache-2.0 per their repos, which were not re-checked this session. — [PDF](https://arxiv.org/pdf/2503.17213) / [abs](https://arxiv.org/abs/2503.17213) **[abstract only]**
- DocLayout-YOLO's repository is AGPL-3.0, and no separate weights licence is stated. That is a copyleft concern for a networked service. — [GitHub](https://github.com/opendatalab/DocLayout-YOLO)
- Kraken is Apache-2.0 and provides a trainable baseline segmenter (`-bl`) for handwritten and historical pages. — [GitHub](https://github.com/mittagessen/kraken)
- ARU-Net (Grüning et al., 2018) does baseline detection for historical handwriting. On the cBAD ICDAR2017 complex track it raised F-value from 0.859 to 0.922, and it is open source. — [PDF](https://arxiv.org/pdf/1802.03345) / [abs](https://arxiv.org/abs/1802.03345) **[snippet only]**
- cBAD ICDAR2017 has 2,035 page images from 9 archives. Track B includes tables, multi-column and rotated lines. The metric is baseline detection, not polygons. — [cBAD PDF](https://arxiv.org/pdf/1705.03311) / [abs](https://arxiv.org/abs/1705.03311) **[snippet only]**
- dhSegment is a generic deep-learning approach to document segmentation, covering pages, baselines and regions. — [PDF](https://arxiv.org/pdf/1804.10371) / [abs](https://arxiv.org/abs/1804.10371) **[snippet only]**
- Line-level vs paragraph-level HTR (VAN, Coquenet et al.): on IAM, paragraph-level CER was 4.54% against 4.97% at line level. On RIMES, paragraph-level CER was 2.15%. The follow-up DAN notes that paragraph CER includes line-break characters. — [VAN PDF](https://arxiv.org/pdf/2012.03868) / [abs](https://arxiv.org/abs/2012.03868); [DAN PDF](https://arxiv.org/pdf/2209.15362) **[snippet only]**
- In the Arabic VLM study (Table 5, read in full text), VLMs were close to Tesseract on line-level Muharaf but better on page-level Madinah. Qwen CER was 70.4 on lines against 40.7 on pages, and Tesseract was 69.2 against 51.0. The authors note that the datasets differ in content, quality and annotation unit, so page context is not isolated, and Madinah has only 40 pages. — [PDF](https://arxiv.org/pdf/2608.22366)
- Crosilla et al. (2025) benchmark MLLMs against Transkribus on modern and historical handwriting in EN, FR, DE and IT. Claude 3.5 Sonnet was best zero-shot, and MLLMs did very well on modern handwriting. Neither MLLMs nor Transkribus had a consistent advantage, and self-correction was limited. — [PDF](https://arxiv.org/pdf/2503.15195) / [abs](https://arxiv.org/abs/2503.15195) **[abstract only; line vs page numbers not retrieved]**
- CHURRO (EMNLP 2025) argues the field is moving to direct page-level recognition instead of box-detection pipelines. The 3B model scored 70.1% accuracy on handwritten text (an accuracy metric, not CER). — [PDF](https://arxiv.org/pdf/2509.19768) / [ACL PDF](https://aclanthology.org/anthology-files/pdf/emnlp/2025.emnlp-main.1763.pdf) **[snippet only]**

### Inferences
- For exam booklets, a robust route is region-level reading. Detect answer regions or question-number anchors (template or ruled-paper aware), then give the VLM region crops. Cutting into lines should happen only where it is reliable, for example by projecting onto ruled-line positions that are detected and then removed. The local 87.6% → 92.9% gain implies lines are worth it when they are accurate. A failed cutter is worse than none, so a fallback to region or page reading on low segmentation confidence is essential.
- For ruled paper, the printed rules give a strong segmentation prior (Hough or projection on rule lines). This may beat generic baseline detectors, which are trained on historical archives. That is an inference only; no paper on this was found.
- On licences, prefer Kraken (Apache-2.0) and PP-DocLayout/PaddleX (Apache-2.0, verify) over DocLayout-YOLO (AGPL-3.0) for self-hosting.

### Gaps
- No published controlled comparison of line-crop vs page input for the same modern English handwriting with the same VLM was found.
- No Kraken segmentation accuracy on modern ruled-paper handwriting was found.
- Word segmentation evidence was not gathered in this pass.
- LayoutParser was not reviewed in this pass.

---

## Q5. Strike-through and crossed-out text: detection, removal, datasets, accuracy, skip logic

### Takeaway
Strike-through handling is a small but established subfield. Paired image-to-image models remove strokes better than CycleGAN, reaching F1 of about 0.81 on genuine strikes. CRNNs trained with struck-out examples can tag struck words as a token (`#`) without hurting overall accuracy. Public datasets exist on Zenodo. No paper found addresses exam-grading skip logic.

### Cited Findings
- Heil, Vats, Hast, "Paired Image to Image Translation for Strikethrough Removal From Handwritten Words" (DAS 2022), read in full text. It tests 4 paired architectures against CycleGAN, with 7 stroke types: single, double, diagonal, cross, zigzag, wave and scratch. Datasets are IAM_synth (3,066 train / 273 val / 819 test), Dracula_real (126/126/378, a single writer with genuine strikes) and Dracula_synth. Results on genuine Dracula_real strikes, with the best model ("Generator") trained on aggregated Dracula_synth, were F1 0.8122 and RMSE 0.0592, against CycleGAN at F1 0.6788 and RMSE 0.1148. On IAM_synth→IAM_synth the scores were F1 0.9697 against 0.7981. The Generator has 1.35M parameters against CycleGAN's 8.2M. The paper uses F1 and RMSE on images; it does not report HTR CER. — [PDF](https://arxiv.org/pdf/2201.09633) / [abs](https://arxiv.org/abs/2201.09633)
- Datasets and code on Zenodo: IAM Strikethrough Database [10.5281/zenodo.4767095](https://doi.org/10.5281/zenodo.4767095); Single-Writer Strikethrough Dataset [10.5281/zenodo.4765063](https://doi.org/10.5281/zenodo.4765063); Dracula_synth [10.5281/zenodo.6406538](https://doi.org/10.5281/zenodo.6406538); code [10.5281/zenodo.6406284](https://doi.org/10.5281/zenodo.6406284). Licences are not stated in the paper. — [PDF](https://arxiv.org/pdf/2201.09633)
- An RMIT conference paper (2019) on CRNN HTR with struck-out text found that an IAM-trained CRNN's CER rose from 0.09 to 0.11 on lines containing struck-out words. Training with struck-out data let the model detect struck text well without hurting overall recognition. — [RMIT repository](https://research-repository.rmit.edu.au/articles/conference_contribution/A_deep_learning_approach_to_handwritten_text_recognition_in_the_presence_of_struck-out_text/27590553) **[snippet only]**
- The RMIT synthetic IAM cross-out dataset crosses out 30% of IAM training words with several stroke types and replaces crossed words with `#` in the transcripts. — [RMIT dataset](https://research-repository.rmit.edu.au/articles/dataset/Handwritten_synthetic_dataset_from_the_IAM/24309730); related thesis [RMIT thesis](https://research-repository.rmit.edu.au/articles/thesis/Off-line_handwritten_text_recognition_with_cross-outs_and_corrections_using_deep_learning/27599955) **[snippet only]**
- Earlier work: a CNN+SVM classifier separating normal from struck-out words (IJCNN 2017) — [UTS PDF](https://opus.lib.uts.edu.au/bitstream/10453/126461/4/bare_conf_IJCNN.pdf); and a GAN that both detects struck words and localises strokes, evaluated on IAM and real writing (ICDAR 2021 workshop) — [Springer](https://link.springer.com/doi/10.1007/978-3-030-86159-9_7) **[snippet only for both]**

### Inferences
- For grading, the faithful requirement is usually to detect and skip, not to restore: a crossed-out answer should not be marked. A two-stage approach fits this. First, a word or region strike classifier (trainable on the IAM Strikethrough / RMIT synthetic data) or a VLM prompt rule emits a `#`/`[struck]` token. Second, the grader ignores struck spans. For large crossed-out blocks (whole answers struck with a diagonal or "X"), region-level detection is likely more reliable than word-level detection.
- Restoration (Heil et al.) is useful mainly for audit, to show what was struck, and not for scoring.

### Gaps
- I found no paper on exam-script-specific strike handling or on policy for "skip struck answer".
- No accuracy numbers were found for VLMs detecting strike-through. Chaudhuri & Adak's work was not located in this pass. The Scribd-hosted claim of "25/480 struck words detected" has unclear provenance and is excluded.

---

## Q6. Reading order, marginalia, multi-region answer sheets

### Takeaway
Almost no direct evidence was gathered for handwritten exam layouts. The relevant finding is that decoupled pipelines propagate layout errors (TeleOCR), and that page-level readers avoid box-detection error at the cost of hallucination and repetition (TeleOCR, Arabic study).

### Cited Findings
- TeleOCR says decoupled VLM pipelines "depend heavily on layout analysis", so errors compound under distortion. End-to-end VLMs instead suffer redundancy, hallucination and weak structural reasoning at high resolution. — [PDF](https://arxiv.org/pdf/2608.12898) / [abs](https://arxiv.org/abs/2608.12898) **[abstract only]**
- The Arabic study proposes adaptive routing of pages by script, OCR-prior recoverability, length and failure-mode indicators. — [PDF](https://arxiv.org/pdf/2608.22366) / [abs](https://arxiv.org/abs/2608.22366)
- Multi-task handwritten document layout analysis (2018) is foundational work on regions and lines in handwriting. — [PDF](https://arxiv.org/pdf/1806.08852) / [abs](https://arxiv.org/abs/1806.08852) **[title from search only]**

### Inferences
- For answer booklets, deterministic structure (question numbers, printed headers, margins) can be exploited with anchor detection rather than generic layout models. Marginalia and arrows ("continued on p. 7") need explicit handling or human review flags.

### Gaps
- Reading-order models (for example LayoutReader) and marginalia detection in handwriting were not researched in this pass.
- No exam or answer-sheet layout dataset was found.
