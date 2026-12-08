# Release completeness checklist

This is a mandatory release gate. CI success alone is not release approval.
Do not mark a release ready while a required feature is missing, unchecked,
known to be broken, or not verified on the target Debian system.

## 1. Required application tabs

Verify the actual GTK notebook and compare it with this inventory:

- [ ] Подключение — status, location search/selection, connect/disconnect, cached locations.
- [ ] Приложения — Debian/Flatpak catalog, search, saved selection, custom path, protected launch and stop-routing.
- [ ] Программа AdGuard — CLI detection/version, update check/update, backup/list/restore, VPN connect/disconnect.
- [ ] Настройки — confirmation-before-disconnect preference persists across restarts.
- [ ] DNS и защита — runtime DNS apply/restore and separate allowlisted test-profile workflow.
- [ ] Сетевые интерфейсы — read-only discovery, current AdGuard TUN identification; checkboxes must not imply network changes.
- [ ] Информация об ADGuard — version, unofficial-wrapper disclaimer, license, authorship, repository link.
- [ ] Помощь — short in-app guide and complete browser-openable HTML manual.

Do not silently remove, rename, merge, or replace a required tab with a placeholder.

## 2. Mandatory Program AdGuard operations

All eight operations are required. Mocked unit tests do not replace integration
tests against a real Debian 13 installation of AdGuard VPN CLI.

- [ ] **Проверить наличие:** detect installed CLI and distinguish missing/unreadable installation.
- [ ] **Version display:** show installed CLI version.
- [ ] **Проверить обновления:** bounded, non-blocking vendor update check; handle offline, timeout and malformed output.
- [ ] **Установить обновление:** administrator-authorized vendor update with a pre-update backup.
- [ ] **Создать резервную копию:** integrity-checked program-file backup; do not include credentials or user VPN data.
- [ ] **Обновить список:** list backup metadata and availability; integrity must be checked before restore.
- [ ] **Восстановить выбранную версию:** validate archive, require VPN disconnected, create rollback point and recover safely on failure.
- [ ] **Запустить VPN / Остановить VPN:** call supported CLI connect/disconnect without terminating the GUI or unrelated processes.

Security requirements:
- [ ] Privileged file operations use narrow validated helpers and Polkit.
- [ ] No shell interpolation of user-controlled paths/arguments.
- [ ] Reject path traversal, escaping symlinks, corrupt archives and unexpected file types.
- [ ] Preserve rollback state until restored installation passes validation.
- [ ] Explicitly preserve user configuration and credentials outside program backups.
- [ ] Test Polkit allow, deny and cancel paths.

## 3. Button-by-button regression checks

- [ ] Connection: Обновить список, Подключить, Отключить, Обновить статус; stale location cache survives failed/empty refresh.
- [ ] Applications: search, selection checkboxes, Добавить путь, Выбрать все, Снять все, Обновить список, Запустить через VPN, Прекратить работу приложения через VPN.
- [ ] Program: all operations listed in section 2.
- [ ] Settings: toggle confirmation and verify persistence.
- [ ] DNS: Проверить состояние, Пробный план, Создать резервную копию, Проверить копию, Применить AdGuard DNS, Восстановить из копии, Временно включить системный DNS AdGuard, Восстановить временный DNS.
- [ ] Interfaces: Обновить интерфейсы и статус; checkboxes remain informational and do not mutate system state.
- [ ] Info: repository link opens; authorship and disclaimer are visible.
- [ ] Help: browser button opens the installed complete manual.

## 4. Network safety and split tunneling

- [ ] Runtime DNS applies only to active physical Ethernet/Wi-Fi devices, without persistent profile edits.
- [ ] Verify upstream route through active TUN and perform actual DNS probes before reporting ready.
- [ ] Recovery after VPN loss, helper/service stop, GUI exit and reboot; retain recovery state if restore fails.
- [ ] NetworkManager connection UUID changes do not overwrite a newly connected network with stale settings.
- [ ] Test DNS leak behavior for IPv4 and IPv6.
- [ ] Test one protected native application end-to-end; concurrent multiple protected applications are not currently supported.
- [ ] Test Flatpak launch, D-Bus activation refusal, already-running instance refusal, DNS, QUIC/UDP and IPv6.
- [ ] Test disconnect/reconnect, app exit, GUI crash, logout and failed helper operations.
- [ ] Confirm unselected traffic behavior for the chosen CLI SCRIPT configuration; AUTO must not be assumed to be per-app routing.
- [ ] Verify no VPN endpoint routing loop and no changes to foreign nftables tables.

## 5. Packaging and installation

- [ ] Clean Debian package build; exact artifact version matches Debian changelog and app version.
- [ ] Package contains Python modules, helpers, Polkit policies, service unit, desktop launcher and full HTML help.
- [ ] Maintainer metadata and dependencies are correct for Debian 13.
- [ ] Install/upgrade/remove paths are tested.
- [ ] Launch from Debian/Cinnamon application menu as a normal user.
- [ ] Privileged actions request authorization only when required.
- [ ] No development paths, secrets, test fixtures or unintended files are packaged.
- [ ] Compare package SHA-256 with the exact downloaded artifact.

## 6. CI and real-system test evidence

- [ ] Python syntax/static checks pass.
- [ ] Unit tests pass on supported Python versions.
- [ ] GitHub Actions Debian package build succeeds and artifact exists.
- [ ] UI smoke test verifies all tabs and button labels.
- [ ] Install the exact artifact on Debian 13 and run the GUI.
- [ ] Perform real Polkit allow/deny/cancel tests.
- [ ] Perform real DNS apply/restore, VPN loss and reboot recovery tests.
- [ ] Test protected app routing with native and Flatpak applications.
- [ ] Inspect package contents, permissions, dependencies and checksums.

## 7. Documentation accuracy

- [ ] README.md and README.ru.md describe the same current behavior and limitations.
- [ ] Full HTML help and in-app short help list every visible tab and action button.
- [ ] Installation and troubleshooting instructions match the packaged files and runtime dependencies.
- [ ] No document claims that informational interface checkboxes apply routing.
- [ ] No document claims concurrent Chrome/Telegram routing or production readiness.
- [ ] DNS test-profile workflow is distinguished from temporary runtime DNS.
- [ ] CLI program management is distinguished from managing the GUI wrapper itself.
- [ ] Unofficial status, license and authorship are present.

## 8. Release decision

- [ ] All required tabs and button behaviors are implemented and tested.
- [ ] No known regression or unchecked mandatory item remains.
- [ ] CI is green, including Debian package build.
- [ ] Exact .deb artifact is downloaded, inspected and SHA-256 recorded.
- [ ] Debian 13 integration and network tests pass.
- [ ] Release notes accurately state limitations and test coverage.
- [ ] Package version, changelog, application version and release tag agree.

**Current 0.2.7 status (2026-12-08):** the English/Russian READMEs, in-app
help, installed HTML manual, installation guide, troubleshooting, DNS guide,
architecture and split-tunneling guide have been reconciled with the actual UI
and packaged implementation. Python checks, 94 unit tests on Python 3.11 and
3.13, and the Debian package build pass in GitHub Actions. The exact .deb has
been inspected for metadata, required helpers/policies/service/manual and file
permissions; 45 Python files compile. Real Debian 13 integration tests (Polkit,
NetworkManager DNS recovery, VPN loss/reboot, native/Flatpak routing and traffic
leak checks) have not been performed here; therefore CI success does not
authorize declaring the release production-ready.
