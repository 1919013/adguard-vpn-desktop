# ADGuard VPN Desktop

Open-source GTK wrapper for **AdGuard VPN CLI** on Linux. This is a community project, not the official AdGuard desktop application, and is not affiliated with AdGuard.

Documentation version: 0.2.7. Every release is gated by the [release completeness and regression checklist](docs/RELEASE_CHECKLIST.md).

## Application tabs

- **Connection:** CLI status, location selection/search, connect/disconnect, location-list refresh and status refresh. The last-known-good location list is shown immediately; refresh is asynchronous and failed/empty responses do not erase the cache.
- **Applications:** Debian and Flatpak desktop catalog, case-insensitive prefix search, persistent selection, custom executable path, select/clear all and rescan. Launch-through-VPN uses a dedicated systemd user scope and checks TUN, routes, DNS and protection rules. Stop-routing removes the project's rules without terminating the application.
- **Program AdGuard:** manages the installed official CLI: detect/version, vendor update check, administrator-authorized update with pre-update backup (VPN must be disconnected), create/list backups, restore a selected backup with rollback point (VPN must be disconnected), and CLI connect/disconnect.
- **Settings:** currently stores one GUI preference: ask for confirmation before disconnecting VPN. It does not change CLI or network settings.
- **DNS & Protection:** two distinct workflows. Runtime DNS temporarily overrides active physical Ethernet/Wi-Fi device settings after TUN, upstream-route and real DNS-probe checks; persistent NetworkManager profiles are not edited. A systemd recovery monitor attempts restoration after VPN loss, service stop or next boot. Separate backup/dry-run/apply/restore controls are restricted to allowlisted test profiles.
- **Network Interfaces:** read-only device/address/NetworkManager discovery and active AdGuard TUN identification. Device checkboxes are informational and do not change routing.
- **Info ADGuard:** wrapper version, unofficial status, license, authorship and repository link.
- **Help:** short in-app guide and browser-openable full HTML manual.

## Button reference

The Russian UI labels are kept verbatim so they can be matched on screen.

### Connection
- **Обновить список** — ask the CLI for locations again; retain the previous cache on failure.
- **Подключить** — connect to the selected location; automatic/last server passes no explicit city.
- **Отключить** — disconnect VPN; may ask for confirmation according to Settings.
- **Обновить статус** — request CLI status again.

### Applications
- **Добавить путь** — add an existing executable by absolute path.
- **Выбрать все / Снять все** — change selection among the currently filtered results.
- **Обновить список** — rescan desktop entries and Flatpak exports.
- **Запустить через VPN** — start the selected app in an isolated user scope; only one protected app at a time, no D-Bus activation or already-running instances.
- **Прекратить работу приложения через VPN** — remove VPN routing rules while leaving the process running.

### Program AdGuard
- **Проверить наличие** — detect the CLI installation and read its version.
- **Проверить обновления** — call the vendor CLI update-check command.
- **Установить обновление** — run the vendor update command through a narrow Polkit helper after creating a backup.
- **Создать резервную копию** — archive installed CLI program files with metadata and SHA-256; user credentials/configuration are excluded.
- **Обновить список** — reload available backup records.
- **Восстановить выбранную версию** — validate the archive, require VPN disconnected, save a rollback point, and restore the selected version.
- **Запустить VPN / Остановить VPN** — invoke CLI connect/disconnect; the GUI remains open.

### DNS & Protection
- **Проверить состояние** — read VPN status and allowlisted test-profile settings.
- **Пробный план** — show a dry-run plan without changing settings.
- **Создать резервную копию** — save original settings for test profiles.
- **Проверить копию** — validate backup structure, owner and permissions.
- **Применить AdGuard DNS** — change only allowlisted test profiles after confirmation.
- **Восстановить из копии** — restore test-profile settings from the validated backup.
- **Временно включить системный DNS AdGuard** — temporarily apply CLI upstreams to active physical Ethernet/Wi-Fi devices without editing persistent profiles; TUN, routes and real DNS queries are verified.
- **Восстановить временный DNS** — remove runtime overrides and reapply current NetworkManager profile settings.

### Network Interfaces
- **Обновить интерфейсы и статус** — rescan devices, addresses, NetworkManager state and AdGuard TUN. Checkboxes are informational only.

### Help
- **Открыть полную справку в браузере** — open the installed local HTML manual.

## Known limitations

- Only one protected application can be active at a time; concurrent protected Chrome and Telegram sessions are not implemented.
- D-Bus-activatable apps and already-running instances are refused.
- The current process-routing design requires a supported CLI SCRIPT configuration and valid IPv4/IPv6 routes. AUTO may route all system traffic through VPN and must not be assumed to mean split tunneling.
- Local DNS stub resolvers (for example systemd-resolved/dnsmasq) are refused until their upstream can be verified safely.
- Network Interfaces is currently diagnostic; selecting an interface does not apply routes.
- CLI update/backup/restore support the standard `/opt/adguardvpn_cli` installation.
- Runtime DNS requires NetworkManager, Polkit/pkexec and a confirmed active TUN.
- GitHub Actions covers syntax checks, unit tests and .deb build; it does not replace Debian 13 integration tests for Polkit, DNS recovery, VPN loss/reboot, IPv4/IPv6, native apps and Flatpak.

## Safety and license

Privileged actions use narrow helpers through Polkit. Do not publish passwords, tokens, keys, personal DNS addresses or network snapshots. The project is licensed under GPL-3.0-or-later.

Idea: Karpushin Viktor — https://t.me/Karpuschin

See [README.ru.md](README.ru.md) for Russian.
