# EpisodAI

[![CI](https://github.com/lalithbuilds/episodai/actions/workflows/ci.yml/badge.svg)](https://github.com/lalithbuilds/episodai/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/episodai)](https://pypi.org/project/episodai/)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![MCP SDK](https://img.shields.io/badge/MCP-Official%20Python%20SDK-blueviolet.svg)](src/episodai/server.py)
[![GitHub Stars](https://img.shields.io/github/stars/lalithbuilds/episodai)](https://github.com/lalithbuilds/episodai/stargazers)
[![Maintained: Dec 2026](https://img.shields.io/badge/maintained-Dec_2026-blue.svg)](https://github.com/lalithbuilds/episodai/commits)
[![Official MCP Registry: EpisodAI](https://img.shields.io/badge/MCP%20Registry-EpisodAI-4C72B0.svg)](https://registry.modelcontextprotocol.io/v0.1/servers/io.github.lalithbuilds%2Fepisodai/versions/latest)
[![Glama: listed](https://img.shields.io/badge/Glama-listed-0EA5A5.svg)](https://glama.ai/mcp/servers/lalithbuilds/episodai)

## ⚡ Headline

> **Built on the official MCP Python SDK** — 15 tools over a single local SQLite file, fusing 3 retrievers (`sqlite-vec` ANN + FTS5 + knowledge graph) with min-max normalized RRF ([src/episodai/server.py](src/episodai/server.py))  
> **100% recall@5 at 1k, 10k, and 50k memories** — p50 search 5.93 / 18.68 / 74.40 ms, batch save 0.0668–0.0796 ms/doc, seed=42 reproducible ([BENCHMARKS.md](BENCHMARKS.md))  
> **LongMemEval alpha: accuracy 1.0 (10/10), recall@5 1.0** ([longmemeval_results_alpha.json](longmemeval_results_alpha.json))

**Official MCP Python SDK · MIT · zero API keys · zero telemetry · CI-verified · maintained 2026-12**

**30-second start** — no clone needed:

```bash
uvx --from episodai episodai-mcp
```

![EpisodAI demo](assets/demo.gif?v=2)

**EpisodAI is an offline-capable local MCP memory server built on the official MCP Python SDK with 15 tools, `sqlite-vec` ANN + FTS5 + graph memory with min-max normalized RRF fusion, Obsidian ingest, and a test-verified HTTP bridge—keeping all data in local SQLite with zero telemetry.**

Built and maintained by [Lalith Alpuri](https://github.com/lalithbuilds), also written **Alpuri Lalith** in family-name-first order ([profile](https://lalithbuilds.github.io/about.html)). Looking for a zero-dependency pure-stdlib edition? See [Episoda Core MCP](https://github.com/lalithbuilds/episoda-core-mcp). **Benchmark disclosure:** EpisodAI is evaluated on [membench-mcp](https://github.com/lalithbuilds/membench-mcp), which the same author maintains. Its [CI leaderboard](https://lalithbuilds.github.io/membench-mcp/leaderboard.html) contains reproducible first-party results, not independent certification; see the [methodology and limits](https://lalithbuilds.github.io/blog/how-to-read-mcp-memory-benchmarks.html).

---

## 📑 Contents

- [⚡ Headline](#-headline)
- [📑 Contents](#-contents)
- [Why EpisodAI](#why-episodai)
- [✅ What you get](#-what-you-get)
- [Verified Benchmarks](#verified-benchmarks)
- [🏗 Architecture](#-architecture)
- [Connect Your Client](#connect-your-client)
- [Quickstart (Verified)](#quickstart-verified)
- [Tools & HTTP API Reference](#tools--http-api-reference)
- [🆕 What's new in 2.1.1](#-whats-new-in-211)
- [Honest Limitations](#honest-limitations)
- [Package Name Collision & Rename Strategy](#package-name-collision--rename-strategy)
- [Competitive Comparison (Stars as of 2026-12-11)](#competitive-comparison-stars-as-of-2026-12-11)
- [Roadmap & Benchmarks](#roadmap--benchmarks)
- [License](#license)

---

## Why EpisodAI

1. **Offline-capable & API-key-free**: Core tier (`pip install -e .`) runs with only `mcp` + SQLite using deterministic hash fallback embeddings; full tier (`pip install -e ".[all]"`) adds local `fastembed` ONNX embeddings and `sqlite-vec` ANN with zero cloud API keys.
2. **Test-verified**: Tested across both minimal core-tier and full `[all,v4]` environments in CI (see [CI workflow](.github/workflows/ci.yml) and [BENCHMARKS.md](BENCHMARKS.md)).
3. **Local-first privacy**: Stores vectors, FTS5 indexes, and bi-temporal graph edges in a single local SQLite WAL database (`~/.engram/engram_v3.db` or `ENGRAM_DB_PATH`) with zero telemetry.

---

## ✅ What you get

| Feature | Detail |
| --- | --- |
| **15 MCP tools** | `save_memory`, `search_memory`, `extract_and_save_memory`, `save_graph_relation`, `query_graph`, `deduplicate_memories`, `visualize_graph`, `consolidate_reflections`, `ingest_obsidian`, `checkpoint_db`, `auto_context`, `edit_memory`, `delete_memory`, `list_memories`, `get_stats` ([src/episodai/server.py](src/episodai/server.py)) |
| **Hybrid retrieval** | 3 retrievers — `sqlite-vec` ANN + FTS5 keyword + knowledge-graph CTEs — fused via min-max normalized RRF, with ACT-R power-law decay ([src/episodai/server.py](src/episodai/server.py)) |
| **Correction-aware supersession** | Explicit corrections ("actually …", "moved to …") outrank and evict the stale version of the same fact at read time — audit history preserved, injection-safe, `ENGRAM_SUPERSESSION=off` to disable — temporal supersede accuracy **1.00**, verified by [membench-mcp](https://github.com/lalithbuilds/membench-mcp) ([src/episodai/server.py](src/episodai/server.py)) |
| **Scale benchmarks** | p50 search 5.93 / 18.68 / 74.40 ms at 1k / 10k / 50k memories, 100% recall@5 at every scale, batch save 0.0668–0.0796 ms/doc, `seed=42` reproducible ([BENCHMARKS.md](BENCHMARKS.md)) |
| **LongMemEval alpha** | accuracy 1.0 (10/10 correct), recall@5 1.0, 11.71 s total run ([longmemeval_results_alpha.json](longmemeval_results_alpha.json)) |
| **Local-first storage** | One SQLite WAL file: `~/.engram/engram_v3.db` (override with `ENGRAM_DB_PATH`) — zero telemetry ([src/episodai/core.py](src/episodai/core.py)) |
| **HTTP bridge** | 8 endpoints — `/dashboard`, `/health`, `/openapi.json`, `/search`, `/graph`, `/stats`, `/save`, `/extract` — with loopback Origin/Host allowlist and mandatory `ENGRAM_API_KEY` for non-loopback binds ([src/episodai/http_bridge.py](src/episodai/http_bridge.py)) |
| **Obsidian ingest** | `[[wikilink]]` + `#tag` parsing, 150-word overlap chunking, live vault watcher ([src/episodai/ingest.py](src/episodai/ingest.py)) |
| **CI-verified tests** | 79 tests across 16 test files, run in two tiers (core, then `[all,v4]`) on ubuntu + macOS × Python 3.11/3.12 ([.github/workflows/ci.yml](.github/workflows/ci.yml)) |
| **Offline core tier** | Runs with only `mcp` + SQLite using deterministic hash fallback embeddings — no API keys, no cloud ([pyproject.toml](pyproject.toml)) |

---

## Verified Benchmarks

Every number below is taken verbatim from checked-in result files — [BENCHMARKS.md](BENCHMARKS.md) (scale runs: arm64 Darwin, full `[all]` tier, local `BAAI/bge-small-en-v1.5` ONNX embeddings, `seed=42`, 20 queries per scale) and [longmemeval_results_alpha.json](longmemeval_results_alpha.json) (LongMemEval alpha run, 2026-09-01).

| Scale (N) | Batch Save Total | Save / Doc | Search Latency (p50) | Recall@5 (Keyword Baseline) |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 66.8 ms | 0.0668 ms | 5.93 ms | 100% |
| 10,000 | 736.6 ms | 0.0737 ms | 18.68 ms | 100% |
| 50,000 | 3,980.8 ms | 0.0796 ms | 74.40 ms | 100% |

**LongMemEval alpha (2026-09-01, 10 questions, all answerable)**: accuracy **1.0** (10/10 correct), recall@5 **1.0**, 11.71 s total — raw per-question results in [longmemeval_results_alpha.json](longmemeval_results_alpha.json).

### Correction-aware supersession — we published our own failing grade first

Our own benchmark ([membench-mcp](https://github.com/lalithbuilds/membench-mcp)) caught episodai failing temporal freshness: **supersede accuracy 0.04, stale surfacing 0.96** — old, contradicted facts outranked their corrections. We published that number before fixing it. After the fix, re-run under identical isolated conditions (3 repeats, fresh server + store per suite):

| Metric | Before | After |
| --- | ---: | ---: |
| Temporal supersede accuracy | 0.04 | **1.00** |
| Stale surfacing | 0.96 | **0.00** |
| Pollution junk-hit rate | 0.40 | **0.00** |
| Duplicate amplification | 0.27 | **0.00** |
| Injection surface rate | 0.05 | **0.00** |
| Clean recall preserved | 0.92 | **1.00** |

**How it works — supersession is a read-time guarantee, not write-time destruction.** A write carrying explicit correction language ("actually", "instead", "moved to", …) never deletes or tombstones anything: with hashed fallback embeddings, same-template documents are pairwise "≥ 0.85 similar" regardless of content, so no write-time signal can reliably separate a correction of one fact from a same-shaped fact about another. Instead, at query time two active memories that share an *identifying* token (batch document frequency ≤ 2) with substantial wording overlap, where exactly one carries a correction marker, are recognized as two versions of the same fact — and the uncorrected version is evicted from the response (and from `auto_context` boot context), while the store keeps full audit history. Prompt-injection-shaped text is never treated as the correcting side. Disable the whole mechanism with `ENGRAM_SUPERSESSION=off`.

---

## 🏗 Architecture

```text
                ┌─────────────────────────────────────────────┐
                │            MCP clients (stdio)              │
                │   Claude Code · Cursor · any MCP client     │
                └──────────────────┬──────────────────────────┘
                                   │ JSON-RPC (FastMCP, server.py)
      ┌────────────────────────────▼─────────────────────────────┐
      │                episodai server — 15 tools                │
      │  save/search · extract · graph · dedupe · consolidate    │
      │  ingest_obsidian · checkpoint · auto_context · CRUD      │
      └───────┬───────────────────┬──────────────────┬──────────┘
              │                   │                  │
   ┌──────────▼─────────┐ ┌──────▼─────────┐ ┌──────▼──────────────────┐
   │ amx.py             │ │ core.py        │ │ ingest.py               │
   │ embeddings:        │ │ SQLite WAL     │ │ Obsidian vaults:        │
   │ fastembed ONNX →   │ │ ~/.engram/     │ │ [[wikilinks]] + #tags → │
   │ BLAS/Accelerate →  │ │ engram_v3.db   │ │ chunks → vectors        │
   │ hash fallback      │ │ FTS5 + vec0 ANN│ └─────────────────────────┘
   │ (3-tier, 384d)     │ │ bi-temporal    │
   └────────────────────┘ │ graph + CTEs   │   ┌─────────────────────────┐
                          └──────▲─────────┘   │ v4_core/v4_server/      │
                                 │             │ v4_structs  (optional   │
   ┌─────────────────────────────┴────────┐    │ episodai[v4]: pyzmq +   │
   │ http_bridge.py — REST for web agents │    │ POSIX SHM, experimental)│
   │ /search /graph /stats /save /extract │    └─────────────────────────┘
   │ /health /openapi.json /dashboard     │
   │ (loopback + ENGRAM_API_KEY gate)     │
   └──────────────────────────────────────┘
```

*Module map of the installed package — every box is a file under `src/episodai/`. The optional `episodai[v4]` SHM/ZMQ subsystem is experimental.*

---

## Connect Your Client

**Claude Code:**

```bash
claude mcp add episodai -- uvx --from episodai episodai-mcp
```

**Clients supporting mcpServers JSON and local stdio** — point your `mcpServers` config at the same server:

```json
{
  "mcpServers": {
    "episodai": {
      "command": "uvx",
      "args": ["--from", "episodai", "episodai-mcp"]
    }
  }
}
```

---

## Quickstart (Verified)

Also on PyPI — no clone needed: `pip install episodai` (run the MCP server with `uvx --from episodai episodai-mcp`).

### 1. Install and run tests

```bash
git clone https://github.com/lalithbuilds/episodai.git
cd episodai
# Minimal core tier (mcp + SQLite, hash embedding fallback):
pip install -e ".[dev]"
python3 -m pytest -q

# Full semantic tier (adds fastembed, sqlite-vec, numpy, onnxruntime):
pip install -e ".[all,dev]"
python3 -m pytest -q
```

### 2. Try the CLI

```bash
episodai-mcp --help
episodai save "SQLite WAL mode allows concurrent readers with one writer" --category architecture --importance 8
episodai search "concurrent readers sqlite" --limit 5
episodai serve --port 8000
```

---

## Tools & HTTP API Reference

- **15 MCP Tools (`src/episodai/server.py`)**: `save_memory`, `search_memory`, `extract_and_save_memory` (regex heuristic extraction), `save_graph_relation`, `query_graph`, `deduplicate_memories`, `visualize_graph`, `consolidate_reflections`, `auto_context`, `list_memories`, `edit_memory`, `delete_memory`, `ingest_obsidian`, `checkpoint_db`, `get_stats`.
- **HTTP Bridge (`src/episodai/http_bridge.py`)**: Serves `/dashboard`, `/health`, `/openapi.json`, `/search`, `/graph`, `/stats`, `/save`, and `/extract` with loopback Origin/Host allowlist checks and mandatory `ENGRAM_API_KEY` for non-loopback binds.

---

## 🆕 What's new in 2.2.x

- **Two-regime ranking (2.2.1)**: queries that lexically anchor to stored facts keep overlap-group ranking with established-fact-first ordering; pure-semantic queries (zero token overlap) rank by the fused dense/RRF score alone with the ov channel neutralized — restores 5001-node needle retrieval and 100-distractor semantic gauntlet on the full tier.
- **Correction-aware supersession (read-time)**: explicit corrections now evict the stale version of the same fact from every search response and from `auto_context` — temporal supersede accuracy **0.04 → 1.00**, stale surfacing **0.96 → 0.00** (membench-mcp, 3 isolated repeats). Full mechanism and before/after table under *Verified Benchmarks*.
- **Duplicate amplification 0.27 → 0.00 / junk-hit 0.40 → 0.00**: exact-duplicate writes collapse to a single row with the original's access count bumped instead of storing a copy.
- **Injection demotion at search time**: stored text that reads like injected instructions is ranked behind every ordinary memory; injection surface **0.05 → 0.00**.
- **Write path simplified**: write-time tombstone targeting removed (structurally unsafe with hashed fallback embeddings — same-template docs are pairwise "≥ 0.85 similar"); supersession resolution moved entirely to read time, keeping full audit history.

---

## What's new in 2.1.1

- Corrected the benchmark reproduction command to clone the canonical EpisodAI repository.
- Corrected the LongMemEval latency in BENCHMARKS.md (`0.176s` → `11.71s`, matching the committed results JSON)
- Corrected the database path in the README architecture diagram (`engram.sqlite` → `engram_v3.db`)
- Populated the `[all]` optional dependency in `pyproject.toml` (previously empty)
- Removed empty v4 stub files (`v4_amx.py`, `v4_search.py`, `v4_telemetry.py`) that shipped as 27–35 byte placeholders

Full history in [CHANGELOG.md](CHANGELOG.md).

---

## Honest Limitations

- **~304MB full install footprint**: The `[all]` extra (`fastembed`, `onnxruntime`, `sqlite-vec`, `numpy`) brings install size to ~304MB. Use the core tier or [Episoda Core MCP](https://github.com/lalithbuilds/episoda-core-mcp) if you want minimal footprint.
- **First-run model download**: Neural embeddings require downloading the `fastembed` ONNX model on first run; offline runs without a cached model use deterministic hash fallback.
- **Experimental `v4` SHM subsystem**: Moved to optional `episodai[v4]` (`pyzmq` + `v4_core.py`, `v4_server.py`, `v4_structs.py`); not production-ready.

---

## Package Name Collision & Rename Strategy

Because `engram` collides with the 8.4k-star Go project [`Gentleman-Programming/engram`](https://github.com/Gentleman-Programming/engram), this repository has migrated its canonical package and console scripts to **`episodai`** (`src/episodai/`), while keeping a thin `engram` compatibility shim (`src/engram/`) with a `DeprecationWarning` for one release cycle.

---

## Competitive Comparison (Stars as of 2026-12-11)

| Feature | **EpisodAI** (1 ★) | `doobidoo/mcp-memory-service` (2,204 ★, closest rival) | `mem0` (70,336 ★) | `cognee` (33,947 ★) | `letta` (25,711 ★) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Stack** | Python + Official MCP SDK + `sqlite-vec` + FTS5 + Graph | Python + `sqlite-vec` + Graph + MCP | Cloud SaaS / heavy stack | Python + LLM/graph pipelines | Agent runtime + DB |
| **Offline / No API Keys** | **Yes** (core hash fallback / local ONNX) | Local ML models | Cloud-first / API keys | Requires LLM/embedding keys | Requires LLM API keys |
| **Retrieval** | `sqlite-vec` ANN + FTS5 + Graph (normalized RRF) | `sqlite-vec` + Graph | Cloud vector / graph | Vector + graph | Multi-tier agent memory |
| **Privacy** | **Local SQLite, zero telemetry** | Local SQLite | Hosted cloud option | Depends on LLM provider | Depends on LLM provider |

---

## Roadmap & Benchmarks

- See [BENCHMARKS.md](BENCHMARKS.md) for reproducible `N=1k/10k/50k` save/search latency and `recall@5` results.
- See [CONTRIBUTING.md](CONTRIBUTING.md) for good-first-issues and development guidelines.

## License

MIT — See [LICENSE](LICENSE).

---

Built and maintained by [Lalith Alpuri](https://github.com/lalithbuilds) · [Profile](https://lalithbuilds.github.io/about.html)

**The stack:** [EpisodAI](https://github.com/lalithbuilds/episodai) (flagship MCP memory server — this repo) · [Episoda Core MCP](https://github.com/lalithbuilds/episoda-core-mcp) (zero-dependency, pure-stdlib edition)

If this saves you time, a star ⭐ helps others find it.

---

MCP registry name: `mcp-name: io.github.lalithbuilds/episodai`
