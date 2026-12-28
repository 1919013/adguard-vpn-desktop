"""DNS provider selection and temporary NetworkManager DNS controls."""
from __future__ import annotations

from services.copyable_messages import make_messages_copyable

import ipaddress
import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Callable

from core.commands import run_cli
from services.dns_catalog import PROVIDERS, resolve, validate_custom
from services.polkit_dns import PolkitDNSClient


class DNSController:
    """UI-independent DNS selection and privileged runtime operations."""

    def __init__(self, client=None, cli_runner=run_cli):
        self.client = client or PolkitDNSClient()
        self.cli_runner = cli_runner

    @staticmethod
    def _clean_cli_output(output: str) -> str:
        return re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", output or "")

    def vpn_interface(self) -> str:
        code, output = self.cli_runner(["status"], timeout=8)
        if code:
            raise RuntimeError("Не удалось проверить состояние AdGuard VPN CLI: " + output)
        clean = self._clean_cli_output(output)
        match = re.search(r"Connected to .+?running on ([A-Za-z0-9_.:-]+)", clean, re.I)
        if not match:
            raise RuntimeError("Сначала подключите AdGuard VPN в режиме TUN.")
        return match.group(1)

    def _cli_manages_system_dns(self) -> bool:
        code, output = self.cli_runner(["config", "show"], timeout=8)
        if code:
            raise RuntimeError(
                "Не удалось проверить настройку AdGuard VPN CLI «Change system DNS»; "
                "изменение DNS отменено. " + (output or f"Код CLI: {code}")
            )
        clean = self._clean_cli_output(output)
        match = re.search(
            r"(?im)^\s*Change\s+system\s+DNS\s*:\s*(on|off|enabled|disabled|true|false)\s*$",
            clean,
        )
        if not match:
            raise RuntimeError(
                "Не удалось однозначно определить настройку CLI «Change system DNS». "
                "Чтобы исключить конфликт двух владельцев DNS, изменение отменено."
            )
        return match.group(1).casefold() in ("on", "enabled", "true")

    def apply(self, provider: str, mode: str, custom_v4: str = "", custom_v6: str = "") -> dict:
        if provider == "system":
            return self.restore()
        if self._cli_manages_system_dns():
            raise RuntimeError(
                "Сейчас системным DNS управляет сам AdGuard VPN CLI "
                "(Change system DNS: on). Вкладка DNS и защита не будет одновременно "
                "менять DNS NetworkManager: это может нарушить разрешение имён и доступ "
                "к ресурсам через VPN. Сначала отключите настройку CLI командой "
                "`adguardvpn-cli config set-change-system-dns off`, затем повторите."
            )
        if provider == "custom":
            addresses = validate_custom(custom_v4, custom_v6)
        else:
            addresses = resolve(provider, mode)
        servers = tuple(addresses["ipv4"] + addresses["ipv6"])
        return self.client.apply(provider, self.vpn_interface(), servers)

    def restore(self) -> dict:
        return self.client.restore()

    def status(self) -> dict:
        return self.client.status()

    def system_dns_state(self) -> bool:
        return self._cli_manages_system_dns()

    def set_system_dns(self, enabled: bool) -> dict:
        """Transfer DNS ownership only after restoring any wrapper-owned override."""
        if not isinstance(enabled, bool):
            raise ValueError("Ожидалось логическое значение Change system DNS.")
        current = self._cli_manages_system_dns()
        # ON must also reconcile a stale wrapper transaction even when the CLI
        # already reports ON. OFF, by contrast, may legitimately coexist with
        # an active temporary DNS transaction owned by this wrapper.
        if current == enabled and not enabled:
            return {"change_system_dns": current, "already_set": True}

        state = self.client.status()
        if not isinstance(state, dict) or not isinstance(state.get("active"), bool):
            raise RuntimeError("Не удалось достоверно определить состояние временного DNS; настройка CLI не изменена.")
        restored = False
        if state["active"]:
            result = self.client.restore()
            if not isinstance(result, dict) or not result.get("restored", result.get("already_clear", False)):
                raise RuntimeError("Не подтверждено восстановление исходного DNS; настройка CLI не изменена.")
            after = self.client.status()
            if not isinstance(after, dict) or after.get("active") is not False:
                raise RuntimeError("Временный DNS всё ещё активен или его состояние неизвестно; настройка CLI не изменена.")
            restored = True
        if current == enabled:
            return {"change_system_dns": current, "already_set": True, "restored_temporary_dns": restored}

        value = "on" if enabled else "off"
        code, output = self.cli_runner(["config", "set-change-system-dns", value], timeout=20)
        if code:
            raise RuntimeError(
                f"AdGuard VPN CLI не смог установить Change system DNS: {value}. "
                + (output or f"код {code}")
            )
        actual = self._cli_manages_system_dns()
        if actual is not enabled:
            raise RuntimeError(
                f"CLI не подтвердил Change system DNS: {value}; фактическое состояние "
                f"{'on' if actual else 'off'}. Проверьте config show."
            )
        return {"change_system_dns": actual, "restored_temporary_dns": restored}

    def diagnose(self) -> str:
        """Collect read-only system/CLI DNS diagnostics without changing networking."""
        lines = ["ДИАГНОСТИКА СИСТЕМНОГО DNS (только чтение)", ""]

        try:
            result = subprocess.run(
                ["systemctl", "is-active", "systemd-resolved"],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=5, check=False,
            )
            state = (result.stdout or "").strip() or f"код {result.returncode}"
            lines.append("systemd-resolved: " + state)
        except (OSError, subprocess.SubprocessError) as exc:
            lines.append("systemd-resolved: не удалось проверить: " + str(exc))

        resolver = Path("/etc/resolv.conf")
        try:
            info = resolver.lstat()
            if resolver.is_symlink():
                lines.append(" /etc/resolv.conf: символическая ссылка -> " + os.readlink(resolver))
            else:
                lines.append(
                    f" /etc/resolv.conf: обычный файл, владелец UID {info.st_uid}, "
                    f"права {info.st_mode & 0o777:04o}"
                )
            resolved_path = resolver.resolve(strict=False)
            lines.append(" Фактический путь: " + str(resolved_path))
            content = resolver.read_text(encoding="utf-8", errors="replace")
            selected = [
                line.strip() for line in content.splitlines()
                if line.strip().startswith(("nameserver ", "search ", "domain ", "options "))
            ]
            lines.append(" Содержимое DNS-директив:")
            lines.extend("  " + item for item in selected[:20] or ["  (директивы не найдены)"])
            for item in selected:
                if item.startswith("nameserver "):
                    address = item.split(None, 1)[1]
                    try:
                        parsed = ipaddress.ip_address(address)
                    except ValueError:
                        continue
                    if not parsed.is_global:
                        lines.append(
                            f" DNS {parsed} не является публичным глобальным адресом. "
                            "Пояснение AdGuard о перенаправлении публичных DNS "
                            "нельзя автоматически переносить на этот локальный/служебный DNS."
                        )
        except OSError as exc:
            lines.append(" /etc/resolv.conf: ошибка чтения: " + str(exc))

        try:
            result = subprocess.run(
                ["nmcli", "--colors", "no", "--fields",
                 "GENERAL.DEVICE,GENERAL.TYPE,GENERAL.STATE,IP4.DNS,IP6.DNS",
                 "device", "show"],
                text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                timeout=8, check=False,
            )
            lines.append("")
            lines.append("NetworkManager (устройства и полученные DNS):")
            lines.append((result.stdout or "").strip() or f"Команда завершилась с кодом {result.returncode}")
        except (OSError, subprocess.SubprocessError) as exc:
            lines.append("NetworkManager: не удалось получить сведения: " + str(exc))

        code, output = self.cli_runner(["config", "show"], timeout=8)
        lines.append("")
        lines.append("Параметры AdGuard VPN CLI:")
        if code == 0:
            relevant = [
                line.strip() for line in output.splitlines()
                if any(token in line.casefold() for token in ("dns", "tun", "routing"))
            ]
            lines.extend(relevant or ["CLI не вернул строк DNS/TUN/маршрутизации."])
        else:
            lines.append(output or f"config show завершилась с кодом {code}")

        code, output = self.cli_runner(["status"], timeout=8)
        lines.append("")
        lines.append("Состояние AdGuard VPN CLI:")
        lines.append(output or f"status завершилась с кодом {code}")
        lines.append("")
        lines.append(
            "Диагностика ничего не меняет: не перезапускает службы, не редактирует "
            "NetworkManager и не заменяет /etc/resolv.conf."
        )
        return "\n".join(lines)


