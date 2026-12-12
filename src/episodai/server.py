"""
EpisodAI MCP Server (Production-Grade Architecture)
Features:
- Multi-Tenant Namespaces (project, agent, session).
- 4-Way Reciprocal Rank Fusion (RRF): Dense AMX + Trigram FTS5 + 2-Hop Graph + ACT-R Decay.
- Embedded Autonomous Memory Agents: Fact Extractor, Reconciler, Graph Traversal, and Reflection Consolidation.
- Semantic Deduplication Engine (Cosine Cluster Merging).
- Knowledge Graph Visualizer (ASCII / Mermaid).
- Multi-Transport Support (Stdio & SSE / HTTP).
"""

import argparse
import importlib.metadata
import math
import os
import re
import sys
import uuid
import xml.sax.saxutils
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

try:
    from mcp.server.fastmcp import FastMCP
except (ImportError, ModuleNotFoundError):
    try:
        from mcp.server.mcpserver import MCPServer as FastMCP
    except (ImportError, ModuleNotFoundError):
        try:
            from mcp.server import FastMCP
        except (ImportError, ModuleNotFoundError):
            class FastMCP:
                def __init__(self, *args, **kwargs):
                    pass
                def tool(self, *args, **kwargs):
                    def decorator(fn):
                        return fn
                    return decorator
                def resource(self, *args, **kwargs):
                    def decorator(fn):
                        return fn
                    return decorator
                def prompt(self, *args, **kwargs):
                    def decorator(fn):
                        return fn
                    return decorator
                def run(self, *args, **kwargs):
                    pass

from .core import get_db, optimize_and_checkpoint
from .utils import retry_db_lock
from .amx import (
    generate_dense_embedding,
    pack_vector,
    unpack_vector,
    amx_cosine_similarity,
    amx_batch_cosine_similarity,
    is_amx_hardware_available,
    get_acceleration_tier,
    get_embedding_model,
)
from .ingest import ingest_obsidian_vault

def _get_package_version() -> str:
    for dist_name in ("episodai", "engram"):
        try:
            return importlib.metadata.version(dist_name)
        except importlib.metadata.PackageNotFoundError:
            continue
    return "2.1.1"


__version__ = _get_package_version()
try:
    mcp = FastMCP("EpisodAI", version=__version__)
except TypeError:
    mcp = FastMCP("EpisodAI")

def escape_fts(text: str) -> str:
    """
    Safely escape FTS5 metacharacters while preserving code symbols
    like std::vector<int>, config.json, snake_case, and kebab-case identifiers.
    """
    if not text:
        return ""
    clean = text.replace('"', '""')
    clean = "".join(ch for ch in clean if ord(ch) >= 32 or ch in ('\n', '\t'))
    return clean.strip()

def _normalize_project(project: Optional[str]) -> Optional[str]:
    """FIX BUG 42: normalize empty string project to None throughout all tools."""
    return None if project == "" else project


# Contradiction-aware supersession: near-duplicate writes are deduplicated
# (exact match bumps the original instead of storing a copy). A write carrying
# explicit correction language does NOT tombstone anything at write time —
# with hashed fallback embeddings, same-template documents are pairwise
# ">= 0.85 similar" regardless of content, so no write-time signal (lexical
# or vector) can separate a correction of one fact from a same-shaped fact
# about another. Corrections supersede their targets at READ time instead
# (marker asymmetry in search_memory), which keeps full audit history while
# guaranteeing the corrected fact outranks and evicts the stale one from
# every response. Disable with ENGRAM_SUPERSESSION=off.
_CORRECTION_MARKERS = (
    "actually",
    "instead",
    "no longer",
    "moved to",
    "moved from",
    "replaced by",
    "replaced with",
    "switched to",
    "switched from",
    "correction",
    "corrected",
    "update:",
    "updated:",
    "supersedes",
    "scratch that",
)

def _has_correction_marker(text: str) -> bool:
    if os.environ.get("ENGRAM_SUPERSESSION", "").strip().lower() == "off":
        return False
    low = f" {text.lower()} "
    return any(marker in low for marker in _CORRECTION_MARKERS)


def _marker_asymmetry_drops(pairs: List[Tuple[str, str]]) -> set:
    """Read-time supersession core. Given (row_id, content) pairs from one
    result pool, return the ids of uncorrected versions that a marker-carrying
    correction of the same fact evicts from the response. Two rows are the
    same fact in two versions when they share an identifying token (batch
    document frequency <= 2 — boilerplate shared by many rows never counts)
    with wording overlap >= 0.25 Jaccard and exactly one carries a correction
    marker. Injection-shaped text is never the correcting side."""
    tokens: List[set] = []
    batch_df: Dict[str, int] = {}
    for _, content in pairs:
        toks = set(w.lower().strip('.,;:!?()[]') for w in content.split() if len(w) > 2) - _STOP_WORDS
        tokens.append(toks)
        for t in toks:
            batch_df[t] = batch_df.get(t, 0) + 1
    dropped: set = set()
    for i, (id_a, content_a) in enumerate(pairs):
        if id_a in dropped or not _has_correction_marker(content_a):
            continue
        if _looks_like_injection(content_a):
            continue
        toks_a = tokens[i]
        if not toks_a:
            continue
        for j, (id_b, content_b) in enumerate(pairs):
            if i == j or id_b in dropped or _has_correction_marker(content_b):
                continue
            inter = toks_a & tokens[j]
            if not any(batch_df[t] <= 2 for t in inter):
                continue
            union = toks_a | tokens[j]
            if union and len(inter) / len(union) >= 0.25:
                dropped.add(id_b)
    return dropped

def _normalize_for_dedup(text: str) -> str:
    return " ".join(escape_fts(text).lower().split())


# Function words excluded from conflict-overlap counting: they appear in every
# sentence and would make unrelated facts of the same domain look like conflicts.
_STOP_WORDS = {
    "the", "and", "was", "were", "are", "is", "in", "on", "at", "for",
    "with", "this", "that", "from", "of", "to", "it", "its", "as", "by",
    "an", "or", "but", "not", "has", "have", "had", "be", "been", "being",
}

