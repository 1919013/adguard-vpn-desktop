"""Contract tests for the fixed-argument polkit split-tunnel client."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from services.polkit_split_tunnel import PolkitSplitTunnelClient, PolkitSplitTunnelError


class PolkitSplitTunnelClientTests(unittest.TestCase):
    def make_client(self, response):
        responses = list(response) if isinstance(response, list) else [response]
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        helper = Path(temp.name) / "helper"
        helper.write_text("#!/bin/sh\\n", encoding="utf-8")
        helper.chmod(0o755)
        calls = []

        def runner(argv, **kwargs):
            calls.append(list(argv))
            payload = responses.pop(0) if len(responses) > 1 else responses[0]
            return SimpleNamespace(returncode=0, stdout=json.dumps(payload))

        patcher = mock.patch("services.polkit_split_tunnel.shutil.which", return_value="/usr/bin/pkexec")
        patcher.start()
        self.addCleanup(patcher.stop)
        return PolkitSplitTunnelClient(helper=helper, runner=runner), calls

    def test_apply_and_verify_include_exact_shared_mark_and_policy(self):
        client, calls = self.make_client([
            {"active": True, "mark": "0xad000001", "priority": 1061},
            {"ready": True},
        ])
        args = dict(
            scope="app-firefox.scope", level=5, table=880,
            cgroup_path="/user.slice/user-1000.slice/user@1000.service/app.slice/app-firefox.scope",
            tunnel="tun0", dns_servers=("94.140.14.14",),
            priority=1061,
        )
        self.assertTrue(client.apply(**args)["active"])
        self.assertTrue(client.verify(**args))
        self.assertNotIn("--mark", calls[1])
        self.assertNotIn("--mark", calls[0])
        self.assertIn("--table", calls[0])
        self.assertIn("880", calls[0])

    def test_add_and_remove_scope_use_state_owned_shared_policy(self):
        client, calls = self.make_client({"added": True, "count": 2})
        result = client.add_scope(
            scope="app-chrome.scope", level=5,
            cgroup_path="/user.slice/user-1000.slice/user@1000.service/app.slice/app-chrome.scope",
            tunnel="tun0", dns_servers=("94.140.14.14",),
        )
        self.assertTrue(result["added"])
        self.assertIn("add-scope", calls[0])
        self.assertNotIn("--mark", calls[0])
        self.assertNotIn("--table", calls[0])

        client, calls = self.make_client({"removed": True, "count": 1})
        result = client.remove_scope(
            scope="app-chrome.scope", level=5,
            cgroup_path="/user.slice/user-1000.slice/user@1000.service/app.slice/app-chrome.scope",
        )
        self.assertTrue(result["removed"])
        self.assertIn("remove-scope", calls[0])
        self.assertIn("--cgroup", calls[0])

        client, calls = self.make_client({"removed": True})
        self.assertTrue(client.remove()["removed"])
        self.assertEqual(calls[0][2], "remove")
        self.assertEqual(len(calls[0]), 3)

    def test_invalid_scope_is_rejected_before_pkexec(self):
        client, calls = self.make_client({"added": True})
        with self.assertRaises(PolkitSplitTunnelError):
            client.add_scope(
                scope="../../bad.scope", level=5, cgroup_path="/bad",
                tunnel="tun0", dns_servers=("94.140.14.14",),
            )
        self.assertEqual(calls, [])


if __name__ == "__main__":
    unittest.main()
