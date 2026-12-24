# Fine-tuned models on the test pages

35 test pages. Each cell: F1 at score 0.3 / AP50. IoU 0.5.

| Type | Boxes | Heron fine-tuned | PP-DocLayoutV3 fine-tuned |
|---|---|---|---|
| text | 29 | 0.50 / 0.64 | 0.50 / 0.37 |
| diagram | 15 | 0.50 / 0.47 | 0.00 / 0.09 |
| table | 2 | 0.00 / 0.00 | 0.00 / 0.00 |
| formula | 8 | 0.00 / 0.00 | 0.00 / 0.00 |
| code | 2 | 0.09 / 0.09 | 0.17 / 0.50 |
| mcq | 10 | 0.67 / 0.63 | 0.00 / 0.02 |
| label | 38 | 0.26 / 0.10 | 0.07 / 0.01 |
| teacher | 21 | 0.32 / 0.21 | 0.13 / 0.05 |
| printed | 33 | 0.58 / 0.48 | 0.48 / 0.29 |
| calculation | 33 | 0.30 / 0.19 | 0.00 / 0.02 |
| heading | 3 | 0.24 / 0.56 | 0.50 / 0.34 |
| **mean AP50, without teacher** | | **0.32** | **0.16** |
| handwriting inside some box | | 0.98 | 0.51 |
