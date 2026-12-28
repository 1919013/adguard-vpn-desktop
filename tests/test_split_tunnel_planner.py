"""Fail-closed split-tunnel transaction planner tests."""
import unittest

from services.routing_inspector import RoutingSnapshot
from services.split_tunnel_planner import build_split_tunnel_plan


def snapshot():
    return RoutingSnapshot(
        connected=True,
        tunnel_interface="tun0",
        vpn_tables=("880",),
        ipv4_routes=(
            {"dst": "default", "dev": "tun0", "table": 880},
            {"dst": "default", "dev": "enp1s0", "table": "main", "gateway": "192.168.17.1"},
        ),
        ipv6_routes=(
            {"dst": "::/0", "dev": "tun0", "table": 880},
            {"dst": "::/0", "dev": "enp1s0", "table": "main"},
        ),
        rules=({"priority": 0, "table": "local"}, {"priority": 32766, "table": "main"}),
        warnings=(),
    )


class SplitTunnelPlannerTests(unittest.TestCase):
    def test_fails_closed_without_script_and_dns_policy(self):
        plan = build_split_tunnel_plan(
            snapshot(),
            "/user.slice/user-1000.slice/user@1000.service/app.slice/adguard-vpn-firefox.scope",
            routing_mode="AUTO",
        )
        self.assertFalse(plan.ready)
        self.assertIsNone(plan.nft_batch)
        self.assertTrue(any("SCRIPT" in reason for reason in plan.reasons))
        self.assertTrue(any("DNS" in reason for reason in plan.reasons))

    def test_builds_transaction_only_when_all_safety_gates_pass(self):
        plan = build_split_tunnel_plan(
            snapshot(),
            "/user.slice/user-1000.slice/user@1000.service/app.slice/adguard-vpn-firefox.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertTrue(plan.ready)
        self.assertIn("type route hook output priority mangle", plan.nft_batch)
        self.assertIn("socket cgroupv2 level 5 adguard-vpn-firefox.scope", plan.nft_batch)
        self.assertEqual(plan.route_table, 880)
        self.assertIn("lookup 880", " ".join(plan.ip_rule_add))
        self.assertIn("del", plan.ip_rule_delete)

    def test_rejects_full_tunnel_script_routes_in_main_table(self):
        base = snapshot()
        full_tunnel = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=base.ipv4_routes + (
                {"dst": "0.0.0.0/1", "dev": "tun0", "table": "main"},
                {"dst": "128.0.0.0/1", "dev": "tun0", "table": "main"},
            ),
            ipv6_routes=base.ipv6_routes + (
                {"dst": "2000::/3", "dev": "tun0", "table": "main"},
            ),
            rules=base.rules,
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            full_tunnel,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertFalse(plan.ready)
        self.assertIsNone(plan.nft_batch)
        self.assertTrue(any("невыбранные приложения" in reason for reason in plan.reasons))

    def test_rejects_even_narrow_main_table_route_through_tun(self):
        base = snapshot()
        partial_capture = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=base.ipv4_routes + (
                {"dst": "203.0.113.0/24", "dev": "tun0", "table": "main"},
            ),
            ipv6_routes=base.ipv6_routes,
            rules=base.rules,
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            partial_capture,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertFalse(plan.ready)
        self.assertIsNone(plan.nft_batch)
        self.assertTrue(any("203.0.113.0/24" in reason for reason in plan.reasons))
        self.assertTrue(any("невыбранные приложения" in reason for reason in plan.reasons))

    def test_requires_direct_main_defaults_for_unselected_apps(self):
        base = snapshot()
        no_direct = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=(base.ipv4_routes[0],),
            ipv6_routes=(base.ipv6_routes[0],),
            rules=base.rules,
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            no_direct,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertFalse(plan.ready)
        self.assertTrue(any("IPv4" in reason for reason in plan.reasons))

    def test_rejects_unmarked_rule_to_any_other_table_with_tun_route(self):
        base = snapshot()
        secondary_tun_route = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=base.ipv4_routes + (
                {"dst": "203.0.113.0/24", "dev": "tun0", "table": 881},
            ),
            ipv6_routes=base.ipv6_routes,
            rules=base.rules + ({"priority": 110, "table": 881},),
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            secondary_tun_route,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertFalse(plan.ready)
        self.assertTrue(any("таблицы 881" in reason for reason in plan.reasons))

    def test_allows_no_physical_ipv6_default_without_global_vpn_rule(self):
        base = snapshot()
        no_physical_v6 = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=base.ipv4_routes,
            ipv6_routes=(base.ipv6_routes[0],),
            rules=base.rules,
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            no_physical_v6,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertTrue(plan.ready, plan.reasons)

    def test_rejects_unmarked_policy_rule_to_vpn_table(self):
        base = snapshot()
        global_vpn_rule = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=base.ipv4_routes,
            ipv6_routes=base.ipv6_routes,
            rules=base.rules + ({"priority": 100, "table": 880},),
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            global_vpn_rule,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertFalse(plan.ready)
        self.assertTrue(any("немаркированное ip rule" in reason for reason in plan.reasons))

    def test_requires_both_ip_families(self):
        base = snapshot()
        incomplete = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=base.ipv4_routes,
            ipv6_routes=(),
            rules=base.rules,
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            incomplete,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertFalse(plan.ready)
        self.assertTrue(any("IPv6" in reason for reason in plan.reasons))

    def test_avoids_existing_rule_priority_and_mark_collision(self):
        base = snapshot()
        conflict = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=base.ipv4_routes,
            ipv6_routes=base.ipv6_routes,
            rules=base.rules + (
                {"priority": 1061, "fwmark": "0xad61", "table": 880},
            ),
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            conflict,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
        )
        self.assertFalse(plan.ready)
        self.assertTrue(any("метк" in reason.casefold() for reason in plan.reasons))
        self.assertNotEqual(plan.rule_priority, 1061)


    def test_requires_both_families_in_the_same_selected_vpn_table(self):
        base = snapshot()
        split_tables = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=base.ipv4_routes,
            ipv6_routes=({"dst": "::/0", "dev": "tun0", "table": 881},),
            rules=base.rules,
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            split_tables,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertFalse(plan.ready)
        self.assertIsNone(plan.nft_batch)
        self.assertTrue(any("IPv6" in reason and "880" in reason for reason in plan.reasons))

    def test_rejects_route_through_tunnel_when_route_table_is_missing(self):
        base = snapshot()
        missing_table = RoutingSnapshot(
            connected=base.connected,
            tunnel_interface=base.tunnel_interface,
            vpn_tables=base.vpn_tables,
            ipv4_routes=({"dst": "default", "dev": "tun0"},),
            ipv6_routes=base.ipv6_routes,
            rules=base.rules,
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            missing_table,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
            nft_table_absent=True,
        )
        self.assertFalse(plan.ready)
        self.assertTrue(any("IPv4" in reason for reason in plan.reasons))

    def test_rejects_multiple_vpn_tables(self):
        base = snapshot()
        ambiguous = RoutingSnapshot(
            connected=True,
            tunnel_interface="tun0",
            vpn_tables=("880", "881"),
            ipv4_routes=base.ipv4_routes,
            ipv6_routes=base.ipv6_routes,
            rules=base.rules,
            warnings=(),
        )
        plan = build_split_tunnel_plan(
            ambiguous,
            "/user.slice/user-1000.slice/user@1000.service/app.slice/test.scope",
            routing_mode="SCRIPT",
            dns_policy_ready=True,
        )
        self.assertFalse(plan.ready)
        self.assertIsNone(plan.route_table)


if __name__ == "__main__":
    unittest.main()
