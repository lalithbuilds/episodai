# EpisodAI Benchmarks

Measured on **arm64 Darwin (macOS, Python 3.14.8)** using `python benchmark/benchmark_scale.py` (`seed=42`, 20 queries per scale, full `[all]` install with local `BAAI/bge-small-en-v1.5` ONNX embeddings).

| Scale (N) | Batch Save Total | Save / Doc | Search Latency (p50) | Recall@5 (Keyword Baseline) |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 66.8 ms | 0.0668 ms | 5.93 ms | 100% |
| 10,000 | 736.6 ms | 0.0737 ms | 18.68 ms | 100% |
| 50,000 | 3,980.8 ms | 0.0796 ms | 74.40 ms | 100% |

## Reproduce Locally

```bash
pip install -e ".[all]"
python benchmark/benchmark_scale.py
```
