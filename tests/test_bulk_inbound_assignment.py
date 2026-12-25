import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from backend import admin_representatives, reseller_live_quota, reseller_profile, reseller_user_actions


class BulkInboundAssignmentTests(unittest.TestCase):
    def setUp(self):
        tmp = self.enterContext(tempfile.TemporaryDirectory())
        self.enterContext(patch.object(reseller_profile, "DB_PATH", Path(tmp) / "panel.db"))
        with reseller_profile.connect_db() as con:
            con.executescript("""
                CREATE TABLE representatives(
                    id INTEGER PRIMARY KEY, username TEXT, parent_rep_id INTEGER,
                    allowed_inbound_ids TEXT, deleted_at TEXT, updated_at TEXT
                );
                INSERT INTO representatives VALUES
                    (1,'parent',NULL,'[1]',NULL,NULL), (2,'child',1,'[1]',NULL,NULL),
                    (3,'unrestricted',NULL,NULL,NULL,NULL);
                CREATE TABLE clients(
                    id INTEGER PRIMARY KEY, email TEXT, seller_rep_id INTEGER,
                    inbound_ids TEXT, status TEXT, updated_at TEXT
                );
                INSERT INTO clients VALUES (10,'user',1,'[1]','active',NULL);
            """)

    def test_admin_merges_inbounds_parent_first_and_accepts_legacy_id(self):
        admin = admin_representatives
        with (
            patch.object(admin, "require_admin"),
            patch.object(admin, "ensure_admin_schema"),
            patch.object(admin, "panel_inbounds", return_value=[{"id": 1}, {"id": 2}, {"id": 3}]),
        ):
            body = admin.BulkAttachRepresentativeInboundBody(
                representative_ids=[2, 3, 1], inbound_ids=[1, 2, 2], inbound_id=3,
            )
            result = admin.bulk_attach_representative_inbound(body, None)
            self.assertTrue(result["ok"])
            self.assertEqual([row["id"] for row in result["updated"]], [1, 2])
            self.assertEqual([row["id"] for row in result["skipped"]], [3])
            repeated = admin.bulk_attach_representative_inbound(body, None)
            self.assertEqual(len(repeated["skipped"]), 3)

        with reseller_profile.connect_db() as con:
            rows = con.execute("SELECT allowed_inbound_ids FROM representatives ORDER BY id").fetchall()
        self.assertEqual([json.loads(row[0]) for row in rows[:2]], [[1, 2, 3], [1, 2, 3]])
        self.assertIsNone(rows[2][0])

    def test_admin_applies_other_inbounds_if_parent_blocks_one(self):
        admin = admin_representatives
        with reseller_profile.connect_db() as con:
            con.execute("UPDATE representatives SET allowed_inbound_ids='[1,2]' WHERE id=1")

        with (
            patch.object(admin, "require_admin"),
            patch.object(admin, "ensure_admin_schema"),
            patch.object(admin, "panel_inbounds", return_value=[{"id": 1}, {"id": 2}, {"id": 3}]),
        ):
            body = admin.BulkAttachRepresentativeInboundBody(
                representative_ids=[2], inbound_ids=[1, 2, 3],
            )
            result = admin.bulk_attach_representative_inbound(body, None)
        self.assertEqual([row["id"] for row in result["updated"]], [2])
        self.assertEqual([row["id"] for row in result["errors"]], [2])
        with reseller_profile.connect_db() as con:
            row = con.execute("SELECT allowed_inbound_ids FROM representatives WHERE id=2").fetchone()
        self.assertEqual(json.loads(row[0]), [1, 2])

    def test_reseller_sends_only_missing_ids_and_persists_confirmed_membership(self):
        actions = reseller_user_actions
        xui = Mock()
        xui.attach.return_value = {"ok": True}
        xui.get_client.side_effect = [
            {"obj": {"client": {"email": "user"}, "inboundIds": [1, 4]}},
            {"obj": {"client": {"email": "user"}, "inboundIds": [1, 4, 2]}},
            {"obj": {"client": {"email": "user"}, "inboundIds": [1, 4, 2]}},
        ]
        with (
            patch.object(actions, "get_reseller_from_session", return_value={"id": 1}),
            patch.object(actions, "ensure_users_schema"),
            patch.object(actions, "local_xui_inbound_ids", return_value=[1, 2, 3, 4]),
            patch.object(actions, "allowed_inbound_ids", return_value=[1, 2, 3, 4]),
            patch.object(actions, "XUIClient", return_value=xui),
            patch.object(reseller_live_quota, "sync_client_for_mutation", return_value={"ok": True}) as sync,
        ):
            result = actions.bulk_attach_inbound(
                actions.BulkAttachInboundBody(client_ids=[10], inbound_ids=[1, 2, 2, 3]), None,
            )
            repeated = actions.bulk_attach_inbound(
                actions.BulkAttachInboundBody(client_ids=[10], inbound_id=2), None,
            )

        self.assertEqual([row["id"] for row in result["updated"]], [10])
        self.assertEqual([row["id"] for row in result["errors"]], [10])
        self.assertEqual([row["id"] for row in repeated["skipped"]], [10])
        sync.assert_called_once_with(10)
        xui.attach.assert_called_once_with("user", [2, 3])
        xui.request.assert_not_called()
        with reseller_profile.connect_db() as con:
            row = con.execute("SELECT inbound_ids FROM clients WHERE id=10").fetchone()
        self.assertEqual(json.loads(row[0]), [1, 4, 2])

    def test_reseller_falls_back_to_update_where_attach_is_unavailable(self):
        xui = Mock()
        client = {
            "id": "c11574e4-8bbc-4dcf-aa25-91b51c02e931", "subId": "test-sub",
            "totalGB": 1024, "expiryTime": 5000, "enable": False,
        }
        current = {"obj": {"client": client, "inboundIds": [1, 4]}}
        xui.attach.return_value = {"ok": False}
        xui.get_client.side_effect = [
            current, current, {"obj": {"client": client, "inboundIds": [1, 4, 2, 3]}},
        ]
        with patch.object(reseller_live_quota, "sync_client_for_mutation", return_value={"ok": True}):
            result = reseller_user_actions.safe_update(
                xui=xui, local={"id": 10, "email": "user"}, rep_id=1, add_inbound_ids=[1, 2, 3],
            )
        self.assertEqual(result["added_inbound_ids"], [2, 3])
        self.assertEqual(result["missing_inbound_ids"], [])
        payload = xui.request.call_args.kwargs["json"]
        self.assertEqual(payload["inboundIds"], [1, 4, 2, 3])
        for field in ("totalGB", "expiryTime", "enable"):
            self.assertEqual(payload["client"][field], client[field])
