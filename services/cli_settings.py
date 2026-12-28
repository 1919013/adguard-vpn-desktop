"""Safe, explicit controls for official AdGuard VPN CLI routing and DNS ownership."""
from __future__ import annotations

import os
import re
import stat
import subprocess
from pathlib import Path

from core.commands import run_cli
from services.polkit_dns import PolkitDNSClient
from core.commands import disconnect_cli


class CLISettingsError(RuntimeError):
    pass


def _key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _read_config(runner=run_cli) -> dict:
    code, output = runner(["config", "show"], timeout=12)
    if code:
        raise CLISettingsError(
            "Не удалось прочитать конфигурацию AdGuard VPN CLI: "
            + (output or f"код {code}")
        )
    values = {}
    aliases = {
        "mode": "vpn_mode",
        "vpnmode": "vpn_mode",
        "routingmode": "routing_mode",
        "tunroutingmode": "routing_mode",
        "tunnelroutingmode": "routing_mode",
        "vpntunnelroutingmode": "routing_mode",
        "changesystemdns": "change_system_dns",
    }
    for line in (output or "").splitlines():
        match = re.match(r"^\s*([^:=]+?)\s*[:=]\s*(.*?)\s*$", line)
        if not match:
            continue
        target = aliases.get(_key(match.group(1)))
        if target:
            values[target] = match.group(2).strip().strip('"').strip("'")
    if "routing_mode" not in values:
        raise CLISettingsError("CLI не сообщил текущий режим маршрутизации.")
    if "vpn_mode" not in values:
        raise CLISettingsError("CLI не сообщил режим VPN (TUN/SOCKS).")
    dns = values.get("change_system_dns")
    truth = {"on": True, "yes": True, "true": True, "enabled": True, "1": True,
             "off": False, "no": False, "false": False, "disabled": False, "0": False}
    dns_value = truth.get((dns or "").casefold())
    if dns_value is None:
        raise CLISettingsError("CLI не сообщил однозначное значение Change system DNS.")
    return {
        "vpn_mode": values["vpn_mode"].upper(),
        "routing_mode": values["routing_mode"].upper(),
        "change_system_dns": dns_value,
    }


def _require_disconnected(runner=run_cli) -> None:
    code, output = runner(["status"], timeout=10)
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output or "")
    if code != 0:
        raise CLISettingsError(
            "Не удалось достоверно проверить состояние VPN; режим не изменён. "
            + (clean or f"код {code}")
        )
    if re.search(r"(?im)^\s*(?:VPN\s+is\s+)?Connected\b", clean):
        raise CLISettingsError(
            "Сначала штатно отключите AdGuard VPN. Изменение AUTO/SCRIPT при активном "
            "туннеле запрещено, чтобы не оставить частично применённые системные маршруты."
        )
    if not re.search(r"(?im)^\s*(?:VPN\s+is\s+)?Disconnected\b", clean):
        raise CLISettingsError(
            "CLI не подтвердил отключённое состояние VPN; режим не изменён."
        )


def _vpn_connection_state(runner=run_cli) -> str:
    code, output = runner(["status"], timeout=10)
    clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output or "")
    if code != 0:
        return "unknown"
    if re.search(r"(?im)^\s*(?:VPN\s+is\s+)?Connected\b", clean):
        return "connected"
    if re.search(r"(?im)^\s*(?:VPN\s+is\s+)?Disconnected\b", clean):
        return "disconnected"
    return "unknown"


