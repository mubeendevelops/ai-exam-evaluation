# End-to-end systems and datasets for reading and grading handwritten exam answer sheets (fairness, human review, deployment lessons)

Scope note: covers 2024-2026 evidence. Unless marked otherwise, numbers were read from the arXiv HTML full text (via fetch) or the abstract page. "[snippet-only]" means the claim comes from a search-result snippet or secondary summary and was NOT verified in the primary full text. Context: an Indian institution digitising handwritten English answer booklets where nothing may be lost or altered.

## 1. Systems and results: what real exam/answer-sheet systems report

### Takeaway
Real-exam studies from 2024-2026 report high accuracy (95-98%+) only on narrow tasks: single-letter answer tables, rubric items in university maths, and binary physics items after cropping. On free-form handwriting the numbers are much weaker. Transcription errors for mixed maths and text run around 12-20% of scripts. Grade-4 handwriting OCR exact-match was 23-78%. Handwritten graph grading was about 40-57% accuracy. No system grades open-ended work reliably enough for high-stakes use without a human in the loop.

### Cited Findings
**Grabowski 2026, fairness-aware recognition of answer tables (arXiv 2606.11477)**: [PDF](https://arxiv.org/pdf/2606.11477) / [abs](https://arxiv.org/abs/2606.11477)
- Design: students write a single capital letter per answer cell in a machine-readable table, so the paper problems stay unchanged. Benchmark: 61 anonymised exams, 3,141 answer positions, released publicly. Single author, single institution. — [abs](https://arxiv.org/abs/2606.11477)
- Best result: Gemini 3.1 Flash-Lite in "weak-hint" mode reached 98.38% accuracy (95% CI 97.9-98.8), with 11 false positives, 14 false negatives, a false-negative rate (FNR) of 0.58% and specificity of 0.985. Gemini 3.5 Flash weak-hint: 98.22%, FNR 0.50%. — [PDF](https://arxiv.org/pdf/2606.11477)
- Other models (weak-hint / plain): Qwen3-VL-30B 96.69% / 93.92%; GPT-5.2 95.57% / 93.57%; Grok-4.3 90.10% / 89.59%. — [PDF](https://arxiv.org/pdf/2606.11477)
- Detector baselines: YOLOv5 Medium 90.93% (FNR 7.64%) and YOLO26 Medium 89.18% (FNR 10.07%). Earlier pipelines (Grabowski 2023) scored 65.5-88.28%. Gemini beat YOLOv5 by about 7 percentage points, with McNemar p = 3.5×10⁻⁴³. — [PDF](https://arxiv.org/pdf/2606.11477)
- Grade impact under an exemplary grading table, weak-hint mode: 54 of 61 exams unchanged, 3 graded worse, 4 graded better. Plain mode: 49 unchanged, 12 worse, 0 better. All 3 worse-graded exams were caught by a student self-review step. — [PDF](https://arxiv.org/pdf/2606.11477)
- Deployment details:
  - All scans go into one PDF, followed by a page-count completeness check.
  - Matriculation numbers are read by a separate, university-approved OCR step and never sent to VLM providers.
  - The pipeline auto-crops the answer table, maps letters to points, and emails each student an annotated result.
  - A third-party router (OpenRouter) caused schema-compliance failures for the newest Gemini model. These disappeared with the native API.
  - Results may drift as the closed models are updated.
  — [PDF](https://arxiv.org/pdf/2606.11477)

**Levine, Aenlle, Zilles, West, Silva 2026, UIUC (arXiv 2605.19043)**: [PDF](https://arxiv.org/pdf/2605.19043) / [abs](https://arxiv.org/abs/2605.19043)
- Data:
  - Course 1: numerical methods, n=440 students, three questions in an extra-credit in-lecture activity, submitted as photos or screenshots.
  - Course 2: introductory dynamics, n=245 students, two proctored-midterm questions, captured on document cameras.
  - Submissions per question: 55, 69, 122, 242 and 112.
  - Models: GPT-5-mini, GPT-5.1, Gemini-3-flash.
  — [PDF](https://arxiv.org/pdf/2605.19043)
- Rubric-item accuracy, Gemini-3-flash: 96, 99, 99, 89 and 93% per question, 95% overall. GPT-5-mini: 89-98%. GPT-5.1: 87-95%. Course 2 (exam conditions, document cameras) was harder, at 88-93%. — [PDF](https://arxiv.org/pdf/2605.19043)
- "Most errors (87%) stemmed from inaccurate transcription of student solutions" for the best model. Gemini's per-question transcription share was 71-100%. Rubric-application errors were 28% for the GPT models vs 13% for Gemini. Gemini's errors skewed toward false positives at about 2.5:1. — [PDF](https://arxiv.org/pdf/2605.19043)
- In deployment, "human-assigned grades always take precedence". The authors judge Gemini-3-flash adequate for low-stakes formative use, while high-stakes use "demands greater reliability in interpreting student work". — [PDF](https://arxiv.org/pdf/2605.19043)

**Yu et al. 2026, UC Irvine calculus (arXiv 2603.00895)**: [PDF](https://arxiv.org/pdf/2603.00895) / [abs](https://arxiv.org/abs/2603.00895)
- Scale and setup: nearly 800 students; 3,945 handwritten free-response records compared against teaching-assistant (TA) grades; 3,851 records independently reviewed by humans. OCR-conditioned LLM grading with GPT-4.1-mini OCR and GPT-4.1-mini or o3-mini graders. — [PDF](https://arxiv.org/pdf/2603.00895)
- OCR quality:
  - About 88% of transcriptions were acceptable. Independent review found 87.64% acceptable and 12.36% problematic.
  - On a 171-solution subset, GPT-4.1-mini reached 84% acceptable vs 55% for Mathpix.
  - Autocorrection (OCR silently fixing student errors) occurred in under 2% of samples.
  — [PDF](https://arxiv.org/pdf/2603.00895)
- Score agreement: mean AI-minus-TA gap of -0.40 points (SD 1.12), so the AI was slightly harsher. Quiz-level mean absolute error (MAE) was about 0.5-1.06 points. 68-86% of scores fell within 1 point. — [PDF](https://arxiv.org/pdf/2603.00895)
- Human audit of feedback and rubric application: 79.79% fully correct, 9.55% acceptable, 10.67% incorrect. Over 90% of score differences fell within ±1 point. — [PDF](https://arxiv.org/pdf/2603.00895)
- Grader stability: GPT-4.1-mini run-to-run SD 0.083, with 77.2% of questions showing zero variance. Exact agreement between the two grader models was only 46.4%. — [PDF](https://arxiv.org/pdf/2603.00895)
- Student survey: about 60% found the feedback accurate, 52-53% still prefer a TA, and 76-78% are open to AI grading. — [PDF](https://arxiv.org/pdf/2603.00895)

**Perš, Muhovič, Košir, Murovec 2026, handwritten engineering exams (arXiv 2601.00730)**: [PDF](https://arxiv.org/pdf/2601.00730) / [abs](https://arxiv.org/abs/2601.00730)
- Inputs: standard A4 paper with unconstrained handwriting, in Slovenian, including hand-drawn circuit schematics. The lecturer supplies a handwritten reference solution and short grading rules. The reference is converted to a text summary, so the grader never sees the reference scan. — [abs](https://arxiv.org/abs/2601.00730)
- Pipeline:
  - A blank or missing-answer check.
  - An ensemble of independent graders, aggregated by a supervisor.
  - Rigid output templates with deterministic validation, producing auditable, machine-readable reports.
  — [abs](https://arxiv.org/abs/2601.00730)
- Results with GPT-5.2 and Gemini-3 Pro on a held-out real quiz: mean absolute difference of about 8 points from lecturer grades, with low bias. The estimated manual-review trigger rate is about 17% at a threshold of D_max = 40. — [abs](https://arxiv.org/abs/2601.00730)

**Aisyah et al., Indonesian classrooms (arXiv 2506.04822; AIED 2026)**: [PDF](https://arxiv.org/pdf/2506.04822) / [abs](https://arxiv.org/abs/2506.04822)
- Dataset: 646 grade-4 answer sheets, over 14K answers, from six schools (414 urban, 232 rural sheets). Subjects are Mathematics and English (taught as a second language). Each sheet has 10 multiple-choice, 10 short-answer and 2 essay questions. — [PDF](https://arxiv.org/pdf/2506.04822)
- GPT-4o OCR exact match (EM):
  - English: multiple-choice 78.5%; short answer and essay 65.3%; essay ROUGE-L 60.2.
  - Mathematics: multiple-choice 62.4%; short answer and essay 24.9%.
  — [PDF](https://arxiv.org/pdf/2506.04822)
- OCR errors propagate into grading. English total-score MAE (0-100 scale) with GPT-4o grading: 11.7 on GPT-4o OCR vs 7.9 on human transcription. The best English result on human transcription was DeepSeek 671B, at 6.8. — [PDF](https://arxiv.org/pdf/2506.04822)
- Short-answer questions were "the most challenging to evaluate". — [PDF](https://arxiv.org/pdf/2506.04822)

**McGinness 2026, bounding boxes for small VLMs (arXiv 2607.18767; SLM4ED at AIED 2026)**: [PDF](https://arxiv.org/pdf/2607.18767) / [abs](https://arxiv.org/abs/2607.18767)
- Data: 126 scanned handwritten responses to Q1a of the 2025 Australian Physics Olympiad, drawn from 588 consenting students. Grading is binary. Eight open VLMs were tested: Gemma 3 4B, 12B and 27B; Llama 4 Scout; Mistral Small 3.2; and Qwen2.5-VL 7B, 32B and 72B. — [PDF](https://arxiv.org/pdf/2607.18767)
- Size range: the abstract and Table 1 say "4B to 72B", but the text also mentions up to 109B total parameters, for Llama 4 Scout. — [PDF](https://arxiv.org/pdf/2607.18767)
- Results: Qwen2.5-VL-72B reached 0.94 with cropping. Qwen 7B reached 0.95 with cropping and no chain-of-thought. Gemma 4B stayed near chance (0.47-0.56). — [PDF](https://arxiv.org/pdf/2607.18767)

**Wu et al. 2026, HANS dataset and NA-GOT (arXiv 2610.12363)**: [PDF](https://arxiv.org/pdf/2610.12363) / [abs](https://arxiv.org/abs/2610.12363)
- Dataset: 5,213 answer-region images from 745 students, covering 18 problem types. Source is scanned 8th-grade maths assessments from one Chinese school district, over three semesters. — [PDF](https://arxiv.org/pdf/2610.12363)
- Annotations: line-level transcription of the solution process (maths, text and hand-drawn tables). Noise regions (erasures, strikethroughs, overwriting) are labelled with rectangles or polygons. The dataset is to be released on publication. — [PDF](https://arxiv.org/pdf/2610.12363)
- Off-the-shelf F1 is weak: Qwen3-VL 0.724, Paddle-VL1.5 0.678, InternVL3.5 0.650, Deepseek-OCR2 0.649, PaddleOCR PP-V3 0.566, GOT zero-shot 0.409. — [PDF](https://arxiv.org/pdf/2610.12363)
- Fine-tuning helps most: GOT fine-tuned reached F1 0.801 (BLEU 0.577). NA-GOT fine-tuned reached F1 0.810, BLEU 0.594 and edit distance 0.306, with noise suppression at the feature level and in decoder attention. — [PDF](https://arxiv.org/pdf/2610.12363)

**VEHME 2025, handwritten maths evaluation VLM (arXiv 2510.22798; EMNLP 2025)**: [PDF](https://arxiv.org/pdf/2510.22798) / [abs](https://arxiv.org/abs/2510.22798)
- Model: a 7B VLM built on Qwen2.5-VL-7B. Training is supervised fine-tuning plus reinforcement learning, with an Expression-Aware Visual Prompting Module. — [abs](https://arxiv.org/abs/2510.22798)
- Error detection, accuracy/F1:
  - AIHub: VEHME 73.01/49.22, GPT-4o 73.00/48.67, Gemini-2.0-Flash 75.40/50.30.
  - FERMAT: VEHME 62.61/29.81, GPT-4o-mini 81.75/56.62.
  — [PDF](https://arxiv.org/pdf/2510.22798)
- Error localization F1 on FERMAT: VEHME 44.36 vs 74.72-75.13 for the Gemini models. The base Qwen2.5-VL-7B scored much lower than VEHME (error detection accuracy 46.68 on AIHub). — [PDF](https://arxiv.org/pdf/2510.22798)

**Parsaeifard, Hlosta, Bergamin 2025, handwritten graphs (arXiv 2507.03056)**: [PDF](https://arxiv.org/pdf/2507.03056) / [abs](https://arxiv.org/abs/2507.03056)
- Data: 1,174 images of handwritten graphs and text from three economics modules. Labels come from a single teacher, and the data are small and imbalanced. — [PDF](https://arxiv.org/pdf/2507.03056)
- 2-way accuracy: the best meta-learning model scored 54.09-56.89% vs 43.93-53.09% for the best VLLM (gpt-4.1). — [PDF](https://arxiv.org/pdf/2507.03056)
- 3-way accuracy: the best VLLM scored 43.75-50.00% (gpt-4o, o4-mini) vs 41.26-42.69% for meta-learning. — [PDF](https://arxiv.org/pdf/2507.03056)
- Putting several graphs in one prompt caused skipped or hallucinated responses. — [PDF](https://arxiv.org/pdf/2507.03056)

**Caraeni, Scarlatos, Lan 2024, GPT-4o on a handwritten probability exam (arXiv 2411.05231; LAK 2025)**:
- Providing rubrics improves agreement with human graders, but overall accuracy is "still too low for real-world" use. Abstract only; the numbers were not retrieved. — [PDF](https://arxiv.org/pdf/2411.05231) / [abs](https://arxiv.org/abs/2411.05231)

**Indian on-screen marking (OSM) and digitisation** [snippet-only; news and vendor sources, not peer-reviewed]:
- CBSE moved Class 12 evaluation to OSM in 2026: about 98 lakh scripts, about 17 lakh students. Reported problems include faint handwriting, unclear diagrams, eye strain, portal glitches and slow page loads. Some teachers propose a hybrid of manual and on-screen marking. — [Careers360](https://news.careers360.com/cbse-2026-on-screen-marking-osm-portal-onmark-co-in-class-12-risk-errors-tech-glitch-school-teacher-student-exam-manual-paper-scan/amp); [Daily Pioneer](https://www.dailypioneer.com/analysis/cbses-osm-crisis-building-a-trusted-digital-evaluation-system)
- AKTU (2016) adopted digital evaluation. One reported safeguard: the next page appears only after the evaluator has spent a minimum time on the current page. — [Hindustan Times via PressReader](https://www.pressreader.com/india/hindustan-times-lucknow/20160701/281788513374621)
- Osmania University (2019): professors reported physical strain and weak oversight of outside evaluators. — [Deccan Chronicle](https://www.deccanchronicle.com/nation/current-affairs/041219/online-evaluation-in-osmania-university-is-a-mess.html)
- A vendor pilot (Eklavvya) claims 8-9 minutes per script and fewer re-checking requests. This is promotional and unverified. — [Eklavvya](https://www.eklavvya.com/blog/efficiency-of-onscreen-evaluation-process-analysis/)

### Inferences
- Accuracy rises sharply when the response format is constrained: a single letter in a cell gives 98.4%, while free-form grade-4 maths transcription gets an exact match of about 25%. For English answer booklets, short constrained fields (roll number, question number, MCQ letters) could be automated. Long-form English answers need verbatim transcription with human verification.
- Exam-condition captures (document cameras, proctored exams) scored lower than lecture photos in the UIUC study (88-93% vs 95-99%). Lab benchmarks therefore probably overstate production accuracy.

### Gaps
- I found no peer-reviewed study of AI transcription or grading of Indian university or board English answer booklets. Indian evidence is limited to news and vendor reports on human on-screen marking.
- I found no released dataset of handwritten English (L1 or L2) long-form exam answers from secondary or tertiary students. ASAP is typed. The Indonesian set is grade 4 [snippet-only, from a search summary].
- Exact numbers for 2411.05231 (LAK 2025) were not retrieved.

## 2. Where systems fail: transcription vs grading, cursive, crossed-out answers, out-of-box answers, diagrams, maths

### Takeaway
Most end-to-end errors come from transcription, not grading logic (87% for the best UIUC model). The recurring failure modes are:
- crossed-out or overwritten work
- answers written outside their box
- cursive or unusual letterforms
- blurry, rotated or low-resolution captures
- nested fractions
- diagrams and graphs
- blank boxes that trigger hallucinated text
- VLMs silently "fixing" student errors

The last is the most dangerous for a "nothing altered" requirement.

### Cited Findings
- UIUC: 87% of the best model's errors were transcription failures. Causes were blurry or low-resolution photos (often of tablet-written work), out-of-focus images, motion blur and rotated text. Hallucinated text was most common in blurry or rotated images. — [PDF 2605.19043](https://arxiv.org/pdf/2605.19043)
- UC Irvine: OCR failed on nested fractions with unclear bar scope, crossed-out or scribbled work, geometric diagrams, faint or messy handwriting, and final-answer boxes with no surrounding context. Blank or sparse boxes can prompt the model to generate a full solution. — [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- UC Irvine: OCR silently "corrected" student arithmetic (3+2=6 transcribed as 3+2=5) unless explicitly told not to. Overall autocorrection was under 2% with the instruction. — [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- "When VLMs 'Fix' Students" (arXiv 2604.22774; EMNLP 2026):
  - VLMs over-correct student mistakes in 42.1-66.2% of transcriptions of multi-line handwritten maths.
  - 15 VLMs were tested on FERMAT. GPT-4o was heavily penalized for over-correction, and Gemini 2.5 Flash was the most faithful transcriber.
  - The proposed PINK metric was preferred over BLEU by human raters, 55.0% vs 39.5%.
  - [snippet-only; the figures come from search summaries and the ACL Anthology PDF could not be parsed] — [ACL Anthology PDF](https://aclanthology.org/2026.emnlp-main.476.pdf) / [arXiv abs](https://arxiv.org/abs/2604.22774) / [arXiv PDF](https://arxiv.org/pdf/2604.22774)
- Grabowski: of 229 positions where YOLOv5 failed and the VLM succeeded, 92 were missed detections and 137 misclassifications. Failure categories:
  - letters written above or below the cell (one stray mark can shift a whole row)
  - crossed-out or multiple marks
  - cursive or European letter variants absent from the EMNIST training data
  - "F" read as "E" where the stroke touches the cell border
  — [PDF 2606.11477](https://arxiv.org/pdf/2606.11477)
- Indonesia: the VLM "struggles with handwriting recognition, causing error propagation in LLM grading". English short-answer and essay exact match was lower for rural than urban sheets (61.8 vs 67.1). With human transcription, English total-score MAE was 0.8 (urban) vs 23.1 (rural) for GPT-4o. This is a large subgroup disparity. — [PDF 2506.04822](https://arxiv.org/pdf/2506.04822)
- HANS: noise such as erasures, strikethroughs and overwriting makes multi-line answer parsing hard. Zero-shot GOT reached F1 0.409, and the best general VLM (Qwen3-VL) reached 0.724. — [PDF 2610.12363](https://arxiv.org/pdf/2610.12363)
- Full-page scans hurt small VLMs through large image sizes and visual clutter. — [abs 2607.18767](https://arxiv.org/abs/2607.18767)
- Austrian A-level German essays (arXiv 2603.06066): scan quality left only 101 texts usable for automated grading. [snippet-only] — [PDF](https://arxiv.org/pdf/2603.06066) / [abs](https://arxiv.org/abs/2603.06066)
- Grading-side errors at UC Irvine:
  - over-penalising valid methods not in the rubric
  - leniency toward rubric-shaped but wrong reasoning
  - style-based deductions
  - penalising harmless false starts
  — [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- Grading-side error at UIUC: a rubric that accepted both a vector and its negation produced a 76% rubric-error share for GPT-5.1 on one question. — [PDF 2605.19043](https://arxiv.org/pdf/2605.19043)

### Inferences
- For a "nothing altered" goal, over-correction is the critical risk. A transcription step must be instructed and checked for verbatim fidelity, including misspellings, which matter for English answers. Transcripts should never be trusted without image-side verification.
- Struck-through text, marginal additions and answers outside the box are exactly what a booklet pipeline must preserve. All three are documented failure points.

### Gaps
- No study I found quantifies over-correction specifically for English prose (spelling and grammar "fixes"). The evidence is all maths. Over-correction of English prose is likely but unmeasured.
- No study reports page- or answer-level omission rates (content lost entirely) as a separate metric. Grabowski's page-count check is the only explicit completeness control found.

## 3. Design lessons with evidence: reference answers, human review, low-confidence routing, bounding the answer region, fairness metrics

### Takeaway
Evidence supports five design choices:
1. Ground grading in a reference solution or rubric. This cuts false negatives but can bias models toward false positives.
2. Crop or bound each answer region, which raised accuracy by about 8-11 points and cut compute by about 60%.
3. Route disagreements or low-confidence items to humans. About 17% of items were flagged in one pipeline.
4. Keep humans as the final authority, for example by letting students self-review.
5. Report false negatives (correct answers marked wrong) separately from false positives, and report subgroup error rates.

### Cited Findings
- **Reference answer or hint:**
  - Grabowski's "weak-hint" prompt gives the model the page's reference solution, line-aligned, without the student's answer.
  - It cut Gemini 3.1 Flash-Lite's FNR from 2.17% to 0.58%, and GPT-5.2's from 6.02% to 1.13%.
  - But it raised false positives through "hint bias": GPT-5.2 went from 5 to 80, and Grok-4.3 from 1 to 193. Only the Gemini family kept both low.
  — [PDF 2606.11477](https://arxiv.org/pdf/2606.11477)
- In the Perš et al. ablations, removing the reference solution or using simple prompting "noticeably reduce[d] accuracy" and caused "systematic over-grading". — [abs 2601.00730](https://arxiv.org/abs/2601.00730)
- UIUC and UC Irvine both put reference solutions and rubrics in every prompt. UIUC advises rubrics that explicitly accept valid alternative forms. — [PDF 2605.19043](https://arxiv.org/pdf/2605.19043); [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- **Rubrics:** providing rubrics improved GPT-4o agreement with human graders on handwritten probability exams. — [abs 2411.05231](https://arxiv.org/abs/2411.05231)
- **Bounding boxes:** averaged over eight VLMs, accuracy rose from 0.734 to 0.817 with chain-of-thought and from 0.728 to 0.840 without it. Tokens fell from about 1,549 to 694, and estimated FLOPs from 45T to 18T, about 60% less. The paper reports significance at the 99.8% level. — [PDF 2607.18767](https://arxiv.org/pdf/2607.18767)
- UC Irvine transcribes each answer region separately rather than whole pages. It pre-prints "Solution" and "Final Answer" labels on boxes and instructs the OCR not to correct errors. — [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- **Routing and human review:**
  - Perš et al. flag blank answers and use an ensemble with supervisor aggregation. A manual review is triggered when graders disagree beyond D_max, estimated at about 17% of items. — [abs 2601.00730](https://arxiv.org/abs/2601.00730)
  - Grabowski sends each student an annotated result, and students respond only if their grade would worsen. This caught all 3 of 61 exams that were graded worse. — [PDF 2606.11477](https://arxiv.org/pdf/2606.11477)
  - At UIUC, "human-assigned grades always take precedence". Upload interfaces were changed to encourage quality review and transcription previews. — [PDF 2605.19043](https://arxiv.org/pdf/2605.19043)
- **Stability:** at UC Irvine, low temperature (0.0-0.1) gave a run-to-run SD of 0.083, with 77.2% of questions showing zero variance. The two grader models agreed exactly only 46.4% of the time, so model choice matters. A dual rubric with a max-rule gave the lowest MAE. — [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- **Fairness metrics:**
  - Grabowski reports FNR (correct answers marked wrong, which disadvantage students) and specificity separately, plus exam-level "graded worse" counts. — [PDF 2606.11477](https://arxiv.org/pdf/2606.11477)
  - Aisyah et al. report urban vs rural OCR and grading gaps. — [PDF 2506.04822](https://arxiv.org/pdf/2506.04822)
  - At UIUC, Gemini errors skew toward false positives (about 2.5:1), which favours students. At UC Irvine the AI was slightly harsher than TAs (-0.40 points). — [PDF 2605.19043](https://arxiv.org/pdf/2605.19043); [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- **Privacy:** Grabowski keeps student identifiers away from VLM providers by using separate local OCR. — [PDF 2606.11477](https://arxiv.org/pdf/2606.11477)
- Small VLMs are attractive for privacy, cost and scalability, but only reach competitive accuracy with cropping. — [abs 2607.18767](https://arxiv.org/abs/2607.18767)

### Inferences
- Giving the model the reference answer during transcription would bias the transcript toward the "right" answer, as hint bias and over-correction show. For a "nothing altered" archive, transcription should be reference-free. Reference grounding belongs only in a separate grading stage.
- Disagreement-based routing is a proven way to select items for human review: ensemble disagreement in Perš et al., and student contestation in Grabowski. Budget for roughly 15-20% human review of free-form items.

### Gaps
- No study validates calibrated model confidence scores, such as token probabilities, for routing handwritten exam items. The evidence uses ensemble disagreement or student contestation instead.
- No standard fairness metric across demographic groups beyond urban/rural (Indonesia) was found for handwritten grading.

## 4. Diagrams and maths in answer sheets: methods and reported accuracy

### Takeaway
Hand-drawn diagrams, graphs and schematics remain the weakest area. Graph grading reached at most about 50-57% accuracy. One pipeline that included circuit schematics reported an MAE of about 8 points against the lecturer. Handwritten maths transcription is improving: answer-sheet-specific fine-tuning (HANS NA-GOT, F1 0.81) beats general VLMs. Gemini models lead error localization on FERMAT. Formula-specific recognizers (UniMERNet, TexTeller) report strong single-expression results but have not been evaluated on full answer sheets.

### Cited Findings
- Handwritten graphs: best accuracy was 56.89% for 2-way meta-learning and 50.00% for 3-way VLLM (o4-mini). The authors call VLLM reliability for practical use uncertain. — [PDF 2507.03056](https://arxiv.org/pdf/2507.03056)
- Circuit schematics within full exam grading: MAE of about 8 points with GPT-5.2 and Gemini-3 Pro. — [abs 2601.00730](https://arxiv.org/abs/2601.00730)
- Geometric diagrams were a listed OCR failure mode in UC Irvine calculus grading. — [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- Multi-line maths with noise (HANS): NA-GOT fine-tuned reached F1 0.810 vs Qwen3-VL 0.724 and MinerU pipeline 0.439. — [PDF 2610.12363](https://arxiv.org/pdf/2610.12363)
- Maths error detection and localization (VEHME, AIHub/FERMAT): see Section 1. Gemini-2.0/2.5-Flash reach 74-75 localization F1 on FERMAT; VEHME-7B reaches 44.36. — [PDF 2510.22798](https://arxiv.org/pdf/2510.22798)
- At UC Irvine, GPT-4.1-mini was rated acceptable on 84% of transcriptions vs 55% for Mathpix. — [PDF 2603.00895](https://arxiv.org/pdf/2603.00895)
- UniMERNet (arXiv 2404.15254) reports a handwritten-expression BLEU of 0.895 when trained on UniMER-1M. [snippet-only] — [PDF](https://arxiv.org/pdf/2404.15254) / [abs](https://arxiv.org/abs/2404.15254)
- TexTeller (arXiv 2508.09220) claims state-of-the-art results on handwritten and printed benchmarks. [snippet-only; no numbers retrieved] — [PDF](https://arxiv.org/pdf/2508.09220) / [abs](https://arxiv.org/abs/2508.09220)

### Inferences
- For English answer booklets with occasional diagrams, the safest approach is to preserve each diagram as a cropped image linked to its answer, and leave the diagram to human graders. Automated diagram grading accuracy does not support autonomous use.

### Gaps
- No head-to-head comparison of UniMERNet and TexTeller on student answer sheets was found. No CDM metric results on handwritten answer-sheet data were found.
- No published accuracy for diagram detection or segmentation (locating diagrams) in exam booklets was found.

## 5. Legal and ethical guidance: EU AI Act and human oversight

### Takeaway
The EU AI Act classifies AI systems "intended to be used to evaluate learning outcomes" as high-risk (Annex III point 3). Such systems must be designed for effective human oversight, which includes guarding against automation bias and being able to override the system's output (Article 14). It does not bind an Indian institution, but it is the clearest regulatory benchmark for requiring human review.

### Cited Findings
- Annex III point 3 (education and vocational training) lists four kinds of high-risk AI system:
  - systems for admission and placement
  - systems "intended to be used to evaluate learning outcomes", including where outcomes steer the learning process
  - systems assessing the appropriate level of education
  - systems "monitoring and detecting prohibited behaviour of students during tests"
  — [AI Act Annex III (artificialintelligenceact.eu)](https://artificialintelligenceact.eu/annex/3/); official text: [EUR-Lex Regulation (EU) 2024/1689](https://eur-lex.europa.eu/eli/reg/2024/1689/oj) (the EUR-Lex fetch returned empty; wording verified on the mirror only)
- Article 14(1): high-risk systems "shall be designed and developed in such a way ... that they can be effectively overseen by natural persons during the period in which they are in use." — [Art. 14](https://artificialintelligenceact.eu/article/14/)
- Article 14(4)(b): overseers must "remain aware of the possible tendency of automatically relying or over-relying on the output" (automation bias). — [Art. 14](https://artificialintelligenceact.eu/article/14/)
- Article 14(4)(d): overseers must be able "to decide, in any particular situation, not to use the high-risk AI system or to otherwise disregard, override or reverse the output". — [Art. 14](https://artificialintelligenceact.eu/article/14/)
- The research consensus agrees. UIUC limits autonomous use to low-stakes settings, and Caraeni et al. call accuracy too low for real-world use. Grabowski is the exception: he argues fully automated grading is defensible, but only for constrained single-letter answers with student self-review. — [PDF 2605.19043](https://arxiv.org/pdf/2605.19043); [abs 2411.05231](https://arxiv.org/abs/2411.05231); [abs 2606.11477](https://arxiv.org/abs/2606.11477)

### Inferences
- A design where humans verify transcriptions, AI suggestions are advisory, and override is always possible aligns with Article 14. It also matches the "nothing altered" goal.

### Gaps
- Indian regulatory guidance on AI in exam evaluation (UGC, CBSE or state boards) was not found in this search.
- Article 6(3) (exemptions from high-risk classification) and Recital 56 were not retrieved verbatim.
