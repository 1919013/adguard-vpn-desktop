"""Notebook tab assembly and consistent per-tab purpose headers."""
from modules.applications import build_applications_tab
from modules.connection import build_connection_tab
from modules.dns import build_dns_tab
from modules.interfaces import build_interfaces_tab
from modules.help import build_help_tab
from modules.info import build_info_tab
from modules.program import build_program_tab
from modules.settings import build_settings_tab
from modules.language import build_language_tab
from services.language import current_language


TAB_TEXT = [
    (
        "Подключение", "Connect to AdGuard VPN, choose a server, and manage saved favorites.",
        "Подключение", "Подключайтесь к AdGuard VPN, выбирайте сервер и управляйте избранным.",
        build_connection_tab, False,
    ),
    (
        "Приложения", "Choose applications for VPN routing and manage domain bypass rules.",
        "Приложения", "Выбирайте приложения для работы через VPN и настраивайте правила обхода.",
        build_applications_tab, True,
    ),
    (
        "Программа AdGuard", "Inspect, update, back up, and restore the installed AdGuard VPN CLI.",
        "Программа\nAdGuard", "Проверяйте, обновляйте, сохраняйте и восстанавливайте файлы AdGuard VPN CLI.",
        build_program_tab, True,
    ),
    (
        "Сетевые интерфейсы", "View network devices and identify the interface used by the VPN.",
        "Сетевые\nинтерфейсы", "Просматривайте сетевые устройства и определяйте интерфейс VPN.",
        build_interfaces_tab, True,
    ),
    (
        "DNS и защита", "Choose temporary DNS settings and inspect DNS protection and recovery.",
        "DNS и защита", "Выбирайте временный DNS и проверяйте защиту и восстановление DNS.",
        build_dns_tab, True,
    ),
    (
        "Информация об ADGuard", "View the wrapper version, project details, license, and attribution.",
        "Информация\nоб ADGuard", "Сведения о версии оболочки, проекте, лицензии и авторстве.",
        build_info_tab, True,
    ),
    (
        "Помощь", "Read usage guidance, safety notes, and troubleshooting instructions.",
        "Помощь", "Читайте руководство, предупреждения по безопасности и советы по устранению проблем.",
        build_help_tab, True,
    ),
    (
        "Настройки", "Configure startup checks and location-cache behavior.",
        "Настройки", "Настраивайте проверки при запуске и работу кэша VPN-локаций.",
        build_settings_tab, True,
    ),
    (
        "Язык", "Choose the interface language. A restart is required to apply it.",
        "Язык", "Выбирайте язык интерфейса. Для применения потребуется перезапуск.",
        build_language_tab, False,
    ),
]


def _append_scrollable_tab(notebook, widget, title, purpose, title_en, purpose_en,
                           tab_title, has_heading):
    """Add a title and one-sentence purpose before the tab's controls."""
    from gi.repository import Gtk

    language = current_language()
    if has_heading:
        children = widget.get_children()
        if children and isinstance(children[0], Gtk.Label):
            widget.remove(children[0])

    heading = Gtk.Label()
    heading.set_markup("<b>{}</b>".format(title_en if language == "en" else title))
    heading.set_xalign(0)
    heading.set_line_wrap(True)
    heading.get_style_context().add_class("tab-heading")
    widget.pack_start(heading, False, False, 0)
    widget.reorder_child(heading, 0)

    description = Gtk.Label(
        label=purpose_en if language == "en" else purpose,
        xalign=0,
    )
    description.set_line_wrap(True)
    description.set_selectable(True)
    description.get_style_context().add_class("tab-purpose")
    widget.pack_start(description, False, False, 0)
    widget.reorder_child(description, 1)

    scroller = Gtk.ScrolledWindow()
    scroller.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.AUTOMATIC)
    scroller.set_propagate_natural_height(False)
    scroller.set_min_content_height(0)
    scroller.set_hexpand(True)
    scroller.set_vexpand(True)
    scroller.add(widget)

    label = Gtk.Label(label=tab_title)
    label.set_line_wrap(True)
    label.set_justify(Gtk.Justification.CENTER)
    label.set_width_chars(11)
    label.set_max_width_chars(13)
    label.set_xalign(0.5)
    notebook.append_page(scroller, label)


def build_tabs(notebook):
    """Populate the main notebook and return it."""
    for title, purpose, title_en, purpose_en, builder, has_heading in TAB_TEXT:
        widget = builder()
        tab_title = title_en if current_language() == "en" else title
        if title == "Программа AdGuard":
            tab_title = "Program\nAdGuard" if current_language() == "en" else "Программа\nAdGuard"
        elif title == "Сетевые интерфейсы":
            tab_title = "Network\ninterfaces" if current_language() == "en" else "Сетевые\nинтерфейсы"
        elif title == "Информация об ADGuard":
            tab_title = "About\nADGuard" if current_language() == "en" else "Информация об\nADGuard"
        _append_scrollable_tab(
            notebook, widget, title, purpose, title_en, purpose_en, tab_title, has_heading
        )
    return notebook
