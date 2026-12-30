import sqlite3
import unittest
from unittest.mock import patch, Mock
from contextlib import ExitStack

from backend import reseller_live_quota as q, admin_clients as admin, reseller_user_actions as actions


class AccountingTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.db = db = sqlite3.connect(":memory:")
        stack.callback(db.close)
        db.row_factory = sqlite3.Row
        db.executescript("""
            CREATE TABLE representatives (id INTEGER PRIMARY KEY);
            CREATE TABLE clients (id INTEGER PRIMARY KEY, email TEXT, enabled INTEGER,
                created_at TEXT, updated_at TEXT, total_limit_bytes INTEGER, expire_at_ms INTEGER,
                status TEXT, owner_rep_id INTEGER, seller_rep_id INTEGER);
            INSERT INTO clients VALUES(7,'sample',1,'','',100,0,'active',1,1);
        """)
        stack.enter_context(patch.object(q, "connect_db", return_value=db))
        stack.enter_context(patch.object(q, "ensure_profile_schema"))
        stack.enter_context(patch.object(q, "_reconcile_quotas_serialized", return_value={}))
        stack.enter_context(patch.object(q, "XUIClient"))
        stack.enter_context(patch.object(q, "_LAST_MUTATION", {}, create=True))
        self.current = 61
        stack.enter_context(patch.object(q, "_step7b_sqlite_snapshot",
            side_effect=lambda _: ({"sample": self.state(self.current)}, set(), [])))
        q.ensure_live_schema()
        self.client = dict(db.execute("SELECT * FROM clients").fetchone())
        q.sync_one_client(None, self.client, set(), self.state(61))

    def state(self, used):
        return dict(ok=True, enabled=True, panel_used_bytes=used, panel_up_bytes=0,
                    panel_down_bytes=used, total_limit_bytes=100, expiry_ms=0)

    def totals(self):
        return tuple(self.db.execute("""SELECT last_panel_used_bytes,cumulative_used_bytes,
            reset_detected_count,(SELECT SUM(delta_bytes) FROM traffic_daily) FROM traffic_ledger""").fetchone())

    def poll(self, stale, mutate=None):
        def read(*args):
            q._STEP7B_PANEL_SNAPSHOT = {"sample": self.state(stale)}
            if mutate:
                mutate()
            return set()
        with patch.object(q, "fetch_online_emails", read), patch.object(q, "_STEP7B_PANEL_SNAPSHOT", {}):
            return q._USAGE_BASELINE_OLD_SYNC_ALL()

    def test_edit_during_snapshot(self):
        self.current = 62
        self.poll(61, lambda: q.sync_client_for_mutation(7))
        self.current = 91
        self.poll(91)
        self.assertEqual(self.totals(), (91,91,0,91))

    def test_reset_during_snapshot(self):
        def reset():
            with patch.object(actions, "_reset_upstream", side_effect=lambda _: setattr(self,"current",2)):
                actions.reset_verified_usage(7, self.client)
        self.poll(61, reset)
        self.assertEqual(self.totals(), (2,63,1,63))
        self.current = 6
        self.poll(6)
        self.assertEqual(self.totals(), (6,67,1,67))

    def test_unconfirmed_reset_does_not_zero_baseline(self):
        with patch.object(actions, "_reset_upstream"), self.assertRaises(actions.HTTPException):
            actions.reset_verified_usage(7, self.client)
        self.assertEqual(self.totals(), (61,61,0,61))

    def test_missing_user_keeps_history(self):
        result = q.sync_one_client(None, self.client, set(), {"ok":False})
        self.assertFalse(result["panel_ok"])
        self.assertEqual(self.totals(), (61,61,0,61))

    def test_external_reset(self):
        self.current = 4
        self.poll(3)
        self.poll(4)
        self.assertEqual(self.totals(), (4,65,1,65))

    def test_decrease_not_confirmed(self):
        self.poll(60)
        self.assertEqual(self.totals(), (61,61,0,61))

    def test_missing_is_not_zero(self):
        xui = Mock()
        xui.get_client.return_value = {"obj":{"client":{"email":"sample"}}}
        with self.assertRaises(RuntimeError):
            q._direct_client_state(xui,self.client)

    def test_remote_drop_needs_complete_confirmation(self):
        xui = Mock()
        xui.get_client.return_value = {"obj": {"email": "sample", "up": 0}}
        with patch.object(q, "_step7b_sqlite_snapshot", return_value=None), patch.object(q, "XUIClient", return_value=xui):
            self.assertEqual(self.poll(0)["failed_client_ids"], [7])
            self.assertEqual(self.totals(), (61, 61, 0, 61))
            xui.get_client.return_value["obj"]["down"] = 0
            self.assertEqual(self.poll(0)["verified_client_ids"], [7])
            self.assertEqual(self.totals(), (0, 61, 1, 61))

    def test_remote_bulk_usage_formats(self):
        xui = Mock()
        clients = ["sample", "idle", "partial", "missing", "legacy"]
        rows = [{"settings": {"clients": [{"email": name} for name in clients]},
                 "clientStats": [{"email": "sample", "usedTraffic": 91},
                                 {"email": "idle", "used_traffic": 0},
                                 {"email": "partial", "up": 3},
                                 {"email": "legacy", "up": 1, "down": 3}]}]
        xui.request.side_effect = lambda method, path, **kwargs: rows if path.endswith("/list") else []
        with patch.object(q, "_step7b_sqlite_snapshot", return_value=None):
            snapshot, _, errors = q._step7b_build_snapshot(xui, clients)
        self.assertFalse(errors)
        self.assertEqual({name: row["panel_used_bytes"] for name, row in snapshot.items()},
                         {"sample": 91, "idle": 0, "legacy": 4})

    def test_admin_can_enable_after_real_reset(self):
        with patch.object(admin, "_rep_for_client", return_value={"status":"active"}):
            self.assertTrue(admin._can_enable(dict(self.client, panel_used_bytes=91, cumulative_used_bytes=152))[0])
            self.assertFalse(admin._can_enable(dict(self.client, panel_used_bytes=100, cumulative_used_bytes=152))[0])
