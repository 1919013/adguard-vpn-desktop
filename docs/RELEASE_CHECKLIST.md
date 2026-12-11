# Release completeness checklist

This checklist is a release gate for every version of ADGuard VPN Desktop.
A release must not be marked ready while any required item is unchecked,
unverified, or known to be broken. CI success alone is not a release approval.

## 1. Required application tabs

Verify the actual GTK notebook at runtime and compare it with this inventory:

- [ ] Подключение — connect, disconnect, status, location selection.
- [ ] Приложения — Debian/Flatpak discovery, selection, protected launch and stop-routing.
- [ ] **Программа AdGuard** — mandatory product-management tab (see section 2).
- [ ] Сетевые интерфейсы — discover active interfaces and show which interface the VPN uses.
- [ ] DNS и защита — DNS inspection, protection state, safe apply/restore behavior.
- [ ] Информация об ADGuard — project identity, version, license and attribution.
- [ ] Настройки — persistent user preferences with save/reset/apply-restart behavior.
- [ ] Помощь — in-app help and browser-openable full help.

Do not silently remove, rename, merge, or replace a required tab with a placeholder.
If a tab is intentionally deferred, the release is blocked until the project owner
explicitly accepts that scope change.

## 2. Mandatory “Программа AdGuard” functionality

All six operations are required. Test each against a real Debian 13 installation
of AdGuard VPN CLI; mocked unit tests are useful but do not replace integration tests.

- [ ] **Проверка наличия:** reliably detect whether the official AdGuard VPN CLI is installed.
- [ ] **Определение версии:** display the installed CLI version and distinguish missing,
  unsupported, and unreadable installations.
- [ ] **Проверка обновлений:** check for a newer supported release without blocking the GTK
  main loop; handle offline, timeout, and malformed responses safely.
- [ ] **Создание резервной копии:** create a complete, integrity-checked backup of the
  program files needed for rollback; never include credentials or user VPN configuration
  unless explicitly designed and documented.
- [ ] **Список резервных копий:** show available backups with version, timestamp, and
  validation status.
- [ ] **Восстановление предыдущей версии:** restore a selected valid backup safely, with
  confirmation, rollback-on-failure, and no deletion of user data.
- [ ] **Запуск:** start the installed CLI using the supported service/process lifecycle.
- [ ] **Остановка:** stop the CLI cleanly and report failures; do not kill unrelated processes.

Security requirements for this tab:

- [ ] Privileged file operations use a narrowly scoped, validated helper/polkit action.
- [ ] No shell interpolation of user-controlled paths or arguments.
- [ ] Backup and restore reject path traversal, symlinks escaping the backup root,
  corrupt archives, and unexpected file types.
- [ ] Restore is atomic where possible; preserve the current installation as a rollback
  point until the restored version has passed validation.
- [ ] Running VPN state and user configuration are handled explicitly and documented.

## 3. Existing feature regression checks

- [ ] VPN connect/disconnect/status and location selection still work.
- [ ] Last-known-good location cache loads immediately; failed/empty refresh never erases it.
- [ ] DNS changes are scoped to the active connection and are restored after disconnect,
  helper failure, and application exit.
- [ ] DNS leak guard does not block unrelated traffic or overwrite foreign nftables tables.
- [ ] Split tunneling correctly gates traffic through the active TUN and fails closed.
- [ ] Flatpak and Debian desktop applications are discovered and launched as documented.
- [ ] VPN watcher handles disconnects, TUN changes, crashes, and timeouts.
- [ ] Long diagnostics remain readable in resizable, scrollable dialogs.
- [ ] Help, About/Info, attribution, license, desktop launcher, and menu entry are present.

## 4. Responsive window and small-screen compatibility

The interface must adapt to the user's available desktop work area. Do not design
or test only against the developer's or project owner's monitor resolution.

- [ ] Determine the available work area dynamically at runtime, accounting for desktop
  panels and reserved screen space; do not rely on a fixed monitor resolution.
- [ ] Choose the initial window size from the available work area. The window must fit
  within that area when opened and must not extend behind panels or beyond screen edges.
- [ ] Keep the window resizable. Do not impose a fixed minimum width or height that makes
  the application unusable on smaller displays; derive safe limits from the available area.
- [ ] Ensure every required control remains reachable at small sizes. Long pages must
  scroll vertically; wide content must not be clipped or force the window wider than
  the available work area.
- [ ] Keep notebook tabs accessible when their labels do not all fit; use tab scrolling
  or another accessible navigation pattern.
- [ ] Avoid nested scroll containers that create confusing competing scrollbars; verify
  the scrolling behavior of each tab as a whole.
