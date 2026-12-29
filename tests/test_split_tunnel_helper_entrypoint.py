"""Ensure the installed pkexec entry point invokes the shared-scope helper."""
import contextlib
import io
import json
import os
import unittest
from pathlib import Path
from unittest import mock

from services import split_tunnel_privileged


class SplitTunnelHelperEntrypointTests(unittest.TestCase):
    def test_installed_script_targets_shared_scope_helper(self):
        script = Path("tools/adguard-vpn-desktop-helper").read_text(encoding="utf-8")
        self.assertIn("from services.split_tunnel_privileged import main", script)
        self.assertNotIn("from services.multi_app_split_tunnel_privileged import main", script)

    def test_main_exposes_add_and_remove_scope_operations(self):
        class FakeHelper:
            def __init__(self):
                self.expected_uid = None
            def add_scope(self, **kwargs):
                return {"added": True, "scope": kwargs["scope"]}
            def remove_scope(self, **kwargs):
                return {"removed": True, "scope": kwargs["scope"]}

        args = [
            "add-scope", "--scope", "firefox.scope", "--level", "5",
            "--cgroup", "/user.slice/user-1000.slice/user@1000.service/app.slice/firefox.scope",
            "--tunnel", "tun0", "--dns-server", "94.140.14.14",
        ]
        output = io.StringIO()
        with mock.patch.object(split_tunnel_privileged, "SplitTunnelPrivilegedHelper", FakeHelper), \
             mock.patch.dict(os.environ, {"PKEXEC_UID": "1000"}), \
             contextlib.redirect_stdout(output):
            self.assertEqual(split_tunnel_privileged.main(args), 0)
        self.assertEqual(json.loads(output.getvalue()), {"added": True, "scope": "firefox.scope"})

        args = [
            "remove-scope", "--scope", "firefox.scope", "--level", "5",
            "--cgroup", "/user.slice/user-1000.slice/user@1000.service/app.slice/firefox.scope",
        ]
        output = io.StringIO()
        with mock.patch.object(split_tunnel_privileged, "SplitTunnelPrivilegedHelper", FakeHelper), \
             mock.patch.dict(os.environ, {"PKEXEC_UID": "1000"}), \
             contextlib.redirect_stdout(output):
            self.assertEqual(split_tunnel_privileged.main(args), 0)
        self.assertEqual(json.loads(output.getvalue()), {"removed": True, "scope": "firefox.scope"})


if __name__ == "__main__":
    unittest.main()
