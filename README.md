# EpisodAI

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/)
[![MCP SDK](https://img.shields.io/badge/MCP-Official%20Python%20SDK-blueviolet.svg)](src/engram/server.py)
[![Tests: 73/73 Passing](https://img.shields.io/badge/tests-73%2F73%20passing-brightgreen.svg)](tests/)
[![Storage: Local SQLite](https://img.shields.io/badge/privacy-local%20SQLite%20%7C%20no%20telemetry-blue.svg)](src/engram/core.py)

**EpisodAI is an offline-capable local MCP memory server built on the official MCP Python SDK with 15 tools, `sqlite-vec` ANN + FTS5 + graph memory with RRF fusion, Obsidian ingest, an HTTP bridge, and 73/73 passing tests—keeping all data in local SQLite with zero telemetry.**

Built and maintained by [Lalith Alpuri](https://github.com/lalithbuilds) ([profile](https://lalithbuilds.github.io/about.html)). Looking for a zero-dependency pure-stdlib edition? See [Episoda Core MCP](https://github.com/lalithbuilds/episoda-core-mcp).

---

## Why EpisodAI

1. **Offline-capable & API-key-free**: Runs locally without cloud accounts or paid OpenAI/LLM API keys (uses local `fastembed` ONNX embeddings with an automatic offline hash fallback).
2. **Test-verified**: Backed by **73/73 passing tests** covering hybrid retrieval, `sqlite-vec` ANN, graph traversal, Obsidian ingestion, and the HTTP bridge.
3. **Local-first privacy**: Stores vectors, FTS5 indexes, and bi-temporal graph edges in a single local SQLite WAL database (`~/.engram/engram_v3.db`) with zero telemetry.

---

## Quickstart (Verified)

### 1. Install and run tests

```bash
git clone https://github.com/lalithbuilds/episodai.git
cd episodai
pip install -e ".[all,dev]"
python3 -m pytest -q
```

Expected output: **73 passed**.

### 2. Connect to an MCP client

When invoked without a subcommand over non-TTY stdin, `episodai` automatically starts the MCP stdio server (`src/engram/server.py`):

```json
{
  "mcpServers": {
    "episodai": {
      "command": "uvx",
      "args": ["episodai"]
    }
  }
}
```

Or for Claude Code:

```bash
claude mcp add episodai uvx episodai
```

### 3. CLI & HTTP Bridge

```bash
# Save and search memories
episodai save "SQLite WAL mode allows concurrent readers with one writer" --category architecture --importance 8
episodai search "concurrent readers sqlite" --limit 5

# Graph relations
episodai graph "FastMCP" "implements" "StdioProtocol" --weight 1.0
episodai query-graph "FastMCP" --depth 2

# Obsidian vault ingestion & watch
episodai ingest-obsidian /path/to/ObsidianVault --project notes
episodai watch /path/to/ObsidianVault --project notes

# Local HTTP bridge (loopback by default; set ENGRAM_API_KEY for non-loopback)
episodai serve --port 8000
```

### Architecture Overview

- **Official MCP Python SDK (`src/engram/server.py`)**: Exposes **15 MCP tools** over stdio.
- **Hybrid Retrieval**: Combines `sqlite-vec` ANN vector search, SQLite FTS5 keyword search, and knowledge graph traversal via Reciprocal Rank Fusion (RRF).
- **Obsidian Ingest (`src/engram/ingest.py`)**: Parses markdown vaults and `[[wikilinks]]` into nodes and graph edges.
- **HTTP Bridge (`src/engram/http_bridge.py`)**: Serves `/health`, `/openapi.json`, `/dashboard`, `/search`, `/graph`, `/stats`, `/save`, and `/extract`.

---

## Honest Limitations

- **~304MB install footprint**: Dependencies (`fastembed`, `onnxruntime`, `sqlite-vec`, `numpy`, `pyzmq`) bring the install size to ~304MB. If you need a zero-dependency install, use [Episoda Core MCP](https://github.com/lalithbuilds/episoda-core-mcp).
- **First-run model download**: Neural embeddings require downloading the `fastembed` model on first run; in strictly air-gapped environments without a cached model, EpisodAI falls back to deterministic hash embeddings.
- **Experimental v4 SHM subsystem**: The `v4` shared-memory files (`src/engram/v4_core.py`, `src/engram/v4_server.py`, `src/engram/v4_structs.py`, `v4_shm_engine.py`) are experimental and **not production-ready**. Use the default SQLite v3 engine.

---

## Package Name Collision & Rename Strategy

The current internal Python package and CLI alias **`engram`** collides with the 8.4k-star Go project [`Gentleman-Programming/engram`](https://github.com/Gentleman-Programming/engram). To eliminate ecosystem confusion:

1. **Canonical name**: Standardize all PyPI installs, MCP configs, and CLI usage on **`episodai`** (already the primary `[project.name]` and script in `pyproject.toml`).
2. **Module migration**: Rename `src/engram` → `src/episodai` in the next minor release while keeping a thin `engram` deprecation shim for one release cycle.
3. **CLI deprecation**: Emit a deprecation warning on `engram` / `engram-mcp` aliases and point users to `episodai` / `episodai-mcp`.

---

## Competitive Comparison (Stars as of Dec 2026)

| Feature | **EpisodAI** | `doobidoo/mcp-memory-service` (2.2k ★, closest rival) | `mem0` (70k ★) | `cognee` (34k ★) | `letta / MemGPT` (26k ★) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Stack** | Python + Official MCP SDK + `sqlite-vec` + FTS5 + Graph | Python + `sqlite-vec` + Graph + MCP | Cloud SaaS / heavy stack | Python + LLM/graph pipelines | Agent runtime + DB |
| **Offline / No API Keys** | **Yes** (local ONNX + hash fallback) | Local ML models | Cloud-first / API keys | Requires LLM/embedding keys | Requires LLM API keys |
| **Retrieval** | `sqlite-vec` ANN + FTS5 + Graph (RRF fusion) | `sqlite-vec` + Graph | Cloud vector / graph | Vector + graph | Multi-tier agent memory |
| **MCP Tools** | **15 tools** | MCP server | Separate / hosted | MCP integrations | Agent runtime |
| **Verified Test Suite** | **73/73 passing** | Repo tests | Repo tests | Repo tests | Repo tests |
| **Privacy** | **Local SQLite, zero telemetry** | Local SQLite | Hosted cloud option | Depends on LLM provider | Depends on LLM provider |

---

## Roadmap

- Complete the `src/engram` → `src/episodai` namespace migration to resolve the `Gentleman-Programming/engram` collision.
- Either stabilize or archive the experimental `v4` SHM subsystem.
- Reduce optional dependency weight and split lighter install extras from the ~304MB default stack.

---

## License

MIT — See [LICENSE](LICENSE).