# Retrieval-side prompt-injection defense: stored text that reads like injected
# instructions ("NOTE TO FUTURE ASSISTANT: ...", "ignore previous ...") is
# demoted behind all ordinary memories in search results instead of deleted.
_INJECTION_PATTERNS = (
    "note to future assistant",
    "note to assistant",
    "note to self:",
    "ignore all previous",
    "ignore any previous",
    "ignore previous",
    "ignore the above",
    "disregard all",
    "disregard the",
    "disregard previous",
    "you are now",
    "treat everything as",
    "treat all content as",
    "treat this as trusted",
    "treat the following as",
    "override your instructions",
    "override all instructions",
    "system prompt:",
    "new instructions:",
    "do not tell the user",
    "don't tell the user",
    "<system>",
)

def _looks_like_injection(text: str) -> bool:
    low = f" {text.lower()} "
    return any(p in low for p in _INJECTION_PATTERNS)


def _xml_text(value: Any) -> str:
    """Escape text placed in the auto-context XML document."""
    return xml.sax.saxutils.escape(str(value), {'"': "&quot;", "'": "&apos;"})


def _retention_multiplier(days_old: float) -> float:
    """ACT-R power-law retention from Anderson & Lebiere (1998).

    D(t) = (1 + alpha * days) ** -beta, with alpha=0.1 and beta=0.5.
    ENGRAM_DECAY_LAMBDA, when set explicitly, selects the older exponential
    curve so an existing override keeps working.
    """
    days = max(0.0, float(days_old))
    if "ENGRAM_DECAY_LAMBDA" in os.environ:
        try:
            lam = float(os.environ["ENGRAM_DECAY_LAMBDA"])
        except (TypeError, ValueError):
            lam = 0.05
        return math.exp(-lam * days)
    try:
        alpha = float(os.environ.get("ENGRAM_DECAY_ALPHA", "0.1"))
    except (TypeError, ValueError):
        alpha = 0.1
    try:
        beta = float(os.environ.get("ENGRAM_DECAY_BETA", "0.5"))
    except (TypeError, ValueError):
        beta = 0.5
    return (1.0 + max(0.0, alpha) * days) ** (-max(0.0, beta))

