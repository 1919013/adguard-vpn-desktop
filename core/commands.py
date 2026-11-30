"""Safe command execution for the AdGuard VPN CLI."""
from __future__ import annotations

import subprocess
from collections.abc import Sequence

CLI = "adguardvpn-cli"


def _decode_output(value: str | bytes | None) -> str:
    """Normalize subprocess output; TimeoutExpired may expose bytes even in text mode."""
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def run_cli(args: Sequence[str], timeout: int = 25) -> tuple[int, str]:
    """Run the CLI without a shell and return (exit_code, combined_output)."""
    if isinstance(args, (str, bytes)) or not all(isinstance(arg, str) for arg in args):
        return 2, "Аргументы команды должны быть последовательностью строк."
    try:
        result = subprocess.run(
            [CLI, *args],
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            check=False,
        )
        return result.returncode, result.stdout.strip()
    except FileNotFoundError:
        return 127, "Не найден adguardvpn-cli. Установите официальный AdGuard VPN CLI."
    except subprocess.TimeoutExpired as error:
        # Preserve diagnostics emitted before the timeout. In particular, the
        # connection UI needs "Unable to fetch locations" to offer its explicit
        # automatic/last-server fallback instead of hiding it behind a generic
        # timeout message.
        partial_output = _decode_output(error.stdout or error.output).strip()
        timeout_message = "Команда выполняется слишком долго (превышено время ожидания)."
        output = f"{partial_output}\n{timeout_message}" if partial_output else timeout_message
        return 124, output
    except Exception as error:
        return 1, str(error)