- [ ] Check layout behavior with desktop scaling / HiDPI settings and different font sizes.
- [ ] Verify window resizing, maximizing, restoring, and reopening after a previous
  size/position was saved; stale saved geometry must not place the window off-screen.
- [ ] Test at minimum these display resolutions: 1366×768, 1024×600, 800×600, and
  640×480. Also test at least one configuration with desktop panels reducing the
  usable work area.
- [ ] Record which resolutions and desktop environments were actually tested. Do not
  mark untested configurations as passed.

## 5. Packaging and installation

- [ ] Debian package builds from a clean checkout.
- [ ] Package contains every required Python module, helper, polkit policy, desktop file,
  help document, and service unit.
- [ ] Dependencies and maintainer scripts are valid for Debian 13.
- [ ] Install, upgrade, downgrade/rollback, and purge paths are tested.
- [ ] GUI starts from the Debian application menu as a normal user.
- [ ] Privileged actions request authorization only when required.
- [ ] No development paths, test fixtures, secrets, or unintended files enter the package.

## 6. Automated and real-system testing

- [ ] Python unit tests pass.
- [ ] Static/syntax checks pass.
- [ ] UI smoke test verifies the required tabs and labels exist.
- [ ] Settings persistence tests pass; GTK save/reset/restart actions are exercised.
- [ ] Backup/restore tests cover valid, corrupt, truncated, and malicious archives.
- [ ] GitHub Actions Debian package build completes successfully and artifact is present.
- [ ] Install the exact built package on Debian 13 and run the application.
- [ ] Test DNS behavior and DNS leak scenarios on the real system.
- [ ] Test split tunneling with at least two applications and Flatpak.
- [ ] Test polkit authorization, cancellation, and denied authorization.
- [ ] Test VPN CLI absent, installed, running, stopped, offline, and timeout conditions.
- [ ] Run the responsive-window test matrix from section 4 and record the results.

## 7. Release decision

- [ ] All required tabs and all six program-management operations are present and tested.
- [ ] No known regression or unchecked mandatory item remains.
- [ ] GitHub Actions is green, including the Debian package build.
- [ ] The exact Debian package artifact has been downloaded/inspected and its SHA-256 recorded.
- [ ] Release notes describe implemented functionality and known limitations accurately.
- [ ] Version, Debian changelog, package metadata, and release tag agree.
- [ ] Responsive-window requirements are verified on the documented screen-size matrix.

## Current audit: 0.2.11 (2026-12-11)

### Implemented in source (runtime verification still pending)

- [x] Added the “Информация об ADGuard” tab with project identity, version, license and author attribution.
- [x] Replaced the Settings placeholder with three persisted options: startup VPN status check, startup location refresh, and last-known-good location cache.
- [x] Added atomic user-settings storage under XDG config with mode 0700 directory and mode 0600 file.
- [x] Added Save, Reset to defaults, and Save and restart controls.
- [x] Added unit tests for defaults, round-trip persistence, invalid input and file permissions.
- [x] DNS catalog contains only plain UDP/TCP DNS endpoints. Mullvad has been removed because its documented resolver IPs are for DoH/DoT, not plain DNS port 53.
- [x] Updated Russian/English README, in-app help, full HTML help, installation and troubleshooting docs.

### CI and system verification

- [ ] Python checks and tests for the latest Settings/About commit have not yet completed.
- [ ] Debian package build for the latest Settings/About commit has not yet completed.
- [ ] Actual GTK runtime and all required tabs have not been smoke-tested on Debian 13.
- [ ] Settings GTK save/reset/restart actions and persistence after relaunch have not been tested on Debian 13.
- [ ] Program update, backup and restore have not been integration-tested with polkit on Debian 13.
- [ ] DNS apply/restore has not been tested with DHCP DNS, Ethernet and Wi-Fi separately and simultaneously, IPv4/IPv6, VPN loss, CLI crash, watchdog restart and reboot.
- [ ] Packet capture has not confirmed the DNS egress guard on the target machine. DoH/DoT/DoQ are outside its scope.
- [ ] Split tunneling has not been tested with two real applications and Flatpak on the target system.
- [ ] Window behavior has not been tested in GTK on the full 1366×768, 1024×600, 800×600 and 640×480 matrix or with HiDPI scaling.
- [ ] Install, upgrade, rollback and purge have not been exercised on Debian 13.
- [ ] The exact current artifact still needs inspection and SHA-256 recording.
- [ ] Release tag and published release have not been created.

**Decision:** 0.2.11 remains a CI preview for controlled Debian 13 testing until the pending workflows and real-system checklist items pass. Do not claim DNS leak protection beyond classic UDP/TCP port 53.