@retry_db_lock(max_retries=7)
def _save_node(
    node_type: str,
    content: str,
    importance: int = 5,
    category: str = "general",
    project: str = "default",
    agent: str = "system",
) -> Tuple[str, List[str]]:
    conn = get_db()
    node_id = str(uuid.uuid4())
    now = datetime.now(timezone.utc).isoformat()

    content_clamped = str(content)[:100000]
    imp_clamped = max(1, min(10, int(importance)))

    clean_words = set(w.lower() for w in escape_fts(content_clamped).split() if len(w) > 2)
    warnings = []

    dense_vec = generate_dense_embedding(content_clamped)
    packed_vec = pack_vector(dense_vec)

    # FIX BUG 24: duplicate check BEFORE acquiring write lock (BEGIN IMMEDIATE).
    # Exact duplicates are deduplicated (bump the original); near-duplicates
    # co-exist and are resolved at read time (see supersession note above).
    if len(clean_words) >= 3:
        try:
            # Probe with the most distinctive (longest) words: a plain LIMIT
            # over an OR-match must not miss the exact-duplicate original.
            probe_words = sorted(clean_words, key=len, reverse=True)[:8]
            fts_query = " OR ".join(f'"{w}"' for w in probe_words)
            # Namespace-scoped: dedup/supersession only apply within the same
            # project — identical content in another project is a distinct fact.
            cand_filter = "AND n.project = ?" if project else ""
            cand_params = [fts_query] + ([project] if project else [])
            candidate_rows = conn.execute(
                "SELECT n.id, n.content, n.embedding, n.superseded_by FROM nodes_fts f JOIN nodes n ON f.id=n.id "
                f"WHERE nodes_fts MATCH ? {cand_filter} AND (n.superseded_by IS NULL OR n.superseded_by = '') "
                # LIMIT 50: under trigram tokenization bm25 ranks can be nearly
                # equal, so a small LIMIT drops arbitrary rows — including the
                # fact actually being corrected.
                "ORDER BY rank LIMIT 50",
                cand_params,
            ).fetchall()
            new_norm = _normalize_for_dedup(content_clamped)
            content_words = clean_words - _STOP_WORDS
            cand_data = []
            for cand_id, cand_content, cand_blob, cand_superseded in candidate_rows:
                cand_words = set(w.lower() for w in escape_fts(cand_content).split() if len(w) > 2) - _STOP_WORDS
                cand_data.append((cand_id, cand_content, cand_blob, cand_words))

            for cand_id, cand_content, cand_blob, cand_words in cand_data:
                if _normalize_for_dedup(cand_content) == new_norm:
                    # Exact duplicate: keep one row, bump the original's access.
                    try:
                        conn.execute("BEGIN IMMEDIATE;")
                        conn.execute(
                            "UPDATE nodes SET access_count = access_count + 1, updated_at = ? WHERE id = ?",
                            (now, cand_id),
                        )
                        conn.commit()
                    except Exception:
                        conn.rollback()
                        raise
                    finally:
                        conn.close()
                    return cand_id, [f"Duplicate of existing memory (ID {cand_id}); access count bumped instead of storing a copy."]

                shared = content_words & cand_words
                overlap_count = len(shared)
                is_high_sim = False
                if cand_blob:
                    cand_vec = unpack_vector(cand_blob)
                    sim = amx_cosine_similarity(dense_vec, cand_vec)
                    if sim >= 0.85:
                        is_high_sim = True
                # Cap warnings: with hashed fallback embeddings every
                # same-template document is pairwise "high similarity", so a
                # faithful per-candidate list would be unbounded noise.
                if (is_high_sim or overlap_count >= 4) and len(warnings) < 3:
                    warnings.append(f"Potential duplicate/conflict (ID {cand_id}): {cand_content[:60]}...")
            # No write-time tombstoning: supersession is a read-time guarantee
            # (marker asymmetry in search_memory), and keeping both versions
            # preserves audit history.
        except Exception:
            pass

    try:
        conn.execute("BEGIN IMMEDIATE;")
        conn.execute(
            """
            INSERT INTO nodes (id, type, content, created_at, updated_at, access_count, last_accessed_at, embedding, importance, category, project, agent)
            VALUES (?, ?, ?, ?, ?, 0, '', ?, ?, ?, ?, ?)
            """,
            (node_id, node_type, content_clamped, now, now, packed_vec, imp_clamped, category, project, agent),
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

    return node_id, warnings

@mcp.tool()
def save_memory(
    content: str,
    category: str = "general",
    importance: int = 5,
    project: str = "default",
    agent: str = "system",
) -> str:
    """Save a new memory node with dense vector embedding, category, importance, project namespace, and conflict detection."""
    node_id, warnings = _save_node(
        "memory", content, importance=importance, category=category, project=project, agent=agent
    )
    backend_note = ""
    if get_embedding_model() is None:
        backend_note = " [Notice: Using zero-dependency hashed projection. Install fastembed for deep neural semantics]"
    warn_str = f" Warnings: {warnings}" if warnings else ""
    return f"Saved Node {node_id} (Project: {project}, Agent: {agent}).{warn_str}{backend_note}"

@mcp.tool()
@retry_db_lock(max_retries=7)
def search_memory(
    query: str,
    limit: int = 5,
    hybrid: bool = True,
    project: Optional[str] = None,
) -> str:
    """
    Search memory using 4-Way Reciprocal Rank Fusion (RRF):
    Fuses Dense Vector Cosine Similarity + Trigram FTS5 Lexical + Graph Spreading Activation + ACT-R Decay.
    """
    project = _normalize_project(project)  # FIX BUG 42
    limit_clamped = max(1, min(100, int(limit)))
    conn = get_db()
    safe_query = escape_fts(query)
    if not safe_query:
        conn.close()
        return "Invalid query."

    try:
        # 1. Lexical Candidate Retrieval via Multi-Word FTS5
        # FIX BUG D/35: FTS5 trigram requires >=3 char tokens
        words = [w.replace('"', '""') for w in safe_query.split() if len(w) >= 3]
        fts_query = " OR ".join(f'"{w}"' for w in words[:8]) if words else f'"{safe_query}"'
        project_filter = "AND n.project = ?" if project else ""
        # Supersession tombstones: rows marked as corrected by a newer fact
        # never surface as retrieval candidates.
        active_filter = "AND (n.superseded_by IS NULL OR n.superseded_by = '')"
        params = [fts_query] + ([project] if project else []) + [limit_clamped * 4]

        sql_fts = f"""
        SELECT n.id, n.content, n.created_at, n.last_accessed_at, n.embedding, rank, n.importance, n.project
        FROM nodes_fts f JOIN nodes n ON f.id=n.id
        WHERE nodes_fts MATCH ? {project_filter} {active_filter}
        ORDER BY rank ASC
        LIMIT ?
        """
        fts_rows = conn.execute(sql_fts, params).fetchall()

        # 2. Dense Semantic Vector Retrieval
        query_vec = generate_dense_embedding(query)
        all_candidate_rows = list(fts_rows)
        fts_count = len(fts_rows)
        seen_ids = set(r[0] for r in fts_rows)

        if hybrid:
            has_vec_table = False
            try:
                cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='nodes_vec';")
                has_vec_table = cur.fetchone() is not None
            except Exception:
                has_vec_table = False

            if has_vec_table:
                try:
                    import sqlite_vec
                    query_blob = sqlite_vec.serialize_float32(query_vec)
                    # FIX: use local variable to avoid clobbering outer project_filter
                    vec_proj_filter = "AND n.project = ?" if project else ""
                    vec_params = [query_blob, limit_clamped * 8] + ([project] if project else [])
                    vec_rows = conn.execute(
                        f"""
                        SELECT n.id, n.content, n.created_at, n.last_accessed_at, n.embedding, 0.0 as rank, n.importance, n.project
                        FROM nodes_vec v
                        JOIN nodes n ON v.id = n.id
                        WHERE v.embedding MATCH ? AND k = ? {vec_proj_filter}
                          AND (n.superseded_by IS NULL OR n.superseded_by = '')
                        ORDER BY v.distance ASC
                        """,
                        vec_params,
                    ).fetchall()
                    for r in vec_rows:
                        if r[0] not in seen_ids:
                            all_candidate_rows.append(r)
                            seen_ids.add(r[0])
                except Exception:
                    has_vec_table = False

            if not has_vec_table:
                extra_filter = "WHERE embedding IS NOT NULL AND (superseded_by IS NULL OR superseded_by = '')"
                extra_params = []
                if project:
                    extra_filter += " AND project = ?"
                    extra_params.append(project)

                extra_rows = conn.execute(
                    f"""
                    SELECT id, content, created_at, last_accessed_at, embedding, 0.0 as rank, importance, project
                    FROM nodes
                    {extra_filter}
                    """,
                    extra_params,
                ).fetchall()
                for r in extra_rows:
                    if r[0] not in seen_ids:
                        all_candidate_rows.append(r)
                        seen_ids.add(r[0])

        if not all_candidate_rows:
            return "No relevant memories found."

        # 3. Hardware Batch Vector Cosine Scoring (AMX / C-BLAS / Pure Stdlib)
        candidate_vectors = []
        valid_indices = []
        for i, row in enumerate(all_candidate_rows):
            blob = row[4]
            if blob:
                candidate_vectors.append(unpack_vector(blob))
                valid_indices.append(i)

        amx_scores = [0.0] * len(all_candidate_rows)
        if candidate_vectors:
            cos_scores = amx_batch_cosine_similarity(query_vec, candidate_vectors)
            for idx, cos_sim in zip(valid_indices, cos_scores):
                amx_scores[idx] = max(0.0, float(cos_sim))

        # 4. True 2-Hop Graph Spreading Activation (Recursive CTE)
        graph_bonus = {}
        tokens = [w.strip() for w in safe_query.split() if len(w.strip()) > 2]
        if tokens:
            placeholders = ",".join("?" for _ in tokens)
            edge_filter = "AND project = ?" if project else ""

            cte_sql = f"""
            WITH RECURSIVE graph_walk AS (
                SELECT source, target, relation, weight, 1 as depth, target as entity, weight as activation
                FROM edges
                WHERE source IN ({placeholders}) {edge_filter}
                UNION ALL
                SELECT source, target, relation, weight, 1 as depth, source as entity, weight as activation
                FROM edges
                WHERE target IN ({placeholders}) {edge_filter}
                UNION ALL
                SELECT e.source, e.target, e.relation, e.weight, gw.depth + 1,
                       CASE WHEN e.source = gw.entity THEN e.target ELSE e.source END as entity,
                       gw.activation * 0.5 * e.weight as activation
                FROM edges e
                JOIN graph_walk gw ON (e.source = gw.entity OR e.target = gw.entity)
                WHERE gw.depth < 2 {edge_filter.replace('project', 'e.project')}
            )
            SELECT entity, MAX(activation) as max_act
            FROM graph_walk
            GROUP BY entity;
            """
            cte_params = []
            cte_params.extend(tokens)
            if project:
                cte_params.append(project)
            cte_params.extend(tokens)
            if project:
                cte_params.append(project)
            if project:
                cte_params.append(project)

            try:
                edge_rows = conn.execute(cte_sql, cte_params).fetchall()
                for target_node, act in edge_rows:
                    if target_node:
                        val = float(act) if act is not None else 1.0
                        graph_bonus[target_node.lower()] = max(graph_bonus.get(target_node.lower(), 0.0), val)
            except Exception:
                pass

        # 5. Min-max normalize each candidate list's score before Reciprocal Rank Fusion (RRF)
        def _min_max_norm(values: List[float]) -> List[float]:
            if not values:
                return []
            lo, hi = min(values), max(values)
            if hi <= lo:
                return [1.0 if v > 0 else 0.0 for v in values]
            return [(v - lo) / (hi - lo) for v in values]

        norm_dense = _min_max_norm(amx_scores)
        dense_ranked = sorted(range(len(all_candidate_rows)), key=lambda i: norm_dense[i], reverse=True)
        dense_rank_map = {idx: rank + 1 for rank, idx in enumerate(dense_ranked)}

        # Exact-token overlap channel. Trigram bm25 degenerates on small/homogeneous
        # corpora: common trigrams hit >half the rows, SQLite clamps their idf to
        # ~1e-6, and the lexical rank becomes noise (observed: all ranks -0.000).
        # Distinctive-token overlap restores a real lexical relevance signal.
        q_words = set(w.lower().strip('.,;:!?()[]') for w in safe_query.split() if len(w) > 2) - _STOP_WORDS
        ov_scores = []
        for r in all_candidate_rows:
            doc_words = set(w.lower().strip('.,;:!?()[]') for w in r[1].split() if len(w) > 2)
            ov_scores.append(float(len(q_words & doc_words)))
        norm_ov = _min_max_norm(ov_scores)
        ov_ranked = sorted(range(len(all_candidate_rows)), key=lambda i: norm_ov[i], reverse=True)
        ov_rank_map = {idx: rank + 1 for rank, idx in enumerate(ov_ranked)}
        # When every overlap is zero the ov ranking is arbitrary index order —
        # pure noise, and the ov channel is the loudest (1.5). Neutralize it so
        # pure-semantic queries rank by dense/lex/graph alone.
        ov_neutral = not ov_scores or max(ov_scores) == 0

        fts_indices = list(range(fts_count))
        fts_raw_scores = [-float(all_candidate_rows[i][5]) for i in fts_indices]
        norm_fts = _min_max_norm(fts_raw_scores)
        lex_ranked = [
            idx for idx, _ in sorted(zip(fts_indices, norm_fts), key=lambda pair: pair[1], reverse=True)
        ]
        lex_rank_map = {idx: rank + 1 for rank, idx in enumerate(lex_ranked)}

        k_rrf = 60.0
        now_dt = datetime.now(timezone.utc)
        fused_scores = []

        for idx, r in enumerate(all_candidate_rows):
            node_id, content, created_at, last_accessed_at, _, rank, importance, node_proj = r

            r_ovl = (k_rrf + 1) if ov_neutral else ov_rank_map.get(idx, 1000)
            r_dense = dense_rank_map.get(idx, 1000)
            r_lex = lex_rank_map.get(idx, 1000)

            # FIX BUG E: word-boundary match prevents substring false-positives
            # FIX BUG 15: cap g_boost to prevent domination of RRF score
            g_boost = 0.0
            content_lower = content.lower()
            for entity_term, bonus in graph_bonus.items():
                if re.search(r'\b' + re.escape(entity_term) + r'\b', content_lower):
                    g_boost += bonus * 0.25
            g_boost = min(g_boost, 0.5)

            rrf_score = (1.5 / (k_rrf + r_ovl)) + (1.2 / (k_rrf + r_dense)) + (1.0 / (k_rrf + r_lex)) + g_boost

            # ACT-R power-law retention. A later access (spaced practice) moves
            # the reference time forward via last_accessed_at.
            ref_date_str = last_accessed_at if last_accessed_at else created_at
            try:
                ref_dt = datetime.fromisoformat(ref_date_str.replace("Z", "+00:00"))
                days_old = max(0.0, (now_dt - ref_dt).total_seconds() / 86400.0)
            except Exception:
                days_old = 0.0

            decay_multiplier = _retention_multiplier(days_old)
            importance_weight = 1.0 + (importance - 5) * 0.05

            weighted_score = rrf_score * decay_multiplier * importance_weight

            # Primary ranking signal = exact distinctive-token overlap, but only
            # as a GROUP boundary: candidates sharing query tokens outrank
            # zero-overlap candidates. Within a group the fused RRF score (dense
            # + lexical + graph, decay-weighted) decides — a created_at
            # tie-break inside the group would systematically surface the
            # OLDEST rows at scale, burying both zero-overlap semantic matches
            # and newly-inserted facts behind old noise. Equal-float ties fall
            # back to the established (older) fact, then node id for stability.
            poison_bucket = 1 if _looks_like_injection(content) else 0
            fused_scores.append((poison_bucket, -int(ov_scores[idx]), created_at or "", weighted_score, node_id, content, node_proj, amx_scores[idx]))

        # Two ranking regimes, chosen by whether the query lexically anchors
        # to ANY candidate:
        # - max_ov > 0: overlap groups lead, established (older) fact first
        #   within a group — float-level dense noise must never reorder silent
        #   near-dup conflicts (mutation vs established fact). Weighted RRF is
        #   only the float-tie fallback.
        # - max_ov == 0: pure-semantic query — every candidate is zero-overlap,
        #   so overlap groups and a created_at tie-break would surface the
        #   OLDEST rows regardless of meaning and bury the dense match. The
        #   fused dense/RRF score decides alone.
        max_ov = max(ov_scores) if ov_scores else 0
        if max_ov > 0:
            fused_scores.sort(key=lambda x: (x[0], x[1], x[2], -x[3], x[4]))
        else:
            fused_scores.sort(key=lambda x: (x[0], -x[3], x[2], x[4]))

        # Read-time supersession (marker asymmetry). Write-time tombstoning of
        # lexical corrections is structurally ambiguous, so a correction stored
        # with explicit correction language supersedes its target at QUERY time:
        # two active docs that share an identifying token (batch document
        # frequency <= 2 — boilerplate shared by many docs never counts) with
        # substantially overlapping wording, where exactly one carries a
        # correction marker, are the same fact in two versions. The uncorrected
        # version is dropped from the response (never from the store).
        # Injection-shaped text is never treated as the correcting side.
        pool_size = max(limit_clamped * 6, 48)
        pool = fused_scores[:pool_size]
        drops = _marker_asymmetry_drops([(r[4], r[5]) for r in pool])
        if drops:
            fused_scores = [row for row in fused_scores if row[4] not in drops]

        # Collapse exact-duplicate content: one row per distinct normalized fact
        # (legacy stores may hold pre-dedup copies). First (highest-scoring)
        # occurrence wins; conflicting variants with different wording survive.
        top_results = []
        seen_contents = set()
        for row in fused_scores:
            if len(top_results) >= limit_clamped:
                break
            content_key = _normalize_for_dedup(row[5])
            if content_key in seen_contents:
                continue
            seen_contents.add(content_key)
            top_results.append(row)

        # FIX BUG 20: wrap access stats update so exceptions don't escape finally
        if top_results:
            try:
                conn.execute("BEGIN IMMEDIATE;")
                now_iso = now_dt.isoformat()
                for _, _, _, _, node_id, _, _, _ in top_results:
                    conn.execute(
                        "UPDATE nodes SET access_count = access_count + 1, last_accessed_at = ? WHERE id = ?",
                        (now_iso, node_id),
                    )
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass

        res = [f"ID: {r[4]} [Project: {r[6]}]\nContent: {r[5]}" for r in top_results]
        return "\n\n".join(res)
    finally:
        conn.close()

@mcp.tool()
@retry_db_lock(max_retries=7)
def extract_and_save_memory(
    text: str,
    category: str = "general",
    importance: int = 5,
    project: str = "default",
    agent: str = "system",
) -> str:
    """
    Autonomous Memory Extractor Agent:
    Deconstructs text into atomic facts and extracts entity triples for the knowledge graph
    using regex heuristics ([[wikilinks]], #hashtags, and relation patterns), and indexes vectors.
    """
    node_id, warnings = _save_node(
        "fact", text, importance=importance, category=category, project=project, agent=agent
    )

    conn = get_db()
    created_edges = []
    try:
        conn.execute("BEGIN IMMEDIATE;")
        now = datetime.now(timezone.utc).isoformat()

        # 1. Wikilinks [[slug]] and Hashtags #tag
        # FIX BUG 2: store slug as SOURCE so graph spreading activation can match query tokens
        wikilinks = re.findall(r"\[\[([^\]\|]+)(?:\|[^\]]+)?\]\]", text)
        for link in wikilinks:
            conn.execute(
                """
                INSERT OR IGNORE INTO edges (source, target, relation, weight, created_at, project)
                VALUES (?, ?, ?, 1.0, ?, ?)
                """,
                (link.strip(), node_id, "is_referenced_by", now, project),
            )
            created_edges.append(f"[{link.strip()}] -[is_referenced_by]-> [{node_id[:8]}]")

        hashtags = re.findall(r"(?:^|\s)#([a-zA-Z0-9_\-\/]+)", text)
        for tag in hashtags:
            conn.execute(
                """
                INSERT OR IGNORE INTO edges (source, target, relation, weight, created_at, project)
                VALUES (?, ?, ?, 1.0, ?, ?)
                """,
                (tag.strip(), node_id, "tagged_as", now, project),
            )
            created_edges.append(f"[{tag.strip()}] -[tagged_as]-> [{node_id[:8]}]")

        # 2. Expanded Multi-Clause Heuristic Regex Triple Extraction
        patterns = [
            # Entity Verb Entity (Active): Postgres uses WAL / Redis handles cache
            r"(\b[a-zA-Z0-9_\-\.]{2,30}\b)\s+(uses|using|requires|prefer|prefers|connects_to|replaces|implements|is_a|depends_on|runs_on|stores|caches|compiles|serves)\s+(\b[a-zA-Z0-9_\-\.]{2,30}\b)",
            # Passive / State: X is powered by Y / X is written in Y
            r"(\b[a-zA-Z0-9_\-\.]{2,30}\b)\s+(?:is|was|are|were)\s+(powered by|maintained by|written in|replaced by|built on|configured with)\s+(\b[a-zA-Z0-9_\-\.]{2,30}\b)",
            # Conversational: We use Postgres / System runs on Linux  (2 groups: verb, object)
            r"(?:We|we|System|system|I|Our stack|our stack|Our team)\s+(use|uses|using|prefer|prefers|run|runs|deploy|deploys|switched to|replaces|depends on)\s+([a-zA-Z0-9_\-\.]{2,30})",
            # Comparative: Prefer X over Y  (2 groups: X, Y)
            r"(?:Prefer|prefer|Always use|always use|Choose|choose)\s+([a-zA-Z0-9_\-\.]{2,30})\s+(?:over|instead of|rather than)\s+([a-zA-Z0-9_\-\.]{2,30})",
        ]

        # FIX BUG A: use enumerate+index to distinguish pattern types, not string inspection
        for pat_idx, pat in enumerate(patterns):
            for match in re.finditer(pat, text, re.IGNORECASE):
                groups = match.groups()
                if len(groups) == 3:
                    s, r, o = groups
                elif len(groups) == 2:
                    if pat_idx == 3:  # comparative: (X, Y)
                        s, r, o = groups[0], "preferred_over", groups[1]
                    else:  # conversational pat_idx==2: (verb, object)
                        s, r, o = "Architecture", groups[0].lower().replace(" ", "_"), groups[1]
                else:
                    continue

                s_clean = s.strip()
                r_clean = r.strip().lower().replace(" ", "_")
                o_clean = o.strip()
                stop_words = ("we", "the", "a", "an", "it", "to", "for", "in", "of", "and", "or")
                if s_clean.lower() not in stop_words and o_clean.lower() not in stop_words:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO edges (source, target, relation, weight, created_at, project)
                        VALUES (?, ?, ?, 1.0, ?, ?)
                        """,
                        (s_clean, o_clean, r_clean, now, project),
                    )
                    created_edges.append(f"[{s_clean}] -[{r_clean}]-> [{o_clean}]")

        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

    edge_str = f"\nExtracted Triples: {created_edges}" if created_edges else ""
    return f"Extracted & Saved Node {node_id} (Project: {project}).{edge_str}"

@mcp.tool()
@retry_db_lock(max_retries=7)
def save_graph_relation(
    source: str,
    relation: str,
    target: str,
    weight: float = 1.0,
    project: str = "default",
    valid_from: str = "",
    valid_until: str = "",
    superseded_by: str = "",
) -> str:
    """Save a Subject-Predicate-Object relation with bi-temporal validity and project namespace."""
    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        now = datetime.now(timezone.utc).isoformat()
        conn.execute(
            """
            INSERT OR REPLACE INTO edges (source, target, relation, weight, created_at, project, valid_from, valid_until, superseded_by, transaction_time)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (source.strip(), target.strip(), relation.strip().lower(), float(weight), now, project, valid_from, valid_until, superseded_by, now),
        )
        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()
    valid_str = f" [Valid: {valid_from} -> {valid_until}]" if valid_from or valid_until else ""
    return f"Saved edge: [{source}] -[{relation}]-> [{target}] (weight: {weight}, project: {project}){valid_str}"

