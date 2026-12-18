# Paired results

Each panel reviewed 30 requirements twice with `qwen2.5:14b` on Ollama 0.34.1. Each correct decision counts once. A defect means a failing requirement.

| Panel | Correct | Detected | Missed | False alarms | No decision | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| named | 44/60 | 1 | 15 | 1 | 0 | 50.0% | 6.2% | 11.1% |
| hex | 43/60 | 1 | 15 | 2 | 0 | 33.3% | 6.2% | 10.5% |

## Correct decisions

| Project | Named 173 | Hex 173 | Named 941 | Hex 941 |
|---|---:|---:|---:|---:|
| dispatch | 4 | 4 | 4 | 4 |
| printshop | 3 | 3 | 3 | 3 |
| readings | 5 | 4 | 4 | 4 |
| rooms | 6 | 6 | 6 | 6 |
| legacy | 4 | 4 | 5 | 5 |
| Total | 22 | 21 | 22 | 22 |

## What one reviewer noticed

Counting any FAIL vote surfaces minority findings. It also exposes more false alarms.

- named flagged 4 of 16 defects and 4 passing requirements.
- hex flagged 4 of 16 defects and 2 passing requirements.

## Model usage and time

| Panel | Calls | Input tokens | Output tokens | Inference seconds | Client seconds | Missing votes |
|---|---:|---:|---:|---:|---:|---:|
| named | 30 | 18322 | 3280 | 174.3 | 174.9 | 0 |
| hex | 30 | 17572 | 2993 | 157.3 | 297.2 | 0 |

Times sum serial calls. Client time includes inference and, for Hex, a separate Bash startup per role. This does not measure parallel end-to-end latency.

Model digest `7cdf5a0187d5c58cc5d369b255592f7841d1c4696d45a8c8a9489440385b22f6`. Upstream `76d4aab304cfdd5839c1b7e5597bf094bc91da1d`.

See the [individual votes](votes.csv). These are classification scores. A correct label can still have a bad explanation.
