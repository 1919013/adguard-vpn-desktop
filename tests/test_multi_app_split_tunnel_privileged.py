"""Regression tests for independent, concurrent per-application VPN policies."""
import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from services.multi_app_split_tunnel_privileged import (
    MultiApplicationSplitTunnelHelper, state_path_for_scope, table_for_scope,
)
from services.split_tunnel_privileged import HelperError


class FakeRunner:
    def __init__(self):
        self.calls = []
        self.tables = {}
        self.rules = []

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), kwargs.get("input")))
        out = ""
        code = 0
        if argv[:3] == ["nft", "list", "tables"]:
            out = "\n".join(f"table inet {name}" for name in self.tables)
        elif argv[:3] == ["ip", "-j", "rule"] and argv[3:5] == ["show"]:
            out = json.dumps(self.rules)
        elif argv[:3] == ["nft", "-f", "-"]:
            batch = kwargs.get("input") or ""
            first = next((line for line in batch.splitlines() if line.startswith("add table inet ")), None)
            if first:
                name = first.split()[3]
                self.tables[name] = batch
        elif argv[:3] == ["ip", "rule", "add"]:
            args = argv[3:]
            self.rules.append({
                "priority": args[1],
                "fwmark": args[3],
                "table": args[5],
            })
        elif argv[:3] == ["ip", "rule", "del"]:
            args = argv[3:]
            target = (args[1], args[3], args[5])
            self.rules = [
                rule for rule in self.rules
                if (str(rule.get("priority")), str(rule.get("fwmark")), str(rule.get("table"))) != target
            ]
        elif argv[:3] == ["nft", "list", "table"]:
            name = argv[4]
            if name in self.tables:
                first = self.tables[name].splitlines()[0]
                out = first
            else:
                code, out = 1, "No such file or directory"
        elif argv[:3] == ["nft", "list", "chain"]:
            name, chain = argv[4], argv[5]
            batch = self.tables.get(name)
            if batch is None:
                code, out = 1, "No such file or directory"
            else:
                lines = [line for line in batch.splitlines() if f" {name} {chain} " in line]
                out = "\n".join(lines)
        elif argv[:3] == ["nft", "delete", "table"]:
            self.tables.pop(argv[4], None)
        return SimpleNamespace(returncode=code, stdout=out)