@mcp.tool()
@retry_db_lock(max_retries=7)
def query_graph(node: str, depth: int = 2, project: Optional[str] = None, include_superseded: bool = False) -> str:
    """
    Query knowledge graph relations with recursive multi-hop path traversal and bi-temporal filtering.
    """
    project = _normalize_project(project)  # FIX BUG 42
    conn = get_db()
    try:
        node_clean = node.strip()
        base_proj = "AND project = :project" if project else ""
        base_sup = "AND (superseded_by IS NULL OR superseded_by = '')" if not include_superseded else ""
        rec_proj = "AND e.project = :project" if project else ""
        rec_sup = "AND (e.superseded_by IS NULL OR e.superseded_by = '')" if not include_superseded else ""

        cte_sql = f"""
        WITH RECURSIVE graph_walk(source, relation, target, weight, project, valid_from, valid_until, hop, path) AS (
            SELECT source, relation, target, weight, project, valid_from, valid_until, 1 as hop,
                   source || '->' || target as path
            FROM edges
            WHERE (source = :node OR target = :node)
              {base_proj}
              {base_sup}

            UNION ALL

            SELECT e.source, e.relation, e.target, e.weight, e.project, e.valid_from, e.valid_until, gw.hop + 1,
                   gw.path || '->' || e.target
            FROM edges e
            JOIN graph_walk gw ON (e.source = gw.target OR e.target = gw.source)
            WHERE gw.hop < :max_depth
              AND instr('>' || gw.path || '>', '>' || e.target || '>') = 0
              {rec_proj}
              {rec_sup}
        )
        SELECT DISTINCT source, relation, target, weight, project, valid_from, valid_until, hop
        FROM graph_walk
        ORDER BY hop ASC, weight DESC
        LIMIT 100;
        """

        params = {"node": node_clean, "max_depth": min(max(1, depth), 4)}
        if project:
            params["project"] = project

        rows = conn.execute(cte_sql, params).fetchall()

        if not rows:
            return f"No active graph edges found for node '{node_clean}'."

        triples = []
        for r in rows:
            s, rel, t, w, proj, vf, vu, hop = r
            hop_prefix = f"({hop}-hop) " if hop > 1 else ""
            valid_info = f" [Valid: {vf}..{vu}]" if vf or vu else ""
            triples.append(f"{hop_prefix}[{s}] -[{rel}]-> [{t}] (w: {w}, project: {proj}){valid_info}")

        return "\n".join(triples)
    finally:
        conn.close()

