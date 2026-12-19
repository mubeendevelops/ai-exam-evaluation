# Start here

Two lines of work share this folder: **segmentation** (cutting answer sheets into answers) and **text reading (OCR)**.

## What to do next
1. Double-click `open_labelling_tool.bat` and label the 10 starter pages (Edge or Chrome). Read "Rules" in the tool first.
2. Press **Save labels to file** and keep the file as `data/labels/labels.json`.
3. Rule: each part is its own answer box (4a, 4b). The parent 4 is worked out, never drawn.

## Commands
`.venv\Scripts\python run.py` lists every command; `... run.py <name>` runs one.

| Double-click | Opens |
|---|---|
| `open_dashboard.bat` | Rebuilds and opens the status dashboard |
| `open_labelling_tool.bat` | The 100 pages to label |
| `open_compare.bat` | Drop a PDF, see what each region finder does |
| `open_viewer.bat` | Segmentation results, every booklet |
| `open_report.bat` | Rebuilds and opens the OCR results page |
| `run_app.bat` | The OCR upload app |
| `run_demo.ps1` | OCR models on sample booklets |

## Where things are
| Folder | What |
|---|---|
| `src/segmentation` | prep, segment (lines), layout, read_labels, gold, make_tool, box_metrics |
| `src/dashboard` | builds the status dashboard |
| `src/scanning` | scan quality, right edge, defect test |
| `src/ocr/core` | model readers, text metrics |
| `src/ocr/evaluate` | running and scoring models |
| `src/ocr/experiments` | one-off experiments |
| `src/ocr/reports`, `src/ocr/app` | report pages, upload app |
| `src/paths.py`, `run.py` | where things are, one command for all |
| `data` | inputs only; scripts do not write in `NEW_SAMPLE` |
| `results/segmentation`, `results/scanning`, `results/ocr` | everything the scripts make |
| `docs/segmentation` | README (findings), METRICS, ARCHITECTURE |
| `docs/ocr`, `docs/reference` | OCR notes, literature review, supplied PDFs and diagram |
| `tests` | checks to run after preparing pages |
| `archive` | originals, list of moves, undo script |

## Data
| Folder | What | Private |
|---|---|---|
| `data/NEW_SAMPLE` | 83 scanned booklets for segmentation | **Yes: names and roll numbers** |
| `data/sample_collected` | Earlier booklets, question papers, keys | **Yes** |
| `data/raw` | Page images of those booklets | **Yes** |
| `data/misc` | One loose booklet | **Yes** |
| `data/gnhk` | Public handwriting set with correct text | No |
| `data/ocr_typed_images` | Typed samples with correct text | No |
| `data/manifest` | Page lists for the OCR runs | No |
| `data/labels` | Empty; put labels.json here | Yes, when filled |

`results/*/private` links booklet codes to names. Keep it on this machine.

## Status
| Step | State |
|---|---|
| Page preparation | Done, checked |
| Text lines | Works on prose, not on diagrams; not scored |
| Regions | Untrained baseline only |
| Question labels | Draft: 59% of accepted marks real, on 28 development pages |
| Labelling | **Waiting: 0 pages labelled** |
| Trained detector, answer joining, confidence | Not started |
| Right paper edge | 812 of 1,852 pages not visible; agreed with the eye on 35 of 37 |
| Cut-off words (`text_cut_right`) | Does not work; do not use |
| Scan-defect test | Paused at 141 of 380 |

To undo the reorganisation: `.venv\Scripts\python archive\undo.py` (shows the plan; add `--go` to do it).
