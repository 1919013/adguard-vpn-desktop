from pathlib import Path

import pytest

from services.networkmanager_dns import (
    NetworkManagerDNSInventory,
    NetworkManagerDNSError,
    _csv_values,
    _split_nmcli,
)


def test_nmcli_terse_parser_preserves_escaped_colons_and_backslashes():
    assert _split_nmcli(r"Office\\: VLAN:uuid-1:ethernet:enp1s0") == [
        ["Office: VLAN", "uuid-1", "ethernet", "enp1s0"]
    ]


def test_csv_values_splits_nmcli_dns_lists():
    assert _csv_values("1.1.1.1, 8.8.8.8;2001:4860:4860::8888") == [
        "1.1.1.1", "8.8.8.8", "2001:4860:4860::8888"
    ]


def test_inventory_is_read_only_and_reports_multiple_active_connections(tmp_path: Path):
    profile = "\\n".join([
        "connection.id:Wired",
        "connection.uuid:uuid-wired",
        "connection.type:802-3-ethernet",
        "ipv4.method:auto",
        "ipv4.ignore-auto-dns:no",
        "ipv4.dns:",
        "ipv4.dns-search:",
        "ipv4.dns-priority:0",
        "ipv6.method:auto",
        "ipv6.ignore-auto-dns:no",
        "ipv6.dns:",
        "ipv6.dns-search:",
        "ipv6.dns-priority:0",
    ])
    def runner(argv, timeout=12):
        if "general" in argv and "status" in argv:
            return 0, "STATE:connected"
        if "device" in argv and "show" in argv:
            return 0, "\\n".join([
                "GENERAL.DEVICE:enp1s0",
                "GENERAL.TYPE:ethernet",
                "IP4.DNS:192.168.17.3",
                "IP6.DNS:",
                "GENERAL.DEVICE:wlp2s0",
                "GENERAL.TYPE:wifi",
                "IP4.DNS:192.168.17.4",
                "IP6.DNS:",
            ])
        if "connection" in argv and "--active" in argv:
            return 0, "Wired:uuid-wired:802-3-ethernet:enp1s0\\nWiFi:uuid-wifi:802-11-wireless:wlp2s0"
        if "connection" in argv and "uuid" in argv:
            return 0, profile
        raise AssertionError(argv)

    resolv = tmp_path / "resolv.conf"
    resolv.write_text("nameserver 192.168.17.3\\nnameserver 192.168.17.4\\n")
    result = NetworkManagerDNSInventory(
        runner=runner, resolv_conf=resolv
    ).inspect()

    assert len(result["active_connections"]) == 2
    assert result["effective_interface_dns"] == ["192.168.17.3", "192.168.17.4"]
    assert result["resolver"]["nameservers"] == ["192.168.17.3", "192.168.17.4"]
    assert result["changes_made"] is False
    assert result["write_supported"] is False


def test_loopback_stub_is_detected(tmp_path: Path):
    resolv = tmp_path / "resolv.conf"
    resolv.write_text("nameserver 127.0.0.53\\n")
    inventory = NetworkManagerDNSInventory(
        runner=lambda argv, timeout=12: (0, ""),
        resolv_conf=resolv,
    )
    result = inventory._resolver_file()
    assert result["stub_detected"] is True


def test_dns_mutation_fails_closed():
    inventory = NetworkManagerDNSInventory()
    with pytest.raises(NetworkManagerDNSError, match="заблокировано"):
        inventory.apply_temporary_dns(["1.1.1.1"])
    with pytest.raises(NetworkManagerDNSError, match="не создаются"):
        inventory.restore_temporary_dns()