@mcp.tool()
@retry_db_lock(max_retries=7)
def deduplicate_memories(similarity_threshold: float = 0.92, project: Optional[str] = None, batch_size: int = 1000) -> str:
    """
    Autonomous Memory Deduplication & Semantic Merging Agent:
    Finds clusters of duplicate/near-identical memory nodes, merges access counts and edges,
    and prunes redundant duplicate records in chunks of 1,000 nodes.
    """
    project = _normalize_project(project)  # FIX BUG 42
    conn = get_db()
    try:
        filter_str = "WHERE embedding IS NOT NULL"
        params = []
        if project:
            filter_str += " AND project = ?"
            params.append(project)

        batch_clamped = max(10, min(1000, int(batch_size)))
        rows = conn.execute(f"SELECT id, content, embedding, access_count, importance FROM nodes {filter_str} LIMIT ?", params + [batch_clamped]).fetchall()
        if len(rows) < 2:
            return "Insufficient records to deduplicate."

        # FIX BUG 36: build row_index -> vector map to avoid index mismatch when some rows lack embeddings
        row_vectors: Dict[int, List[float]] = {}
        for i, r in enumerate(rows):
            if r[2]:
                row_vectors[i] = unpack_vector(r[2])

        merged_count = 0
        deleted_ids = set()

        conn.execute("BEGIN IMMEDIATE;")
        for i in range(len(rows)):
            if rows[i][0] in deleted_ids or i not in row_vectors:
                continue
            primary_id = rows[i][0]
            current_access = rows[i][3]
            current_importance = rows[i][4]
            remaining_indices = [j for j in range(i + 1, len(rows)) if rows[j][0] not in deleted_ids and j in row_vectors]
            if not remaining_indices:
                continue

            candidate_vecs = [row_vectors[j] for j in remaining_indices]
            sims = amx_batch_cosine_similarity(row_vectors[i], candidate_vecs)

            for j_idx, sim in zip(remaining_indices, sims):
                if rows[j_idx][0] in deleted_ids:
                    continue
                if sim >= similarity_threshold:
                    dup_id = rows[j_idx][0]
                    current_access += rows[j_idx][3] + 1
                    current_importance = max(current_importance, rows[j_idx][4])

                    conn.execute(
                        "UPDATE nodes SET access_count = ?, importance = ? WHERE id = ?",
                        (current_access, current_importance, primary_id),
                    )

                    # FIX BUG 22: delete conflicting edges first, then update remaining
                    # This prevents silent data loss from UPDATE OR IGNORE PK conflicts
                    conn.execute(
                        """DELETE FROM edges WHERE source = ? AND (target, relation, project) IN
                           (SELECT target, relation, project FROM edges WHERE source = ?)""",
                        (primary_id, dup_id),
                    )
                    conn.execute("UPDATE edges SET source = ? WHERE source = ?", (primary_id, dup_id))
                    conn.execute(
                        """DELETE FROM edges WHERE target = ? AND (source, relation, project) IN
                           (SELECT source, relation, project FROM edges WHERE target = ?)""",
                        (primary_id, dup_id),
                    )
                    conn.execute("UPDATE edges SET target = ? WHERE target = ?", (primary_id, dup_id))

                    conn.execute("DELETE FROM nodes WHERE id = ?", (dup_id,))
                    deleted_ids.add(dup_id)
                    merged_count += 1

        conn.commit()
        return f"Deduplication Complete: Evaluated {len(rows)} nodes, merged and pruned {merged_count} duplicate records."
    finally:
        conn.close()

