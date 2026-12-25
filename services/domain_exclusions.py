"""Safe adapter for AdGuard VPN CLI's native site-exclusions feature.

Domain rules are stored and enforced by the official CLI, not translated into
kernel IP routes by this wrapper.
"""
from __future__ import annotations

import re
from typing import Callable

from core.commands import run_cli


class DomainRuleError(ValueError):
    pass


def _ascii_domain(value: str, *, allow_single_label: bool = False) -> str:
    if not isinstance(value, str):
        raise DomainRuleError("Домен должен быть текстовой строкой.")
    raw = value.strip()
    if raw.endswith("."):
        raw = raw[:-1]
    if raw.endswith(".") or not raw or any(
        char in raw for char in ("/", ":", "@", "?", "#", "*")
    ) or any(char.isspace() for char in raw):
        raise DomainRuleError("Введите доменное имя без URL, пути, порта или маски.")
    try:
        ascii_name = raw.encode("idna").decode("ascii").lower()
    except UnicodeError as exc:
        raise DomainRuleError("Не удалось преобразовать IDN-домен в punycode.") from exc
    if len(ascii_name) > 253:
        raise DomainRuleError("Домен слишком длинный.")
    labels = ascii_name.split(".")
    if len(labels) < 2 and not allow_single_label:
        raise DomainRuleError("Укажите полное доменное имя как минимум из двух меток.")
    for label in labels:
        if not label or len(label) > 63 or not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?", label):
            raise DomainRuleError("Домен содержит недопустимую метку.")
    return ascii_name


def normalize_domain_rule(value: str, kind: str) -> str:
    """Return CLI pattern: exact host or wildcard for a whole suffix zone."""
    if kind == "zone":
        suffix = value.strip()
        if suffix.startswith("."):
            suffix = suffix[1:]
        return "*." + _ascii_domain(suffix, allow_single_label=True)
    if kind == "exact":
        if value.strip().startswith("."):
            raise DomainRuleError("Для точного домена не ставьте точку в начале.")
        return _ascii_domain(value)
    raise DomainRuleError("Неизвестный тип доменного правила.")


def run_exclusion_command(args: list[str], runner: Callable = run_cli) -> tuple[int, str]:
    return runner(["site-exclusions", *args], timeout=12)


def inspect_general_exclusions(runner: Callable = run_cli) -> dict:
    mode_code, mode_output = run_exclusion_command(["mode"], runner)
    list_code, list_output = run_exclusion_command(
        ["show", "--for-mode", "general"], runner
    )
    if mode_code:
        raise RuntimeError("Не удалось определить режим исключений: " + mode_output)
    if list_code:
        raise RuntimeError("Не удалось прочитать общий список исключений: " + list_output)
    lowered = mode_output.casefold()
    if "selective" in lowered:
        mode = "selective"
    elif "general" in lowered:
        mode = "general"
    else:
        mode = "unknown"
    return {"mode": mode, "mode_output": mode_output, "exclusions": list_output}


def add_domain_rule(value: str, kind: str, runner: Callable = run_cli) -> tuple[int, str, str]:
    pattern = normalize_domain_rule(value, kind)
    code, output = run_exclusion_command(
        ["add", pattern, "--for-mode", "general"], runner
    )
    return code, output, pattern


def remove_domain_rule(value: str, kind: str, runner: Callable = run_cli) -> tuple[int, str, str]:
    pattern = normalize_domain_rule(value, kind)
    code, output = run_exclusion_command(
        ["remove", pattern, "--for-mode", "general"], runner
    )
    return code, output, pattern
