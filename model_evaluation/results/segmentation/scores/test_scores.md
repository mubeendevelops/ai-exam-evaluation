# Ready-made models on the test pages

35 test pages, labels: labels-merged.json, score threshold 0.3, IoU 0.5.

## By type (box must be found AND given the right type)

| Type | Boxes | PP-DocLayoutV3 F1 | AP50 | DocLayout-YOLO F1 | AP50 | Heron F1 | AP50 | Our rules F1 | AP50 |
|---|---|---|---|---|---|---|---|---|---|
| text | 32 | 0.07 | 0.08 | 0.00 | 0.00 | 0.02 | 0.05 | 0.08 | 0.01 |
| diagram | 15 | 0.75 | 0.69 | 0.07 | 0.01 | 0.11 | 0.14 | 0.00 | 0.00 |
| table | 2 | 0.40 | 0.25 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| formula | 41 | 0.08 | 0.05 | 0.00 | 0.00 | 0.18 | 0.05 | 0.00 | 0.00 |
| code | 2 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| printed | 33 | 0.49 | 0.28 | 0.19 | 0.07 | 0.20 | 0.06 | 0.00 | 0.00 |

## Found at all, any type (recall)

| Our type | Boxes | PP-DocLayoutV3 | DocLayout-YOLO | Heron | Our rules |
|---|---|---|---|---|---|
| calculation | 33 | 0.42 | 0.18 | 0.48 | 0.27 |
| code | 2 | 0.00 | 1.00 | 0.50 | 1.00 |
| diagram | 15 | 0.80 | 0.20 | 0.67 | 0.47 |
| formula | 8 | 0.25 | 0.00 | 0.50 | 0.00 |
| heading | 3 | 0.33 | 0.00 | 0.33 | 0.00 |
| label | 38 | 0.05 | 0.00 | 0.13 | 0.00 |
| mcq | 10 | 1.00 | 0.00 | 0.70 | 0.10 |
| printed | 33 | 0.52 | 0.24 | 0.30 | 0.03 |
| table | 2 | 0.50 | 0.00 | 0.50 | 1.00 |
| teacher | 21 | 0.00 | 0.00 | 0.05 | 0.00 |
| text | 29 | 0.31 | 0.31 | 0.69 | 0.24 |

## Handwriting inside some box (ink recall)

| PP-DocLayoutV3 | DocLayout-YOLO | Heron | Our rules |
|---|---|---|---|
| 0.91 | 0.99 | 1.00 | 0.99 |