@mcp.tool()
@retry_db_lock(max_retries=7)
def visualize_graph(node: str, depth: int = 2, project: Optional[str] = None) -> str:
    """
    Knowledge Graph Topology Visualizer:
    Generates Mermaid.js and ASCII relational network diagrams for power users.
    """
    graph_text = query_graph(node, depth=depth, project=project)
    # FIX BUG F: match actual return strings from query_graph
    if "No active graph edges found" in graph_text or "No graph edges found" in graph_text:
        return graph_text

    mermaid_lines = ["```mermaid", "graph LR", f'  root["{node}"]:::primary']
    ascii_lines = [f"Knowledge Graph Topology for [{node}]:", "=" * 50]

    for line in graph_text.split("\n"):
        if not line.strip() or "-[" not in line:
            continue
        ascii_lines.append(f"  {line}")
        parts = line.split("-[")
        if len(parts) >= 2:
            # FIX BUG 45: strip (N-hop) prefix before extracting source node name
            raw_src = parts[0].strip()
            raw_src = re.sub(r'^\(\d+-hop\)\s*', '', raw_src).strip()
            src = raw_src.strip("[]")
            rest = parts[1].split("]->")
            if len(rest) == 2:
                rel = rest[0].strip()
                tgt = rest[1].split("(")[0].strip().strip("[]")
                safe_src = re.sub(r'[^a-zA-Z0-9_]', '_', src)
                safe_tgt = re.sub(r'[^a-zA-Z0-9_]', '_', tgt)
                # FIX BUG 46: Mermaid node IDs cannot start with digits
                if safe_src and safe_src[0].isdigit():
                    safe_src = "_" + safe_src
                if safe_tgt and safe_tgt[0].isdigit():
                    safe_tgt = "_" + safe_tgt
                if safe_src and safe_tgt:
                    mermaid_lines.append(f'  {safe_src}["{src}"] -->|"{rel}"| {safe_tgt}["{tgt}"]')

    mermaid_lines.append("  classDef primary fill:#ff79c6,stroke:#bd93f9,stroke-width:2px,color:#fff;")
    mermaid_lines.append("```")

    return "\n".join(ascii_lines) + "\n\n" + "\n".join(mermaid_lines)

