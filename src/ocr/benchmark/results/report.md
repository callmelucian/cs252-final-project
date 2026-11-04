# OCR quality check results

Images in manifest: 100 (50 unique GT pages). CER: lower is better. BoW F1 and formula similarity: higher is better (%).

| System | Subset | n | CER | BoW F1 | Formula sim | s/img (p50) | s/img (p95) | Peak RAM MB | Peak GPU MB |
|---|---|---|---|---|---|---|---|---|---|
| ppocrv6 | all | 100 | 0.76 | 76.7 | 0.0 | 2.71 | 5.18 | 1602 | – |
| ppocrv6 | clean | 50 | 0.80 | 77.6 | 0.0 | 4.08 | 5.64 | 1602 | – |
| ppocrv6 | video480 | 50 | 0.72 | 75.9 | 0.0 | 1.79 | 2.64 | 1602 | – |
| ppstructurev3 | all | 100 | 0.23 | 84.8 | 62.8 | 19.57 | 44.06 | 3322 | – |
| ppstructurev3 | clean | 50 | 0.24 | 85.6 | 65.5 | 21.81 | 51.47 | 3322 | – |
| ppstructurev3 | video480 | 50 | 0.23 | 84.1 | 60.1 | 16.36 | 30.16 | 3322 | – |
