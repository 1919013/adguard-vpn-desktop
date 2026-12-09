"""Curated public DNS provider catalogue for the DNS settings UI.

Addresses are IP literals suitable for NetworkManager's system resolver.
DNS-over-HTTPS/TLS endpoints are intentionally not advertised as supported:
NetworkManager's plain DNS server setting does not enable encrypted DNS.
"""
from __future__ import annotations

import ipaddress

PROVIDERS = {
    "adguard": {
        "label": "AdGuard DNS",
        "modes": {
            "default": {
                "label": "Обычный (блокировка рекламы и трекеров)",
                "ipv4": ("94.140.14.14", "94.140.15.15"),
                "ipv6": ("2a10:50c0::ad1:ff", "2a10:50c0::ad2:ff"),
            },
            "non_filtering": {
                "label": "Без фильтрации",
                "ipv4": ("94.140.14.140", "94.140.14.141"),
                "ipv6": ("2a10:50c0::1:ff", "2a10:50c0::2:ff"),
            },
            "family": {
                "label": "Семейный (взрослый контент и вредоносные сайты)",
                "ipv4": ("94.140.14.15", "94.140.15.16"),
                "ipv6": ("2a10:50c0::bad1:ff", "2a10:50c0::bad2:ff"),
            },
        },
    },
    "google": {
        "label": "Google Public DNS",
        "modes": {
            "standard": {
                "label": "Обычный",
                "ipv4": ("8.8.8.8", "8.8.4.4"),
                "ipv6": ("2001:4860:4860::8888", "2001:4860:4860::8844"),
            },
        },
    },
    "cloudflare": {
        "label": "Cloudflare",
        "modes": {
            "standard": {
                "label": "Обычный",
                "ipv4": ("1.1.1.1", "1.0.0.1"),
                "ipv6": ("2606:4700:4700::1111", "2606:4700:4700::1001"),
            },
            "security": {
                "label": "Защита от вредоносных доменов",
                "ipv4": ("1.1.1.2", "1.0.0.2"),
                "ipv6": ("2606:4700:4700::1112", "2606:4700:4700::1002"),
            },
            "family": {
                "label": "Семейный (вредоносные сайты и контент для взрослых)",
                "ipv4": ("1.1.1.3", "1.0.0.3"),
                "ipv6": ("2606:4700:4700::1113", "2606:4700:4700::1003"),
            },
        },
    },
    "quad9": {
        "label": "Quad9",
        "modes": {
            "security": {
                "label": "Защита от вредоносных доменов (рекомендуемый)",
                "ipv4": ("9.9.9.9", "149.112.112.112"),
                "ipv6": ("2620:fe::fe", "2620:fe::9"),
            },
            "unsecured": {
                "label": "Без блокировки",
                "ipv4": ("9.9.9.10", "149.112.112.10"),
                "ipv6": ("2620:fe::10", "2620:fe::fe:10"),
            },
        },
    },
    "opendns": {
        "label": "OpenDNS",
        "modes": {
            "standard": {
                "label": "Обычный",
                "ipv4": ("208.67.222.222", "208.67.220.220"),
                "ipv6": ("2620:119:35::35", "2620:119:53::53"),
            },
        },
    },
    "mullvad": {
        "label": "Mullvad DNS",
        "modes": {
            "standard": {
                "label": "Обычный",
                "ipv4": ("194.242.2.2",),
                "ipv6": ("2a07:e340::2",),
            },
            "adblock": {
                "label": "Блокировка рекламы и трекеров",
                "ipv4": ("194.242.2.3",),
                "ipv6": ("2a07:e340::3",),
            },
            "family": {
                "label": "Семейный",
                "ipv4": ("194.242.2.4",),
                "ipv6": ("2a07:e340::4",),
            },
        },
    },
}


def provider_ids() -> tuple[str, ...]:
    return tuple(PROVIDERS)


def mode_ids(provider_id: str) -> tuple[str, ...]:
    try:
        return tuple(PROVIDERS[provider_id]["modes"])
    except KeyError as exc:
        raise ValueError("Неизвестный DNS-провайдер") from exc


def resolve(provider_id: str, mode_id: str) -> dict[str, tuple[str, ...]]:
    """Return validated IPv4/IPv6 addresses for a provider mode."""
    try:
        mode = PROVIDERS[provider_id]["modes"][mode_id]
    except KeyError as exc:
        raise ValueError("Неизвестный провайдер или режим DNS") from exc
    result = {}
    for family in ("ipv4", "ipv6"):
        addresses = tuple(mode[family])
        expected_version = 4 if family == "ipv4" else 6
        if any(ipaddress.ip_address(address).version != expected_version for address in addresses):
            raise ValueError("В каталоге обнаружен адрес DNS неверного семейства")
        result[family] = addresses
    return result


def validate_custom(ipv4: str, ipv6: str) -> dict[str, tuple[str, ...]]:
    """Parse comma/space-separated custom addresses, rejecting family mismatches."""
    result = {"ipv4": [], "ipv6": []}
    for raw, family, version in ((ipv4, "ipv4", 4), (ipv6, "ipv6", 6)):
        for value in raw.replace(",", " ").split():
            address = str(ipaddress.ip_address(value))
            if ipaddress.ip_address(address).version != version:
                raise ValueError(f"Адрес {value} не относится к {family}")
            if address not in result[family]:
                result[family].append(address)
    if not result["ipv4"] and not result["ipv6"]:
        raise ValueError("Укажите хотя бы один DNS-адрес")
    return {key: tuple(value) for key, value in result.items()}
