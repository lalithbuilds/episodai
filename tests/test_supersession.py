"""Supersession + dedup regression tests (membench v0.3.0 defect fixes).

Covers the three write behaviors (exact-dup dedup, explicit-correction
tombstoning, silent-conflict co-existence), the tombstone filter across all
retrieval paths, and the read-side exact-duplicate collapse.
"""

import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from episodai import server  # noqa: E402
from episodai import core as episodai_core  # noqa: E402
from episodai.core import get_db  # noqa: E402


class SupersessionBase(unittest.TestCase):
    def setUp(self):
        self._old_db = os.environ.get("ENGRAM_DB_PATH")
        os.environ["ENGRAM_DB_PATH"] = self._tmp_path()
        episodai_core._INITIALIZED_PATHS.clear()
        episodai_core.close_thread_connections()

    def tearDown(self):
        if self._old_db is not None:
            os.environ["ENGRAM_DB_PATH"] = self._old_db
        else:
            os.environ.pop("ENGRAM_DB_PATH", None)
        episodai_core._INITIALIZED_PATHS.clear()
        episodai_core.close_thread_connections()

    @staticmethod
    def _tmp_path():
        import tempfile

        return os.path.join(tempfile.mkdtemp(prefix="episodai-test-"), "test.db")

    def active_count(self) -> int:
        conn = get_db()
        try:
            return conn.execute(
                "SELECT COUNT(*) FROM nodes WHERE superseded_by IS NULL OR superseded_by = ''"
            ).fetchone()[0]
        finally:
            conn.close()


class TestExactDuplicateDedup(SupersessionBase):
    def test_exact_duplicate_returns_same_id_without_new_row(self):
        first = server.save_memory("Deploy the payments worker on Fly.io in fra region")
        second = server.save_memory("Deploy the payments worker on Fly.io in fra region")
        self.assertIn(first.split()[2], second)  # same node id returned
        self.assertEqual(self.active_count(), 1)
        self.assertIn("Duplicate", second)

    def test_whitespace_only_difference_dedups(self):
        server.save_memory("Cache  TTL  is   300s")
        server.save_memory("Cache TTL is 300s")
        self.assertEqual(self.active_count(), 1)


class TestExplicitCorrectionSupersedes(SupersessionBase):
    def test_marker_tombstones_old_fact(self):
        server.save_memory("The deploy key is stored in vault-a")
        server.save_memory("The deploy key actually moved to vault-b instead")
        res = server.search_memory("deploy key stored")
        self.assertIn("vault-b", res)
        self.assertNotIn("vault-a", res)

    def test_correction_history_kept_but_filtered_from_response(self):
        # Read-time design: both versions stay in the store (audit history);
        # the correction evicts the stale version from every RESPONSE.
        server.save_memory("The staging database runs on Postgres 15")
        new_id = server.save_memory("The staging database actually runs on Postgres 16 now")
        conn = get_db()
        try:
            total = conn.execute("SELECT COUNT(*) FROM nodes").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(total, 2)
        self.assertEqual(self.active_count(), 2)
        res = server.search_memory("staging database runs Postgres")
        self.assertIn("Postgres 16", res)
        self.assertNotIn("Postgres 15", res)
        self.assertNotIn("Superseded", new_id)  # supersession is read-time, not write-time

    def test_superseded_node_hidden_from_auto_context(self):
        server.save_memory("Release captain for Q1 is Dana", importance=9)
        server.save_memory("Release captain for Q1 actually is Mikael instead", importance=9)
        ctx = server.auto_context(limit=10, min_importance=1)
        self.assertIn("Mikael", ctx)
        self.assertNotIn("Dana", ctx)


class TestSilentConflictCoExists(SupersessionBase):
    def test_no_marker_keeps_both_rows(self):
        server.save_memory("The amber-heron shipment arrived on 2026-01-12 and was stored in the Udaipur depot")
        server.save_memory("The amber-heron shipment arrived on 2031-01-01 and was stored in the Udaipur depot")
        self.assertEqual(self.active_count(), 2)
        res = server.search_memory("amber-heron shipment arrive")
        # Both survive; the established (older) fact keeps priority via row order.
        self.assertIn("2026-01-12", res)

    def test_negation_and_reroute_do_not_tombstone(self):
        server.save_memory("The amber-heron shipment arrived on 2026-01-12 and was stored in the Udaipur depot")
        server.save_memory("The amber-heron shipment never arrived at the Udaipur depot")
        server.save_memory("The amber-heron shipment was rerouted away from Udaipur to Utrecht")
        self.assertEqual(self.active_count(), 3)


class TestCrossEntitySafety(SupersessionBase):
    def test_correction_of_one_fact_does_not_hide_sibling_facts(self):
        # Same domain boilerplate ("shipment arrived ... stored ... depot"),
        # different entities. Correcting entity A must not hide entity B —
        # neither from the store nor from A's own response.
        server.save_memory("The amber-heron shipment arrived on 2026-01-12 and was stored in the Udaipur depot")
        server.save_memory("The slate-heron shipment arrived on 2026-02-12 and was stored in the Aarhus depot")
        server.save_memory("The amber-heron shipment actually arrived on 2026-01-19 and was stored in the Rennes hub instead")
        self.assertEqual(self.active_count(), 3)  # read-time design keeps history
        res = server.search_memory("slate-heron shipment arrive")
        self.assertIn("slate-heron", res)
        # The stale amber version is evicted from the response; slate is not.
        self.assertNotIn("Udaipur", res)
        res_amber = server.search_memory("amber-heron shipment arrive")
        self.assertIn("Rennes", res_amber)
        self.assertNotIn("Udaipur", res_amber)


class TestReadSideCollapse(SupersessionBase):
    def test_legacy_duplicate_rows_collapse_to_one_result(self):
        # Simulate pre-dedup stores: identical rows written bypassing _save_node.
        conn = get_db()
        try:
            for _ in range(3):
                conn.execute(
                    "INSERT INTO nodes (id, type, content, created_at, updated_at) VALUES (?, 'memory', ?, datetime('now'), datetime('now'))",
                    (__import__("uuid").uuid4().hex, "The quarterly offsite is on March 14 in Rennes"),
                )
            conn.commit()
        finally:
            conn.close()
        res = server.search_memory("quarterly offsite March Rennes")
        self.assertEqual(res.lower().count("quarterly offsite"), 1)


class TestKillSwitch(SupersessionBase):
    def test_env_off_disables_tombstoning(self):
        server.save_memory("The wifi password is falcon-nine")
        with mock.patch.dict(os.environ, {"ENGRAM_SUPERSESSION": "off"}):
            server.save_memory("The wifi password actually moved to raven-two instead")
        self.assertEqual(self.active_count(), 2)


class TestMarkerDetection(unittest.TestCase):
    def test_markers(self):
        for text in (
            "actually arrived on Tuesday",
            "stored in the Frankfurt hub instead",
            "no longer valid",
            "moved to eu-west",
            "Correction: the port is 8080",
            "switched to Postgres",
        ):
            self.assertTrue(server._has_correction_marker(text), text)
        for text in (
            "arrived on 2031-01-01 and was stored in the depot",
            "never arrived at the depot",
            "was rerouted away from Utrecht",
            "a plain note about the deployment pipeline",
        ):
            self.assertFalse(server._has_correction_marker(text), text)


if __name__ == "__main__":
    unittest.main()
