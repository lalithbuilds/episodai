"""Reproducible fixed-seed benchmark for EpisodAI (N=1k, 10k, 50k)."""

import os
import platform
import random
import tempfile
import time
from pathlib import Path

from episodai import server
from episodai.amx import pack_vector
from episodai.core import _INITIALIZED_PATHS, get_db, init_db


def run_benchmark(sizes=(1000, 10000, 50000), seed=42):
    random.seed(seed)
    print(f"Machine: {platform.machine()} {platform.system()} Python {platform.python_version()}")
    for n in sizes:
        with tempfile.TemporaryDirectory() as td:
            db_path = str(Path(td) / f"bench_{n}.db")
            os.environ["ENGRAM_DB_PATH"] = db_path
            _INITIALIZED_PATHS.clear()
            init_db(db_path)
            conn = get_db(db_path)
            dummy_vec = pack_vector([0.01] * 384)
            t0 = time.perf_counter()
            rows = []
            for i in range(n):
                c = f"seed{seed} doc {i} topic_{i % 200} architecture sqlite wal fts5"
                rows.append(
                    (
                        f"id_{i}",
                        "fact",
                        c,
                        "{}",
                        dummy_vec,
                        0,
                        "",
                        5,
                        "project",
                        "bench",
                        "system",
                        "2026-01-01T00:00:00Z",
                        "2026-01-01T00:00:00Z",
                    )
                )
            conn.executemany(
                "INSERT OR IGNORE INTO nodes (id, type, content, metadata, embedding, access_count, last_accessed_at, importance, category, project, agent, created_at, updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                rows,
            )
            conn.commit()
            conn.close()
            save_ms = (time.perf_counter() - t0) * 1000

            latencies = []
            hits = 0
            for q_idx in range(20):
                target = f"topic_{q_idx}"
                tq0 = time.perf_counter()
                res = server.search_memory(f"{target} sqlite", limit=5, project="bench")
                latencies.append((time.perf_counter() - tq0) * 1000)
                if target in res:
                    hits += 1
            latencies.sort()
            p50 = latencies[len(latencies) // 2]
            print(
                f"N={n}: save_total={save_ms:.1f}ms ({save_ms / n:.4f}ms/doc) | "
                f"search_p50={p50:.2f}ms | recall@5={hits / 20 * 100:.0f}%"
            )


if __name__ == "__main__":
    run_benchmark()