def route_script_status(home: Path | None = None) -> dict:
    """Inspect, but never create or edit, the official per-user route script."""
    base = Path(home) if home is not None else Path.home()
    path = base / ".local/share/adguardvpn-cli/setup_routes.sh"
    try:
        info = path.lstat()
    except OSError as exc:
        return {"path": str(path), "ready": False, "reason": "Файл route script не найден: " + str(exc)}
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        return {"path": str(path), "ready": False, "reason": "Route script должен быть обычным файлом, не символической ссылкой."}
    if info.st_size == 0:
        return {"path": str(path), "ready": False, "reason": "Route script пуст."}
    if not os.access(path, os.R_OK | os.X_OK):
        return {"path": str(path), "ready": False, "reason": "Route script должен быть доступен для чтения и исполнения текущему пользователю."}
    try:
        with path.open("r", encoding="utf-8") as stream:
            first_line = stream.readline(256).strip()
        if first_line not in {"#!/bin/sh", "#!/usr/bin/env sh"}:
            return {"path": str(path), "ready": False, "reason": "Route script должен использовать поддерживаемую оболочку /bin/sh."}
        check = subprocess.run(
            ["/bin/sh", "-n", str(path)],
            text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            timeout=5, check=False,
        )
        if check.returncode:
            return {"path": str(path), "ready": False, "reason": "Синтаксис route script не прошёл проверку /bin/sh -n: " + (check.stdout or "ошибка shell")}
    except (OSError, UnicodeError, subprocess.SubprocessError) as exc:
        return {"path": str(path), "ready": False, "reason": "Не удалось проверить route script: " + str(exc)}
    return {"path": str(path), "ready": True, "reason": ""}


def _recover_interrupted_cli_script(path: Path) -> dict:
    """Finish permissions only for the exact safe template written by a timed-out CLI."""
    try:
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
            raise CLISettingsError("После тайм-аута CLI появился не обычный файл route script.")
        if info.st_uid != os.getuid():
            raise CLISettingsError("Route script после тайм-аута принадлежит не текущему пользователю.")
        if info.st_size > 16384:
            raise CLISettingsError("Route script после тайм-аута имеет неожиданный размер; файл не изменён.")
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError) as exc:
        raise CLISettingsError("Не удалось безопасно проверить созданный CLI файл: " + str(exc)) from exc

    lines = [line.strip() for line in content.splitlines() if line.strip()]
    expected = (
        "#!/bin/sh",
        "ip route add 0.0.0.0/1 dev $1",
        "ip route add 128.0.0.0/1 dev $1",
        "ip -6 route add 2000::/3 dev $1 || true",
    )
    if len(lines) != 4 or tuple(lines) != expected:
        raise CLISettingsError(
            "CLI успел создать файл, но его содержимое не совпадает с проверенным "
            "шаблоном. Файл оставлен без изменений; приложите диагностику."
        )
    # The official CLI normally sets executable permissions after writing the
    # template. If its process times out in that narrow window, complete only
    # the missing owner-execute bit and remove unsafe group/world write access.
    safe_mode = (stat.S_IMODE(info.st_mode) & ~0o022) | stat.S_IXUSR
    try:
        os.chmod(path, safe_mode, follow_symlinks=False)
    except (OSError, NotImplementedError) as exc:
        raise CLISettingsError("Не удалось завершить права созданного route script: " + str(exc)) from exc
    result = route_script_status(path.parents[3])
    if not result["ready"]:
        raise CLISettingsError("Файл CLI создан, но проверка после восстановления не пройдена: " + result["reason"])
    result["recovered_after_timeout"] = True
    return result


def create_route_script(home: Path | None = None, runner=run_cli) -> dict:
    """Create the official route script using AdGuard VPN CLI's own command.

    Never overwrite an existing file. The CLI is responsible for creating the
    script with its documented permissions and template.
    """
    base = Path(home) if home is not None else Path.home()
    path = base / ".local/share/adguardvpn-cli/setup_routes.sh"
    try:
        path.lstat()
    except FileNotFoundError:
        pass
    except OSError as exc:
        raise CLISettingsError("Не удалось проверить путь route script: " + str(exc)) from exc
    else:
        raise CLISettingsError(
            f"Файл уже существует: {path}. Оболочка не перезаписывает его. "
            "Проверьте или отредактируйте существующий скрипт вручную."
        )

    # The official English KB documents create-route-script, while the
    # current Russian KB documents create-routes-script. Probe both spellings:
    # only try the alternative after a failed command and while the target file
    # is still absent. Never overwrite or retry after a file appeared.
    commands = (
        ["config", "create-route-script"],
        ["config", "create-routes-script"],
    )
    errors = []
    for command in commands:
        code, output = runner(command, timeout=30)
        if code == 0:
            break
        errors.append(" ".join(command) + ": " + (output or f"код {code}"))
        try:
            path.lstat()
        except FileNotFoundError:
            continue
        except OSError as exc:
            raise CLISettingsError(
                "Команда CLI завершилась ошибкой, а состояние route script "
                "не удалось проверить: " + str(exc)
            ) from exc
        if code == 124:
            recovered = _recover_interrupted_cli_script(path)
            recovered["cli_output"] = output or "CLI завершился по тайм-ауту после записи файла."
            return recovered
        raise CLISettingsError(
            "CLI вернул ошибку, но файл route script уже появился; повторную "
            "команду не запускаю во избежание изменения существующего файла. "
            + errors[-1]
        )
    else:
        raise CLISettingsError(
            "Не удалось создать route script ни одной из документированных "
            "команд AdGuard VPN CLI. " + " | ".join(errors)
        )
    result = route_script_status(base)
    if not result["ready"]:
        raise CLISettingsError(
            "CLI сообщил об успешном создании, но проверка скрипта не пройдена: "
            + result["reason"]
        )
    return result