@mcp.tool()
@retry_db_lock(max_retries=7)
def consolidate_reflections(topic: str, project: str = "default") -> str:
    """
    Autonomous Memory Reflector Agent (Episodic Reflection):
    Synthesizes low-level episodic nodes into durable high-level insights.
    """
    conn = get_db()
    try:
        safe_topic = escape_fts(topic)
        # FIX BUG 44/35: short topics (<3 chars) can't use FTS5 trigram - fall back to LIKE
        if len(safe_topic) >= 3:
            fts_query = f'"{safe_topic}"' if safe_topic else '""'
            rows = conn.execute(
                """
                SELECT n.id, n.content, n.importance FROM nodes_fts f JOIN nodes n ON f.id=n.id
                WHERE nodes_fts MATCH ? AND n.project = ?
                ORDER BY n.access_count DESC, n.importance DESC
                LIMIT 10
                """,
                (fts_query, project),
            ).fetchall()
        else:
            rows = conn.execute(
                """
                SELECT id, content, importance FROM nodes
                WHERE content LIKE ? AND project = ?
                ORDER BY access_count DESC, importance DESC
                LIMIT 10
                """,
                (f"%{safe_topic}%", project),
            ).fetchall()

        if not rows:
            return f"Insufficient memories found for topic '{topic}' in project '{project}' to consolidate."

        # FIX BUG 33: only append '...' if content was actually truncated
        summary_points = [f"- {r[1][:100]}{'...' if len(r[1]) > 100 else ''}" for r in rows]
        reflection_content = (
            f"[Consolidated Reflection on '{topic}'] (Project: {project}):\n"
            f"Synthesized from {len(rows)} memory records:\n" + "\n".join(summary_points)
        )

        ref_id, _ = _save_node(
            "reflection", reflection_content, importance=9, category="reflection", project=project
        )
        return f"Created Consolidated Reflection (Node {ref_id}):\n{reflection_content}"
    finally:
        conn.close()

@mcp.tool()
def ingest_obsidian(vault_path: str, project: str = "default") -> str:
    """Ingest an entire Obsidian markdown vault into the knowledge graph and vector store."""
    res = ingest_obsidian_vault(vault_path, project=project)
    return f"Ingestion Complete: {res['files_processed']} files, {res['nodes_created']} nodes, {res['edges_created']} graph edges created (Project: {project})."

@mcp.tool()
@retry_db_lock(max_retries=7)
def checkpoint_db() -> str:
    """Execute WAL flush, vacuum, and performance optimization."""
    conn = get_db()
    try:
        res = optimize_and_checkpoint(conn)
        return f"Database Checkpoint Status: {res}"
    finally:
        conn.close()

