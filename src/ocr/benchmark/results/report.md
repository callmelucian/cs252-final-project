# OCR quality check results

Images in manifest: 300 (50 unique GT pages). CER: lower is better. BoW F1 and formula similarity: higher is better (%).

| System | Subset | n | CER | BoW F1 | Formula sim | s/img (p50) | s/img (p95) | Peak RAM MB | Peak GPU MB |
|---|---|---|---|---|---|---|---|---|---|
| ppocrv6 | all | 100 | 0.76 | 76.7 | 0.0 | 2.71 | 5.18 | 1602 | – |
| ppocrv6 | clean | 50 | 0.80 | 77.6 | 0.0 | 4.08 | 5.64 | 1602 | – |
| ppocrv6 | video480 | 50 | 0.72 | 75.9 | 0.0 | 1.79 | 2.64 | 1602 | – |
| ppstructurev3 | all | 300 | 0.23 | 85.4 | 63.4 | 10.73 | 30.09 | 2811 | – |
| ppstructurev3 | clean | 50 | 0.24 | 85.6 | 65.5 | 21.81 | 51.47 | 2811 | – |
| ppstructurev3 | res1080 | 50 | 0.23 | 85.7 | 63.2 | 9.74 | 19.64 | 2811 | – |
| ppstructurev3 | res240 | 50 | 0.22 | 85.4 | 59.4 | 7.90 | 12.98 | 2811 | – |
| ppstructurev3 | res480 | 50 | 0.23 | 86.0 | 66.8 | 7.95 | 15.16 | 2811 | – |
| ppstructurev3 | res720 | 50 | 0.23 | 85.7 | 65.2 | 8.30 | 17.80 | 2811 | – |
| ppstructurev3 | video480 | 50 | 0.23 | 84.1 | 60.1 | 16.36 | 30.16 | 2811 | – |
| ppstructurev3_fast_cpu | all | 100 | 0.24 | 85.3 | 61.9 | 6.68 | 15.21 | 2064 | – |
| ppstructurev3_fast_cpu | clean | 50 | 0.24 | 85.6 | 65.0 | 7.16 | 19.42 | 2064 | – |
| ppstructurev3_fast_cpu | video480 | 50 | 0.23 | 85.0 | 58.8 | 6.30 | 14.70 | 2064 | – |
| ppstructurev3_m | all | 100 | 0.23 | 84.8 | 68.7 | 20.41 | 72.98 | 2990 | – |
| ppstructurev3_m | clean | 50 | 0.24 | 85.6 | 69.6 | 24.76 | 142.68 | 2990 | – |
| ppstructurev3_m | video480 | 50 | 0.23 | 84.1 | 67.8 | 17.15 | 51.72 | 2990 | – |