class RoutingModeController:
    def __init__(self, runner=run_cli, home: Path | None = None, dns_client=None):
        self.runner = runner
        self.home = home
        self.dns_client = dns_client or PolkitDNSClient()

    def create_route_script(self) -> dict:
        """Create the missing route script via the official CLI command."""
        return create_route_script(self.home, self.runner)

    def status(self) -> dict:
        result = _read_config(self.runner)
        if self.home is None:
            script = route_script_status()
        else:
            script = route_script_status(self.home)
        result["route_script"] = script
        result["vpn_connection"] = _vpn_connection_state(self.runner)
        try:
            dns_state = self.dns_client.status()
            result["temporary_dns_active"] = (
                dns_state.get("active") if isinstance(dns_state, dict)
                and isinstance(dns_state.get("active"), bool) else None
            )
        except Exception:
            result["temporary_dns_active"] = None
        return result

    def set_change_system_dns(self, enabled: bool) -> dict:
        """Change the official CLI DNS ownership setting from this page."""
        from modules.dns import DNSController
        return DNSController(client=self.dns_client, cli_runner=self.runner).set_system_dns(enabled)

    def prepare_auto_mode(self) -> dict:
        """Switch back to whole-system AUTO routing with automatic disconnect."""
        current = self.status()
        if current["routing_mode"] == "AUTO":
            return current
        connection = current.get("vpn_connection", "unknown")
        if connection == "unknown":
            raise CLISettingsError("Не удалось достоверно определить состояние VPN; режим AUTO не изменён.")
        if connection == "connected":
            code, output = disconnect_cli(runner=self.runner, timeout=45)
            if code:
                raise CLISettingsError(
                    "Не удалось отключить VPN; режим AUTO не изменён. "
                    + (output or f"код {code}")
                )
        _require_disconnected(self.runner)
        result = self.set_mode("AUTO")
        result["preparation"] = {"disconnected_vpn": connection == "connected", "mode": "AUTO"}
        return result

    def prepare_script_mode(self) -> dict:
        """Perform the complete, user-confirmed AUTO -> SCRIPT preparation.

        Preflight first, then disconnect, create the official route script if
        absent, transfer DNS ownership to the CLI, and finally switch mode.
        If the final mode change fails after DNS was changed, restore the
        previous CLI DNS setting when possible.
        """
        current = self.status()
        if current["vpn_mode"] != "TUN":
            raise CLISettingsError(
                "Для раздельной маршрутизации нужен VPN mode TUN. Сейчас выбран "
                + current["vpn_mode"] + ". Измените режим VPN на TUN в настройках CLI и повторите."
            )
        if current["routing_mode"] == "SCRIPT":
            return current
        if current.get("temporary_dns_active") not in (True, False):
            raise CLISettingsError(
                "Не удалось достоверно определить состояние временного DNS оболочки; "
                "операция отменена без изменения настроек."
            )
        script = current["route_script"]
        if not script["ready"] and "не найден" not in script["reason"].casefold():
            raise CLISettingsError(
                "Файл route script уже существует, но не прошёл проверку. "
                "Оболочка не будет его перезаписывать. Подробности: " + script["reason"]
            )

        connection = current.get("vpn_connection", "unknown")
        if connection == "unknown":
            raise CLISettingsError("Не удалось достоверно определить состояние VPN; операция отменена.")
        if connection == "connected":
            code, output = disconnect_cli(runner=self.runner, timeout=45)
            if code:
                raise CLISettingsError(
                    "Не удалось отключить VPN; остальные настройки не менялись. "
                    + (output or f"код {code}")
                )
        _require_disconnected(self.runner)

        if not script["ready"]:
            try:
                script = self.create_route_script()
            except Exception as exc:
                raise CLISettingsError(
                    "VPN отключён, но создать route script не удалось. "
                    "Настройки DNS и режим маршрутизации не менялись. " + str(exc)
                ) from exc

        dns_was_enabled = current["change_system_dns"]
        try:
            # set_system_dns(True) also restores a wrapper-owned temporary DNS
            # transaction, even if the CLI setting already reads ON.
            self.set_change_system_dns(True)
        except Exception as exc:
            raise CLISettingsError(
                "Route script подготовлен, но включить Change system DNS "
                "или восстановить временный DNS не удалось. Режим остался прежним. "
                + str(exc)
            ) from exc

        try:
            result = self.set_mode("SCRIPT")
        except Exception as exc:
            if not dns_was_enabled:
                try:
                    self.set_change_system_dns(False)
                except Exception as rollback_exc:
                    raise CLISettingsError(
                        "Не удалось переключить режим SCRIPT: " + str(exc)
                        + ". Также не удалось вернуть Change system DNS в OFF: "
                        + str(rollback_exc)
                    ) from exc
            raise CLISettingsError(
                "Подготовка остановлена: " + str(exc)
                + (" Change system DNS возвращён в исходное состояние." if not dns_was_enabled else "")
            ) from exc
        result["preparation"] = {
            "disconnected_vpn": connection == "connected",
            "created_route_script": not current["route_script"]["ready"],
            "enabled_change_system_dns": not dns_was_enabled,
            "mode": "SCRIPT",
        }
        return result

    def set_mode(self, target: str) -> dict:
        target = (target or "").upper()
        if target not in {"AUTO", "SCRIPT"}:
            raise CLISettingsError("Поддерживаются только режимы AUTO и SCRIPT.")
        current = _read_config(self.runner)
        if current["routing_mode"] == target:
            return self.status()
        if target == "SCRIPT":
            if current["vpn_mode"] != "TUN":
                raise CLISettingsError("Для SCRIPT требуется режим VPN TUN; сначала измените режим VPN отдельно.")
            if not current["change_system_dns"]:
                raise CLISettingsError("Для защищённого запуска приложений требуется Change system DNS: on.")
            try:
                dns_state = self.dns_client.status()
            except Exception as exc:
                raise CLISettingsError(
                    "Не удалось проверить временный DNS оболочки; переход на SCRIPT заблокирован: " + str(exc)
                ) from exc
            if not isinstance(dns_state, dict) or dns_state.get("active") is not False:
                raise CLISettingsError(
                    "Временный DNS оболочки активен или его состояние неизвестно. "
                    "Сначала восстановите исходный DNS во вкладке «DNS и защита» "
                    "и повторите переключение."
                )
            script = route_script_status(self.home)
            if not script["ready"]:
                raise CLISettingsError(
                    script["reason"] + " Используйте кнопку «Подготовить SCRIPT» на вкладке «Приложения»: "
                    "она создаёт отсутствующий route script штатной командой CLI и проверяет его."
                )
        _require_disconnected(self.runner)
        code, output = self.runner(
            ["config", "set-tun-routing-mode", target], timeout=20
        )
        if code:
            raise CLISettingsError(
                f"CLI не смог установить режим {target}: " + (output or f"код {code}")
            )
        verified = self.status()
        if verified["routing_mode"] != target:
            raise CLISettingsError(
                f"Команда завершилась, но config show не подтвердил режим {target}; "
                f"обнаружен {verified['routing_mode']}."
            )
        return verified