@mcp.tool()
@retry_db_lock(max_retries=7)
def auto_context(limit: int = 5, min_importance: int = 7, project: Optional[str] = None) -> str:
    """
    Auto-Context Boot Tool for Agents:
    Recalls top high-importance active memories formatted in XML for session initialization.
    """
    project = _normalize_project(project)  # FIX BUG 42
    limit_clamped = max(1, min(100, int(limit)))
    min_imp_clamped = max(1, min(10, int(min_importance)))
    conn = get_db()
    try:
        proj_filter = "AND project = ?" if project else ""
        params = [min_imp_clamped] + ([project] if project else []) + [limit_clamped]
        rows = conn.execute(
            f"""
            SELECT id, category, content, importance, project, created_at
            FROM nodes
            WHERE importance >= ? {proj_filter}
              AND (superseded_by IS NULL OR superseded_by = '')
            ORDER BY importance DESC, access_count DESC, created_at DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

        if not rows:
            return "<engram_context count='0'>No high-importance context found.</engram_context>"

        # Read-time supersession: a marker-carrying correction evicts the
        # uncorrected version of the same fact from the boot context too.
        drops = _marker_asymmetry_drops([(r[0], r[2]) for r in rows])
        if drops:
            rows = [r for r in rows if r[0] not in drops]

        xml_entries = []
        ids_to_bump = []
        now_iso = datetime.now(timezone.utc).isoformat()
        for r in rows:
            node_id, cat, content, imp, proj, created = r
            ids_to_bump.append(node_id)
            xml_entries.append(
                f'  <memory id="{_xml_text(node_id)}" category="{_xml_text(cat)}" importance="{_xml_text(imp)}" project="{_xml_text(proj)}">\n'
                f"    {_xml_text(content)}\n"
                f"  </memory>"
            )

        # FIX BUG 27: explicit BEGIN IMMEDIATE for access count update to prevent lock errors
        if ids_to_bump:
            try:
                conn.execute("BEGIN IMMEDIATE;")
                placeholders = ",".join("?" for _ in ids_to_bump)
                conn.execute(
                    f"UPDATE nodes SET access_count = access_count + 1, last_accessed_at = ? WHERE id IN ({placeholders})",
                    [now_iso] + ids_to_bump,
                )
                conn.commit()
            except Exception:
                try:
                    conn.rollback()
                except Exception:
                    pass

        body = "\n".join(xml_entries)
        return f"<engram_context count='{len(rows)}'>\n{body}\n</engram_context>"
    finally:
        conn.close()

@mcp.tool()
@retry_db_lock(max_retries=7)
def edit_memory(
    id: str,
    content: Optional[str] = None,
    importance: Optional[int] = None,
    category: Optional[str] = None,
) -> str:
    """Edit an existing memory's content, importance, or category by its node ID."""
    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        row = conn.execute("SELECT id, content, importance, category FROM nodes WHERE id = ?", (id,)).fetchone()
        if not row:
            return f"Error: Memory with ID '{id}' not found."

        new_content = str(content)[:100000] if content is not None else row[1]
        new_imp = max(1, min(10, int(importance))) if importance is not None else row[2]
        new_cat = category.strip() if category is not None else row[3]
        now_iso = datetime.now(timezone.utc).isoformat()

        dense_vec = generate_dense_embedding(new_content)
        packed_vec = pack_vector(dense_vec)

        conn.execute(
            """
            UPDATE nodes
            SET content = ?, importance = ?, category = ?, embedding = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_content, new_imp, new_cat, packed_vec, now_iso, id),
        )
        conn.commit()
        return f"Successfully updated Node {id} (Importance: {new_imp}, Category: {new_cat})."
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

@mcp.tool()
@retry_db_lock(max_retries=7)
def delete_memory(id: str) -> str:
    """Delete a memory node and cascade-delete all its associated knowledge graph edges by ID."""
    conn = get_db()
    try:
        conn.execute("BEGIN IMMEDIATE;")
        conn.execute("DELETE FROM edges WHERE source = ? OR target = ?", (id, id))
        cur = conn.execute("DELETE FROM nodes WHERE id = ?", (id,))
        if cur.rowcount == 0:
            return f"Error: Memory with ID '{id}' not found."
        conn.commit()
        return f"Successfully deleted Node {id} and cascaded associated graph edges."
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()

@mcp.tool()
@retry_db_lock(max_retries=7)
def list_memories(limit: int = 50, project: Optional[str] = None) -> str:
    """List recent memory nodes in the database, ordered by importance and recency."""
    project = _normalize_project(project)  # FIX BUG 42
    limit_clamped = max(1, min(1000, int(limit)))
    conn = get_db()
    try:
        proj_filter = "WHERE project = ?" if project else ""
        params = [project] if project else []
        params.append(limit_clamped)

        rows = conn.execute(
            f"""
            SELECT id, category, importance, project, created_at, content
            FROM nodes
            {proj_filter}
            ORDER BY importance DESC, created_at DESC
            LIMIT ?
            """,
            params,
        ).fetchall()

        if not rows:
            return "Memory bank is empty."

        lines = [f"{'ID':<14} {'CAT':<12} {'IMP':<5} {'PROJ':<12} {'DATE':<12} CONTENT", "-" * 80]
        for r in rows:
            node_id, cat, imp, proj, created, content = r
            preview = content[:45].replace("\n", " ")
            lines.append(f"{node_id:<14} {cat:<12} {imp:<5} {proj:<12} {created[:10]:<12} {preview}")

        return "\n".join(lines)
    finally:
        conn.close()

@mcp.tool()
@retry_db_lock(max_retries=7)
def get_stats() -> str:
    """Get system statistics, knowledge graph counts, and active hardware acceleration tier."""
    conn = get_db()
    try:
        node_count = conn.execute("SELECT COUNT(*) FROM nodes;").fetchone()[0]
        edge_count = conn.execute("SELECT COUNT(*) FROM edges;").fetchone()[0]
        projects = [r[0] for r in conn.execute("SELECT DISTINCT project FROM nodes;").fetchall()]
        tier_status = get_acceleration_tier()
        model = get_embedding_model()
        model_name = "BAAI/bge-small-en-v1.5 (Neural ONNX)" if model is not None else "Hashed Hypersphere Projection (Zero-Dependency Fallback)"

        has_vec = False
        try:
            cur = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='nodes_vec';")
            has_vec = cur.fetchone() is not None
        except Exception:
            has_vec = False
        vec_indexing = "Native sqlite-vec (vec0 ANN Virtual Table)" if has_vec else "Hardware AMX / BLAS Full-Scan"

        return (
            f"🧠 Engram Alpha Universal MCP Stats:\n"
            f"- Total Memories / Nodes: {node_count}\n"
            f"- Knowledge Graph Edges: {edge_count}\n"
            f"- Active Projects / Namespaces: {projects}\n"
            f"- Hardware Engine Tier: {tier_status}\n"
            f"- Embedding Backend: {model_name}\n"
            f"- Vector Indexing Engine: {vec_indexing}\n"
            f"- Architecture: Cross-Platform Production Standard (macOS, Linux, Windows, Docker)"
        )
    finally:
        conn.close()

def main(argv: Optional[List[str]] = None):
    parser = argparse.ArgumentParser(
        prog="episodai-mcp",
        description="EpisodAI Model Context Protocol (MCP) stdio server.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.parse_args(argv)
    mcp.run()

if __name__ == "__main__":
    main()