def build_dns_tab(client=None):
    """Build the DNS tab. GTK is imported lazily for headless tests."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib

    controller = DNSController(client)
    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    root.set_border_width(14)

    heading = Gtk.Label()
    heading.set_markup("<b>DNS и защита</b>")
    heading.set_xalign(0)
    root.pack_start(heading, False, False, 0)

    note = Gtk.Label()
    note.set_xalign(0)
    note.set_line_wrap(True)
    note.set_markup(
        "Это отдельная функция GUI, а не настройка <b>Change system DNS</b> самого CLI. "
        "DNS применяется <b>временно</b> к активным физическим Ethernet/Wi-Fi устройствам "
        "NetworkManager; TUN — виртуальный интерфейс, через который маршрутизируется VPN-трафик. "
        "Профили на диске не изменяются. До применения проверяется маршрут и ответ каждого "
        "DNS-сервера через TUN; после применения проверяется разрешение example.com системным "
        "резолвером. При ошибке исходные параметры автоматически восстанавливаются. "
        "Пока временный DNS активен, обычные DNS-запросы вне loopback и VPN TUN блокируются. "
        "При отключении VPN или перезапуске системы watchdog возвращает исходные параметры. "
        "Защита не охватывает DoH/DoT/DoQ."
    )
    root.pack_start(note, False, False, 0)

    owner_frame = Gtk.Frame(label="Кто управляет системным DNS")
    owner_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
    owner_box.set_border_width(8)
    owner_frame.add(owner_box)
    owner_status = Gtk.Label(label="Проверка настройки Change system DNS CLI…", xalign=0)
    owner_status.set_line_wrap(True)
    owner_box.pack_start(owner_status, False, False, 0)
    owner_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    owner_refresh = Gtk.Button(label="Обновить состояние CLI DNS")
    owner_off = Gtk.Button(label="Отключить управление CLI (OFF)")
    owner_on = Gtk.Button(label="Включить управление CLI (ON)")
    for control in (owner_refresh, owner_off, owner_on):
        owner_row.pack_start(control, False, False, 0)
    owner_box.pack_start(owner_row, False, False, 0)
    root.pack_start(owner_frame, False, False, 0)

    grid = Gtk.Grid(column_spacing=10, row_spacing=8)
    root.pack_start(grid, False, False, 0)

    provider_label = Gtk.Label(label="Провайдер:")
    provider_label.set_xalign(0)
    grid.attach(provider_label, 0, 0, 1, 1)
    provider = Gtk.ComboBoxText()
    provider_items = [(key, item["label"]) for key, item in PROVIDERS.items()]
    provider_items.extend([("custom", "Собственный DNS"), ("system", "Системный DNS (восстановить)")])
    for key, label in provider_items:
        provider.append(key, label)
    provider.set_active_id("adguard")
    provider.set_tooltip_text("Выберите DNS-провайдера. Настройки применяются временно только к активным Ethernet/Wi-Fi устройствам.")
    grid.attach(provider, 1, 0, 1, 1)

    mode_label = Gtk.Label(label="Режим:")
    mode_label.set_xalign(0)
    grid.attach(mode_label, 0, 1, 1, 1)
    mode = Gtk.ComboBoxText()
    mode.set_tooltip_text("Выберите вариант фильтрации выбранного DNS-провайдера.")
    grid.attach(mode, 1, 1, 1, 1)

    custom_v4_label = Gtk.Label(label="IPv4:")
    custom_v4_label.set_xalign(0)
    custom_v4 = Gtk.Entry()
    custom_v4.set_placeholder_text("Например: 1.1.1.1, 1.0.0.1")
    custom_v4.set_tooltip_text("Один или несколько IPv4-адресов DNS через запятую или пробел.")
    grid.attach(custom_v4_label, 0, 2, 1, 1)
    grid.attach(custom_v4, 1, 2, 1, 1)

    custom_v6_label = Gtk.Label(label="IPv6:")
    custom_v6_label.set_xalign(0)
    custom_v6 = Gtk.Entry()
    custom_v6.set_placeholder_text("Необязательно: IPv6 DNS-адреса")
    custom_v6.set_tooltip_text("Необязательные IPv6-адреса DNS. Оставьте пустым, если провайдер не предоставляет IPv6.")
    grid.attach(custom_v6_label, 0, 3, 1, 1)
    grid.attach(custom_v6, 1, 3, 1, 1)

    preview = Gtk.Label()
    preview.set_xalign(0)
    preview.set_line_wrap(True)
    root.pack_start(preview, False, False, 0)

    output = Gtk.TextView()
    output.set_editable(False)
    output.set_cursor_visible(False)
    output.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    output.get_buffer().set_text("DNS не изменён. Выберите провайдера и нажмите «Проверить состояние».")
    scroller = Gtk.ScrolledWindow()
    scroller.set_hexpand(True)
    scroller.set_vexpand(True)
    scroller.add(output)
    root.pack_start(scroller, True, True, 0)

    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    root.pack_start(row, False, False, 0)
    buttons = [owner_refresh, owner_off, owner_on]

    def set_output(text: str):
        output.get_buffer().set_text(text)

    def update_modes(*_args):
        selected = provider.get_active_id()
        mode.remove_all()
        if selected in PROVIDERS:
            for key, item in PROVIDERS[selected]["modes"].items():
                mode.append(key, item["label"])
            mode.set_active(0)
        is_custom = selected == "custom"
        custom_v4_label.set_visible(is_custom)
        custom_v4.set_visible(is_custom)
        custom_v6_label.set_visible(is_custom)
        custom_v6.set_visible(is_custom)
        mode_label.set_visible(selected in PROVIDERS)
        mode.set_visible(selected in PROVIDERS)
        if selected == "system":
            preview.set_text("Системный DNS: будут восстановлены исходные параметры подключений.")
        elif selected == "custom":
            preview.set_text("Укажите собственные IPv4/IPv6 DNS-адреса.")
        else:
            preview.set_text("")

    provider.connect("changed", update_modes)
    update_modes()

    def run_async(label: str, operation: Callable, formatter: Callable = str):
        for button in buttons:
            button.set_sensitive(False)
        set_output(label + "\n\nВыполняется…")

        def worker():
            try:
                result = operation()
                message, error = formatter(result), None
            except Exception as exc:
                message, error = None, exc
            GLib.idle_add(finish, message, error)

        def finish(message, error):
            for button in buttons:
                button.set_sensitive(True)
            set_output(("ОШИБКА\n\n" + str(error)) if error else message)
            refresh_owner_state()
            return False

        threading.Thread(target=worker, daemon=True).start()

    def format_status(data):
        if not data.get("active"):
            return "Временный DNS не активирован. Системные DNS-параметры не изменялись."
        return (
            "ВРЕМЕННЫЙ DNS АКТИВЕН\n"
            f"Провайдер: {data.get('provider')}\n"
            f"Устройства: {', '.join(data.get('devices', []))}\n"
            f"Серверы: {', '.join(data.get('servers', []))}\n"
            f"VPN TUN: {data.get('tunnel', 'не указан')}\n"
            f"Состояние: {data.get('phase')}"
        )

    def format_apply(data):
        return (
            "DNS ВРЕМЕННО ПРИМЕНЁН\n"
            f"Провайдер: {data.get('provider')}\n"
            f"Устройства: {', '.join(data.get('devices', []))}\n"
            f"Серверы: {', '.join(data.get('servers', []))}\n"
            f"VPN TUN: {data.get('tunnel', 'не указан')}\n"
            "Исходные параметры сохранены в защищённом системном состоянии."
        )

    def format_restore(data):
        message = "Исходные DNS-настройки NetworkManager восстановлены; временная DNS-защита снята."
        warning = data.get("resolver_warning")
        if warning:
            message += (
                "\n\nВНИМАНИЕ: настройки восстановлены, но системный DNS пока "
                "не подтвердил разрешение имён. Проверьте подключение к сети и "
                "DNS маршрутизатора.\n" + str(warning)
            )
        return message

    def add_button(label, callback):
        button = Gtk.Button(label=label)
        button.connect("clicked", lambda *_: callback())
        row.pack_start(button, False, False, 0)
        buttons.append(button)

    def confirm(parent, title, detail, callback):
        dialog = Gtk.MessageDialog(
            transient_for=parent if isinstance(parent, Gtk.Window) else None,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.CANCEL,
            text=title,
        )
        make_messages_copyable(dialog)
        dialog.format_secondary_text(detail)
        dialog.add_button("Продолжить", Gtk.ResponseType.OK)
        response = dialog.run()
        dialog.destroy()
        if response == Gtk.ResponseType.OK:
            callback()

    def refresh_owner_state(*_args):
        owner_status.set_text("Читаю config show AdGuard VPN CLI…")
        def worker():
            try:
                enabled = controller.system_dns_state()
                text = (
                    "Change system DNS: ON — системным DNS управляет официальный AdGuard VPN CLI. "
                    "Временный DNS этой вкладки применять нельзя."
                    if enabled else
                    "Change system DNS: OFF — CLI не меняет системный DNS; доступна временная DNS-функция оболочки."
                )
                GLib.idle_add(owner_status.set_text, text)
            except Exception as exc:
                GLib.idle_add(owner_status.set_text, "Состояние CLI DNS неизвестно: " + str(exc))
        threading.Thread(target=worker, name="adguard-cli-dns-state", daemon=True).start()

    def change_cli_dns(enabled):
        target = "ON" if enabled else "OFF"
        detail = (
            f"Переключить Change system DNS на {target}? "
            "Перед передачей управления будет проверено состояние временного DNS. "
            "Если временный DNS оболочки активен, сначала будут восстановлены исходные "
            "параметры NetworkManager и снята только защита оболочки. Если восстановление "
            "не подтвердится, настройка CLI останется без изменений. "
            "ON передаёт управление системным DNS официальному CLI; OFF разрешает "
            "использовать временную DNS-функцию этой вкладки."
        )
        confirm(
            root.get_toplevel(), f"Изменить Change system DNS на {target}?",
            detail,
            lambda: run_async(
                f"Переключение Change system DNS: {target}",
                lambda: controller.set_system_dns(enabled),
                lambda data: (
                    f"Подтверждено CLI: Change system DNS: {'ON' if data['change_system_dns'] else 'OFF'}. "
                    + ("Временные DNS-настройки предварительно восстановлены." if data.get("restored_temporary_dns") else "")
                ),
            ),
        )

    owner_refresh.connect("clicked", refresh_owner_state)
    owner_off.connect("clicked", lambda *_: change_cli_dns(False))
    owner_on.connect("clicked", lambda *_: change_cli_dns(True))

    def apply_selected():
        selected = provider.get_active_id()
        selected_mode = mode.get_active_id() or ""
        v4, v6 = custom_v4.get_text(), custom_v6.get_text()
        if selected == "system":
            confirm(root.get_toplevel(), "Восстановить системный DNS?",
                    "Будут возвращены исходные DNS-параметры активных подключений. "
                    "Если VPN уже отключён, watchdog мог выполнить это автоматически.",
                    lambda: run_async("Восстановление исходного DNS", controller.restore,
                                      format_restore))
            return
        confirm(
            root.get_toplevel(), "Временно применить DNS?",
            "Будут изменены только текущие активные Ethernet/Wi-Fi устройства. "
            "Профили NetworkManager на диске не изменяются. Продолжение возможно "
            "только если VPN TUN активен, DNS-серверы доступны через туннель, "
            "и создана защищённая резервная копия.",
            lambda: run_async(
                "Проверка VPN, маршрутов и DNS-серверов",
                lambda: controller.apply(selected, selected_mode, v4, v6),
                format_apply,
            ),
        )

    add_button("Проверить состояние", lambda: run_async(
        "Проверка временного DNS", controller.status, format_status))
    add_button("Диагностика системы", lambda: run_async(
        "Сбор read-only диагностики DNS", controller.diagnose, lambda value: value))
    add_button("Применить выбранный DNS", apply_selected)
    buttons[-1].set_tooltip_text("Проверить VPN TUN, маршруты и DNS; применить временные настройки и проверить системное разрешение имён. При ошибке будет выполнен откат.")
    add_button("Восстановить исходный DNS", lambda: confirm(
        root.get_toplevel(), "Восстановить исходный DNS?",
        "Текущие временные DNS-параметры будут отменены.",
        lambda: run_async("Восстановление DNS", controller.restore,
                          format_restore),
    ))
    buttons[-1].set_tooltip_text("Отменить временный DNS и вернуть сохранённые исходные параметры NetworkManager.")
    refresh_owner_state()
    return root
