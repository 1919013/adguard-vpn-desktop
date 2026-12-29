"""GTK application catalog with concurrent per-application VPN routing."""
from __future__ import annotations

from services.copyable_messages import make_messages_copyable

import threading

from services.application_selection import load_selection, save_selection
from services.domain_exclusions import add_domain_rule, inspect_general_exclusions, remove_domain_rule
from services.split_tunnel_runtime import SplitTunnelRuntime
from services.cli_settings import RoutingModeController
from services.desktop_applications import (
    custom_application_from_path,
    discover_applications,
    filter_applications,
)


def build_applications_tab():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk, GLib, Gdk

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    root.set_border_width(8)
    root.set_name("applications-tab")
    compact_css = Gtk.CssProvider()
    compact_css.load_from_data(b"""
        #applications-tab { font-size: 9pt; }
        #applications-tab button { padding: 2px 5px; min-height: 20px; }
        #applications-tab checkbutton { padding: 0; }
        #applications-tab label { padding-top: 0; padding-bottom: 0; }
        #applications-tab entry { min-height: 24px; padding: 2px 5px; }
    """)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), compact_css,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION,
    )
    title = Gtk.Label()
    title.set_markup("<b>Приложения</b>")
    title.set_xalign(0)
    root.pack_start(title, False, False, 0)

    note = Gtk.Label(
        label=("Выберите несколько приложений и запускайте каждое кнопкой «Запустить через VPN». "
               "Каждое получает отдельную cgroup и независимые правила маршрутизации; "
               "несколько разных приложений могут работать через VPN одновременно. "
               "Для раздельной защиты нужны TUN, SCRIPT и Change system DNS: on. "
               "Кнопка «Подготовить SCRIPT» сама отключит VPN, создаст route script при необходимости, "
               "включит DNS ON и переключит режим. AUTO направляет весь системный трафик через VPN. "
               "Перед запуском проверяются реальные маршруты: если route script отправляет широкие "
               "диапазоны через TUN, запуск будет заблокирован, чтобы остальные программы не ушли в VPN. "
               "Сначала полностью закрой уже работающий экземпляр выбранной программы."),
        xalign=0,
    )
    note.set_line_wrap(True)
    root.pack_start(note, False, False, 0)

    routing_box = Gtk.Frame(label="Режим маршрутизации AdGuard VPN")
    routing_content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    routing_content.set_border_width(5)
    routing_box.add(routing_content)
    routing_status = Gtk.Label(label="Проверка текущего режима CLI…", xalign=0)
    routing_status.set_line_wrap(True)
    routing_content.pack_start(routing_status, False, False, 0)
    routing_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    routing_refresh = Gtk.Button(label="Обновить режим")
    routing_auto = Gtk.Button(label="Переключить на AUTO")
    routing_script = Gtk.Button(label="Подготовить SCRIPT")
    dns_on_button = Gtk.Button(label="DNS ON")
    dns_off_button = Gtk.Button(label="DNS OFF")
    for button in (routing_refresh, routing_auto, dns_on_button, dns_off_button, routing_script):
        routing_actions.pack_start(button, False, False, 0)
    routing_content.pack_start(routing_actions, False, False, 0)
    restore_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    routing_restore = Gtk.Button(label="Восстановить исходный route script")
    routing_restore.set_sensitive(False)
    restore_actions.pack_start(routing_restore, False, False, 0)
    routing_content.pack_start(restore_actions, False, False, 0)
    root.pack_start(routing_box, False, False, 0)

    domain_expander = Gtk.Expander(label="Домены в обход VPN")
    domain_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    domain_box.set_border_width(5)
    domain_expander.add(domain_box)
    root.pack_start(domain_expander, False, False, 0)

    domain_note = Gtk.Label(
        label=(
            "Правила записываются в штатный список исключений AdGuard VPN CLI (режим General). "
            "Точный домен действует только для указанного имени; доменная зона создаёт правило "
            "маски для доменов этой зоны. Текущий режим VPN автоматически не меняется."
        ),
        xalign=0,
    )
    domain_note.set_line_wrap(True)
    domain_box.pack_start(domain_note, False, False, 0)

    domain_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    domain_input = Gtk.Entry()
    domain_input.set_placeholder_text("Например: example.com, .ru или .рф")
    domain_input.set_hexpand(True)
    domain_row.pack_start(domain_input, True, True, 0)
    domain_kind = Gtk.ComboBoxText()
    domain_kind.append("exact", "Точный домен")
    domain_kind.append("zone", "Доменная зона")
    domain_kind.set_active_id("exact")
    domain_row.pack_start(domain_kind, False, False, 0)
    domain_box.pack_start(domain_row, False, False, 0)

    domain_actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    domain_add = Gtk.Button(label="Добавить исключение")
    domain_remove = Gtk.Button(label="Удалить исключение")
    domain_refresh = Gtk.Button(label="Обновить список")
    for button in (domain_add, domain_remove, domain_refresh):
        domain_actions.pack_start(button, False, False, 0)
    domain_box.pack_start(domain_actions, False, False, 0)

    domain_status = Gtk.Label(label="Список исключений ещё не загружен.", xalign=0)
    domain_status.set_line_wrap(True)
    domain_box.pack_start(domain_status, False, False, 0)
    domain_view = Gtk.TextView()
    domain_view.set_editable(False)
    domain_view.set_cursor_visible(False)
    domain_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    domain_view.set_size_request(-1, 48)
    domain_scroll = Gtk.ScrolledWindow()
    domain_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    domain_scroll.set_min_content_height(48)
    domain_scroll.set_max_content_height(88)
    domain_scroll.add(domain_view)
    domain_box.pack_start(domain_scroll, False, False, 0)

    def set_domain_list(text):
        domain_view.get_buffer().set_text(text)

    def show_domain_data(result, error=None):
        if error:
            domain_status.set_text("Не удалось получить исключения: " + error)
            return False
        mode = result["mode"]
        if mode == "general":
            prefix = "Активен режим General. "
        elif mode == "selective":
            prefix = (
                "Внимание: активен режим Selective. Список General сохранён, "
                "но сейчас он не управляет обходом VPN. Режим автоматически не изменён. "
            )
        else:
            prefix = "Не удалось однозначно определить активный режим исключений. "
        domain_status.set_text(prefix + "Список General получен из AdGuard VPN CLI.")
        set_domain_list(result["exclusions"] or "В списке General пока нет исключений.")
        return False

    def refresh_domain_exclusions(*_):
        domain_status.set_text("Читаю список исключений AdGuard VPN CLI…")
        def worker():
            try:
                result = inspect_general_exclusions()
                GLib.idle_add(show_domain_data, result, None)
            except Exception as exc:
                GLib.idle_add(show_domain_data, None, str(exc))
        threading.Thread(target=worker, name="adguard-domain-exclusions-read", daemon=True).start()

    def change_domain_exclusion(operation):
        value = domain_input.get_text().strip()
        kind = domain_kind.get_active_id()
        if not value:
            domain_status.set_text("Введите домен или доменную зону.")
            return
        domain_add.set_sensitive(False)
        domain_remove.set_sensitive(False)
        domain_status.set_text("Изменяю список исключений AdGuard VPN CLI…")
        def worker():
            try:
                code, output, pattern = operation(value, kind)
                if code:
                    GLib.idle_add(domain_status.set_text, "CLI отклонил правило " + pattern + ": " + output)
                else:
                    GLib.idle_add(domain_status.set_text, "Правило " + pattern + " обработано: " + output)
                    GLib.idle_add(refresh_domain_exclusions)
            except Exception as exc:
                GLib.idle_add(domain_status.set_text, "Не удалось изменить правило: " + str(exc))
            GLib.idle_add(domain_add.set_sensitive, True)
            GLib.idle_add(domain_remove.set_sensitive, True)
        threading.Thread(target=worker, name="adguard-domain-exclusion-write", daemon=True).start()

    domain_add.connect("clicked", lambda *_: change_domain_exclusion(add_domain_rule))
    domain_remove.connect("clicked", lambda *_: change_domain_exclusion(remove_domain_rule))
    domain_refresh.connect("clicked", refresh_domain_exclusions)
    domain_expander.connect("notify::expanded", lambda expander, *_: refresh_domain_exclusions() if expander.get_expanded() else None)
    domain_expander.set_expanded(False)

    search = Gtk.SearchEntry()
    search.set_placeholder_text("Поиск по началу названия: например, tel")
    root.pack_start(search, False, False, 0)

    custom_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    custom_path = Gtk.Entry()
    custom_path.set_placeholder_text("Полный путь к программе, например /opt/app/bin/app")
    custom_row.pack_start(custom_path, True, True, 0)
    add_custom = Gtk.Button(label="Добавить путь")
    custom_row.pack_start(add_custom, False, False, 0)
    root.pack_start(custom_row, False, False, 0)

    actions = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    select_all = Gtk.Button(label="Выбрать все")
    clear_button = Gtk.Button(label="Снять все")
    refresh = Gtk.Button(label="Обновить список")
    for button in (select_all, clear_button, refresh):
        actions.pack_start(button, False, False, 0)
    root.pack_start(actions, False, False, 0)

    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroller.set_vexpand(True)
    root.pack_start(scroller, True, True, 0)
    rows = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    rows.set_border_width(2)
    scroller.add(rows)

    summary = Gtk.Label(label="Загрузка каталога приложений…", xalign=0)
    summary.set_line_wrap(True)
    summary.set_selectable(True)
    summary_scroll = Gtk.ScrolledWindow()
    summary_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.ALWAYS)
    summary_scroll.set_min_content_height(48)
    summary_scroll.set_max_content_height(88)
    summary_scroll.add(summary)
    root.pack_start(summary_scroll, False, False, 0)
    applications = []
    selected = set()
    custom_paths = set()
    runtime = SplitTunnelRuntime()
    routing_controller = RoutingModeController()
    active_apps = {}
    stopping_apps = set()
    launch_controls = {}
    mode_change_pending = False

    def render_routing_status(data=None, error=None):
        if error:
            routing_status.set_text("Не удалось прочитать режим CLI: " + error)
            routing_auto.set_sensitive(False)
            routing_script.set_sensitive(False)
            routing_restore.set_sensitive(False)
            return False
        mode_name = data["routing_mode"]
        explanation = (
            "AUTO: весь системный трафик маршрутизируется по правилам AdGuard VPN."
            if mode_name == "AUTO" else
            "SCRIPT: маршруты задаёт пользовательский route script; доступен защищённый запуск выбранных приложений."
        )
        dns_text = "включён" if data["change_system_dns"] else "выключен"
        script = data["route_script"]
        script_text = "Route script найден, исполняемый и прошёл проверку синтаксиса." if script["ready"] else "Route script не готов: " + script["reason"]
        vpn_state = data.get("vpn_connection", "unknown")
        vpn_text = "подключён" if vpn_state == "connected" else "отключён" if vpn_state == "disconnected" else "состояние неизвестно"
        temporary_dns = data.get("temporary_dns_active")
        dns_gui_text = (
            "временный DNS оболочки активен" if temporary_dns is True else
            "временный DNS оболочки не активен" if temporary_dns is False else
            "состояние временного DNS оболочки неизвестно"
        )
        backup_warning = script.get("backup_warning")
        backup_text = (
            "Резервная копия исходного скрипта проверена; можно восстановить."
            if script.get("backup_available") else
            ("Резервная копия не готова к безопасному восстановлению: " + backup_warning)
            if backup_warning else
            "Резервная копия исходного скрипта не найдена."
        )
        routing_status.set_text(
            f"Текущий режим: {mode_name}. {explanation}\n"
            f"VPN: {vpn_text}; VPN mode: {data['vpn_mode']}; "
            f"Change system DNS: {dns_text}; {dns_gui_text}.\n{script_text}\n{backup_text}"
        )
        routing_auto.set_sensitive(mode_name != "AUTO" and not mode_change_pending)
        routing_script.set_sensitive(mode_name != "SCRIPT" and not mode_change_pending)
        routing_restore.set_sensitive(
            bool(script.get("backup_available")) and not mode_change_pending and not active_apps
        )
        return False

    def refresh_routing_mode(*_):
        routing_status.set_text("Читаю config show AdGuard VPN CLI…")
        routing_auto.set_sensitive(False)
        routing_script.set_sensitive(False)
        routing_restore.set_sensitive(False)
        def worker():
            try:
                data = routing_controller.status()
                GLib.idle_add(render_routing_status, data, None)
            except Exception as exc:
                GLib.idle_add(render_routing_status, None, str(exc))
        threading.Thread(target=worker, name="adguard-routing-mode-read", daemon=True).start()

    def change_routing_mode(target):
        nonlocal mode_change_pending
        if active_apps:
            routing_status.set_text("Сначала закройте все приложения, запущенные через эту вкладку, и дождитесь очистки их VPN-маршрутизации.")
            return
        detail = (
            "AUTO направляет весь системный трафик через VPN. Программа отключит VPN "
            "перед переключением, если он подключён. Для режима «VPN только для выбранных "
            "приложений» штатный шаблон route script будет сохранён в резервную копию и "
            "заменён на безопасный пустой скрипт: остальные программы останутся на прямом "
            "маршруте, а выбранные приложения будут направляться через VPN отдельно. "
            "Пользовательский скрипт, не совпадающий со штатным шаблоном, программа не изменит. "
            "После подготовки подключите VPN заново. Продолжить?"
        )
        dialog = Gtk.MessageDialog(
            transient_for=root.get_toplevel() if isinstance(root.get_toplevel(), Gtk.Window) else None,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.CANCEL,
            text=f"Переключить режим маршрутизации на {target}?",
        )
        make_messages_copyable(dialog)
        dialog.format_secondary_text(detail)
        dialog.add_button("Переключить", Gtk.ResponseType.OK)
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            return
        mode_change_pending = True
        routing_auto.set_sensitive(False)
        routing_script.set_sensitive(False)
        routing_restore.set_sensitive(False)
        for controls in launch_controls.values():
            controls[0].set_sensitive(False)
            controls[1].set_sensitive(False)
        routing_status.set_text(f"Устанавливаю {target} и проверяю результат…")
        def worker():
            try:
                data = routing_controller.prepare_auto_mode() if target == "AUTO" else routing_controller.set_mode(target)
                GLib.idle_add(mode_change_finished, data, None)
            except Exception as exc:
                GLib.idle_add(mode_change_finished, None, str(exc))
        threading.Thread(target=worker, name="adguard-routing-mode-write", daemon=True).start()

    def mode_change_finished(data, error):
        nonlocal mode_change_pending
        mode_change_pending = False
        render_routing_status(data, error)
        refresh_launch_controls()
        if error:
            routing_status.set_text("Режим не подтверждён: " + error)
        else:
            routing_status.set_text(routing_status.get_text() + "\nРежим изменён и подтверждён CLI. Теперь вручную подключитесь к VPN.")
        return False

    def prepare_script_clicked(*_):
        nonlocal mode_change_pending
        if mode_change_pending:
            return
        if active_apps:
            routing_status.set_text("Сначала остановите приложения, запущенные через эту вкладку.")
            return
        dialog = Gtk.MessageDialog(
            transient_for=root.get_toplevel() if isinstance(root.get_toplevel(), Gtk.Window) else None,
            flags=Gtk.DialogFlags.MODAL, message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.CANCEL, text="Подготовить SCRIPT автоматически?",
        )
        make_messages_copyable(dialog)
        dialog.format_secondary_text(
            "Программа отключит VPN, создаст route script при необходимости, включит Change system DNS и переключит режим на SCRIPT. После завершения VPN останется отключённым — подключите его на вкладке «Подключение». Требуется режим VPN TUN."
        )
        dialog.add_button("Продолжить", Gtk.ResponseType.OK)
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            return
        mode_change_pending = True
        for button in (routing_refresh, routing_auto, dns_on_button, dns_off_button, routing_script, routing_restore):
            button.set_sensitive(False)
        for controls in launch_controls.values():
            controls[0].set_sensitive(False)
            controls[1].set_sensitive(False)
        routing_status.set_text("Подготовка SCRIPT: проверяю настройки и выполняю необходимые действия…")
        def worker():
            try:
                data = routing_controller.prepare_script_mode()
                GLib.idle_add(script_preparation_finished, data, None)
            except Exception as exc:
                try:
                    data = routing_controller.status()
                except Exception:
                    data = None
                GLib.idle_add(script_preparation_finished, data, str(exc))
        threading.Thread(target=worker, name="adguard-script-mode-prepare", daemon=True).start()

    def script_preparation_finished(data, error):
        nonlocal mode_change_pending
        mode_change_pending = False
        if data is not None:
            render_routing_status(data, None)
        else:
            render_routing_status(None, error)
        refresh_launch_controls()
        if error:
            routing_status.set_text("Не удалось подготовить SCRIPT: " + error)
        else:
            prep = (data or {}).get("preparation", {})
            backup = prep.get("route_script_backup")
            suffix = (" Резервная копия исходного route script: " + backup + ".") if backup else ""
            routing_status.set_text(
                "SCRIPT включён и подтверждён CLI. Основная таблица остаётся прямой; "
                "VPN-маршрутизация будет применяться только к выбранным приложениям. "
                "Теперь подключите VPN на вкладке «Подключение»." + suffix
            )
        routing_refresh.set_sensitive(True)
        dns_on_button.set_sensitive(True)
        dns_off_button.set_sensitive(True)
        if data is None:
            routing_auto.set_sensitive(False)
            routing_script.set_sensitive(False)
        return False

    def restore_route_script_clicked(*_):
        nonlocal mode_change_pending
        if mode_change_pending:
            return
        if active_apps:
            routing_status.set_text(
                "Сначала остановите защищённые приложения: восстановление route script во время их работы запрещено."
            )
            return
        dialog = Gtk.MessageDialog(
            transient_for=root.get_toplevel() if isinstance(root.get_toplevel(), Gtk.Window) else None,
            flags=Gtk.DialogFlags.MODAL,
            message_type=Gtk.MessageType.WARNING,
            buttons=Gtk.ButtonsType.CANCEL,
            text="Восстановить исходный route script?",
        )
        make_messages_copyable(dialog)
        dialog.format_secondary_text(
            "Сначала VPN будет отключён и режим маршрутизации возвращён на AUTO. "
            "Затем программа атомарно восстановит исходный файл и сохранённые права доступа. "
            "Настройка Change system DNS ON/OFF при этом не меняется. "
            "Резервная копия останется на месте. Продолжить?"
        )
        dialog.add_button("Восстановить", Gtk.ResponseType.OK)
        response = dialog.run()
        dialog.destroy()
        if response != Gtk.ResponseType.OK:
            return
        mode_change_pending = True
        for button in (routing_refresh, routing_auto, dns_on_button, dns_off_button, routing_script, routing_restore):
            button.set_sensitive(False)
        for controls in launch_controls.values():
            controls[0].set_sensitive(False)
            controls[1].set_sensitive(False)
        routing_status.set_text("Отключаю VPN и восстанавливаю исходный route script…")

        def worker():
            try:
                result = routing_controller.restore_route_script()
                data = routing_controller.status()
                GLib.idle_add(route_script_restore_finished, data, result, None)
            except Exception as exc:
                try:
                    data = routing_controller.status()
                except Exception:
                    data = None
                GLib.idle_add(route_script_restore_finished, data, None, str(exc))

        threading.Thread(target=worker, name="adguard-route-script-restore", daemon=True).start()

    def route_script_restore_finished(data, result, error):
        nonlocal mode_change_pending
        mode_change_pending = False
        if data is not None:
            render_routing_status(data, None)
        else:
            render_routing_status(None, error)
        refresh_launch_controls()
        if error:
            routing_status.set_text("Исходный route script не восстановлен: " + error)
        else:
            routing_status.set_text(
                "Исходный route script восстановлен; исходные права доступа: "
                + result["mode_octal"] + ". Режим AUTO подтверждён; Change system DNS не изменён. VPN можно подключить снова."
            )
        routing_refresh.set_sensitive(True)
        dns_on_button.set_sensitive(True)
        dns_off_button.set_sensitive(True)
        return False

    def set_dns_setting(enabled):
        nonlocal mode_change_pending
        if mode_change_pending:
            return
        if active_apps:
            routing_status.set_text(
                "Сначала остановите защищённые приложения: изменение DNS во время их работы запрещено."
            )
            return
        mode_change_pending = True
        for button in (routing_refresh, routing_auto, dns_on_button, dns_off_button, routing_script, routing_restore):
            button.set_sensitive(False)
        routing_status.set_text("Проверяю DNS и применяю настройку…")
        def worker():
            try:
                result = routing_controller.set_change_system_dns(enabled)
                data = routing_controller.status()
                GLib.idle_add(dns_setting_finished, data, result, None)
            except Exception as exc:
                try:
                    data = routing_controller.status()
                except Exception:
                    data = None
                GLib.idle_add(dns_setting_finished, data, str(exc))
        threading.Thread(target=worker, name="adguard-dns-mode-setting", daemon=True).start()

    def dns_setting_finished(data, result, error):
        nonlocal mode_change_pending
        mode_change_pending = False
        if data is not None:
            render_routing_status(data, None)
        refresh_launch_controls()
        routing_status.set_text("Настройка DNS не изменена: " + error if error else "Change system DNS: " + ("ON" if result.get("change_system_dns") else "OFF") + ".")
        routing_refresh.set_sensitive(True)
        dns_on_button.set_sensitive(True)
        dns_off_button.set_sensitive(True)
        if data is None:
            routing_auto.set_sensitive(False)
            routing_script.set_sensitive(False)
        return False

    routing_refresh.connect("clicked", refresh_routing_mode)
    routing_auto.connect("clicked", lambda *_: change_routing_mode("AUTO"))
    routing_script.connect("clicked", prepare_script_clicked)
    routing_restore.connect("clicked", restore_route_script_clicked)
    dns_on_button.connect("clicked", lambda *_: set_dns_setting(True))
    dns_off_button.connect("clicked", lambda *_: set_dns_setting(False))

    def refresh_launch_controls():
        for desktop_id, pair in launch_controls.items():
            launch_button, stop_button, status_label = pair
            active = active_apps.get(desktop_id)
            launch_button.set_sensitive(
                desktop_id in selected and active is None and not mode_change_pending
            )
            stop_button.set_sensitive(
                bool(active and active.get("routing") and desktop_id not in stopping_apps and not mode_change_pending)
            )
            if active is None:
                status_label.set_text("Не запущено")
            elif active.get("state") == "starting":
                status_label.set_text("Проверка и запуск…")
            elif active.get("routing"):
                status_label.set_text("VPN-маршрутизация активна")
            else:
                status_label.set_text("Работает напрямую")

    def launch_application(app):
        if mode_change_pending:
            summary.set_text("Дождитесь завершения переключения режима маршрутизации.")
            return
        if app.desktop_id not in selected:
            summary.set_text("Сначала отметь приложение флажком.")
            return
        if app.desktop_id in active_apps:
            summary.set_text("Это приложение уже запущено. Другие выбранные приложения можно запускать независимо.")
            return
        active_apps[app.desktop_id] = {"name": app.name, "routing": False, "state": "starting"}
        stopping_apps.discard(app.desktop_id)
        refresh_launch_controls()
        summary.set_text(f"Подготовка безопасного запуска {app.name}…")

        def worker():
            try:
                code = runtime.launch(
                    app,
                    on_started=lambda: GLib.idle_add(mark_app_routed, app.desktop_id),
                )
                message = f"{app.name}: завершено (код {code}). Правила маршрутизации очищены."
            except Exception as exc:
                message = f"{app.name}: запуск отменён. {exc}"
            GLib.idle_add(finish_launch, app.desktop_id, message)

        threading.Thread(
            target=worker, name="adguard-split-tunnel-" + app.desktop_id[:24], daemon=True
        ).start()

    def mark_app_routed(desktop_id):
        active = active_apps.get(desktop_id)
        if active is not None:
            active["routing"] = True
            active["state"] = "routing"
            refresh_launch_controls()
        return False

    def finish_launch(desktop_id, message):
        active_apps.pop(desktop_id, None)
        stopping_apps.discard(desktop_id)
        summary.set_text(message)
        refresh_launch_controls()
        return False

    def stop_application_routing(app):
        active = active_apps.get(app.desktop_id)
        if not active or not active.get("routing"):
            summary.set_text("Для этого приложения сейчас нет активной VPN-маршрутизации.")
            return
        if app.desktop_id in stopping_apps:
            return
        stopping_apps.add(app.desktop_id)
        refresh_launch_controls()
        summary.set_text(
            f"Отключение VPN-маршрутизации для {app.name}… "
            "Само приложение останется запущенным и продолжит работать напрямую."
        )

        def worker():
            try:
                runtime.stop_routing(app.desktop_id)
                GLib.idle_add(
                    finish_stop_routing, app.desktop_id,
                    f"{app.name}: VPN-маршрутизация прекращена. Приложение продолжает работать напрямую.",
                    False,
                )
            except Exception as exc:
                GLib.idle_add(
                    finish_stop_routing, app.desktop_id,
                    f"Не удалось отключить VPN-маршрутизацию {app.name}: {exc}", True,
                )

        threading.Thread(
            target=worker, name="adguard-split-tunnel-stop-" + app.desktop_id[:20], daemon=True
        ).start()

    def finish_stop_routing(desktop_id, message, failed=False):
        stopping_apps.discard(desktop_id)
        if not failed and desktop_id in active_apps:
            active_apps[desktop_id]["routing"] = False
            active_apps[desktop_id]["state"] = "direct"
        summary.set_text(message)
        refresh_launch_controls()
        return False

    def persist():
        try:
            save_selection(selected, custom_paths)
        except (OSError, ValueError) as exc:
            summary.set_text("Не удалось сохранить выбор приложений: " + str(exc))

    def on_toggle(widget, desktop_id):
        if widget.get_active():
            selected.add(desktop_id)
        else:
            selected.discard(desktop_id)
        persist()
        refresh_launch_controls()
        summary.set_text(f"Найдено: {len(applications)} · Выбрано: {len(selected)}")

    def render(*_):
        launch_controls.clear()
        for child in rows.get_children():
            rows.remove(child)
        visible = filter_applications(applications, search.get_text())
        for app in visible:
            details = "Flatpak" if app.flatpak else "Системное приложение"
            if app.dbus_activatable:
                details += " · D-Bus activation (пока не поддерживается)"
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
            check = Gtk.CheckButton(label=f"{app.name} — {details}\\n{app.desktop_id}")
            check.set_active(app.desktop_id in selected)
            check.connect("toggled", on_toggle, app.desktop_id)
            line.pack_start(check, True, True, 0)
            launch_button = Gtk.Button(label="Запустить через VPN")
            launch_button.connect("clicked", lambda _button, item=app: launch_application(item))
            launch_button.set_sensitive(app.desktop_id in selected and app.desktop_id not in active_apps and not app.dbus_activatable and not mode_change_pending)
            if app.dbus_activatable:
                launch_button.set_tooltip_text("D-Bus activation пока не поддерживается")
            stop_button = Gtk.Button(label="Остановить маршрутизацию")
            stop_button.set_tooltip_text(
                "Удалить правила VPN-маршрутизации, не завершая работу приложения"
            )
            stop_button.connect(
                "clicked", lambda _button, item=app: stop_application_routing(item)
            )
            active = active_apps.get(app.desktop_id)
            status_label = Gtk.Label(label="Не запущено" if active is None else (
                "Проверка и запуск…" if active.get("state") == "starting" else (
                    "VPN-маршрутизация активна" if active.get("routing") else "Работает напрямую"
                )
            ))
            status_label.set_xalign(0)
            line.pack_start(status_label, False, False, 0)
            stop_button.set_sensitive(
                bool(active and active.get("routing") and app.desktop_id not in stopping_apps and not mode_change_pending)
            )
            launch_controls[app.desktop_id] = (launch_button, stop_button, status_label)
            line.pack_start(launch_button, False, False, 0)
            line.pack_start(stop_button, False, False, 0)
            rows.pack_start(line, False, False, 0)
        if not visible:
            rows.pack_start(Gtk.Label(label="Приложения не найдены.", xalign=0), False, False, 0)
        rows.show_all()
        summary.set_text(
            f"Найдено: {len(applications)} · Показано: {len(visible)} · Выбрано: {len(selected)}"
        )

    def load(*_):
        nonlocal applications
        try:
            saved = load_selection()
            custom_paths.clear()
            custom_paths.update(saved["custom_paths"])
            discovered = discover_applications()
            custom_apps = []
            valid_custom_paths = set()
            for path in sorted(custom_paths):
                try:
                    custom_apps.append(custom_application_from_path(path))
                    valid_custom_paths.add(path)
                except Exception:
                    continue
            custom_paths.intersection_update(valid_custom_paths)
            applications = discovered + custom_apps
            applications.sort(key=lambda item: (item.name.casefold(), item.desktop_id.casefold()))
            known_ids = {app.desktop_id for app in applications}
            selected.clear()
            selected.update(set(saved["selected_ids"]) & known_ids)
            if custom_paths != set(saved["custom_paths"]):
                persist()
            render()
        except Exception as exc:
            summary.set_text("Не удалось загрузить каталог или сохранённый выбор: " + str(exc))

    def add_custom_path(*_):
        try:
            app = custom_application_from_path(custom_path.get_text())
            applications[:] = [item for item in applications if item.desktop_id != app.desktop_id]
            applications.append(app)
            applications.sort(key=lambda item: (item.name.casefold(), item.desktop_id.casefold()))
            custom_paths.add(app.source)
            selected.add(app.desktop_id)
            custom_path.set_text("")
            persist()
            render()
        except Exception as exc:
            summary.set_text("Не удалось добавить приложение: " + str(exc))

    def choose_all(*_):
        selected.update(app.desktop_id for app in filter_applications(applications, search.get_text()))
        persist()
        render()

    def clear_selection(*_):
        selected.clear()
        persist()
        render()

    search.connect("search-changed", render)
    add_custom.connect("clicked", add_custom_path)
    select_all.connect("clicked", choose_all)
    clear_button.connect("clicked", clear_selection)
    refresh.connect("clicked", load)
    load()
    refresh_routing_mode()
    return root
