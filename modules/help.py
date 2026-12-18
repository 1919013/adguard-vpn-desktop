"""Help tab and browser-openable local documentation."""
from __future__ import annotations

import webbrowser
from pathlib import Path

from config import APP_NAME

HELP_FILE = Path("/usr/share/doc/adguard-vpn-desktop/help.html")


def _help_file() -> Path:
    return HELP_FILE


def build_help_tab():
    import gi
    gi.require_version("Gtk", "3.0")
    from gi.repository import Gtk

    root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
    root.set_border_width(16)

    title = Gtk.Label()
    title.set_markup("<b>Помощь</b>")
    title.set_xalign(0)
    root.pack_start(title, False, False, 0)

    intro = Gtk.Label(
        label=f"{APP_NAME} — сторонняя графическая оболочка для AdGuard VPN CLI. "
              "Это не официальное настольное приложение AdGuard и проект не связан с AdGuard.",
        xalign=0,
    )
    intro.set_line_wrap(True)
    intro.set_selectable(True)
    root.pack_start(intro, False, False, 0)

    content = Gtk.TextView()
    content.set_editable(False)
    content.set_cursor_visible(False)
    content.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    content.get_buffer().set_text(
        "Краткое руководство\n\n"
        "Подключение — статус, выбор VPN-локации, подключение и отключение. "
        "Последний корректный список локаций показывается сразу; обновление выполняется в фоне.\n\n"
        "Приложения — поиск Debian/Flatpak-программ, защищённый запуск и снятие правил VPN. "
        "Поддерживается одно защищённое приложение; уже запущенные и D-Bus-активируемые приложения не поддерживаются. "
        "Раздел «Домены в обход VPN» использует штатные исключения AdGuard VPN CLI: точные домены и маски доменных зон записываются в список General. "
        "Для действия исключений должен быть активен режим General; оболочка не переключает режим автоматически.\n\n"
        "Программа AdGuard — проверка установленного AdGuard VPN CLI, версия, ID сборки и SHA-256 исполняемого файла, проверка и установка обновлений, "
        "резервное копирование файлов программы, список копий, восстановление с точкой отката, подключение и отключение VPN с повторной проверкой статуса. "
        "Резервная копия не включает пользовательские настройки и данные входа.\n\n"
        "DNS и защита — отдельная функция GUI для временного изменения DNS активных физических Ethernet/Wi-Fi устройств NetworkManager; "
        "это не настройка Change system DNS CLI и не изменение DNS на TUN. TUN — виртуальный интерфейс маршрутизации VPN. "
        "Доступны AdGuard DNS, Google, Cloudflare, Quad9, OpenDNS и собственные IP-адреса. "
        "Для применения требуется активный VPN TUN; проверяются маршруты, ответы выбранных серверов и фактическое разрешение example.com системным резолвером. Если системное разрешение не работает, выполняется откат. "
        "Сохранённые профили NetworkManager не меняются; исходные параметры сохраняются для восстановления. "
        "Кнопка «Диагностика системы» только читает состояние systemd-resolved, /etc/resolv.conf, NetworkManager и конфигурацию/статус CLI; непубличные DNS-адреса отмечаются отдельно. "
        "Разработчик AdGuard в issue #99 пояснил, что системная DNS-настройка CLI поддерживается в среде systemd, а публичный DNS может перенаправляться самим CLI. Предупреждение само по себе не доказывает утечку; DNS-трафик нужно проверить отдельно. "
        "Защита nftables относится только к UDP/TCP порту 53 и не покрывает DoH/DoT/DoQ.\n\n"
        "Сетевые интерфейсы — только просмотр. Ethernet/Wi-Fi являются физическим подключением к сети, tun0 — виртуальным VPN-туннелем. UP/DOWN показывает состояние интерфейса, а не доступность сайтов. Обновление перечитывает данные и ничего не меняет.\n\n"
        "Запуск из меню Debian/Cinnamon — пакет устанавливает системный ярлык без терминала. "
        "Начиная с 0.2.14 пакет безопасно архивирует известный старый пользовательский ярлык "
        "с Terminal=true в файл .legacy.bak, чтобы меню запускало GUI независимо от терминала. "
        "Если после обновления меню показывает старую запись, проверьте наличие пользовательского файла "
        "~/.local/share/applications/adguard-vpn-desktop.desktop и обратитесь к инструкции по миграции ярлыка.\n\n"
        "Инфо об AdG GUI — версия оболочки, назначение проекта, лицензия и авторство.\n\n"
        "Язык — отдельная вкладка сохраняет выбор языка и применяет его после перезапуска. Русский перевод полный; английский пока частичный.\n\n"
        "Настройки — проверка статуса VPN при запуске, обновление списка локаций при запуске и сохранение последнего списка. "
        "Параметры записываются отдельно для текущего пользователя; для применения можно перезапустить оболочку из этой вкладки.\n\n"
        "Подключение и переключение VPN-сервера (0.2.17)\n"
        "Долгоживущий процесс CLI запускается отдельно без наследуемого PIPE; вывод записывается в закрытый пользовательский журнал, stdin отключён. "
        "Результат проверяется отдельными вызовами status, а не ожиданием завершения фонового процесса. "
        "При необходимости sudo показывает графический GTK askpass-диалог; пароль не сохраняется и не записывается в журнал. "
        "Не нажимайте подключение повторно при незавершённой операции. После тайм-аута проверьте adguardvpn-cli status и не завершайте процессы VPN вслепую. "
        "Если status не подтверждает отключённое состояние, новый процесс не запускается. "
        "Опция -y отвечает на вопросы CLI, но не отменяет sudo-аутентификацию.\n\n"
        "Безопасность\n"
        "При выборе другого сервера во время подключения оболочка сначала подтверждает отключение прежнего сервера и только затем запускает новый; если отключение или завершение прежнего процесса не подтверждено, новая сессия не запускается. "
         "Не отключайте VPN во время временного DNS или защищённого запуска. Если проверка TUN, DNS или маршрутов не пройдена, "
        "операция должна быть отменена. Для системных изменений используйте только штатный запрос polkit. "
        "Не удаляйте вручную состояние DNS или таблицу nftables, пока временная настройка активна.\n\n"
        "Полная справка содержит ограничения, диагностику и источники.\n\n"
        "idea: Karpushin Viktor — https://t.me/Karpuschin\n"
        "Репозиторий: https://github.com/1919013/adguard-vpn-desktop\n"
        "Лицензия: GPL-3.0-or-later."
    )
    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroll.set_vexpand(True)
    scroll.add(content)
    root.pack_start(scroll, True, True, 0)

    button = Gtk.Button(label="Открыть полную справку в браузере")

    def open_help(*_):
        path = _help_file()
        if path.is_file():
            webbrowser.open(path.as_uri())
        else:
            dialog = Gtk.MessageDialog(
                transient_for=root.get_toplevel(),
                flags=Gtk.DialogFlags.MODAL,
                message_type=Gtk.MessageType.WARNING,
                buttons=Gtk.ButtonsType.OK,
                text="Файл полной справки не найден",
            )
            dialog.format_secondary_text("Краткая справка доступна во вкладке. Проверьте установку пакета.")
            dialog.run()
            dialog.destroy()

    button.connect("clicked", open_help)
    root.pack_start(button, False, False, 0)
    return root
