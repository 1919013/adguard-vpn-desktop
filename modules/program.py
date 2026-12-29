"""GTK tab for checking, updating, backing up and rolling back AdGuard VPN CLI."""
from __future__ import annotations

from services.copyable_messages import make_messages_copyable

import json
import threading

from services import program_manager


def build_program_tab():
    """Build the program-management page without blocking GTK's main loop."""
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib
    from ui.dialogs import show_scrolled_message

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    root.set_border_width(12)

    title = Gtk.Label()
    title.set_markup("<b>Управление установленной программой AdGuard VPN CLI</b>")
    title.set_xalign(0)
    root.pack_start(title, False, False, 0)

    disclaimer = Gtk.Label(
        label="Это управление официальным AdGuard VPN CLI через стороннюю графическую оболочку. "
              "Проверка и обновление используют команды CLI; резервная копия охватывает "
              "только файлы программы в /opt/adguardvpn_cli, не учётную запись и настройки пользователя.",
        xalign=0,
    )
    disclaimer.set_line_wrap(True)
    root.pack_start(disclaimer, False, False, 0)

    install_label = Gtk.Label(label="Наличие: ещё не проверено", xalign=0)
    install_label.set_selectable(True)
    install_label.set_line_wrap(True)
    root.pack_start(install_label, False, False, 0)

    vpn_label = Gtk.Label(label="Состояние VPN: ещё не проверено", xalign=0)
    vpn_label.set_selectable(True)
    vpn_label.set_line_wrap(True)
    root.pack_start(vpn_label, False, False, 0)

    feedback = Gtk.Label(label="", xalign=0)
    feedback.set_line_wrap(True)
    root.pack_start(feedback, False, False, 0)

    def show_message(heading: str, body: str, message_type=None):
        parent = root.get_toplevel()
        if not isinstance(parent, Gtk.Window):
            parent = None
        if message_type is None:
            show_scrolled_message(parent, heading, body)
        else:
            show_scrolled_message(parent, heading, body, message_type)

    def async_task(label_text, operation, callback, failure_result=None):
        feedback.set_text(label_text)

        def worker():
            try:
                result = operation()
            except Exception as exc:
                result = failure_result(exc) if failure_result else (1, str(exc))
            GLib.idle_add(callback, result)

        try:
            threading.Thread(target=worker, daemon=True).start()
        except Exception as exc:
            message = "Не удалось запустить фоновую операцию: " + str(exc)
            result = failure_result(exc) if failure_result else (1, message)
            callback(result)

    def refresh_installation():
        def done(result):
            if result["installed"]:
                install_label.set_text(
                    "AdGuard VPN CLI обнаружен"
                    f"\nВерсия AdGuard VPN CLI: {result.get('version') or 'не определена'}"
                    f"\nID: {result.get('build_id') or 'не предоставлен CLI'}"
                    f"\nSHA-256: {result.get('sha256') or 'не удалось вычислить'}"
                    f"\nПуть: {result['path']}"
                )
            else:
                install_label.set_text("AdGuard VPN CLI не обнаружен.")
            feedback.set_text(result.get("message", ""))
        async_task(
            "Проверяю наличие и версию CLI…",
            program_manager.inspect_installation,
            done,
            failure_result=lambda exc: {
                "installed": False,
                "message": "Не удалось запустить проверку CLI: " + str(exc),
            },
        )

    vpn_refresh_generation = 0
    vpn_lifecycle_busy = False

    def refresh_vpn():
        nonlocal vpn_refresh_generation
        vpn_refresh_generation += 1
        request_generation = vpn_refresh_generation

        def operation():
            return program_manager.get_status()

        def done(result):
            if vpn_lifecycle_busy or request_generation != vpn_refresh_generation:
                return
            code, output = result
            vpn_label.set_text("Состояние VPN:\\n" + (output or ("Не удалось получить статус." if code else "Команда выполнена.")))
        async_task("Проверяю состояние VPN…", operation, done)

    def refresh_backups(*_):
        backup_combo.remove_all()
        backup_summary.set_text("Читаю список резервных копий без запроса прав администратора…")

        def done(result):
            backups, listing_error = result
            backup_combo.remove_all()
            for item in backups:
                status = "архив найден (проверка при восстановлении)" if item.get("available") else "архив отсутствует"
                label = f"{item.get('version', '?')} · {item.get('created_utc', '?')} · {status}"
                backup_combo.append(item["id"], label)
            if backups:
                backup_combo.set_active(0)
            if listing_error:
                backup_summary.set_text(
                    "Список резервных копий недоступен. " + listing_error
                    + " Архивы и права системного каталога не открываются для обычного пользователя."
                )
            elif backups:
                backup_summary.set_text(
                    f"Найдено резервных копий: {len(backups)}. Список доступен без запроса пароля; сами архивы остаются закрытыми."
                )
            else:
                backup_summary.set_text("Резервных копий пока нет. Они появятся здесь после создания первой копии.")
            return False

        async_task(
            "Читаю список резервных копий без административной авторизации…",
            program_manager.list_backups_with_status,
            done,
            failure_result=lambda exc: (
                [],
                "Не удалось запустить чтение списка резервных копий: " + str(exc),
            ),
        )

    lifecycle_buttons = []

    def run_cli_action(label, operation, heading, controls=None):
        nonlocal vpn_refresh_generation, vpn_lifecycle_busy
        controls = controls or []
        is_lifecycle_operation = controls is lifecycle_buttons and bool(controls)
        if is_lifecycle_operation:
            vpn_lifecycle_busy = True
            vpn_refresh_generation += 1
        for control in controls:
            control.set_sensitive(False)

        def done(result):
            nonlocal vpn_refresh_generation, vpn_lifecycle_busy
            for control in controls:
                control.set_sensitive(True)
            if is_lifecycle_operation:
                vpn_lifecycle_busy = False
                vpn_refresh_generation += 1
            code, output = result
            feedback.set_text("Операция завершена." if code == 0 else "Операция завершилась с ошибкой.")
            show_message(heading, output or ("Команда выполнена." if code == 0 else f"Код ошибки: {code}"))
            refresh_vpn()
            refresh_installation()
        async_task(label, operation, done)

    program_controls = Gtk.Box(spacing=8)
    root.pack_start(program_controls, False, False, 0)

    detect_button = Gtk.Button(label="Проверить наличие")
    detect_button.connect("clicked", lambda *_: refresh_installation())
    program_controls.pack_start(detect_button, False, False, 0)

    update_check_button = Gtk.Button(label="Проверить обновления")
    update_check_button.connect(
        "clicked",
        lambda *_: run_cli_action(
            "Проверяю наличие обновлений…", program_manager.check_updates,
            "Проверка обновлений AdGuard VPN CLI",
        ),
    )
    program_controls.pack_start(update_check_button, False, False, 0)

    update_button = Gtk.Button(label="Установить обновление")
    update_button.set_tooltip_text("Официальная команда AdGuard VPN CLI update; потребуется подтверждение администратора.")
    update_button.connect(
        "clicked",
        lambda *_: run_cli_action(
            "Запускаю штатное обновление CLI через pkexec…", program_manager.install_update,
            "Обновление AdGuard VPN CLI",
        ),
    )
    program_controls.pack_start(update_button, False, False, 0)

    backup_heading = Gtk.Label()
    backup_heading.set_markup("<b>Резервные копии и восстановление</b>")
    backup_heading.set_xalign(0)
    root.pack_start(backup_heading, False, False, 0)

    backup_row = Gtk.Box(spacing=8)
    root.pack_start(backup_row, False, False, 0)

    backup_button = Gtk.Button(label="Создать резервную копию")
    backup_row.pack_start(backup_button, False, False, 0)

    refresh_backup_button = Gtk.Button(label="Обновить список")
    backup_row.pack_start(refresh_backup_button, False, False, 0)

    backup_combo = Gtk.ComboBoxText()
    backup_combo.set_hexpand(True)
    backup_row.pack_start(backup_combo, True, True, 0)

    restore_button = Gtk.Button(label="Восстановить выбранную версию")
    root.pack_start(restore_button, False, False, 0)

    backup_summary = Gtk.Label(label="Резервные копии ещё не загружены.", xalign=0)
    backup_summary.set_line_wrap(True)
    root.pack_start(backup_summary, False, False, 0)

    def create_backup_done(result):
        code, output = result
        try:
            data = json.loads(output) if output else {}
        except ValueError:
            data = {}
        if code == 0 and data.get("id"):
            show_message(
                "Резервная копия создана",
                f"Версия: {data.get('version')}\nID: {data.get('id')}\nSHA-256: {data.get('sha256')}\n\n"
                "В резервную копию включены только файлы программы. Пользовательские настройки и учётные данные не копируются.",
            )
        else:
            show_message("Не удалось создать резервную копию", data.get("error", output or f"Код ошибки: {code}"))
        feedback.set_text("Резервное копирование завершено." if code == 0 else "Ошибка резервного копирования.")
        refresh_backups()

    backup_button.connect(
        "clicked",
        lambda *_: async_task(
            "Создаю резервную копию; потребуется подтверждение администратора…",
            program_manager.create_backup, create_backup_done,
        ),
    )
    refresh_backup_button.connect("clicked", refresh_backups)

    def restore_selected(*_):
        backup_id = backup_combo.get_active_id()
        if not backup_id:
            show_message("Резервная копия не выбрана", "Сначала выберите доступную резервную копию.")
            return
        dialog = Gtk.MessageDialog(
            transient_for=root.get_toplevel(),
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.CANCEL,
            text="Восстановить предыдущую версию AdGuard VPN CLI?",
        )
        make_messages_copyable(dialog)
        dialog.format_secondary_text(
            "Текущая установка будет сохранена как дополнительная резервная копия. "
            "Перед восстановлением VPN должен быть отключён. Пользовательские настройки не заменяются."
        )
        dialog.add_button("Восстановить", Gtk.ResponseType.OK)
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            return

        def done(result):
            code, output = result
            try:
                data = json.loads(output) if output else {}
            except ValueError:
                data = {}
            if code == 0 and data.get("restored"):
                body = (
                    f"Восстановлена версия: {data.get('version')}\n"
                    f"Предыдущая версия: {data.get('previous_version')}\n"
                    f"Автоматическая точка отката: {data.get('rollback_backup')}"
                )
            else:
                body = data.get("error", output or f"Код ошибки: {code}")
            show_message("Результат восстановления", body)
            feedback.set_text("Восстановление завершено." if code == 0 else "Восстановление не выполнено.")
            refresh_backups()
            refresh_installation()
            refresh_vpn()

        async_task("Проверяю резервную копию и выполняю восстановление…", lambda: program_manager.restore_backup(backup_id), done)

    restore_button.connect("clicked", restore_selected)

    lifecycle_heading = Gtk.Label()
    lifecycle_heading.set_markup("<b>Управление VPN-подключением</b>")
    lifecycle_heading.set_xalign(0)
    root.pack_start(lifecycle_heading, False, False, 0)

    lifecycle_hint = Gtk.Label(
        label="Кнопки управляют VPN-подключением через официальный CLI: «Подключить» выполняет connect -y "
              "и проверяет результат командой status; «Отключить» выполняет disconnect и также проверяет статус. "
              "Это не управление отдельной службой systemd и не завершает графический интерфейс.",
        xalign=0,
    )
    lifecycle_hint.set_line_wrap(True)
    root.pack_start(lifecycle_hint, False, False, 0)

    lifecycle_row = Gtk.Box(spacing=8)
    root.pack_start(lifecycle_row, False, False, 0)
    start_button = Gtk.Button(label="Подключить VPN")
    start_button.connect(
        "clicked",
        lambda *_: run_cli_action("Запускаю VPN через CLI…", program_manager.connect, "Запуск VPN", lifecycle_buttons),
    )
    lifecycle_row.pack_start(start_button, False, False, 0)

    stop_button = Gtk.Button(label="Отключить VPN")
    stop_button.connect(
        "clicked",
        lambda *_: run_cli_action("Останавливаю VPN через CLI…", program_manager.disconnect, "Остановка VPN", lifecycle_buttons),
    )
    lifecycle_row.pack_start(stop_button, False, False, 0)
    lifecycle_buttons.extend([start_button, stop_button])

    refresh_installation()
    refresh_vpn()
    refresh_backups()
    return root
