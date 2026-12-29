"""Tests for the shared multi-application split-tunnel lifecycle."""
import threading
import time
import unittest

from services.split_tunnel_session import SplitTunnelSession, SplitTunnelSessionError
from services.split_tunnel_privileged import DEFAULT_MARK


class FakeHelper:
    def __init__(self):
        self.calls = []
        self.scopes = set()
        self.fail_apply = False
        self.fail_remove = False

    def apply(self, *, scope, level, table, cgroup_path, tunnel, dns_servers, priority):
        self.calls.append(("apply", scope, priority))
        if self.fail_apply:
            raise RuntimeError("apply failed")
        self.scopes.add(scope)
        return {"active": True, "mark": hex(DEFAULT_MARK), "priority": priority}

    def add_scope(self, *, scope, level, cgroup_path, tunnel, dns_servers):
        self.calls.append(("add", scope))
        self.scopes.add(scope)
        return {"added": True}

    def verify(self, *, scope, level, table, cgroup_path, tunnel, dns_servers, priority):
        return scope in self.scopes

    def remove_scope(self, *, scope, level, cgroup_path):
        self.calls.append(("remove", scope))
        if self.fail_remove:
            raise RuntimeError("remove failed")
        self.scopes.discard(scope)
        return {"removed": True}

    def remove(self):
        if self.fail_remove:
            raise RuntimeError("global remove failed")
        self.scopes.clear()
        return {"removed": True}


class SplitTunnelSessionTests(unittest.TestCase):
    def make_app(self, session, desktop_id, scope, tunnel="tun0", dns=("46.243.231.30",)):
        return session.begin_app(
            desktop_id=desktop_id, name=desktop_id, scope=scope, level=5,
            cgroup_path=f"/user.slice/user-1000.slice/user@1000.service/app.slice/{scope}",
            tunnel=tunnel, dns_servers=dns, table=880, mark=DEFAULT_MARK, priority=1061,
        )

    def test_refcount_transitions_and_shared_policy(self):
        helper = FakeHelper()
        session = SplitTunnelSession(helper)
        self.assertEqual(session.count(), 0)
        self.make_app(session, "firefox.desktop", "firefox.scope")
        self.assertEqual(session.count(), 1)
        self.make_app(session, "chrome.desktop", "chrome.scope")
        self.assertEqual(session.count(), 2)
        self.assertEqual(session.policy["mark"], DEFAULT_MARK)
        self.assertEqual([call[0] for call in helper.calls], ["apply", "add"])
        self.assertEqual(session.policy, {
            "tunnel": "tun0", "dns_servers": ("46.243.231.30",),
            "table": 880, "priority": 1061, "mark": DEFAULT_MARK,
        })
        self.assertTrue(session.verify_app("firefox.desktop"))
        self.assertTrue(session.end_app("firefox.desktop"))
        self.assertEqual(session.count(), 1)
        self.assertTrue(session.verify_app("chrome.desktop"))
        self.assertTrue(session.end_app("chrome.desktop"))
        self.assertEqual(session.count(), 0)
        self.assertIsNone(session.policy)
        self.assertEqual(helper.scopes, set())

    def test_rejects_mismatched_tunnel_dns_or_table(self):
        session = SplitTunnelSession(FakeHelper())
        self.make_app(session, "firefox.desktop", "firefox.scope")
        with self.assertRaises(SplitTunnelSessionError):
            session.begin_app(
                desktop_id="chrome.desktop", name="chrome", scope="chrome.scope",
                level=5,
                cgroup_path="/user.slice/user-1000.slice/user@1000.service/app.slice/chrome.scope",
                tunnel="tun1", dns_servers=("46.243.231.30",), table=880, mark=DEFAULT_MARK, priority=1061,
            )
        self.assertEqual(session.count(), 1)

    def test_duplicate_app_registration_does_not_remove_existing_scope(self):
        helper = FakeHelper()
        session = SplitTunnelSession(helper)
        self.make_app(session, "firefox.desktop", "firefox.scope")
        with self.assertRaises(SplitTunnelSessionError):
            self.make_app(session, "firefox.desktop", "firefox-duplicate.scope")
        self.assertEqual(session.count(), 1)
        self.assertEqual(helper.scopes, {"firefox.scope"})
        self.assertEqual([call[0] for call in helper.calls], ["apply"])

    def test_retry_cleanup_after_gate_exits(self):
        helper = FakeHelper()
        session = SplitTunnelSession(helper)
        app = self.make_app(session, "firefox.desktop", "firefox.scope")
        helper.fail_remove = True
        with self.assertRaises(SplitTunnelSessionError):
            session.end_app("firefox.desktop")
        session.mark_gate_finished("firefox.desktop")
        self.assertFalse(app.gate_running)
        self.assertEqual(session.count(), 1)
        helper.fail_remove = False
        self.assertTrue(session.request_stop("firefox.desktop", timeout=1))
        self.assertEqual(session.count(), 0)

    def test_failed_initial_apply_keeps_retryable_cleanup_record(self):
        helper = FakeHelper()
        session = SplitTunnelSession(helper)
        helper.fail_apply = True
        helper.fail_remove = True
        with self.assertRaises(SplitTunnelSessionError) as raised:
            self.make_app(session, "firefox.desktop", "firefox.scope")
        self.assertIn("состояние сохранено для повторной очистки", str(raised.exception))
        self.assertEqual(session.count(), 1)
        helper.fail_remove = False
        self.assertTrue(session.request_stop("firefox.desktop", timeout=1))
        self.assertEqual(session.count(), 0)

    def test_request_stop_waits_for_scope_removal(self):
        session = SplitTunnelSession(FakeHelper())
        app = self.make_app(session, "firefox.desktop", "firefox.scope")
        worker = threading.Thread(target=lambda: (
            app.stop_event.wait(1), session.end_app("firefox.desktop")
        ))
        worker.start()
        self.assertTrue(session.request_stop("firefox.desktop", timeout=2))
        worker.join(timeout=1)
        self.assertFalse(worker.is_alive())
        self.assertEqual(session.count(), 0)


if __name__ == "__main__":
    unittest.main()