class MultiApplicationSplitTunnelTests(unittest.TestCase):
    def _cgroup(self, root, scope):
        value = f"/user.slice/user-1000.slice/user@1000.service/app.slice/{scope}"
        target = root.joinpath(*[part for part in value.split("/") if part])
        target.mkdir(parents=True)
        (target / "cgroup.procs").write_text("")
        return value

    def test_two_apps_have_independent_tables_rules_and_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "state"
            cgroups = root / "cgroup"
            cgroups.mkdir()
            runner = FakeRunner()
            helper = MultiApplicationSplitTunnelHelper(
                state_dir=state, runner=runner, euid=lambda: 0,
                owner_uid=os.getuid, caller_uid=lambda: 1000,
                which=lambda name: "/usr/sbin/nft", cgroup_root=cgroups,
            )
            scope_a, scope_b = "app-a.scope", "app-b.scope"
            path_a = self._cgroup(cgroups, scope_a)
            path_b = self._cgroup(cgroups, scope_b)
            common = {
                "level": 5, "table": 880, "tunnel_interface": "tun0",
                "dns_servers": ["46.243.231.30"],
            }
            result_a = helper.apply(
                scope=scope_a, cgroup_path=path_a, mark=0xAD123456,
                priority=1061, **common,
            )
            # Simulate both GUI workers having planned from the same stale
            # ip-rule snapshot: the privileged lock/helper must allocate a
            # different free priority for the second app.
            result_b = helper.apply(
                scope=scope_b, cgroup_path=path_b, mark=0xAD654321,
                priority=1061, **common,
            )
            self.assertEqual(result_b["priority"], 1062)
            self.assertNotEqual(result_a["nft_table"], result_b["nft_table"])
            self.assertNotEqual(table_for_scope(scope_a, 1000), table_for_scope(scope_b, 1000))
            self.assertTrue(state_path_for_scope(scope_a, state, 1000).exists())
            self.assertTrue(state_path_for_scope(scope_b, state, 1000).exists())
            self.assertEqual(len(runner.rules), 2)
            self.assertTrue(helper.verify_active(
                scope=scope_a, level=5, table=880, cgroup_path=path_a,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            ))
            self.assertTrue(helper.verify_active(
                scope=scope_b, level=5, table=880, cgroup_path=path_b,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD654321, priority=1062,
            ))

            helper.remove(scope=scope_a)
            self.assertFalse(state_path_for_scope(scope_a, state, 1000).exists())
            self.assertTrue(state_path_for_scope(scope_b, state, 1000).exists())
            self.assertIn(table_for_scope(scope_b, 1000), runner.tables)
            self.assertEqual(len(runner.rules), 1)
            helper.remove(scope=scope_b)
            self.assertFalse(state_path_for_scope(scope_b, state, 1000).exists())
            self.assertEqual(runner.tables, {})
            self.assertEqual(runner.rules, [])

    def test_loopback_is_allowed_before_non_tunnel_egress_drop(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cgroups = root / "cgroup"
            cgroups.mkdir()
            scope = "app-loopback.scope"
            cgroup_path = self._cgroup(cgroups, scope)
            runner = FakeRunner()
            helper = MultiApplicationSplitTunnelHelper(
                state_dir=root / "state", runner=runner, euid=lambda: 0,
                owner_uid=os.getuid, caller_uid=lambda: 1000,
                which=lambda name: "/usr/sbin/nft", cgroup_root=cgroups,
            )
            result = helper.apply(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            )
            batch = runner.tables[result["nft_table"]]
            dns_drops = [
                batch.index(f'oifname "lo" {protocol} dport {port} drop')
                for protocol, port in (("udp", 53), ("tcp", 53), ("udp", 853), ("tcp", 853))
            ]
            loopback = batch.index('oifname "lo" accept')
            drop = batch.index('oifname != "tun0" drop')
            self.assertLess(max(dns_drops), loopback)
            self.assertLess(loopback, drop)
            self.assertTrue(helper.verify_active(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            ))
            runner.tables[result["nft_table"]] = batch.replace(
                f'add rule inet {result["nft_table"]} app_guard meta mark 0xad123456 oifname "lo" udp dport 53 drop\n',
                "",
            )
            self.assertFalse(helper.verify_active(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            ))
            runner.tables[result["nft_table"]] = batch.replace(
                f'add rule inet {result["nft_table"]} app_guard meta mark 0xad123456 oifname "lo" accept\n',
                "",
            )
            self.assertFalse(helper.verify_active(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            ))

    def test_verify_rejects_broadened_fwmark_mask(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cgroups = root / "cgroup"
            cgroups.mkdir()
            scope = "app-mask.scope"
            cgroup_path = self._cgroup(cgroups, scope)
            runner = FakeRunner()
            helper = MultiApplicationSplitTunnelHelper(
                state_dir=root / "state", runner=runner, euid=lambda: 0,
                owner_uid=os.getuid, caller_uid=lambda: 1000,
                which=lambda name: "/usr/sbin/nft", cgroup_root=cgroups,
            )
            helper.apply(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            )
            self.assertTrue(helper.verify_active(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            ))
            runner.rules[0]["fwmark"] = "0xad123456/0xff000000"
            self.assertFalse(helper.verify_active(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            ))

    def test_verify_rejects_duplicate_or_overlapping_fwmark_rules(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cgroups = root / "cgroup"
            cgroups.mkdir()
            scope = "app-overlap.scope"
            cgroup_path = self._cgroup(cgroups, scope)
            runner = FakeRunner()
            helper = MultiApplicationSplitTunnelHelper(
                state_dir=root / "state", runner=runner, euid=lambda: 0,
                owner_uid=os.getuid, caller_uid=lambda: 1000,
                which=lambda name: "/usr/sbin/nft", cgroup_root=cgroups,
            )
            helper.apply(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            )
            runner.rules.append(dict(runner.rules[0]))
            self.assertFalse(helper.verify_active(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            ))
            runner.rules.pop()
            runner.rules.append({
                "priority": "1050", "fwmark": "0xad000000/0xff000000",
                "table": "881",
            })
            self.assertFalse(helper.verify_active(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            ))

    def test_state_and_removal_are_bound_to_requesting_user(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cgroups = root / "cgroup"
            cgroups.mkdir()
            scope = "app-private.scope"
            cgroup_path = self._cgroup(cgroups, scope)
            runner = FakeRunner()
            common = {
                "state_dir": root / "state", "runner": runner, "euid": lambda: 0,
                "owner_uid": os.getuid, "which": lambda name: "/usr/sbin/nft",
                "cgroup_root": cgroups,
            }
            user_a = MultiApplicationSplitTunnelHelper(caller_uid=lambda: 1000, **common)
            user_a.apply(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xAD123456, priority=1061,
            )
            self.assertTrue(state_path_for_scope(scope, root / "state", 1000).exists())
            self.assertNotEqual(table_for_scope(scope, 1000), table_for_scope(scope, 2000))

            user_b = MultiApplicationSplitTunnelHelper(caller_uid=lambda: 2000, **common)
            self.assertFalse(user_b.remove(scope=scope, allow_running=True)["removed"])
            self.assertTrue(state_path_for_scope(scope, root / "state", 1000).exists())
            with self.assertRaisesRegex(HelperError, "текущего пользователя"):
                user_b.apply(
                    scope=scope, level=5, table=880,
                    cgroup_path=cgroup_path, tunnel_interface="tun0",
                    dns_servers=["46.243.231.30"], mark=0xAD654321,
                    priority=1062,
                )

    def test_running_app_can_only_be_removed_with_explicit_allow_running(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cgroups = root / "cgroup"
            cgroups.mkdir()
            scope = "app-live.scope"
            cgroup_path = self._cgroup(cgroups, scope)
            process_file = cgroups.joinpath(*[p for p in cgroup_path.split("/") if p]) / "cgroup.procs"
            process_file.write_text("123\n")
            runner = FakeRunner()
            helper = MultiApplicationSplitTunnelHelper(
                state_dir=root / "state", runner=runner, euid=lambda: 0,
                owner_uid=os.getuid, caller_uid=lambda: 1000,
                which=lambda name: "/usr/sbin/nft", cgroup_root=cgroups,
            )
            helper.apply(
                scope=scope, level=5, table=880, cgroup_path=cgroup_path,
                tunnel_interface="tun0", dns_servers=["46.243.231.30"],
                mark=0xADABCDEF, priority=1061,
            )
            with self.assertRaisesRegex(HelperError, "ещё содержит процессы"):
                helper.remove(scope=scope)
            self.assertTrue(helper.remove(scope=scope, allow_running=True)["removed"])


if __name__ == "__main__":
    unittest.main()
