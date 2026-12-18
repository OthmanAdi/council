# Paired results

Each panel reviewed 30 requirements twice with `qwen2.5:3b` on Ollama 0.34.1. Each correct decision counts once. A defect means a failing requirement.

| Panel | Correct | Detected | Missed | False alarms | No decision | Precision | Recall | F1 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| named | 38/60 | 3 | 13 | 8 | 2 | 27.3% | 18.8% | 22.2% |
| hex | 35/60 | 2 | 14 | 6 | 7 | 25.0% | 12.5% | 16.7% |

## Correct decisions

| Project | Named 173 | Hex 173 | Named 941 | Hex 941 |
|---|---:|---:|---:|---:|
| dispatch | 3 | 4 | 4 | 0 |
| printshop | 4 | 4 | 4 | 4 |
| readings | 4 | 4 | 5 | 4 |
| rooms | 5 | 4 | 3 | 5 |
| legacy | 4 | 3 | 2 | 3 |
| Total | 20 | 19 | 18 | 16 |

## What one reviewer noticed

Counting any FAIL vote surfaces minority findings. It also exposes more false alarms.

- named flagged 8 of 16 defects and 21 passing requirements.
- hex flagged 3 of 16 defects and 18 passing requirements.

## Model usage and time

| Panel | Calls | Input tokens | Output tokens | Inference seconds | Client seconds | Missing votes |
|---|---:|---:|---:|---:|---:|---:|
| named | 30 | 18322 | 3923 | 56.5 | 57.2 | 13 |
| hex | 30 | 17572 | 3367 | 51.3 | 191.3 | 23 |

Times sum serial calls. Client time includes inference and, for Hex, a separate Bash startup per role. This does not measure parallel end-to-end latency.

Model digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`. Upstream `76d4aab304cfdd5839c1b7e5597bf094bc91da1d`.

See the [individual votes](votes.csv). These are classification scores. A correct label can still have a bad explanation.
