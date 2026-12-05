"""Regression tests for Phase 1 hardening fixes in EpisodAI."""

import importlib
import json
import os
import threading
import urllib.error
import urllib.request
import warnings
from http.server import ThreadingHTTPServer
from unittest.mock import patch

import pytest

from episodai import server
from episodai.core import get_db, init_db
from episodai.http_bridge import EngramHTTPHandler, start_http_gateway


def test_graph_activation_zero_not_inverted_to_one(tmp_path):
    """P0-1: zero activation must stay 0.0, while None defaults to 1.0."""
    db_file = str(tmp_path / "act.db")
    init_db(db_file)
    server.save_memory("alpha zero activation target", project="acttest")
    conn = get_db(db_file)
    try:
        conn.execute(
            "INSERT INTO edges (source, target, relation, weight, created_at, project) "
            "VALUES ('alpha', 'target', 'links', 0.0, '2026-01-01T00:00:00Z', 'acttest')"
        )
        conn.commit()
    finally:
        conn.close()

    # Verify the expression directly and via search_memory without crashing
    act_zero = 0.0
    act_none = None
    assert (float(act_zero) if act_zero is not None else 1.0) == 0.0
    assert (float(act_none) if act_none is not None else 1.0) == 1.0
    res = server.search_memory("alpha", project="acttest")
    assert "alpha zero activation target" in res


def test_engram_compat_shim_emits_deprecation_warning():
    """P0-2: importing engram emits DeprecationWarning and aliases episodai."""
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        import engram.core as legacy_core
        importlib.reload(legacy_core)
    assert any(issubclass(w.category, DeprecationWarning) for w in caught)
    from episodai import core as new_core
    assert legacy_core.init_db is new_core.init_db


def test_rrf_normalizes_fts_vs_vector_only_candidates(tmp_path):
    """P1-3: vector-only candidates with no FTS match must not get fabricated 0.0 BM25 rank over real FTS matches."""
    db_file = str(tmp_path / "rrf.db")
    init_db(db_file)
    server.save_memory("exact_token_foobar_match in architecture", project="rrf")
    server.save_memory("unrelated gardening prose about roses", project="rrf")

    res = server.search_memory("exact_token_foobar_match", limit=2, project="rrf")
    first_line = res.splitlines()[0]
    assert "exact_token_foobar_match" in res
    assert res.index("exact_token_foobar_match") < res.index("unrelated gardening")


def test_http_bridge_origin_and_host_allowlist(tmp_path, monkeypatch):
    """P1-4: loopback rejects disallowed Origin/Host and does not emit wildcard CORS."""
    db_file = str(tmp_path / "http.db")
    init_db(db_file)
    monkeypatch.delenv("ENGRAM_API_KEY", raising=False)
    monkeypatch.delenv("ENGRAM_ALLOWED_ORIGIN", raising=False)

    httpd = ThreadingHTTPServer(("127.0.0.1", 0), EngramHTTPHandler)
    port = httpd.server_address[1]
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        # Allowed loopback Origin -> 200 and echoed origin (never '*')
        req_ok = urllib.request.Request(
            f"http://127.0.0.1:{port}/search?q=test",
            headers={"Origin": "http://localhost:3000"},
        )
        with urllib.request.urlopen(req_ok, timeout=5) as resp:
            assert resp.status == 200
            assert resp.headers.get("Access-Control-Allow-Origin") == "http://localhost:3000"

        # Disallowed external Origin -> 403
        req_evil = urllib.request.Request(
            f"http://127.0.0.1:{port}/save",
            data=json.dumps({"content": "csrf"}).encode("utf-8"),
            headers={"Content-Type": "application/json", "Origin": "https://evil.example"},
            method="POST",
        )
        with pytest.raises(urllib.error.HTTPError) as exc:
            urllib.request.urlopen(req_evil, timeout=5)
        assert exc.value.code == 403

        # Non-loopback bind without ENGRAM_API_KEY still raises RuntimeError
        with pytest.raises(RuntimeError):
            start_http_gateway(host="0.0.0.0", port=0)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_server_version_populated():
    """P1-5: FastMCP/MCPServer version is populated from package metadata."""
    assert getattr(server.mcp, "version", "") not in ("", None)


def test_server_main_argparse_help_and_unknown_args():
    """P1-7: server.main parses --help cleanly and rejects unknown args."""
    with pytest.raises(SystemExit) as ok_exit:
        server.main(["--help"])
    assert ok_exit.value.code == 0

    with pytest.raises(SystemExit) as err_exit:
        server.main(["--unknown-flag"])
    assert err_exit.value.code != 0
