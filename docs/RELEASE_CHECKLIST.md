## Version numbering and release identity — mandatory for every delivered build

- [ ] Before changing any version, inspect the repository's existing Debian changelog, application version constant, Git tags and GitHub Releases.
- [ ] Assign the next unused sequential wrapper version to every distinct build delivered to the user (for example, 0.2.23 → 0.2.24). Never reuse a previously delivered version number for changed package contents.
- [ ] Keep the wrapper version synchronized in `config.py`, the first entry in `debian/changelog`, README status text, packaged metadata and the output .deb filename.
- [ ] Keep the official AdGuard VPN CLI version clearly separate from the wrapper/package version in UI, logs, help and release notes.
- [ ] Distinguish a CI artifact/development preview from a published GitHub Release and tag. Do not claim a release exists unless the corresponding tag and GitHub Release have been verified.
- [ ] Record the exact source commit, workflow run, artifact ID, .deb SHA-256 and package metadata for every delivered build.
- [ ] If a build is replaced after delivery, increment the wrapper version again; do not silently overwrite or reissue the same version.

Acceptance criterion: every user-delivered .deb has a unique, monotonically increasing wrapper version, and all visible/package version sources agree.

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
- [ ] Инфо об AdG GUI — project identity, version, license and attribution.
- [ ] Настройки — persistent user preferences with save/reset/apply-restart behavior.
- [ ] Помощь — in-app help and browser-openable full help.

- [x] **Язык / Language** — dedicated language-selection tab is present in source; language persistence is covered by unit tests, but GTK/runtime verification remains pending (see requirements below).

### Language selection tab — application-wide language switching (new user requirement)

Add a dedicated **Язык / Language** tab where the user can choose the application's
display language. This is a separate required tab, not merely a language selector
hidden in Settings.

- [ ] Provide a clearly visible list of all languages actually supported by the
  application; do not advertise a language until its UI translations are complete
  enough to use.
- [ ] Allow the user to switch the interface language without reinstalling the
  package. Apply the change immediately where practical; if a restart is required
  for some components, explain this clearly and provide a safe restart action or
  instruction.
- [ ] Persist the selected language per user so it survives application close,
  restart, Debian reboot, and package upgrade.
- [ ] On first launch, choose a sensible default from the user's desktop/system
  locale when a supported translation exists; otherwise fall back to the project's
  documented default language.
- [ ] Always provide a reliable fallback language and ensure missing translation
  strings never appear as blank labels, raw translation keys, or application errors.
- [ ] Translate all user-visible application text consistently: tab headings and
  purpose descriptions, buttons, labels, dialogs, validation and error messages,
  notifications, menus, tooltips, and status text.
- [ ] Keep in-app Help, full HTML Help, and packaged documentation language-aware;
  if a document is not available in the selected language, clearly offer an
  available language rather than showing a broken or empty page.
- [ ] Ensure language switching does not change VPN, DNS, routing, favorites,
  backup, or other user settings and does not interrupt an active VPN connection.
- [ ] Store the preference safely in the user's configuration directory with
  appropriate permissions; handle invalid values, missing files, and write errors
  without crashing or silently losing other settings.
- [ ] Document how new translations are added and maintained; use a consistent
  translation mechanism and avoid hardcoding user-facing strings in UI modules.
- [ ] Add automated tests for supported-language discovery, locale-based first
  launch, switching, persistence, fallback for missing strings, and malformed
  preference data.
- [ ] Manually verify the language tab and complete UI on Debian 13/Cinnamon,
  including switching while connected to VPN and after restarting the application.

Acceptance criterion: the user can open the dedicated language tab, select any
fully supported language, and see the application consistently use that language;
the choice remains selected after restart and does not alter network or VPN state.

Do not silently remove, rename, merge, or replace a required tab with a placeholder.
If a tab is intentionally deferred, the release is blocked until the project owner
explicitly accepts that scope change.


### Tab purpose descriptions — concise explanation below every tab title (new user requirement)

At the top of **every** application tab, directly below its title/header, show a
short, plain-language explanation of what that tab is for. This is a consistent
orientation aid, not a replacement for the tab title, controls, tooltips, or full help.

- [x] Add a concise purpose sentence to every required tab, including Connection,
  Applications, Program, Network Interfaces, DNS & Protection, Info AdG GUI,
  Settings, Help, and Language.
- [x] Place the sentence immediately under the tab's main heading, before the
  tab's controls or content; do not put it only in a tooltip, status bar, or Help.
- [x] Describe the actual functions available in that tab, using clear language
  understandable to a non-technical user; avoid vague phrases such as “manage
  settings here”.
- [ ] Keep each explanation brief (normally one sentence), visually secondary to
  the tab title, readable at 1366×768 and smaller supported screen sizes, and
  consistent in style across tabs.
- [ ] Ensure the explanation remains visible and does not get pushed out of view
  by scrolling or responsive layout; it may scroll with the tab content if the
  whole tab is a single scrollable page, but must remain at the top.
- [x] Provide the explanations in the application's UI language and keep wording
  aligned with the in-app Help, full HTML Help, and user documentation.
- [x] Update the Help and release documentation whenever a tab's purpose or
  functionality changes.
- [ ] Add UI tests that verify every required tab has a non-empty purpose
  description in the correct position; manually review wording and layout in GTK.

Acceptance criterion: when the user opens any tab, its heading is immediately
followed by a short explanation of what can be done there, before the tab's
interactive controls.

### Connection tab — favorite VPN servers (new user requirement)

The existing server/location list currently works normally. The branch contains a
persistent Favorites implementation in the Connection tab. Keep the following
acceptance requirements as a release gate; runtime verification remains pending.

- [x] Allow the user to mark/unmark any server or location as a favorite directly
  from the normal server list (for example, with a star/favorite control).
- [x] Provide a separate, clearly accessible **Избранное / Favorites** list in the
  Connection tab.
- [x] Allow the user to connect to a server directly from the Favorites list.
- [x] Allow removal from Favorites without deleting or changing the server in the
  full server list.
- [x] Persist the Favorites list in the user's configuration so it survives
  application close, application restart, Debian reboot, and package upgrade.
- [x] Load saved Favorites at startup without waiting for a network refresh or
  successful server-list request.
- [x] If the VPN server list is temporarily unavailable, keep and display saved
  Favorites; do not silently clear or overwrite them.
- [x] When refreshing the server list, reconcile saved Favorites safely. If a
  favorite is temporarily absent from the refreshed list, retain its saved
  identity and indicate that it is currently unavailable rather than deleting it.
- [x] Store stable server identifiers, not display names alone, so renamed
  locations do not create duplicate or lost favorites.
- [x] Handle duplicate favorite actions, invalid/corrupt saved data, and
  configuration read/write errors without crashing the Connection tab.
- [x] Verify favorite state is per-user and is not written to root-owned
  application or system directories.

Acceptance tests:

- [ ] Mark several servers as favorites, close the application, reopen it, and
  confirm that the same favorites are present.
- [ ] Reboot Debian and confirm the Favorites list is still present.
- [ ] Remove one favorite and verify other favorites and the full server list
  remain unchanged.
- [ ] Connect to a server from Favorites and verify the actual connected
  location/status.
- [ ] Refresh the server list and confirm favorites remain correctly associated.
- [ ] Simulate offline mode, CLI timeout, and an unavailable/changed server list;
  saved favorites must remain visible and intact.
- [ ] Test malformed or unreadable favorites storage and confirm graceful
  recovery without silently replacing valid saved data.
- [ ] Verify persistence after upgrading the Debian package to a newer version.


### Applications tab — split-tunneling configuration validation (new user-reported error)

During testing, launching an application from the “Приложения” tab was cancelled with
this message:

> ChatGPT: запуск отменён. Раздельный туннель заблокирован. Требуются режим TUN,
> режим маршрутизации SCRIPT и Change system DNS: on. Текущая конфигурация не
> распознана или не соответствует требованиям.

This must be investigated and corrected. The error indicates that the application
currently cannot recognize or validate the active AdGuard VPN CLI configuration,
or that one or more required settings are not enabled. Do not simply suppress the
warning or bypass the safety check.

- [ ] Inspect how the installed AdGuard VPN CLI v1.8.3 reports its actual connection
  mode, routing mode, and “Change system DNS” setting; use supported CLI commands
  and documented output rather than guessed configuration-file values.
- [x] Identify the exact source of truth for each prerequisite: TUN mode, routing
  mode SCRIPT, and Change system DNS enabled.
- [x] Correct the configuration parser/detector so it recognizes valid real-world
  CLI output and configuration formats, including whitespace, capitalization,
  localization, and version-specific output differences where applicable.
- [x] Distinguish the three possible failures in diagnostics: TUN is not active,
  routing mode is not SCRIPT, and system DNS changes are disabled. Do not report
  only a generic “configuration not recognized” message when the cause is known.
- [x] If the configuration cannot be read or verified, fail safely and explain
  which check could not be completed; do not silently assume that prerequisites
  are satisfied.
- [x] Explain to the user how to enable the required settings using supported
  AdGuard VPN CLI commands or the existing GUI controls. Do not modify the user's
  CLI settings automatically without explicit confirmation.
- [x] Re-check the active configuration immediately before protected application
  launch so stale startup results do not authorize or block the operation.
- [x] Ensure the validation does not confuse the VPN's connected/disconnected
  state with its configured TUN/routing/DNS modes.
- [x] Add automated tests for valid SCRIPT+TUN+DNS-on configuration, each
  individual missing prerequisite, malformed/unavailable CLI output, CLI timeout,
  and supported output variations.
- [ ] Run integration tests on Debian 13 with the actual installed CLI v1.8.3:
  verify the three required settings, then launch and stop a protected application.
- [x] Confirm that an invalid configuration blocks protected launch with a precise,
  actionable explanation, while a valid configuration no longer produces a
  false-positive block.

Acceptance criterion: with AdGuard VPN CLI configured for TUN mode, SCRIPT routing,
and Change system DNS enabled, the Applications tab recognizes the configuration
and permits the protected launch; if any prerequisite is genuinely missing, it
identifies that specific prerequisite and explains how to correct it.

## 2. Mandatory “Программа AdGuard” functionality

All six operations are required. Test each against a real Debian 13 installation
of AdGuard VPN CLI; mocked unit tests are useful but do not replace integration tests.

- [x] **Проверка наличия:** reliably detect whether the official AdGuard VPN CLI is installed.
- [x] **Определение версии:** display the installed CLI version and distinguish missing,
  unsupported, and unreadable installations.
- [x] **Проверка обновлений:** check for a newer supported release without blocking the GTK
  main loop; handle offline, timeout, and malformed responses safely.
- [x] **Создание резервной копии:** create a complete, integrity-checked backup of the
  program files needed for rollback; never include credentials or user VPN configuration
  unless explicitly designed and documented.
- [x] **Список резервных копий:** show available backups with version, timestamp, and
  validation status.
- [x] **Восстановление предыдущей версии:** restore a selected valid backup safely, with
  confirmation, rollback-on-failure, and no deletion of user data.
- [x] **Запуск:** start the installed CLI using the supported service/process lifecycle.
- [x] **Остановка:** stop the CLI cleanly and report failures; do not kill unrelated processes.

Security requirements for this tab:

- [x] Privileged file operations use a narrowly scoped, validated helper/polkit action.
- [x] No shell interpolation of user-controlled paths or arguments.
- [x] Backup and restore reject path traversal, symlinks escaping the backup root,
  corrupt archives, and unexpected file types.
- [x] Restore is atomic where possible; preserve the current installation as a rollback
  point until the restored version has passed validation.
- [x] Running VPN state and user configuration are handled explicitly and documented.


### Program tab — backup-list permissions and unnecessary Polkit prompts (2026-12-23)

The earlier implementation tried to read the root-owned backup directory directly
from the GUI and failed with Errno 13. A blanket Polkit prompt for listing was
considered, but the implementation now uses a narrower read-only metadata design:
validated root-owned JSON metadata is readable by the GUI; the backup archives
remain root-owned and unreadable. The GUI checks archive metadata via stat only.
Creation, update and restore continue to use privileged helpers.

- [x] Identify the permission failure and stop direct unprivileged directory reads.
- [x] Read only validated backup metadata files with restricted, non-secret fields.
- [x] Keep backup archives and the protected backup directory root-owned with
  restrictive permissions; do not expose archive contents to the GUI.
- [x] Keep backup creation, update and restore behind narrowly scoped privileged
  helpers and Polkit authorization.
- [x] Validate backup identifiers and archive paths inside the helper; verify
  archive integrity before restore and preserve a rollback point.
- [x] Handle missing metadata, malformed helper responses, authorization denial
  and restore errors without crashing the Program tab.
- [x] Add automated tests for metadata listing and privileged restore/update paths.
- [ ] Verify on Debian 13 that opening/refreshing the backup list does not prompt
  for an unnecessary administrator password, while create/update/restore prompt
  only when required.
- [ ] Verify that the normal user still cannot directly read protected backup
  archives and that the list displays correct version/date/checksum metadata.

Acceptance criterion: listing backups is read-only and does not request needless
administrator authorization; privileged mutations remain protected and archive
permissions are not weakened.

### Application menu launcher — Cinnamon integration and legacy user-launcher migration

- User-reported behaviour: starting ADGuard VPN Desktop from the Debian application menu opened an empty command-line window; closing that window also closed the GUI. Diagnosis identified a stale per-user override at `~/.local/share/applications/adguard-vpn-desktop.desktop` with `Terminal=true`, which took precedence over the correct package launcher.
- [x] Ensure the package installs the canonical `/usr/share/applications/adguard-vpn-desktop.desktop` entry with `Terminal=false`, `DBusActivatable=false`, and an explicit installed executable path.
- [x] Ensure the GUI process is independent of interactive terminals; closing any terminal must not terminate the application. Do not rely on `nohup`, shell backgrounding, or other launch hacks.
- [x] During package install/upgrade, detect and safely migrate only the known conflicting per-user launcher for this application (including the legacy `~/.local/share/applications/adguard-vpn-desktop.desktop` override). The migration must work for all applicable local user accounts, not only the account running the package manager.
- [x] Before changing a user launcher, preserve it as a clearly named backup; never overwrite or delete unrelated desktop entries. Handle missing home directories, unusual home paths, permissions, symlinks and malformed desktop files safely; do not follow paths outside the intended user's home.
- [x] Make the migration idempotent: repeated installs/upgrades must not create backup piles, duplicate menu entries, or undo a valid canonical launcher. Document where the backup is kept and how to restore it.
- [x] Refresh the desktop-entry database/cache when appropriate (when the utility is installed); and verify Cinnamon discovers the canonical menu item without requiring the user to edit files manually.
- [x] Add automated package/maintainer-script tests covering `Terminal=false`, the exact `Exec` command, detection of the legacy override, safe backup/migration, multi-user handling, idempotency, and protection of unrelated files.
- Manual acceptance test on Debian 13 + Cinnamon: upgrade while the legacy per-user override exists; confirm it is backed up and no longer shadows the system entry; launch from the menu with no terminal; close unrelated terminals and confirm the GUI remains open; close GUI normally and confirm no orphaned process remains.
- Test both a fresh installation and an upgrade from a version that left the old user-level desktop file behind.



## 3. Existing feature regression checks

- [ ] VPN connect/disconnect/status and location selection still work.
- [ ] Last-known-good location cache loads immediately; failed/empty refresh never erases it.
- [ ] DNS changes are scoped to the active connection and are restored after disconnect,
  helper failure, and application exit.
- [ ] DNS leak guard does not block unrelated traffic or overwrite foreign nftables tables.
- [ ] Split tunneling supports simultaneous protected applications and fails closed.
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

- [ ] Keep the tab-navigation button area compact horizontally: allow long tab
  names to wrap onto two lines (where needed) instead of forcing a single long
  horizontal row or excessively wide buttons. Preserve readable alignment,
  consistent button sizing, and the full tab name; do not truncate labels.
- [ ] Verify two-line tab labels at 1366×768 and smaller supported resolutions,
  including that all tabs remain reachable and the navigation area does not
  consume excessive vertical space.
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

## 5. Package-build checklist gate — mandatory for every package

Before starting every Debian package build (including preview, diagnostic and
rebuild packages), review this entire checklist against the exact source commit.

- [ ] Record the source branch and full commit SHA being built.
- [ ] Review every section of this checklist; do not rely only on the items changed
  since the previous package.
- [ ] For each item, record one of: passed with evidence, not applicable with a
  reason, not yet tested, or failed. Never convert an untested item into a pass.
- [ ] Resolve every known failure that affects the package, or explicitly document
  it as an outstanding limitation and obtain the project owner's acceptance before
  presenting the package as ready. A CI-green build alone is not release approval.
- [ ] Confirm the package includes the current checklist and current in-app/browser
  help files, including all newly added requirements and known limitations.
- [ ] After building, inspect the exact .deb, record its version and SHA-256, and
  compare its contents/maintainer scripts/desktop entry against the checklist.
- [ ] Add a dated package audit record with CI run/artifact identifiers and clearly
  separate automated checks from manual Debian/Cinnamon acceptance tests.
- [ ] Repeat this review for every subsequent package version; a previous version's
  checklist review does not carry forward as evidence for a new build.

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

### Implemented and verified by automated tests / package inspection

- [x] Added the “Инфо об AdG GUI” tab with project identity, version, license and author attribution.
- [x] Replaced the Settings placeholder with three persisted options: startup VPN status check, startup location refresh, and last-known-good location cache.
- [x] Added atomic user-settings storage under XDG config with mode 0700 directory and mode 0600 file.
- [x] Added Save, Reset to defaults, and Save and restart controls.
- [x] Added unit tests for defaults, round-trip persistence, invalid input and file permissions.
- [x] DNS catalog contains only plain UDP/TCP DNS endpoints. Mullvad has been removed because its documented resolver IPs are for DoH/DoT, not plain DNS port 53.
- [x] Hardened DNS recovery state directory ownership and symlink checks.
- [x] CLI restore now fails closed if the CLI cannot prove that VPN is disconnected.
- [x] Package configuration prepares a root-owned, readable backup-metadata directory while keeping backup archives root-only.
- [x] Added the full GPL-3.0-or-later license file and packaged the user documentation.
- [x] Updated Russian/English README, in-app help, full HTML help, installation and troubleshooting docs.
- [x] Python checks passed on commit 3804e800d023db64c395c3bac9f30d0b9eef98e2 (workflow run 48780258763).
- [x] Python unit tests passed on Python 3.11 and 3.13 (workflow run 48780258658; push run 48780247876).
- [x] Debian package build passed for version 0.2.11 (workflow run 48780258711; artifact ID 16520775862). The package was inspected: version 0.2.11, architecture all, Maintainer field, postinst mode 0755, helper, settings/About modules and documentation are present.

### Known gaps / not verified on the real system

- [ ] Actual GTK runtime and all required tabs have not been smoke-tested on Debian 13.
- [ ] Settings GTK save/reset/restart actions and persistence after relaunch have not been tested on Debian 13.
- [ ] Program update, backup and restore have not been integration-tested with polkit on Debian 13.
- [ ] DNS apply/restore has not been tested with DHCP DNS, Ethernet and Wi-Fi separately and simultaneously, IPv4/IPv6, VPN loss, CLI crash, watchdog restart and reboot.
- [ ] Packet capture has not confirmed the DNS egress guard on the target machine. DoH/DoT/DoQ are outside its scope.
- [ ] Multi-application split-tunneling backend has been implemented in the development branch; CI and live Debian 13 acceptance for two simultaneous applications remain pending. The currently installed package is unchanged until the user installs a new build.
- [ ] Split tunneling has not been tested with Flatpak on the target system.
- [ ] Window behavior has not been tested in GTK on the full 1366×768, 1024×600, 800×600 and 640×480 matrix or with HiDPI scaling.
- [ ] Install, upgrade, rollback and purge have not been exercised on Debian 13.
- [ ] Exact final preview artifact SHA-256 must be recorded with the delivered file.
- [ ] Release tag and published release have not been created.

**Decision:** 0.2.11 is a CI-built preview for controlled Debian 13 testing, not a production-ready release. Do not mark the release checklist complete or claim DNS leak protection beyond classic UDP/TCP port 53.


## 0.2.12 follow-up work (2026-12-11)

- [x] Correct JSON boolean normalization in the split-tunnel configuration parser; valid JSON true/false and uppercase TRUE/FALSE tokens emitted by CLI variants are recognized without weakening prerequisite checks.
- [x] Add installed CLI build-ID extraction and calculate the SHA-256 digest of the actual executable for the Program tab.
- [x] Point the Debian menu launcher at the packaged /usr/bin/adguard-vpn-desktop executable, retain Terminal=false, and disable D-Bus activation so the launcher does not depend on an interactive terminal.
- [x] Add automated regression coverage for JSON false values and CLI build-ID/SHA-256 reporting.
- [x] Add an automated desktop-entry regression test for Terminal=false, the installed launcher path and exec-based wrapper.
- [ ] Manually confirm on Debian 13 Cinnamon that no terminal window appears and closing an unrelated terminal does not terminate the GUI.
- [ ] Verify the displayed CLI build ID and SHA-256 against the installed v1.8.3 binary on the target Debian 13 machine.
- [ ] Complete the existing 0.2.11 real-system acceptance tests; do not treat CI or package construction as proof of GTK, polkit, DNS, split-tunnel or small-screen runtime behavior.


### 0.2.12 CI/package record (2026-12-11)

- [x] Python unit tests passed on Python 3.11 and 3.13 for commit 38728bb97c526d7a644dd20aeb7872e22edc910b (workflow run 48840542836; duplicate run 48840531775).
- [x] Python compile/static checks passed for commit 38728bb97c526d7a644dd20aeb7872e22edc910b (workflow run 48840542463).
- [x] Debian package build passed for commit 38728bb97c526d7a644dd20aeb7872e22edc910b (workflow run 48840542827; artifact ID 16554191360).
- [x] Downloaded and inspected adguard-vpn-desktop_0.2.12_all.deb: Version 0.2.12, Architecture all, expected Maintainer, desktop launcher Terminal=false and Exec=/usr/bin/adguard-vpn-desktop; required GUI/helper/help/checklist files are present.
- [x] SHA-256 of adguard-vpn-desktop_0.2.12_all.deb: 79a246a8a0e11bf266606fc84c611dfdef6df45c35537daf41c91c4f69fbf885.
- [ ] Install and test this exact package on Debian 13/Cinnamon; verify no terminal window appears and closing unrelated terminals does not close the GUI.
- [ ] Verify the Program tab shows the actual installed CLI version, build ID and binary SHA-256 on the target machine.
- [ ] Complete the outstanding real-system DNS, polkit, backup/restore, split-tunnel, responsive-window and install/upgrade acceptance tests.


### Applications tab — domain and domain-zone bypass rules (new user requirement)

Add domain-based exclusions to the **Приложения** tab. The 0.2.14 branch now uses
the official AdGuard VPN CLI site-exclusions feature for exact domains and wildcard
suffix patterns, writing to the General exclusion list. This avoids inventing kernel
IP routes from DNS answers. The active exclusion mode is never changed automatically;
when Selective mode is active, the UI warns that General exclusions are stored but
are not currently effective. Full runtime acceptance tests are still required.

- [x] Add a clearly named section Домены в обход VPN in the Applications tab.
- [x] Add and remove exact-domain and wildcard domain-zone exclusions using the
  official CLI site-exclusions command, targeting the General list explicitly.
- [x] Normalize case and trailing dots, convert IDN input to punycode, and reject
  URLs, paths, ports, malformed names, and manually supplied wildcard syntax.
- [ ] Verify on the installed AdGuard VPN CLI v1.8.3 that wildcard patterns such as
  *.ru and *.xn--p1ai are accepted and match the intended domains.
- [ ] Add edit, enable/disable, import/export and richer rule-management controls
  if required after the initial native CLI integration is tested.
- [ ] Persist rules per user in the application's configuration. Rules must survive
  application restart, Debian reboot, and package upgrade; corrupt or unreadable
  storage must not silently erase the last valid rules.
- [ ] Provide safe import/export with validation and clear duplicate/conflict handling.
- [ ] Show which rules are enabled and explain when a rule is temporarily unresolved
  or cannot be applied.
- [ ] Implement domain-to-route handling using a documented, supportable mechanism
  compatible with the installed AdGuard VPN CLI and its actual routing modes.
  Do not assume that domain names can be routed directly by the kernel.
- [ ] Handle DNS answer changes, multiple A/AAAA records, TTL expiry, CNAME chains,
  IPv4 and IPv6, dynamic addresses, CDN changes, and refresh failures without
  leaving stale or unsafe routes indefinitely.
- [ ] Prevent shared-IP collateral bypass: an IP address shared by an excluded
  domain and unrelated domains must not cause all traffic to that IP to bypass
  the VPN unless the limitation is explicitly surfaced and the user confirms it.
- [ ] Avoid DNS leaks and preserve the user's configured DNS protection behavior.
  Document interactions with system DNS, encrypted DNS (DoH/DoT/DoQ), application
  DNS caches, and the limits of domain matching when name-to-IP attribution is
  unavailable.
- [ ] Define deterministic precedence when domain rules conflict with application
  rules or other routing policies; show the effective behavior in the UI/help.
- [ ] Fail safely: if rules cannot be resolved or applied, do not silently broaden
  the bypass to unrelated destinations or disable existing VPN protection.
- [ ] Add diagnostics that identify the matching rule, resolved addresses, route
  application result, and relevant failure without exposing sensitive browsing data.
- [ ] Verify compatibility with TUN and SCRIPT routing modes on the actual supported
  AdGuard VPN CLI version; do not claim support for a mode that cannot enforce the
  required domain policy.
- [ ] Update in-app help, full HTML help, README and release notes with setup steps,
  examples, matching semantics, limitations and troubleshooting.

Acceptance tests:

- [ ] Add and persist multiple suffix rules (including `.ru` and an IDN example)
  and exact-domain rules; restart the GUI and reboot Debian to verify persistence.
- [ ] Verify matching for apex domain, subdomains, mixed case, trailing dot and IDN.
- [ ] Verify non-matching domains are not accidentally bypassed.
- [ ] Verify add/edit/disable/remove/import/export operations and duplicate handling.
- [ ] Exercise DNS changes, multiple A/AAAA answers, CNAME, TTL expiry, CDN address
  rotation, unavailable DNS, and stale cache behavior.
- [ ] Test shared-IP scenarios and confirm unrelated domains do not become bypassed
  without an explicit, documented limitation and user consent.
- [ ] Verify IPv4 and IPv6 route behavior and confirm no unexpected DNS leak.
- [ ] Test interactions and precedence with application-based split tunneling.
- [ ] Test real traffic on Debian 13 with the installed AdGuard VPN CLI in every
  supported routing mode; capture traffic/routes to prove included destinations
  use the intended path and excluded destinations bypass VPN as specified.
- [ ] Confirm unsupported CLI modes and unresolved/ambiguous domain-to-IP cases
  produce a clear explanation and do not weaken VPN protection.

## 0.2.14 implementation record (2026-12-17)

### Source changes present in the PR branch

- [x] Added a shared purpose-description header to all nine notebook tabs, including the dedicated Language tab.
- [x] Added compact tab labels with explicit line breaks for long names and GTK wrapping/width limits.
- [x] Added a dedicated Language tab and per-user language persistence in settings.
- [x] Clearly mark English as a partial translation; only tab names and purpose descriptions are currently translated. Russian remains the complete UI language.
- [x] Added native AdGuard VPN CLI domain-exclusion integration for exact domains and wildcard zone patterns in the General exclusion list.
- [x] Keep the active CLI exclusion mode unchanged and warn when Selective mode is active.
- [x] Added unit tests for domain normalization, IDN/punycode, CLI argument construction, and persisted language preference.
- [x] Changed backup/update safety validation: when CLI status says the user is logged out, independently inspect CLI processes, TUN interfaces and routes before allowing the operation.
- [x] Added tests for logged-out state with no runtime evidence and for process/TUN/route evidence that must block restore.
- [x] Updated in-app Help, browser-openable Help, README files, installation guide and Debian changelog.
- [x] Added the Debian maintainer-script migration helper for the known legacy Cinnamon launcher override, with backup preservation and no-follow path checks.
- [x] Added tests for symlink rejection, unrelated entries, existing backups, idempotency, multi-user behavior, and package integration.

### Not yet verified

- [x] Python checks and the complete unit-test suite passed on source commit 006860a642a40d3ec909d97d67b406062b68f54b (Python 3.11 and 3.13; 157 tests in the integration test job).
- [x] GitHub Actions Debian package build passed for source commit 006860a642a40d3ec909d97d67b406062b68f54b; the exact .deb was downloaded, inspected and compiled.
- [ ] GTK runtime test: all nine tabs, purpose text placement, no duplicate headings, and two-line tab labels.
- [ ] Manual language switching, persistence after restart/reboot, and preservation of other settings. English remains partial.
- [ ] Real CLI v1.8.3 integration: list/add/remove/show of exact and wildcard exclusions, .ru, .рф, and behavior under General versus Selective mode.
- [ ] Verify that existing user exclusions in both modes are preserved.
- [ ] Real Debian 13 test: create backup, log out of CLI, restore backup while independently confirming that no CLI process, TUN interface or route remains.
- [ ] Verify that active VPN processes, TUN interfaces or routes always block restore/update even when CLI is logged out.
- [ ] Complete all outstanding real-system DNS, polkit, split-tunneling, Cinnamon launcher, favorites, and responsive-window tests.

**Decision:** 0.2.14 is an implementation preview until CI and the required Debian 13/Cinnamon acceptance tests are complete. The English UI is not a complete translation. Do not mark the release ready based only on source changes or CI.

### 0.2.14 CI and package audit — 2026-12-17

- Source branch: fix/0.2.12-launcher-cli-metadata-parser.
- Source commit: 006860a642a40d3ec909d97d67b406062b68f54b.
- Python unit tests passed on Python 3.11 and 3.13 (workflow run 50075870145).
- Complete integration test job passed: 157 tests (workflow run 50075869819).
- Debian package build passed (workflow run 50075869843; artifact ID 17127890204).
- Package: adguard-vpn-desktop_0.2.14_all.deb; Version 0.2.14; Architecture all; expected Maintainer metadata.
- SHA-256: 9c618499f2846aed28e962bc640d4101a83deaa5cd387a289ff9ad11a6de7c89.
- Artifact inspection confirmed the language tab module, domain-exclusion service, launcher-migration service/helper, in-app/browser help, installation guide, split-tunneling guide and release checklist are packaged.
- Package desktop entry confirmed Exec=/usr/bin/adguard-vpn-desktop, TryExec=/usr/bin/adguard-vpn-desktop, Terminal=false and DBusActivatable=false.
- Package postinst invokes the launcher migration helper; helper mode is executable. Extracted Python modules passed compileall and postinst passed sh -n.
- Manual GTK, Debian 13/Cinnamon, actual CLI v1.8.3 domain wildcard, DNS/polkit, backup/restore and network traffic acceptance tests remain outstanding.

**Audit scope:** this record describes the exact source commit and artifact above. Later documentation-only commits do not change the recorded artifact; the final delivered package must be identified separately by its own build commit and SHA-256.


## 0.2.15 user acceptance follow-up — 2026-12-17

### DNS reliability and recovery

- [x] Add a system-resolver check after applying temporary DNS settings; a failed lookup triggers transactional rollback.
- [x] Validate that each direct DNS probe receives a successful response with at least one answer.
- [x] Explain the post-apply resolver check and rollback behavior in the DNS tab, in-app help, HTML help and troubleshooting guide.
- [ ] On Debian 13, test every provider/mode and confirm ordinary websites load after applying DNS.
- [ ] Confirm the system resolver is actually using the selected provider on NetworkManager-managed Ethernet and Wi-Fi, separately and simultaneously.
- [ ] Verify rollback when the selected resolver is unreachable, the system resolver fails, NetworkManager changes state, or VPN disconnects during application.
- [ ] Verify DNS restoration after service restart, CLI crash, DHCP renewal, suspend/resume and reboot.
- [ ] Capture traffic to verify classic DNS port 53 uses TUN; remember DoH/DoT/DoQ are outside this guard.

### VPN connection lifecycle

- [x] Use the documented CLI `connect -y` option in the Program tab to avoid an unanswered interactive confirmation.
- [x] Re-check CLI `status` after connect and disconnect; never report success solely because the command exited with code 0.
- [x] Rename Program-tab controls to “Подключить VPN” and “Отключить VPN” and clarify that they manage the VPN connection, not a separate systemd service.
- [ ] On Debian 13/CLI 1.8.3, verify connect after disconnect, reconnect to the last location, and correct error display when logged out/offline.
- [ ] Verify no duplicate CLI processes or orphaned TUN state are created by repeated connect/disconnect actions.

### Network interfaces and restore diagnostics

- [x] Replace inert, non-persistent interface checkboxes with a read-only interface list and role explanations.
- [x] Explain physical Ethernet/Wi-Fi, virtual TUN, UP/DOWN state, IP addresses and NetworkManager metadata.
- [x] Deduplicate CLI process PIDs, TUN interface names and route-interface names in restore diagnostics.
- [ ] Confirm the interface descriptions match actual Debian 13/Cinnamon output for wired, Wi-Fi, TUN and other virtual interfaces.
- [ ] Verify active VPN always blocks CLI update/restore; logged-out status must still fail closed when live process/TUN/route evidence exists.

### Explicitly deferred

- Split-tunneling redesign and simultaneous multi-application routing are not part of 0.2.15. Preserve existing behavior and limitations; do not mark split-tunneling integration tests as passed.

### 0.2.15 package gate

- [x] Record the exact source branch and commit for the CI build: `fix/0.2.12-launcher-cli-metadata-parser`, `a0f57abe9318b20bdb22cd246f1afbee63a5c164`.
- [x] Pass Python 3.11/3.13 unit tests (CI runs 50084938191 and 50084920759; both passed).
- [x] Build and inspect the Debian 13-compatible `.deb` (workflow run 50084952036; helper/service units, polkit policy, desktop launcher and help/checklist files present; Python sources compile; postinst passes `sh -n`).
- [x] Record CI run 50084952036, artifact ID 17131491314, package version 0.2.15 and SHA-256 `ef8ad327fcf449ebe1ffd20fb8bd952c892b537469e63d9bb77251e451542111`.
- [ ] Install the exact package on Debian 13/Cinnamon and complete the manual checks above before calling it stable.


### 0.2.15 CI/package audit — 2026-12-17

- Source branch: `fix/0.2.12-launcher-cli-metadata-parser`.
- Source commit: `a0f57abe9318b20bdb22cd246f1afbee63a5c164`.
- Python unit tests passed on Python 3.11 and 3.13 (workflow runs 50084938191 and 50084920759).
- Debian package build passed (workflow run 50084952036; artifact ID 17131491314).
- Package: `adguard-vpn-desktop_0.2.15_all.deb`; Version 0.2.15; Architecture all.
- SHA-256: `ef8ad327fcf449ebe1ffd20fb8bd952c892b537469e63d9bb77251e451542111`.
- Package inspection confirmed version and Maintainer metadata, systemd DNS watchdog unit, executable launcher, in-app/HTML help and release checklist. Extracted Python modules compiled; maintainer `postinst` passed shell syntax validation.
- Desktop entry confirmed `Exec=/usr/bin/adguard-vpn-desktop`, `TryExec=/usr/bin/adguard-vpn-desktop`, `Terminal=false`, `DBusActivatable=false`.
- Actual Debian 13/Cinnamon DNS provider, connect/disconnect, DNS watchdog, restore, launcher and interface acceptance tests remain outstanding.

## 8. VPN connection lifecycle and GUI hang regression (0.2.16)

The Connection tab, favorite-server action, and “Программа AdGuard” tab must
use one shared connection lifecycle. The previously observed GUI hang is
consistent with the CLI starting a long-lived background process that inherits
the GUI worker's stdout/stderr PIPE. The GUI can then wait for pipe EOF even
after the VPN is connected. This is a plausible cause, not a proven exclusive
root cause.

- [ ] Verify the long-lived connect command is started with Popen and does not
  use a captured stdout/stderr PIPE.
- [ ] Verify stdout/stderr are redirected to a private per-user log file with
  restrictive permissions and that no password or credential is written there.
- [ ] Verify stdin is DEVNULL and the background process is detached from the
  GUI session; closing a terminal or the GUI must not be required for it to
  finish starting.
- [ ] Verify the CLI receives SUDO_ASKPASS pointing to the packaged GTK helper.
  When sudo authorization is not cached, a graphical password dialog must
  appear. Cancel must fail safely; the password must never be logged or saved.
- [ ] Verify cached sudo authorization is reused without an unnecessary
  prompt; the askpass dialog is shown only when sudo requests authentication.
- [ ] Verify -y/--yes is used for CLI confirmation questions but is never
  described as bypassing sudo authentication.
- [ ] Verify connection success is determined by separate bounded status
  calls, not by waiting for the long-lived connect process to exit.
- [ ] Verify timeout handling checks status again and never kills a possibly
  working VPN process blindly. If a launch remains alive without confirmed
  status, prevent another connect attempt and explain how to inspect status.
- [ ] Verify a pre-existing connected VPN is detected before launching another
  connect process.
- [ ] Verify a failed, timed-out, or unrecognized preflight status prevents
  a new connect launch; do not assume the VPN is disconnected when status is unknown.
- [ ] Verify a shared in-process operation lock prevents overlapping connect
  and disconnect calls from the Connection and Program tabs; the UI also
  disables its local lifecycle buttons while an operation is pending.
- [ ] Verify favorite-server connection uses the same service and lock.
- [ ] Verify disconnect is confirmed through status and stale launcher handles
  are cleared only after the process has actually exited.
- [ ] Add automated tests for Popen descriptors, SUDO_ASKPASS propagation,
  connected/disconnected parsing, existing process, duplicate calls, timeout,
  and no blind process termination.
- [ ] On Debian 13/Cinnamon, manually test connect, favorite connect,
  disconnect/reconnect, cached sudo authorization, fresh password prompt,
  cancelled prompt, wrong password, slow/unavailable backend, repeated clicks,
  and GUI responsiveness. Record the observed results.
- [ ] Verify package contains /usr/libexec/adguard-vpn-desktop-askpass,
  it is executable and owned by root, and sudo is declared as a dependency.
- [ ] Update Help and release notes only with behavior that is actually present;
  keep manual acceptance items unchecked until the user verifies them.

**Current implementation note:** the launcher uses a detached Popen process,
a private log, stdin=DEVNULL, SUDO_ASKPASS, status polling and duplicate
operation protection. CI tests do not replace the required Debian 13 runtime
checks. The exact cause of the earlier hang remains unconfirmed.

## 0.2.16 — пользовательская проверка вкладок перед дальнейшей разработкой

Порядок работы согласован с пользователем: сначала пользователь самостоятельно
проверяет все вкладки установленной версии 0.2.16 и сообщает замечания. До
получения отдельной команды **«делай»** не вносить функциональные изменения,
не исправлять найденные дефекты в коде и не начинать новую сборку. В этот период
только фиксировать результаты и дополнять этот чек-лист.

### Последовательная проверка вкладок

- [ ] **Подключение:** проверить отображение состояния VPN, список локаций,
  обновление списка, подключение, отключение, повторное подключение и отсутствие
  зависания интерфейса. Проверить, что уже активное соединение распознаётся и
  повторный запуск не создаёт второе подключение.
- [ ] **Приложения:** проверить отображение списка приложений, доступность
  предусмотренных действий и понятность сообщений. Пользователь отдельно
  разрешил переработку раздельного туннелирования 2026-12-22; изменения
  реализуются в рамках требования о нескольких одновременно защищённых
  приложениях.
- [ ] **Программа AdGuard:** проверить обнаружение CLI, версию, ID сборки и
  SHA-256, проверку обновлений, список резервных копий, создание и восстановление
  резервной копии, запуск и остановку VPN. Отдельно проверить запрос системной
  авторизации и обработку отмены/ошибки.
- [ ] **Сетевые интерфейсы:** проверить автоматическое обнаружение физических,
  беспроводных и виртуальных интерфейсов, состояния UP/DOWN, адреса и корректное
  определение интерфейса, используемого VPN.
- [ ] **DNS и защита:** проверить отображение текущего DNS и состояния защиты,
  выбор провайдера и режима, применение настроек, проверку разрешения имён,
  откат при ошибке и восстановление DNS после отключения VPN. Не считать
  непроверенные сценарии реальной сетевой защиты подтверждёнными.
- [ ] **Инфо об AdG GUI:** проверить версию самой оболочки, сведения о
  проекте, назначение программы как графической оболочки для AdGuard VPN CLI,
  лицензию и авторство.
- [ ] **Настройки:** проверить все доступные параметры, сохранение после
  закрытия/повторного запуска, корректное применение и отсутствие неожиданного
  сброса других пользовательских настроек.
- [ ] **Помощь:** проверить полноту и соответствие фактическому интерфейсу,
  доступность встроенной и открываемой в браузере справки, инструкции и
  диагностические пояснения.
- [ ] **Язык / Language:** проверить наличие вкладки, список реально
  поддерживаемых языков, переключение, сохранение выбора и отсутствие
  непереведённых ключей или пустых надписей. Английский язык пока обозначен
  как частичный; не считать его полной локализацией.

### Общие проверки при просмотре всех вкладок

- [ ] Все обязательные вкладки присутствуют, не пусты и не заменены заглушками.
- [ ] Заголовок и краткое описание назначения вкладки видны и соответствуют
  её реальным функциям.
- [ ] Все кнопки и элементы управления имеют понятное назначение и дают
  ожидаемый результат; нет неработающих или вводящих в заблуждение элементов.
- [ ] Диалоги ошибок читаемы, длинный текст можно прокручивать; сообщения
  объясняют причину и следующий безопасный шаг.
- [ ] Окно и содержимое вкладок помещаются на экране 1366×768 и на меньших
  поддерживаемых разрешениях; важные кнопки не оказываются за пределами окна.
- [ ] Длительные операции не блокируют GTK-интерфейс; повторные нажатия не
  запускают конфликтующие операции.
- [ ] Проверить поведение при отключённой сети, тайм-ауте CLI, пустом ответе,
  недоступном VPN backend и отмене запроса авторизации.
- [ ] Проверить, что закрытие постороннего терминала не закрывает приложение,
  запущенное из меню Cinnamon; при запуске из меню не появляется пустое окно
  терминала.
- [ ] Проверить, что обновление/перезапуск GUI не приводит к потере избранного,
  настроек, языка и других пользовательских данных.

### Журнал замечаний пользователя

- [ ] Замечания по вкладке «Подключение»: ожидают проверки.
- [ ] Замечания по вкладке «Приложения»: ожидают проверки.
- [ ] Замечания по вкладке «Программа AdGuard»: ожидают проверки.
- [ ] Замечания по вкладке «Сетевые интерфейсы»: ожидают проверки.
- [ ] Замечания по вкладке «DNS и защита»: ожидают проверки.
- [ ] Замечания по вкладке «Инфо об AdG GUI»: переименование реализовано; ручная проверка ожидает совместной приёмки.
- [ ] Замечания по вкладке «Настройки»: ожидают проверки.
- [ ] Замечания по вкладке «Помощь»: ожидают проверки.
- [ ] Замечания по вкладке «Язык / Language»: ожидают проверки.
- [ ] Общие замечания по окну, размерам, запуску из меню и стабильности:
  ожидают проверки.

### Разрешение на реализацию

18.12.2026 пользователь дал явное разрешение выполнить максимум согласованной
работы без дополнительных запросов, после чего провести совместные испытания.
Реализация 0.2.17 начата. Это разрешение не означает, что ручные проверки на
Debian 13/Cinnamon можно отметить как пройденные: их результаты фиксируются
только после совместной приёмки. Не выполнять опасные изменения сетевой
конфигурации ОС без отдельного согласования и обратимого плана.


### User acceptance issue 1 — switching server while VPN is already connected

The user reports that selecting another server in the Connection tab and trying to connect does not switch the active server. The CLI continues to report `Connected to STOCKHOLM in TUN mode, running on tun0`, followed by a warning that system DNS could not be configured and that the DNS configuration was saved to `/home/vk/.local/share/adguardvpn-cli/resolv.conf`.

- [ ] Reproduce in the GUI while already connected to one location and selecting a different location.
- [ ] Inspect how the Connection tab and shared VPN lifecycle handle a connect request while a VPN session is already active.
- [x] Implement a safe server-switch sequence: validate the selected target, confirm the old session is disconnected, wait for the prior CLI process to exit, then connect to the selected target under one re-entrant lifecycle lock.
- [x] Verify through bounded CLI status that the actual active location equals the selected target before showing success; a different location is reported as a mismatch, not success.
- [x] If switching fails, report the actual state and do not claim the new server is connected.
- [ ] Ensure timeout, disconnect failure, unavailable backend, and user cancellation do not start overlapping VPN sessions or leave an ambiguous UI state.
- [ ] Investigate the separate `System DNS could not be configured` warning and determine whether it is related to or independent from the switching failure. Do not assume causation.
- [ ] On Debian 13/CLI 1.8.3, test switching between at least two locations, switching back, repeated selection, timeout/offline and DNS-warning cases.
- [ ] Update Help/release documentation only after actual behavior is verified.



### User acceptance issue 6 — inconsistent administrator password dialogs and window focus

During manual testing, the user observed two different password/authentication windows:

1. A small light dialog displaying `[sudo] пароль для vk:`. It does not reliably come to the foreground and can remain behind the application window.
2. A dark system authentication dialog displaying:
   `Authentication is required to temporarily change active NetworkManager DNS settings`.
   It comes to the foreground and blocks interaction with the desktop until the user authenticates or cancels.

These are different authorization paths: the first is a `sudo` password prompt (apparently through a graphical askpass helper); the second is a Polkit authentication dialog for a privileged NetworkManager operation. The exact call sites and helper configuration must be confirmed in the code before changing them.

User preference: the dark Polkit-style system dialog is preferable because it is foregrounded and clearly associated with the protected system operation.

- [x] Map the observed DNS authorization path: `services.polkit_dns.PolkitDNSClient`
  invokes `pkexec` for the privileged DNS helper; the CLI lifecycle passes
  `SUDO_ASKPASS` to the official CLI, which may independently request sudo authentication.
- [x] Confirm these are distinct authorization mechanisms, not two styles of the same dialog.
- [ ] Audit any remaining privileged operations across every tab and map each prompt to its call site.
- [ ] Determine why the `sudo` askpass window does not reliably appear above the main application window; inspect parent/transient-window, startup-notification, focus, and desktop-agent behavior.
- [ ] Prefer the existing narrowly scoped Polkit action/helper for privileged operations where one is appropriate; do not replace secure authorization with broad `sudo` access or weaken privilege boundaries merely to standardize appearance.
- [ ] Where a Polkit action is the correct authorization mechanism, ensure it is invoked through the system Polkit flow and that the desktop authentication agent presents the dialog in the foreground.
- [ ] Avoid prompting twice for the same operation. Handle cancellation, denial, timeout, and missing authentication-agent cases distinctly and without hanging the GUI.
- [x] Improve the remaining sudo askpass dialog: modal, keep-above, urgency hint,
  centered presentation, password-field focus, dark-theme preference where supported,
  and clearing the entry after use.
- [ ] Verify on Cinnamon that the askpass prompt reliably appears above the main window;
  the helper has no transient-parent handle from the CLI, so live focus testing remains required.
- [ ] Review all tabs and privileged operations for consistent, understandable authorization behavior; explain which system action requires authentication.
- [ ] Manually test on Debian 13/Cinnamon both the NetworkManager DNS Polkit dialog and any remaining sudo/askpass prompt, including focus when the main window is active or minimized, cancellation, wrong password, and successful authentication.
- [ ] Do not mark the dialogs as standardized or verified until the user confirms the real desktop behavior.

Acceptance criterion: privileged operations use the narrowest appropriate authorization mechanism; authentication dialogs reliably appear in the foreground, do not get lost behind the GUI, and do not produce duplicate or unexplained password prompts. Prefer the system Polkit dialog where technically appropriate.


### User acceptance issue 5 — server switching is blocked until VPN is manually stopped

During manual testing of the **Подключение** tab, the user tried to switch servers while the VPN was already connected. The GUI displayed:

`VPN подключён, но активную локацию нельзя надёжно определить; переключение отменено.`

The CLI output showed that the VPN was still connected to STOCKHOLM in TUN mode on `tun0`, followed by:

`Warning: System DNS could not be configured. DNS queries may bypass the VPN tunnel`

The CLI also reported that its DNS configuration had been saved to
`/home/vk/.local/share/adguardvpn-cli/resolv.conf`.

The user found a workaround, but it is unnecessarily long: open the **Программа AdGuard**
tab, stop AdGuard VPN, return to **Подключение**, select/switch the server, return to
**Программа AdGuard**, and start AdGuard VPN again. The user expects server switching
to be handled directly from the Connection tab without this manual tab-hopping.

- [ ] Reproduce the failure by attempting to switch from the currently active STOCKHOLM
  location to another location while VPN is connected.
- [ ] Inspect why the GUI cannot reliably determine the active location even though
  CLI output explicitly reports `Connected to STOCKHOLM`, TUN mode and `tun0`.
- [x] Strip ANSI CSI formatting before parsing the active location; add a regression
  test using the exact bold-formatted `STOCKHOLM` / `TUN` status reported by the user.
- [ ] Complete live Debian 13 testing of stdout/stderr variations, warnings, and repeated
  server switching; the parser fix and unit test do not replace runtime acceptance.
- [ ] Distinguish inability to parse the active location from an actual disconnected,
  transitional, timed-out, or otherwise unknown VPN state. Do not treat a parse failure
  as proof that the VPN is disconnected or as a reason to leave the user with no clear
  recovery path.
- [ ] Ensure the Connection tab can safely switch servers in one operation: validate
  the target, disconnect the current session, wait for the old CLI process/session to
  finish, connect to the selected target, and verify the actual resulting location.
- [ ] If the switch cannot be completed, preserve a truthful status and give a clear,
  actionable explanation; do not require the user to visit the Program tab to stop
  and restart the VPN manually as the normal workflow.
- [ ] Investigate the `System DNS could not be configured` warning separately.
  Determine whether it is merely concurrent CLI output or affects switching; do not
  assume it caused the active-location detection failure.
- [ ] Test on the user's Debian 13/Cinnamon installation with the actual installed
  AdGuard VPN CLI: switch between at least two locations while connected, switch back,
  repeat the operation, and test with the DNS warning present.
- [ ] Verify that the final CLI status reports the selected server and that the GUI
  displays the same location and connection state.
- [ ] Update Help and release notes only after the direct server-switch workflow has
  passed manual acceptance testing.

Acceptance criterion: the user can choose another server directly in the Connection
tab while VPN is connected; the application performs and verifies the switch without
requiring manual stop/start actions in the Program tab. The DNS warning is diagnosed
independently and is not silently suppressed.


### User acceptance issue 2 — backup restore is blocked by detected VPN state

During an attempted restore in the Program tab, the GUI displayed:

`Состояние VPN нельзя считать отключённым: обнаружены процессы CLI: 16846; TUN-интерфейсы: tun0; маршруты через TUN: tun0. Отключите VPN и повторите операцию.`

This is an intentional fail-closed safety check: restore must not proceed while a CLI process, TUN interface, or route through TUN indicates that VPN state may still be active. The message is appropriate if these indicators belong to a live VPN session. However, the indicators must be verified and stale/orphaned state must be diagnosed rather than treated as proof that a healthy connection is active.

- [ ] Reproduce the restore block while the VPN is genuinely connected; confirm restore is refused and no files are changed.
- [ ] Disconnect VPN normally, then verify the CLI process exits and TUN interface/routes are removed before retrying restore.
- [ ] Verify that a remaining CLI process, TUN interface, or TUN route independently causes a safe block, including when CLI status says logged out or disconnected.
- [ ] Determine whether PID 16846 is a live AdGuard VPN CLI process and whether `tun0` and the listed routes are current; do not terminate processes or remove routes automatically without validating ownership and state.
- [ ] Test stale/orphaned process, interface, and route cases separately. Diagnostics should identify which evidence remains and give a safe, actionable next step.
- [ ] Ensure process detection checks executable identity/command line and does not mistake unrelated processes for AdGuard VPN CLI.
- [ ] Ensure TUN and route detection is dynamic and does not hardcode `tun0` or physical interface names.
- [ ] Re-check state immediately before privileged restore begins to avoid a race with a new VPN connection.
- [ ] Confirm that after a verified clean disconnect, the user can restore a valid backup; retain atomic restore, rollback-on-failure, and user-data preservation guarantees.
- [ ] Test on Debian 13/CLI 1.8.3 with connected, cleanly disconnected, CLI-logged-out-but-stale-TUN, orphaned-process, and stale-route scenarios.
- [ ] Keep the restore block in place whenever VPN state is uncertain; never weaken the safety check merely to make the restore button proceed.



### User acceptance issue 3 — disconnect, backup restore, reconnect, and DNS warning

The user tested the following sequence in the Program tab / Connection tab:

1. Pressed disconnect. CLI output reported `VPN stopped`, `You are now disconnected`, and the follow-up status check reported `VPN is disconnected`.
2. After disconnect, the restore operation reported:
   - `Восстановлена версия: 1.9.3`
   - `Предыдущая версия: 1.9.3`
   - `Автоматическая точка отката: 20261218T091153129190Z-v1.9.3`
3. Connected again. The GUI reported that connection was confirmed by `status`, and the CLI reported `Connected to STOCKHOLM in TUN mode, running on tun0`.
4. A terminal check of `adguardvpn-cli status` independently confirmed the same STOCKHOLM/TUN/tun0 state.
5. Both GUI and terminal output included: `Warning: System DNS could not be configured. DNS queries may bypass the VPN tunnel`; the CLI says its DNS configuration was saved to `/home/vk/.local/share/adguardvpn-cli/resolv.conf`.

- [ ] Verify that the GUI disconnect action waits for and confirms the real disconnected state, and that CLI process, TUN interface, and TUN routes are cleaned up.
- [ ] Verify backup restore succeeds only after a confirmed clean disconnect; record the selected backup identity, restored version, previous version, and automatic rollback-point identity.
- [x] Matching restored and previous version values `1.9.3` accepted by the user; no further investigation requested.
- [ ] Verify that the automatic rollback point is actually created, integrity-checked, retained until post-restore validation succeeds, and usable if restore validation fails.
- [ ] After restore, verify the installed CLI executable's actual version and integrity using supported CLI/package metadata; do not rely only on the GUI's success message.
- [x] User confirmed reconnect after restore; GUI and terminal `adguardvpn-cli status` both reported STOCKHOLM in TUN mode on `tun0`.
- [x] Review official AdGuard VPN CLI issue #99 and its developer response: the CLI's system-DNS setting is supported in a systemd environment; a public system resolver may still be redirected by the CLI. This warning alone does not prove a DNS leak.
- [x] Add a read-only GUI diagnostic for systemd-resolved, `/etc/resolv.conf`, NetworkManager DNS and CLI config/status.
- [ ] Use the new diagnostic on Debian 13/CLI 1.9.3 and determine the exact local reason for the warning; do not infer it from the warning text alone.
- [x] Explain in the GUI that VPN tunnel state and system DNS configuration are separate; the warning is not proof of a leak, but DNS protection still requires independent verification.
- [x] The new diagnostic is read-only. No automatic replacement/symlink of `/etc/resolv.conf`, NetworkManager profile changes, or application of the CLI resolver file was introduced.
- [x] User already completed and accepted disconnect → restore → reconnect; do not request this sequence again.
- [ ] Verify DNS traffic and resolver behavior separately during joint testing.
- [ ] Keep DNS-related acceptance items unchecked until actual resolver behavior and traffic routing have been verified.

### User acceptance issue 4 — rename the project information tab

The user requests that the tab currently named **«Инфо об AdG GUI»** be renamed to **«Инфо об AdG GUI»** so that users do not mistake the GUI wrapper for an official AdGuard application.

- [x] Rename the visible tab title to exactly `Инфо об AdG GUI` in Russian and `About AdG GUI` in English.
- [x] Preserve the independent-wrapper disclaimer and project identity.
- [x] Update tab purpose text, in-app Help, browser Help and README references.
- [x] Preserve repository link, GPL-3.0-or-later license and author attribution; package/project identity unchanged.
- [x] Update the structural regression test for the exact compact tab label.
- [ ] Manually verify the renamed tab on Debian 13/Cinnamon and check the layout at 1366×768 and smaller supported screen sizes.



### User clarification — accept disconnect and backup restore result (2026-12-18)

The user explicitly confirmed that the disconnect and backup-restore behavior described in User acceptance issue 3 is correct and does not need further investigation. Treat the observed sequence as accepted by the user:

- [x] GUI disconnect reported `VPN is disconnected`.
- [x] Backup restore completed and reported restored CLI version `1.9.3`.
- [x] The displayed previous version was also `1.9.3`; the user confirmed this is expected and asked not to investigate the matching version values.
- [x] The automatic rollback point was created and its identifier was displayed; the user accepted this result and does not request further checking of it.

Do not reopen these accepted points as defects or ask the user to repeat these tests. This clarification does not waive the separate DNS warning investigation in User acceptance issue 3.



## DNS / NetworkManager / DHCP review — follow-up (2026-12-18)

Research bibliography: `docs/REFERENCE_SOURCES.md` (repository-only; intentionally absent from `debian/install`, so it is not shipped in the .deb).

- [x] Reviewed Debian Reference chapter 5, Debian Wiki resolver/network configuration, Debian Administrator's Handbook, Debian 13 release notes, NetworkManager manuals, and official AdGuard VPN Linux DNS settings.
- [x] Confirmed NetworkManager `nmcli device modify` changes the active device configuration temporarily and does not save the changes to the persistent connection profile.
- [x] Confirmed NetworkManager `ignore-auto-dns` controls whether automatically supplied DNS servers/search domains (including DHCP-provided values) are ignored for automatic IPv4/IPv6 configuration.
- [x] Documented the distinction between CLI `Change system DNS`, GUI temporary DNS on active physical Ethernet/Wi-Fi devices, and VPN TUN.
- [x] Added `docs/dns.md` describing DHCP/RA DNS ownership, current implementation, risks and required integration tests.
- [x] **Implementation:** stopped using saved profile DNS addresses as a restoration recipe. The helper now records active device identity/connection UUID and restores a still-matching connection with `nmcli device reapply`, allowing NetworkManager to apply its current profile and current DHCP/RA-derived state.
- [x] **Fail-safe restore:** verify the active connection UUID again after reapply; verify system name resolution before removing the DNS egress guard; retain the state file and guard for watchdog retry if reapply or resolver verification fails.
- [x] **Regression tests added:** simulate two active physical connections, changed DHCPv4 DNS and changed IPv6 DNS advertisement during the temporary override, and a failed reapply that must preserve recovery state and the guard.
- [x] Updated Python unit tests passed: 182 tests on Python 3.11 and 3.13 (latest run 50289974554; PR run 50289982135).
- [x] Python compile/check workflow passed (run 50289982058).
- [x] Debian 0.2.18 package build passed (PR workflow run 50290083294).
- [x] Downloaded and inspected artifact ID `17222623012`: `adguard-vpn-desktop_0.2.18_all.deb`, 118,986 bytes, Package `adguard-vpn-desktop`, Version `0.2.18`, Architecture `all`.
- [x] Verified package contents include the updated DNS helper, DNS watchdog service/helper, browser Help and release checklist.
- [x] SHA-256: `bd8c3bae375bc36c3f22fde08577a870ddd963acbc324012f55f3f8620d191a8`.
- [ ] Install and test the package on the user's Debian 13/Cinnamon system; CI packaging does not constitute live NetworkManager/DHCP/RA acceptance.
- [ ] **Critical manual acceptance:** on Debian 13, prove that DNS from DHCP/router and DHCPv6/RA is restored after lease/advertisement changes while the GUI override is active. The unit tests are simulations, not proof of real NetworkManager behavior.
- [ ] Preserve and test DHCP-provided IPv4 DNS, DHCPv6/RA DNS, DNS search domains and routing domains. Verify that DHCP DNS returns after restore without stale overrides.
- [ ] Test DHCP lease renewal and router DNS changes while temporary GUI DNS is active.
- [ ] Test two simultaneous physical connections with different DNS sources; restore each by matching active connection UUID, not interface name alone.
- [ ] Establish a single-owner policy for AdGuard CLI `Change system DNS` and the GUI NetworkManager DNS feature. Test both CLI setting ON and OFF; do not assume the mechanisms compose safely.
- [ ] Keep NetworkManager profiles, DHCP configuration and `/etc/resolv.conf` unchanged unless a separate user-approved design explicitly requires otherwise.
- [ ] Perform packet-capture integration tests for IPv4/IPv6 DNS, DHCP renewal, reconnect, VPN disconnect, CLI crash, watchdog recovery and reboot.
- [ ] Do not mark DHCP/RA restoration or DNS leak protection as verified until these tests pass on Debian 13.

## 0.2.17 — реализация по разрешению пользователя (2026-12-18)

### Реализовано в коде; CI пройден; требуется совместная приёмка

- [x] Переключение сервера при уже активном VPN: подтверждение исходного статуса, штатное отключение старой сессии, ожидание завершения предыдущего процесса CLI, затем запуск выбранной локации.
- [x] Единая re-entrant блокировка охватывает весь цикл отключения/подключения, чтобы вкладки не запускали пересекающиеся операции.
- [x] После подключения проверяется фактическая локация из CLI status; если CLI сообщил другой сервер, интерфейс не объявляет переключение успешным.
- [x] Добавлены тесты для переключения, выбора уже активной локации, отказа при неудачном отключении, зависшего старого процесса, неизвестного статуса и несовпадения фактического сервера.
- [x] Добавлена read-only диагностика DNS: состояние systemd-resolved, тип/цель и DNS-директивы `/etc/resolv.conf`, классификация непубличных DNS-адресов, DNS-параметры устройств NetworkManager, конфигурация и статус AdGuard VPN CLI.
- [x] Диагностика не меняет сеть: не перезапускает службы, не редактирует NetworkManager, не заменяет `/etc/resolv.conf`.
- [x] Документация различает параметр CLI `Change system DNS`, временное изменение DNS физических Ethernet/Wi-Fi устройств через NetworkManager и TUN как виртуальный интерфейс маршрутизации VPN.
- [x] Предупреждение CLI объясняется с учётом ответа разработчика AdGuard в issue #99: само предупреждение не доказывает утечку; при публичном системном DNS запросы могут перенаправляться самим CLI.
- [x] Информационная вкладка переименована в «Инфо об AdG GUI» / “About AdG GUI”.
- [x] CI: 179 Python-тестов прошли на Python 3.11 и 3.13 (run 50267341111).
- [x] Python compile checks прошли (run 50267341072).
- [x] Debian package build прошёл (run 50267340998).
- [x] Проверены метаданные пакета: Package `adguard-vpn-desktop`, Version `0.2.17`, Architecture `all`; зависимости включают python3, GTK, NetworkManager, nftables, systemd, pkexec, sudo и polkitd.
- [x] Проверено содержимое пакета: launcher, askpass helper, DNS helper, Program helper, launcher migration helper и browser Help присутствуют.
- [x] Пакет: `adguard-vpn-desktop_0.2.17_all.deb`, 117 202 байта, SHA-256 `ad3489949cfa8f64d6b462880959908fa729b2b73059398129cad3b6e983f397`; Actions artifact ID `17212882666`.
- [ ] Совместно проверить переключение серверов на Debian 13/Cinnamon.
- [ ] Совместно выполнить DNS-диагностику и отдельные тесты фактического DNS-трафика; не считать read-only отчёт доказательством отсутствия утечки.
- [ ] Проверить вручную переименование вкладки, адаптивность окна, запуск из меню, избранное и остальные вкладки.
- [ ] Не сливать PR #21 и не создавать release tag без отдельного разрешения пользователя.

### Источники по поведению DNS CLI

- [x] Изучен официальный ответ разработчика AdGuard VPN CLI в issue [#99](https://github.com/AdguardTeam/AdGuardVPNCLI/issues/99): настройка системного DNS поддерживается в среде systemd; публичный системный DNS может продолжать перенаправляться CLI.
- [ ] Локальную причину предупреждения на Debian 13/CLI 1.9.3 определить по диагностике и фактическим тестам, не по предположению о systemd-resolved.

### User acceptance issue 7 — DNS change breaks VPN resource access; DNS restore cannot verify resolution

During manual testing of the **DNS и защита** tab on Debian 13/Cinnamon (2026-12-21), the user reported that after changing DNS, resources accessed through AdGuard VPN become unreachable.

When attempting to restore DNS, the GUI displayed:

`Не удалось подтвердить восстановление DNS для всех подключений; DNS-защита оставлена включённой, watchdog повторит попытку: проверка системного DNS: Системный DNS не смог разрешить example.com после применения настроек. Исходные DNS будут восстановлены. Код getent: 2`

The read-only diagnostic reported:

- `systemd-resolved: inactive`.
- `/etc/resolv.conf` is a regular file, owned by UID 0, mode 0644; actual path `/etc/resolv.conf`.
- Resolver directives: `search law`, `nameserver 192.168.17.3`.
- Both active physical NetworkManager devices, Ethernet `enp1s0` and Wi-Fi `wlp2s0`, report `IP4.DNS[1]: 192.168.17.3`.
- `tun0` is active as an external TUN device; loopback is also active.
- AdGuard VPN CLI configuration: Mode `tun`; DNS upstream `Default (provided by AdGuard VPN)`; tunnel routing `auto`; `Change system DNS: on`; TUN interface name unset; use existing TUN interface off.
- CLI status reports connected to STOCKHOLM in TUN mode on `tun0`, but warns: `System DNS could not be configured. DNS queries may bypass the VPN tunnel`. The CLI says its resolver configuration is saved to `/home/vk/.local/share/adguardvpn-cli/resolv.conf`.
- The user subsequently ran `adguardvpn-cli connect -l "STOCKHOLM"` manually. The CLI requested a sudo password, logged a TUN reconnect, and reported `Successfully Connected to STOCKHOLM` / `You are now connected`, but repeated the same system-DNS warning.

The diagnostic explicitly states that it is read-only: it does not restart services, edit NetworkManager, or replace `/etc/resolv.conf`. Do not change this safety property without a separately approved design.

- [ ] Reproduce the loss of access to VPN resources after changing DNS in the GUI; record the exact selected DNS provider/address, active physical connections, and whether VPN remains connected.
- [ ] Reproduce the restore failure and determine why `getent` cannot resolve `example.com` after the restore operation. Distinguish failure of the local resolver, upstream reachability, DNS routing through TUN, and a temporary lookup timeout.
- [ ] Determine the role and reachability of the local resolver `192.168.17.3`; do not classify it as a public resolver or assume AdGuard CLI's public-DNS redirection behavior applies to it.
- [ ] Inspect the actual contents and permissions of the CLI-generated `/home/vk/.local/share/adguardvpn-cli/resolv.conf` during connected and disconnected states, without replacing the system resolver.
- [x] Establish a fail-safe single-owner rule: before applying GUI DNS, read CLI
  `config show`; refuse the GUI change if `Change system DNS` is on, missing, or
  ambiguous. The GUI does not alter the user's CLI setting. Manual CLI ON/OFF
  integration tests remain required.
- [ ] Verify DNS routing and resolution separately for both active physical devices (`enp1s0`, `wlp2s0`) and for the VPN TUN path. Do not hardcode these interface names in implementation.
- [x] Separate NetworkManager restoration from resolver health: after all matching
  active connection UUIDs successfully reapply, remove the temporary VPN-only DNS
  guard and clear recovery state; report a subsequent failed `getent` check as a
  resolver warning instead of retaining a rule that can block private LAN DNS.
- [ ] Manually verify restored DNS values, search domain and working name resolution
  on Debian 13; a successful reapply is not proof that the resolver is healthy.
- [x] Preserve recovery state and watchdog retries when NetworkManager reapply or
  removal of the project's own firewall guard fails; if only the resolver probe fails
  after the original NM state is restored, remove the VPN-only guard and show a warning.
- [ ] Verify watchdog retry behavior and user connectivity on the actual Debian 13 host.
- [ ] Confirm that the DNS egress guard is retained only as long as required for safety and does not itself block the resolver traffic needed for recovery; test both IPv4 and IPv6.
- [ ] Verify DHCP/router-provided DNS `192.168.17.3`, search domain `law`, DHCP lease renewal, simultaneous Ethernet+Wi-Fi, VPN reconnect, GUI exit, CLI disconnect/crash, watchdog recovery, and reboot.
- [ ] Compare GUI behavior with the observed manual CLI reconnect: CLI can reconnect to STOCKHOLM, but still warns that system DNS could not be configured. Determine whether this is an independent CLI/host resolver problem or a GUI-induced state.
- [ ] Do not automatically rewrite `/etc/resolv.conf`, create a symlink to the CLI resolver file, restart networking services, or persistently change NetworkManager profiles as a workaround without explicit user approval.
- [x] Add automated regression coverage for resolver failure after NetworkManager
  restoration, guard removal, DNS-owner conflict and ANSI-formatted VPN status.
- [x] Update DNS design notes, troubleshooting, browser Help, README and changelog.
- [ ] Perform real Debian 13 integration tests for private router DNS, VPN resource
  access, DHCP/RA, IPv4/IPv6, simultaneous Ethernet/Wi-Fi and watchdog recovery.

Acceptance criterion: changing DNS in the DNS и защита tab must not make VPN resources unreachable; restoring DNS must restore the correct current DHCP/NetworkManager resolver state and verify working resolution without persistent or unapproved system changes.


## 0.2.19 — реализация по разрешению пользователя (2026-12-21)

### Исправления внесены в исходный код; CI пройден; ручная приёмка Debian 13 ещё обязательна

- [x] Устранён разборный дефект переключения сервера: ANSI CSI-последовательности очищаются перед поиском текущей локации и проверкой результата подключения.
- [x] Добавлен тест с реальным форматом CLI-строки: `Connected to \x1b[1mSTOCKHOLM\x1b[0m in \x1b[1mTUN\x1b[0m mode, running on \x1b[1mtun0\x1b[0m`.
- [x] GUI DNS больше не применяется одновременно с CLI `Change system DNS: on`; при включённой, отсутствующей или неоднозначной настройке операция блокируется с инструкцией. Настройки CLI автоматически не меняются.
- [x] При восстановлении успешный `nmcli device reapply` и совпадение UUID отделены от проверки системного резолвера. После восстановления исходной NM-конфигурации снимается временная VPN-only DNS-защита; ошибка `getent` показывается как предупреждение и не оставляет блокировку локального DNS маршрутизатора.
- [x] Recovery state и watchdog сохраняются, если не удалось выполнить reapply или снять собственную таблицу nftables.
- [x] Окно sudo askpass получает модальность, keep-above, центрирование, фокус поля пароля и предпочтение тёмной GTK-темы (если она поддерживается); поле очищается после чтения.
- [x] Добавлены тесты DNS ownership, восстановления при недоступном resolver и foreground askpass.
- [x] Обновлены Help, troubleshooting, DNS design notes, README и Debian changelog.
- [x] CI: 188 Python unit tests passed on Python 3.11 and 3.13; Python compile checks passed; Debian 0.2.19 package build passed. Package metadata, required files, launcher flags and Python bytecode compilation were inspected. Live Debian 13/Cinnamon acceptance remains open.
- [ ] На Debian 13 проверить переключение серверов из подключённого состояния без перехода во вкладку «Программа».
- [ ] На Debian 13 проверить, что GUI DNS блокируется при CLI `Change system DNS: on`, а при OFF — проходит все проверки, не теряя VPN-доступ.
- [ ] Проверить восстановление исходного DNS `192.168.17.3`, search domain `law`, работу ресурсов через VPN и снятие nftables guard.
- [ ] Проверить DHCP renewal, DHCPv6/RA, одновременно активные Ethernet и Wi-Fi, VPN disconnect, CLI crash, watchdog и reboot.
- [ ] На Cinnamon проверить оба диалога авторизации: тёмный Polkit и оставшийся sudo askpass, включая окно приложения поверх/свёрнуто, отмену и неверный пароль.
- [ ] Не считать 0.2.19 принятым или готовым к релизу до ручной приёмки. Не сливать PR #21 и не создавать release tag без отдельного разрешения.

### User acceptance issue — DNS watchdog cannot remove nftables guard: missing AF_NETLINK in systemd sandbox (2026-12-21)

During manual DNS testing on Debian 13.7 / Cinnamon, the user selected temporary Quad9 DNS. The application showed:

- Temporary DNS active; provider Quad9.
- Devices: `enp1s0`, `wlp2s0`.
- DNS servers: `9.9.9.10`, `149.112.112.10`, `2620:fe::10`, `2620:fe::fe:10`.
- VPN TUN: `tun0`.
- State: `restore-pending`.

A subsequent DNS change was rejected with: “Другая операция DNS уже выполняется или файл блокировки небезопасен.”

The watchdog journal repeatedly reported that NetworkManager settings had been restored, but the temporary DNS guard could not be removed:

`Не удалось проверить таблицу DNS-защиты: src/mnl.c:64: Unable to initialize Netlink socket: Address family not supported by protocol`

Host diagnostics established:

- Debian kernel: `6.12.122+deb13-amd64`.
- `nftables` package is installed (version `1.1.3-1`); root can run `/usr/sbin/nft`.
- Kernel modules `nf_tables`, `nfnetlink` and `libcrc32c` are loaded.
- `sudo nft list ruleset` succeeds and currently prints no rules.
- The DNS lock file `/var/lib/adguard-vpn-desktop/dns-runtime.lock` is a root-owned regular file, mode 0600, size 0; its existence alone does not establish that a process holds the flock.
- The systemd unit `adguard-vpn-desktop-dns-guard.service` in the PR branch contains `RestrictAddressFamilies=AF_UNIX AF_INET AF_INET6`, which omits `AF_NETLINK`. This is the identified cause: nftables' netlink socket is unavailable inside the sandboxed watchdog even though nftables works from an ordinary root shell.

Required correction and acceptance:

- [x] Add `AF_NETLINK` to the DNS watchdog unit's `RestrictAddressFamilies` allow-list; preserve the other sandbox restrictions.
- [x] Add a regression test that checks the unit grants `AF_NETLINK` while retaining the required existing address families and hardening directives.
- [ ] Add an integration/packaging test that runs the watchdog's nftables list/delete path under the actual systemd unit sandbox, not merely from an unrestricted shell.
- [ ] Verify on Debian 13 that the watchdog can inspect and remove the app-owned `inet adguard_vpn_desktop_dns` table through Netlink.
- [ ] Verify that a pending restore completes: NetworkManager state is restored, the app-owned guard is removed, recovery state is cleared, and DNS status no longer reports `restore-pending`.
- [ ] Verify that a subsequent DNS operation is no longer rejected by the stale/in-progress lock condition.
- [ ] Verify the watchdog does not delete or alter unrelated nftables tables/rules.
- [ ] Test service restart, watchdog retry and reboot recovery; confirm no tight retry loop persists after a successful restore.
- [ ] Do not treat the zero-byte lock file's presence as proof of a stale lock; inspect flock ownership/holders and state-file lifecycle before any cleanup.
- [ ] Keep live Debian acceptance open until the user confirms DNS resolution, VPN resource access, and restoration of the original NetworkManager/DHCP DNS state.



### DNS watchdog AF_NETLINK correction — implementation update (0.2.20)

- [x] The systemd watchdog unit now explicitly permits `AF_NETLINK`, required by nftables' Netlink socket while the service is sandboxed.
- [x] Added a unit regression test that verifies `AF_NETLINK`, the existing address families, and the required hardening directives.
- [ ] Run the packaged service on Debian 13/Cinnamon and verify nftables list/delete operations succeed under the actual systemd sandbox.
- [ ] Complete the pending restore test and verify NetworkManager state, removal of only the project's nftables table, cleared recovery state, and subsequent DNS operations.

## DNS watchdog — inconclusive VPN status and concurrent operations (0.2.21, 2026-12-22)

During manual testing of 0.2.20 on Debian 13.7/Cinnamon, the GUI reported that
temporary DNS had been applied, but shortly afterward the helper reported
`{"active": false}`, the runtime state file was absent, and the nftables ruleset
was empty. The user's ordinary CLI status and the watchdog's `runuser` status
both returned `Connected to STOCKHOLM in TUN mode, running on tun0`. The lock
file was root-owned, regular and mode 0600. The journal also showed a lock
contention warning. This establishes that the prior environment-mismatch
hypothesis was not confirmed; the exact live trigger still requires reproduction.

Required behavior:

- [x] Distinguish VPN status as **connected**, **explicitly disconnected**, or
  **unknown**. A CLI timeout, non-zero exit, missing executable, unrecognized
  output, or malformed status must be treated as unknown, never as proof of
  disconnection.
- [x] Restore temporary DNS only when CLI status explicitly confirms disconnect,
  or confirms that the connected VPN now uses a different TUN from the one
  recorded by the active DNS transaction.
- [x] When status is unknown, retain the runtime state and existing DNS guard,
  retry on the next watchdog cycle, and re-establish the guard if it has
  disappeared while the transaction is still active.
- [x] Distinguish a busy flock from an unsafe lock file. A normal lock collision
  with GUI apply/restore must cause the watchdog to skip that cycle quietly;
  it must not be reported as a corrupt/unsafe lock or trigger restoration.
- [x] Keep unsafe lock-file ownership/type/permission failures visible and fail
  safely; do not weaken the root-owned 0600 lock or 0700 state-directory policy.
- [x] Add unit tests for non-zero CLI status, unknown/malformed CLI output,
  explicit disconnect, concurrent lock ownership, and preservation of the
  active DNS state/guard during an inconclusive status check.
- [x] Keep the apply response truthful: return active only after the helper has
  completed the DNS transaction, persisted phase `active`, and retained the
  app-owned guard. The GUI must not infer success from a command launch alone.
- [x] Update DNS design notes, troubleshooting, browser Help, README and Debian
  changelog to describe tri-state status and lock contention.
- [ ] On Debian 13.7/Cinnamon, reproduce repeated apply/status/watchdog cycles
  while connected to VPN and verify the runtime state file, NetworkManager DNS,
  and app-owned nftables table remain active.
- [ ] Test an actual CLI status timeout/non-zero exit while temporary DNS is
  active; verify no premature restore, no loss of DNS guard, and automatic
  recovery on the next successful status check.
- [ ] Test an explicit VPN disconnect and a TUN-interface change; verify only
  then the watchdog restores the current NetworkManager/DHCP DNS state, removes
  only the project's nftables table, and clears runtime state.
- [ ] Test GUI apply/restore concurrent with watchdog cycles; confirm lock
  contention is quiet and a subsequent DNS operation succeeds.
- [ ] Verify a missing/foreign/unsafe lock file is reported distinctly and is
  never treated as ordinary contention.
- [ ] After every restore, verify the router DNS `192.168.17.3`, search domain
  `law`, access to VPN resources, and normal name resolution.

Acceptance criterion: a transient inability to query the CLI must never be
mistaken for VPN disconnection and must never discard an active DNS transaction.
Only a positively identified disconnect or TUN replacement may trigger restore.
CI success does not replace the required live Debian acceptance above.

### 0.2.21 CI and package record

- [x] Python unit tests: 196 tests passed on Python 3.11 and 3.13 for final
  source head `7d84ac61edfabc3b37a0dbd70ad1fd6e7fec12bb`.
- [x] Python compile checks and the separate Python checks workflow passed on
  the same final source head.
- [x] Debian package build passed (workflow run `51083601212`). Artifact ID:
  `17558465175`; ZIP SHA-256:
  `8dd60f2975385cd46d4078eed630d1fa7b48459958590410d2e18d6ace65e4f3`.
  Extracted package SHA-256:
  `f1a4a5d523fdd2e7f1231031e4eeb80be34531afa42b0117f84a327e3b51434d`.
- [x] Extracted package metadata reports package `adguard-vpn-desktop`,
  version `0.2.21`, architecture `all`; packaged DNS helper compiles, and
  systemd unit includes `AF_NETLINK` while retaining `NoNewPrivileges`,
  `PrivateTmp`, `ProtectSystem=strict`, `ProtectHome=read-only`,
  explicit `ReadWritePaths`, and `LockPersonality`.
- [ ] Complete the live Debian 13.7/Cinnamon acceptance tests listed above.
  CI and package inspection do not prove the real NetworkManager, VPN and
  resolver behavior on the target machine.

## Help/documentation mismatch — “Домены в обход VPN” was collapsed in the UI (2026-12-22)

During manual review of the in-app Help on 2026-12-22, the user could not
find the documented “Домены в обход VPN” section. Source inspection showed that
the controls existed inside a collapsed GTK Expander, which made the feature
easy to miss. In development version 0.2.23 the expander is opened by default.
The feature uses the official CLI General exclusion list; real CLI/traffic
acceptance remains a release gate.

- [x] Make the “Домены в обход VPN” controls visible by expanding the section
  by default; keep the exact-domain/domain-zone selector, add/remove and list
  refresh controls.
- [x] Keep in-app Help, browser Help, README and troubleshooting aligned with
  the actual UI and explain the General-mode prerequisite.
- [x] Verify official CLI syntax for exact domains and wildcard domain zones;
  normalize IDN zones to punycode and pass arguments without shell interpolation.
- [x] Keep the active General/Selective mode visible; never silently change it.
- [x] Add unit tests for exact domains, .ru, .рф, invalid URL/path/wildcard
  input and the native General-list command construction.
- [ ] Manually verify on Debian 13/CLI v1.9.3 that adding, listing and removing
  exact domains and domain-zone masks work and persist.
- [ ] Verify actual traffic bypass behavior for .ru and .рф in General mode,
  and confirm Selective mode does not apply General-list bypass rules.

Acceptance criterion: the section is visibly available in the Applications tab,
Help describes the current controls accurately, and actual exclusion behavior
is not declared accepted until live CLI and traffic tests pass.

## Applications tab — multiple protected applications through AdGuard VPN (user requirement, 2026-12-22)

The user clarified that the intended behavior is **not** to limit protected
launch to one application. Multiple selected applications must be able to use
AdGuard VPN simultaneously.

Keep the two routing scenarios distinct:

- **System-wide VPN:** when the official AdGuard VPN CLI is connected in its
  normal system-wide mode, all applications currently use the VPN. This is
  the user's present working behavior and must remain intact.
- **Per-application protection:** the Applications tab must allow several
  selected applications to be routed through AdGuard VPN at the same time,
  without one protected application replacing or displacing another.

Required implementation and acceptance:

- [x] Replace the single global launch/session slot with independent active
  sessions for different application IDs; prevent only a duplicate concurrent
  launch of the same application.
- [x] Give each application an independent systemd scope, nftables table,
  packet mark, policy-routing rule and root-owned state file. Removal of one
  application's policy is scoped and does not delete another application's
  routing objects.
- [x] Preserve the per-user selected-application list across restarts, reboot
  and package upgrades using the existing atomic XDG configuration storage.
- [x] Provide independent launch/stop controls and per-application status in
  the Applications tab. A user-requested stop removes only that app's routing
  policy while leaving the app process running directly.
- [x] Document unsupported lifecycle cases: already-running apps, D-Bus
  activation and a second concurrent instance of the same application.
- [x] Verify the official Linux CLI's documented routing modes: AUTO is
  system-wide, SCRIPT provides user-defined routes; native CLI Exclusions
  documented for Linux are domain lists, not the process-level app routing
  implemented here. Keep process routing in the wrapper's cgroup/nftables/
  policy-routing layer and preserve TUN/SCRIPT/DNS preflight checks.
- [x] Preserve current system-wide AUTO behavior: the wrapper does not switch
  CLI mode, disconnect VPN, alter the route script or change DNS settings.
- [x] Explain the AUTO/SCRIPT conflict in the GUI and Help. A user who wants
  selected-app routing must deliberately configure SCRIPT and its route
  script in the official CLI; the wrapper does not do this automatically.
- [x] Replace the obsolete Help statement “Поддерживается одно защищённое
  приложение” with the multi-application behavior and remaining limitations.
- [x] Add helper-level regression tests for two independent app tables, policy
  rules and state files, independent removal, verification and explicit
  allow-running behavior. CI execution and broader runtime tests remain open.
- [ ] On Debian 13/Cinnamon, manually verify at least two different
  applications can use the VPN simultaneously, that removing one does not
  affect the other, and that system-wide AUTO behavior remains unchanged until
  the user deliberately changes CLI configuration.

Acceptance criterion: multiple selected applications can simultaneously use
AdGuard VPN through the Applications tab, with independent persistent state;
the existing system-wide VPN mode remains unchanged and continues to route
all applications when enabled. No release may claim multi-application support
until the real Debian acceptance test passes.


## 0.2.22 — concurrent protected applications (implementation record, 2026-12-22)

- [x] Add an independent active-session registry for different desktop application IDs.
- [x] Make systemd user scope names collision-resistant for long desktop IDs.
- [x] Add one deterministic per-app nftables table, packet mark, policy-routing rule
  and root-owned state record per protected application.
- [x] Serialize privileged apply/remove operations with a root-owned flock and
  allocate a free ip-rule priority if two launches planned from the same snapshot.
- [x] Bind every protected-app state file and nftables table to the initiating
  `PKEXEC_UID`; verify the cgroup's user slice/service matches that UID so a
  different desktop account cannot remove or replace another user's policy.
- [x] Verify each app's own nftables output/guard chains and exact ip rule before
  releasing its process from the launch gate.
- [x] Remove only the selected app's policy when the user stops routing; keep its
  process alive and direct. Normal process exit performs the ordinary cleanup.
- [x] Show per-app preparation, active VPN routing and direct-running states in
  the Applications tab.
- [x] Explain AUTO (system-wide all-app routing) versus SCRIPT (selected-app
  routing) and never switch the CLI mode, route script, VPN or DNS automatically.
- [x] Update in-app Help, browser Help, README, split-tunneling design notes,
  changelog and this checklist.
- [x] CI Python tests: 200 tests passed on Python 3.11 and 3.13
  (workflow run 51092773082; source head `a5bdd5a1ce1f9dc1bb2df8fc08aa29f56f179c68`).
- [x] Python compile checks and unit tests passed (workflow run 51092783931).
- [x] Debian package build and artifact inspection (workflow run 51091947477; artifact ID `17561191437`). ZIP SHA-256: `4833fd626235c8969595e0da2b43c80c3a41caaf7bd02b70d4c38f1338e88c74`; extracted `.deb` SHA-256: `ed72ee9cef124676db2a01930b524b9dacf57287d7c47e570f8f9e2b249e376c`.
- [x] Package metadata verified: `adguard-vpn-desktop` version `0.2.22`, architecture `all`; the multi-app privileged helper and updated Help/troubleshooting files are included; packaged Python modules compile successfully.
- [ ] Install the resulting package on Debian 13.7/Cinnamon and verify two
  different native apps simultaneously use the VPN.
- [ ] Stop routing for one app and confirm the other remains protected; verify
  the stopped app continues directly and each app's state/rules are cleaned
  independently when it exits.
- [ ] Verify DNS, IPv4/IPv6, QUIC/UDP, VPN endpoint reachability, app crash,
  disconnect/reconnect, TUN replacement, GUI exit, logout and reboot.
- [ ] Verify Flatpak behavior for applications that can be launched as a fresh
  scoped process; D-Bus activation, already-running apps and a second concurrent
  instance of the same app remain explicitly unsupported.
- [ ] Confirm the user's current system-wide AUTO behavior remains unchanged
  unless the user deliberately configures SCRIPT and its route script.

Release gate: CI success and a successful Debian package build are not proof of
real traffic routing. Do not mark 0.2.22 accepted or create a release tag until
the Debian 13/Cinnamon multi-app manual tests above pass. Do not merge PR #21
without the project owner's explicit approval.

### Applications tab — protected launch blocked by AUTO + DNS-off prerequisites (manual test, 2026-12-23)

During a manual attempt to launch an application from the **Приложения** tab, the wrapper cancelled the launch and displayed a diagnostic identifying `AUTO` instead of `SCRIPT` and `Change system DNS` as disabled. The message explains that `AUTO` is system-wide (all applications use the VPN), while per-application routing requires `TUN`, `SCRIPT` and `Change system DNS: on`; changing to `SCRIPT` changes the routing model and must be a deliberate user action.

Observed facts and interpretation:

- [x] The GUI identifies the active routing mode as `AUTO` and explicitly reports that `SCRIPT` is required for per-application routing.
- [x] The GUI reports `Change system DNS` as disabled and lists it as another missing prerequisite.
- [x] The GUI explains that `AUTO` is the system-wide mode and all applications currently use the VPN; this is not evidence that the VPN connection itself is broken.
- [x] The GUI does not silently change the official CLI routing mode, route script, or DNS setting; it cancels the protected launch instead.
- [ ] Manually verify the reported `AUTO` and DNS-off values against the official CLI's live status/configuration output.
- [ ] Confirm that ordinary applications continue to use the VPN in the existing system-wide `AUTO` configuration after the protected launch is cancelled.
- [ ] Do not change the user's CLI mode or DNS setting merely to make this test pass. If the user later deliberately configures `SCRIPT`, a valid route script, TUN and `Change system DNS: on`, repeat the protected-launch test.
- [ ] In that deliberately configured state, verify that the GUI recognizes all prerequisites and permits protected launch; verify that returning to `AUTO` blocks only per-application routing and leaves system-wide VPN behavior intact.
- [ ] Review the wording for clarity: distinguish the expected prerequisite block from a VPN failure, and make clear that enabling `SCRIPT` changes the system routing model and is a deliberate user decision.

Acceptance criterion: the current `AUTO` + `Change system DNS: off` state is reported accurately and safely blocks only per-application protected launch; the existing system-wide VPN behavior remains untouched. A valid, deliberately configured `SCRIPT` + TUN + DNS-on setup must be tested separately before claiming protected launch works.

### Applications / Settings — deliberate AUTO ↔ SCRIPT routing-mode controls (user design requirement, 2026-12-23)

The user explicitly authorized implementation on 2026-12-23. The Applications tab now contains visible controls to switch between `AUTO` and `SCRIPT`; the implementation is covered by unit tests. Debian 13 live acceptance remains open.

- [x] Place explicit AUTO/SCRIPT controls in the Applications tab, where the routing workflow is visible. Prefer making the choice visible in the Applications tab because it directly affects the available launch behavior; a clearly linked Settings control is also acceptable if the current mode and consequences remain obvious.
- [x] Display the live CLI routing mode, AUTO/SCRIPT semantics, and wrapper temporary-DNS state separately from CLI Change system DNS.
- [x] Provide separate explicit AUTO/SCRIPT buttons; launch clicks never change CLI mode.
- [x] Require confirmation and explain the routing consequences before changing the mode.
- [x] Before SCRIPT, verify TUN, Change system DNS ON, no active/unknown wrapper temporary-DNS transaction, and an existing non-empty executable regular route script with supported /bin/sh syntax; never create or edit it automatically.
- [x] Refuse mode changes while VPN is connected or while protected app sessions are active; require manual reconnect after the confirmed setting change.
- [x] Provide a confirmed return-to-AUTO control with the system-wide routing warning.
- [x] Read back config show after every mode change; errors and timeouts are reported without false success.
- [x] Route script is read-only inspected; the GUI never creates or edits it.
- [x] Add unit tests for mode detection, AUTO/SCRIPT transitions, missing/non-executable/invalid route script, DNS/TUN prerequisites, active/unknown temporary-DNS refusal, connected VPN refusal and read-back.
- [ ] Manually verify on Debian 13/Cinnamon that AUTO continues to route all applications system-wide, SCRIPT enables the intended selected-app routing, and switching back restores the expected AUTO behavior without leaving stale nftables/policy-routing state.

Acceptance criterion: users can deliberately select AUTO or SCRIPT through a clearly explained and confirmed control, understand the system-wide routing consequences, and cannot accidentally change routing mode by merely attempting to launch an application. Implementation is present in development version 0.2.23; do not mark the feature fully accepted until the Debian 13 manual tests above pass.

### DNS & Protection — explicit Change system DNS ON/OFF controls (user design requirement, 2026-12-23)

The user explicitly authorized implementation on 2026-12-23. The DNS & Protection tab now has visible, confirmed ON/OFF controls for the official CLI setting, with restore-before-transfer and read-back verification. Debian 13 live acceptance remains open.

- [x] Add clear, confirmed OFF/ON controls using `adguardvpn-cli config set-change-system-dns off|on`.
- [x] Display the live CLI setting separately from the wrapper's temporary DNS status.
- [x] Explain the single-owner rule and mutual exclusion in the DNS tab.
- [x] Require explicit confirmation; opening the tab and other actions do not change the CLI setting.
- [x] Verify CLI acceptance and read back config show after switching OFF.
- [x] Before changing either direction, inspect wrapper DNS state; if active, restore NetworkManager and remove only the wrapper-owned guard/state, verify inactive, then change CLI and read back. Unknown/failed restore blocks the transition.
- [x] Keep the independent Restore original DNS button available regardless of CLI ON/OFF.
- [x] Handle CLI errors/timeouts, unknown wrapper DNS state, Polkit restore failure and read-back mismatch without false success.
- [x] Update in-app Help, browser Help, README and troubleshooting with the new controls and ownership transfer sequence.
- [x] Add automated tests for ON/OFF, command construction, read-back, restore-before-transfer, restore failure, unknown state and CLI failure.
- [ ] Manually test on Debian 13/NetworkManager with DHCP/router-provided DNS: OFF permits the wrapper's temporary DNS workflow and restores the original resolver/search domain; ON returns DNS ownership to the official CLI and prevents simultaneous wrapper DNS apply. Test reconnect, DHCP renewal, VPN disconnect, watchdog recovery and reboot.

Acceptance criterion: the user can deliberately switch the official CLI's `Change system DNS` setting ON or OFF from the DNS & Protection tab, see the verified effective state, and safely transfer DNS ownership without overlapping NetworkManager and CLI changes or losing the independent restore path. Implementation is present in development version 0.2.23; do not mark the feature fully accepted until the Debian 13 manual tests above pass.


## Privilege and password audit — unnecessary administrator prompts (user authorization, 2026-12-23)

The user asked to verify whether every command launched by the wrapper requires
a sudo password. The source audit must distinguish ordinary user CLI calls,
Polkit-mediated system changes, and root-owned background services. pkexec is
the Polkit authorization mechanism; it is not a blanket requirement for every
CLI command.

- [x] Confirm ordinary CLI inspection, status, update checks, connection and
  disconnection are invoked as the logged-in desktop user; do not run the
  official CLI as root merely to avoid a prompt.
- [x] Confirm temporary NetworkManager DNS changes and nftables DNS guard
  operations use the dedicated root helper through Polkit.
- [x] Confirm per-application nftables/ip-rule changes use the dedicated
  root helper through Polkit; process launch and ordinary app management stay
  in the desktop user's session.
- [x] Confirm CLI program update, backup creation and restore require elevated
  privileges because they modify /opt/adguardvpn_cli and root-owned archives.
- [x] Correct the privileged update/restore preflight: the helper now reads
  `adguardvpn-cli status` as the requesting desktop user via `runuser` and the
  user's HOME/XDG/DBus session, rather than asking the root CLI context. Missing
  PKEXEC_UID or an unavailable user context fails closed as unknown.
- [x] Remove administrator authentication from backup-list refresh: the GUI
  now reads only validated root-owned public JSON metadata (0644) and checks
  the root-only archive (0600) without opening it. The restore helper remains
  responsible for checksum and archive-content verification.
- [x] Remove the unnecessary administrator prompt from read-only DNS status:
  it now uses a fixed-argument helper and a dedicated Polkit action with
  `allow_active=yes`. DNS apply/restore remain authenticated operations.
- [ ] Verify Polkit auth_admin_keep caching behavior on Debian 13/Cinnamon:
  first privileged action should request administrator authentication as
  required by system policy; subsequent actions may reuse the authorization
  cache. Cancellation or expired authorization must fail safely and clearly.
- [ ] On the target PC, record whether each operation actually opens a password
  dialog: status/refresh, connect/disconnect, DNS apply/restore, protected app
  launch/stop, backup list/creation/restore, CLI update and package install.
- [ ] Specifically verify that pressing “Проверить состояние” in DNS &
  Protection does not open an administrator dialog, while Apply/Restore still
  use the intended Polkit authorization.
- [ ] Confirm no ordinary CLI operation is accidentally launched with sudo
  or as root, and that the askpass dialog appears only if the official CLI
  itself explicitly invokes sudo in a supported workflow.
- [ ] Verify watchdog restore runs as the root systemd service without an
  interactive password prompt, including service stop and VPN-loss recovery.
- [ ] Verify denied/cancelled Polkit requests do not leave partial DNS,
  nftables, policy-routing, backup or installation state.
- [ ] Review all pkexec, sudo, SUDO_ASKPASS, runuser and root-helper call sites
  again before release; document the exact operation and privilege boundary
  for each one.

Acceptance criterion: read-only and user-session VPN operations do not request
administrator credentials; only operations that modify protected system or
installation state use Polkit/root privileges. No helper bypasses Polkit, and
all cancellation/failure paths leave a recoverable, verified state.


## 0.2.23 CI and Debian package audit — 2026-12-23

- [x] GitHub Actions unit tests passed: **224 tests** on Python 3.11 and Python 3.13.
- [x] Python compile/check workflow passed on the package source.
- [x] Debian package build and artifact upload passed for commit
  `1b2ecf48d346f367fa15c7a846c1ec093cd8c4de` (run `51319481705`).
- [x] Package metadata verified: `adguard-vpn-desktop 0.2.23`, architecture `all`,
  size 143,418 bytes.
- [x] Package contains the new routing-mode controller, Applications AUTO/SCRIPT
  controls, DNS CLI ON/OFF controls, persistent Favorites and visible domain-bypass
  section, plus Help/troubleshooting and the read-only DNS status helper.
- [x] Extracted package Python modules passed `compileall`.
- [x] Cinnamon desktop entry uses `Terminal=false`.
- [x] Artifact ZIP SHA-256:
  `1520a66108cf046cfb89611b1df312532f38cc090255196921b3a5c961bae71d`.
- [x] Debian package SHA-256:
  `fc6545d03758560c858592a567941aacc4a5549f6a122ed5c99890da04f47c59`.
- [ ] Install and test on the user's Debian 13/Cinnamon system. This has not been
  done by CI or by the package inspection.

### Mandatory manual acceptance still open

- [ ] Verify AUTO keeps all ordinary applications routed through VPN.
- [ ] Verify SCRIPT transition and return to AUTO, including route-script behavior
  and absence of stale routes or nftables state.
- [ ] Run at least two selected applications simultaneously; stop one and confirm
  the other remains protected.
- [ ] Verify CLI DNS OFF permits temporary DNS and restores DHCP/router DNS; verify
  CLI DNS ON safely restores temporary DNS and returns ownership to official CLI.
- [ ] Test DNS recovery after VPN disconnect, CLI failure, watchdog restart,
  DHCP/RA renewal and reboot.
- [ ] Test Favorites across application restart, Debian reboot, server-list failure
  and package upgrade; test domain exclusions against real traffic in General mode.
- [ ] Verify Polkit/askpass dialogs and ensure read-only DNS status and backup-list
  inspection do not request unnecessary administrator authentication.
- [ ] Verify install/upgrade/launcher migration on Debian 13/Cinnamon and the
  1366×768 desktop work area.

This is a development package, not a production release. PR #21 remains open,
unmerged, and untagged; the package has not been installed on the user's PC.


### Applications tab — D-Bus-capable applications: direct Exec launch (Telegram observed; manual acceptance pending)

The user reported the Telegram refusal in 0.2.23. The old blanket guard has been replaced with a safer direct-launch path: entries with `DBusActivatable=true` are not activated through the session bus. Their parsed desktop-entry `Exec` argv is passed to the existing gated launcher, which starts a worker in the per-app systemd scope, applies and verifies the cgroup routing policy, and only then execs the application in place. This means the D-Bus broker does not choose the process or place it outside the scope.

- [x] Remove the blanket runtime refusal for `DBusActivatable=true` entries while retaining the existing-instance guard.
- [x] Keep the fail-closed launch gate: the application command is not exec'd until its cgroup membership and per-app nftables/ip rule policy have been independently verified.
- [x] Keep direct argv execution without a shell; preserve desktop-entry arguments and Flatpak launch argv.
- [x] Add regression tests proving a D-Bus-capable desktop entry builds a scoped direct-Exec command and passes runtime preflight rather than failing on the metadata flag.
- [x] Update in-app Help, browser Help, troubleshooting and process design documentation.
- [ ] Inspect the actual Telegram desktop entry and its executable behavior on Debian 13/Cinnamon; verify the direct `Exec` command does not forward to an existing process outside the scope.
- [ ] Manually verify Telegram launch, cgroup membership, traffic over VPN, normal unprotected launch, stop/exit cleanup, and concurrency with another selected app.
- [ ] Keep apps whose `Exec` command delegates to an existing D-Bus-owned process unsupported until their complete process tree is demonstrably contained.

Acceptance criterion: Telegram is reported as protected only after live Debian testing confirms the application process and relevant descendants remain inside the per-app cgroup and traffic tests confirm routing. The old blanket metadata refusal is removed, but this is not yet a claim that Telegram has passed live acceptance.

### Applications tab — message/output area too short and mouse scrolling unavailable (manual test, 2026-12-23)

During manual testing on the user's Debian 13/Cinnamon desktop at 1366×768, the
lower message/output area was reported as too small. Its contents could not be
conveniently scrolled with the mouse wheel; the user could navigate only with
the keyboard Up/Down arrows. Long diagnostics are therefore difficult to read
and inspect.

- [x] Increase the usable/minimum height of the lower message/output area
  (minimum 120 px, maximum 220 px) while preserving the application's layout
  on a 1366×768 work area; dialog default size is 760×520 with 300 px minimum
  content height.
- [x] Put the message/output area in a GTK ScrolledWindow with automatic
  horizontal and always-visible vertical scrollbar policies.
- [x] Provide a visible vertical scrollbar when content exceeds the viewport.
- [ ] Verify with a mouse wheel on Debian 13/Cinnamon that wheel events over
  the output area scroll its contents (source configuration alone is not
  sufficient to claim desktop acceptance).
- [ ] Ensure long messages wrap or otherwise remain fully accessible and are
  not clipped horizontally or vertically.
- [ ] Verify that scrolling works with the mouse wheel, scrollbar dragging,
  keyboard navigation and text selection/copying where applicable.
- [ ] Check resizing and smaller supported window sizes so the message area
  remains usable without forcing the whole application beyond the screen.

Acceptance criterion: the user can comfortably read the complete diagnostic
output in the lower area using the mouse wheel or scrollbar, as well as the
keyboard, at 1366×768; long output is not hidden or clipped.

### Program tab — created backups missing from the backup list (manual test, 2026-12-23)

The user reports that creating a backup completes, but the backup list remains
completely empty. Treat this as a functional defect: a successful archive
creation must result in a discoverable entry in the Program tab. Do not assume
the archive itself is missing; diagnose archive creation, metadata registration,
read-only listing and UI refresh as separate stages.

- [ ] Reproduce on Debian 13/Cinnamon: create a backup, note the success result,
  then refresh/reopen the backup list and record whether it remains empty.
- [x] Fix a silent-empty-list edge case: pathlib.Path.exists() can report False
  for a permission-denied path, making an inaccessible root-owned backup
  directory appear empty. The reader now uses lstat(), reports permission and
  other filesystem errors, and checks /var/lib plus both application-owned
  directory levels before reading metadata.
- [x] Add an automated regression test proving PermissionError is surfaced
  instead of being reported as “no backups”.
- [ ] Verify the actual directory owner/modes and backup metadata on the user's
  Debian PC; the code-side fix does not prove that the existing on-disk backup
  files are valid or accessible.
- [ ] Inspect the privileged backup helper's actual output and confirm whether
  it creates the archive and its corresponding metadata record.
- [ ] Verify the metadata directory and files: expected path, ownership,
  permissions, filenames, JSON schema/content and timestamps. Do not weaken
  archive or directory protections to make the GUI list work.
- [ ] Verify that the GUI's unprivileged read-only listing can enumerate and
  read the intended public metadata files under the current permissions.
- [ ] Check for mismatches between the helper's metadata format and the GUI
  parser, including missing/optional fields, malformed JSON, stale cache and
  filename/identifier assumptions.
- [ ] Ensure a successful create operation refreshes the visible list after
  the helper returns; surface listing/parse errors instead of silently showing
  an empty list.
- [ ] Confirm that existing valid backups remain visible and are not hidden by
  one malformed or unreadable metadata record.
- [ ] Add automated tests covering create -> metadata write -> unprivileged
  list -> GUI display, plus permission errors, malformed records, empty
  directory and refresh after creation.
- [ ] Manually verify on Debian 13 that newly created and pre-existing backups
  appear with correct version/date/status, and that selecting a valid backup
  still performs the expected restore flow.

Acceptance criterion: after a successful backup creation, its entry appears in
the Program tab's backup list without requiring manual filesystem intervention
or an unnecessary administrator prompt. Listing failures must be diagnosed,
not silently represented as “no backups”.

### Applications tab — compact layout and more visible application rows (user report, 2026-12-24)

The user reports that the Applications tab still shows only one application row at a time on a 1366×768 Debian 13/Cinnamon desktop. The screenshot shows oversized vertical spacing, a tall lower output panel and an expanded domain-exclusions section consuming space above the application catalog.

- [x] Reduce the Applications tab's overall spacing and outer padding.
- [x] Apply a compact 9 pt font and reduce button, entry and checkbox padding/heights within this tab.
- [x] Reduce spacing and borders inside the routing and domain-exclusion sections.
- [x] Collapse the domain-exclusions expander by default so the application catalog has more room; the section remains available on demand.
- [x] Reduce the domain-exclusion list viewport while retaining scrolling.
- [x] Reduce the lower diagnostic/output panel from 120–220 px to a compact 48–88 px range so it does not consume the space needed by the application list.
- [x] Reduce per-application row spacing and shorten the stop-routing button label without changing its action.
- [ ] Verify on Debian 13/Cinnamon at 1366×768 that several application rows are visible at once and the font remains readable.
- [ ] Verify mouse-wheel and scrollbar scrolling within the application list and diagnostic/output area.
- [ ] Verify the domain-exclusion section still expands, displays its controls and scrolls correctly.
- [ ] Check the compact layout at smaller window sizes and confirm no buttons or status labels are clipped.

Acceptance criterion: the Applications tab prioritizes the app catalog; several rows are visible without scrolling on a 1366×768 work area, while diagnostics and domain exclusions remain accessible when needed. Source changes alone do not count as manual desktop acceptance.

### SCRIPT mode cannot be enabled — missing route script (manual test, 2026-12-24)

The user tested wrapper version 0.2.24. The Applications/routing status panel reports:

`Route script не готов: Файл route script не найден: [Errno 2] Нет такого файла или каталога: '/home/vk/.local/share/adguardvpn-cli/setup_routes.sh'`

- [x] Record the exact failure and expected path.
- [ ] Verify the official AdGuard VPN CLI's supported route-script location and required script contract for the installed CLI version; do not assume the wrapper's default path is valid.
- [ ] Decide and document how the user can select or configure an existing executable route script; avoid silently creating or overwriting user scripts.
- [ ] Ensure SCRIPT readiness reports the actual configured path and a clear actionable instruction when absent.
- [ ] Test switching AUTO → SCRIPT with a valid script, including executable permissions and required routing behavior.
- [ ] Test that missing, empty, non-executable, malformed, or unsupported scripts block the switch without changing the CLI mode.
- [ ] Confirm AUTO remains unchanged and system-wide VPN routing continues to work after a failed SCRIPT switch.

Acceptance criterion: SCRIPT mode can be enabled only with a verified, user-approved route script compatible with the installed official CLI; the GUI must not assume that a nonexistent default path is configured.

### Backup creation/listing still fails on Debian 13 — permission denied (manual test, 2026-12-24)

The user reports that the Program tab shows:
`Список резервных копий недоступен. Не удалось проверить каталог резервных копий: [Errno 13] Отказано в доступе: '/var/lib/adguard-vpn-desktop/program-backups'`
The UI additionally states that archives and system-directory permissions are not opened to ordinary users.

Code review of the 0.2.24 branch found a likely design mismatch:
- `modules/program.py` refreshes the list through `program_manager.list_backups_with_status()`.
- `services/program_manager.py` attempts to `lstat()` and traverse `/var/lib/adguard-vpn-desktop/program-backups` as the desktop user, then deliberately reports permission errors.
- `services/program_privileged.py` already contains `_list_backup_metadata()`, which runs as root, ensures the directory layout, and returns only minimal metadata (ID, version, timestamp, availability) without exposing archive contents.
- The existing privileged metadata-listing path is not currently used by the GUI refresh path. Thus a root-only or previously mis-permissioned parent directory can still make the unprivileged UI list fail even though a safe privileged metadata operation exists.

Required follow-up:
- [x] Record screenshot/error and identify the unprivileged-vs-privileged listing mismatch.
- [ ] Trace the program-helper CLI dispatch and wire GUI refresh to the safe metadata-only privileged operation, or provide an equally safe noninteractive metadata broker; do not grant the desktop user access to archives.
- [ ] Ensure listing does not unnecessarily prompt for administrator authentication on every refresh; assess Polkit policy/caching and cancellation behavior.
- [ ] Verify helper creates/repairs root-owned state and backup directories with safe searchable permissions, without following symlinks or weakening archive permissions.
- [ ] Verify backup creation registers metadata atomically and list refresh immediately shows the new backup.
- [ ] Verify existing backups created before the fix are discoverable; report corrupt/invalid metadata instead of silently presenting an empty list.
- [ ] Verify restore still requires authorization and validates archive checksum and contents.
- [ ] Manual Debian 13 test: create two backups, refresh repeatedly, reboot, list, restore a selected backup, and confirm archive files remain inaccessible to the ordinary user.

Acceptance criterion: backup creation, metadata listing and restore work end-to-end; ordinary user can view only validated backup metadata, while archive bytes and privileged filesystem operations remain root-protected.

### 0.2.25 — privileged backup metadata listing fix (2026-12-24)

- [x] GUI no longer traverses `/var/lib/adguard-vpn-desktop/program-backups` as the desktop user.
- [x] Add a dedicated `adguard-vpn-desktop-backup-list` root helper and package it under `/usr/libexec`.
- [x] Add dedicated Polkit action `org.adguard-vpn-desktop.backup-list` with `allow_active=yes`; it returns metadata only and should not prompt for an administrator password during ordinary refresh.
- [x] Listing is read-only and does not chmod/create/repair backup directories.
- [x] Validate root-owned directories, metadata files and private archive files; reject symlinks and unsafe modes.
- [x] Return warnings for malformed metadata instead of silently treating corrupt entries as no backups.
- [x] Keep create/update/restore under the existing authenticated program-management action.
- [x] GUI validates the helper's JSON response before populating the backup selector.
- [x] Add automated tests for metadata-only output, malformed metadata reporting, helper errors and GUI-side response validation.
- [ ] Verify package installs the helper and Polkit policy correctly on Debian 13.
- [ ] On the user's Debian system, create at least two backups, refresh repeatedly without an authentication prompt, and confirm both appear.
- [ ] Reboot and confirm backups remain listed.
- [ ] Restore a selected backup; confirm checksum/structure validation and automatic rollback backup behavior.
- [ ] Confirm ordinary user cannot read archive bytes and that existing pre-fix backups are discovered.

Acceptance criterion: create, list and restore work end-to-end on Debian 13; metadata refresh is noninteractive for an active local user, while archive contents and all mutations remain protected.


### 0.2.26 — create missing route script through official CLI command (2026-12-24)

- [x] Confirm official AdGuard VPN documentation specifies `adguardvpn-cli config create-route-script` for creating the route script with proper permissions.
- [x] Add an explicit, confirmed GUI action on the Applications tab to run that command as the desktop user.
- [x] Never overwrite an existing script; refuse if any filesystem object already occupies the expected path.
- [x] After CLI reports success, verify the expected file exists, is a regular non-symlink file, non-empty, readable/executable and passes `/bin/sh -n`.
- [x] Creating the file does not change AUTO/SCRIPT, connect/disconnect VPN, or modify the route script contents.
- [x] Add tests for successful CLI creation, no-overwrite, and CLI success without a valid output file.
- [ ] Install 0.2.26 on Debian 13 and verify the button creates `~/.local/share/adguardvpn-cli/setup_routes.sh` with the official CLI's permissions and contents.
- [ ] Inspect generated script content and confirm it provides the intended routing semantics for the user's multi-app workflow; do not assume that an empty/default template is sufficient.
- [ ] Verify the official CLI accepts SCRIPT mode with the generated script while disconnected, then reconnect manually.
- [ ] Verify TUN reconnect, interface changes, disconnect cleanup, DNS behavior and actual traffic routing; ensure AUTO can be restored safely.
- [ ] Confirm per-app routing tests against real applications only after SCRIPT route behavior is proven.

Acceptance criterion: GUI can create the official CLI route script without overwriting user data; SCRIPT is enabled only after script validation and manual confirmation that the generated route logic is suitable. Do not mark real split tunneling as complete until traffic tests pass.

### 0.2.27 — route-script creation command compatibility (2026-12-24)

The user reports that the route script still does not work. In 0.2.26 the GUI's “Создать route script” button invoked only `adguardvpn-cli config create-route-script`. Current official documentation is inconsistent:
- English documentation specifies `config create-route-script`.
- Russian documentation specifies `config create-routes-script`.
The user's installed CLI is reported as 1.9.4; the actual accepted spelling must be confirmed on that machine.

- [x] Try the English singular command first.
- [x] If it fails and the expected script path is still absent, try the Russian documentation's plural command.
- [x] Never try the second command if the first command has created any file; never overwrite an existing script.
- [x] Verify generated file is a regular file, readable/executable and valid under `/bin/sh -n`.
- [x] Add regression test for plural-command fallback.
- [ ] On Debian 13 with the user's AdGuard VPN CLI 1.9.4, press “Создать route script”; confirm which command succeeds and that `~/.local/share/adguardvpn-cli/setup_routes.sh` appears.
- [ ] Inspect the generated script and determine whether it contains a usable route policy for the wrapper's per-application policy-routing design; CLI creation alone does not prove selected-app traffic works.
- [ ] Switch AUTO → SCRIPT only after reviewing the generated script, TUN/DNS prerequisites and disconnect state; reconnect manually and verify route changes on connect/disconnect.
- [ ] Verify selected applications reach VPN and unselected applications remain direct; verify AUTO restore still routes the whole system through VPN.

Acceptance criterion: on the user's installed CLI version, the GUI can create and validate the official route script using the accepted CLI command; SCRIPT mode and actual per-app traffic must be separately verified before being declared working.

### 0.2.28 — one-page, one-action SCRIPT setup and routing UX (2026-12-24)

User feedback: the previous workflow was too complicated. Users should not have to navigate between Applications and DNS tabs or manually remember the sequence “disconnect VPN → set Change system DNS ON → create route script → switch SCRIPT”. This is a release-blocking usability defect.

**One-page Applications tab**
- [x] Put AUTO, SCRIPT preparation, Change system DNS ON and OFF, and refresh controls together in the Applications tab.
- [x] Replace the separate manual “create route script” step with the main “Подготовить SCRIPT” action; it creates the official script only if missing and never overwrites an existing file.
- [x] Show VPN connection state, VPN mode, CLI DNS state, wrapper temporary-DNS state and route-script validation beside the controls.
- [x] Keep AUTO directly accessible on the same page; AUTO continues to mean whole-system VPN routing.
- [x] Make AUTO return a one-confirmation operation too: disconnect VPN if needed, switch to AUTO, verify the CLI result, then tell the user to reconnect.
- [x] Keep explicit confirmation before making the multi-step change.
- [x] Disable conflicting controls while an operation is running; refuse while protected app sessions are active.
- [x] Add direct DNS ON/OFF controls on this same page; route through the existing DNS ownership-transfer logic and verify the CLI read-back.
- [x] Do not require the user to visit the DNS tab to restore a wrapper-owned temporary DNS transaction: SCRIPT preparation reconciles/restores it automatically, and blocks only if its state is unknown.
- [x] Preflight VPN mode TUN and DNS-state readability before disconnecting or changing settings.
- [x] If VPN is connected, disconnect it through the shared CLI lifecycle function and verify disconnection before continuing.
- [x] Create the official route script if absent; reject an existing invalid file without overwriting it.
- [x] Enable Change system DNS ON and verify it; then switch to SCRIPT and verify the actual CLI config.
- [x] If SCRIPT mode change fails after this workflow changed DNS from OFF to ON, attempt to restore the original DNS OFF setting and report rollback failures.
- [x] Keep VPN disconnected after successful mode switch; clearly tell the user to reconnect on the Connection tab.
- [x] Add automated tests for successful end-to-end sequence, disconnect order, DNS ON before SCRIPT, TUN preflight, active/unknown temporary DNS behavior and no changes on failed preflight.
- [ ] Manual Debian 13 / AdGuard VPN CLI 1.9.4 test: from AUTO with VPN connected and DNS OFF, press only “Подготовить SCRIPT”; confirm it disconnects, creates script if missing, restores wrapper temporary DNS if active, turns DNS ON and sets SCRIPT.
- [ ] Repeat from disconnected state, from DNS already ON, and when route script already exists.
- [ ] Verify failures leave the mode unchanged and report exact stage; verify DNS rollback when mode switch fails.
- [ ] Reconnect VPN and confirm status shows SCRIPT and the actual TUN interface.
- [ ] Verify two or more supported apps can simultaneously use VPN; verify unselected applications remain direct.
- [ ] Verify AUTO button on the same page automatically disconnects if needed, restores system-wide VPN behavior, and reconnects cleanly.
- [ ] Test all controls at 1366×768; no horizontal clipping, no hidden controls, progress/status text remains readable.

Acceptance criterion: ordinary user needs one explicit confirmation and one click to prepare SCRIPT from AUTO; no manual visit to the DNS tab and no manual pre-disconnect/DNS/script sequence. Real multi-app traffic must still pass the separate Debian integration tests before split tunneling is called complete.

#### 0.2.28 CI/package record

- [x] Python unit tests passed on Python 3.11 and 3.13 for head `52969ec6c721cb6eda135a02f8ecbfce3d3bd5c6` (workflow run 51631507711).
- [x] Python compile/check workflow passed for the same head (run 51631507702).
- [x] Debian package build passed for the same head (run 51631507693).
- [x] Extracted package and verified Debian metadata reports version `0.2.28`, architecture `all`, expected dependencies and community-wrapper description.
- [x] Extracted Python modules pass `compileall`.
- [x] Desktop launcher uses `Terminal=false` and `DBusActivatable=false`.
- [x] Packaged helper executables are mode 0755.
- [ ] Manual Debian 13/Cinnamon acceptance remains mandatory, including CLI 1.9.4 sequence and actual traffic tests.

Build artifact: `17785553785`; .deb SHA-256: `056d4b6c45dc2ba5008a6677f4ea4e6467e026832d35b2e20d6741231721cf03`.

### 0.2.28 — application startup crash from stale route-script button reference (user reproduction, 2026-12-25)

The user ran `adguard-vpn-desktop` on Debian 13 and the application exited before showing its main window. The traceback ends at `modules/applications.py:430`:

```text
create_route_script_button.connect("clicked", create_route_script_clicked)
NameError: name 'create_route_script_button' is not defined
```

Source inspection of PR #21 branch `fix/0.2.12-launcher-cli-metadata-parser` confirms the stale connection remains in `modules/applications.py`: the current Applications tab defines the combined SCRIPT preparation controls and no longer defines `create_route_script_button`, but still tries to connect its clicked signal. This is a confirmed application-startup regression, not a Polkit/password-dialog failure.

- [x] Remove the obsolete signal connection; keep the one-page SCRIPT preparation control and do not restore the separate route-script button.
- [x] Add a regression test that parses the Applications tab builder and verifies connected widgets are defined; specifically rejects the removed route-script button/callback references.
- [ ] Add a GUI startup smoke test that constructs the main window (with GTK/display test support where feasible), not merely Python byte-compilation.
- [ ] Run the complete unit test suite, static checks and Debian package build on the corrected commit.
- [ ] Inspect the built .deb and verify the installed `modules/applications.py` no longer contains the stale reference.
- [ ] On Debian 13/Cinnamon, launch from terminal and from the Cinnamon menu; confirm the main window opens without a traceback and that the Polkit dialog is only requested when a privileged action actually needs it.
- [ ] Verify the Applications tab still exposes the intended one-page AUTO/SCRIPT and DNS controls; do not reintroduce the obsolete standalone route-script button.
- [ ] Re-run a full application-startup check after packaging and before offering the next development artifact.

Acceptance criterion: the application opens normally on Debian 13/Cinnamon; building the Applications tab cannot fail because of a removed widget; no password prompt is expected merely to open the application.


## 0.2.29 replacement build audit — 2026-12-25

- [x] Confirm the previously delivered 0.2.28 package version and preserve sequential versioning: replacement is 0.2.29.
- [x] Remove the stale Applications-tab signal hookup to the deleted standalone route-script button.
- [x] Add an AST regression test for the removed callback and undefined signal receivers.
- [x] Add automated consistency checks for APP_VERSION, Debian changelog and both README development headings.
- [ ] Python 3.11/3.13 complete test matrix on the exact 0.2.29 commit.
- [ ] Debian package workflow succeeds for the exact 0.2.29 commit.
- [ ] Inspect the exact 0.2.29 .deb metadata, contents, launcher, Python compilation and stale-reference absence; record SHA-256 and artifact ID.
- [ ] Install and launch the exact package on Debian 13/Cinnamon; verify no startup traceback and that Polkit appears only for privileged actions.
- [ ] Complete the remaining real-system acceptance items in this checklist. CI and package inspection do not prove DNS, routing, split-tunnel, backup/restore or desktop integration behavior.
- [ ] Do not merge PR #21 or create a release tag without separate explicit approval.


## AdGuard VPN for macOS — reference model for application split tunneling (2026-12-28)

Research completed and sources recorded in `docs/REFERENCE_SOURCES.md`. The official AdGuard VPN macOS client exposes application and website exclusions in one
Exclusions section. App and website modes are independent. For each category the user
can choose either:
- VPN everywhere except listed apps/sites (General mode); or
- VPN only for listed apps/sites (Selective mode).

The app list is the *exclusion/include list* for the selected mode. AdGuard also offers
predefined service categories, domain lists, import/export of exclusion lists, and
automatically adds browsers to the app list under specific first-run/selective-mode
conditions. The product documentation warns that excluding a browser bypasses VPN for
all sites opened in that browser, and selective app mode does not automatically protect
a browser unless it is explicitly included. These are UX and semantics references,
not evidence that the macOS routing implementation can be copied to Linux.

### Required Linux product behavior

- [ ] Replace the confusing low-level AUTO/SCRIPT-first presentation with a user-facing
  **Приложения и исключения** model: app list + clear mode selector (VPN for all except
  listed / VPN only for listed).
- [ ] Keep app and website/domain rules independent, as in AdGuard VPN; clearly show
  which list and mode are currently active.
- [ ] Persist both modes and their separate lists per user, with schema migration and
  safe handling of malformed settings.
- [ ] Provide a searchable installed-app catalog, custom executable addition, and
  predefined categories only where reliable package/service identifiers exist.
- [ ] Explain browser semantics in the UI: excluding a browser bypasses every site
  opened in it; selective app mode requires explicitly including the browser.
- [ ] Do not display a mode as available until its traffic behavior is implemented and
  verified. In particular, "VPN everywhere except selected apps" requires a safe
  inverse policy for ordinary processes; it must not be simulated by merely launching
  selected applications in dedicated cgroups.
- [ ] Design a Linux routing backend that can apply per-application policy to already
  running processes and newly started processes, handle child processes/D-Bus
  activation, and reliably clean up on app exit, VPN disconnect, crash and reboot.
- [ ] Preserve whole-system AUTO as an explicit fallback and provide one-click,
  verified transition/rollback; never silently change CLI DNS ownership or route mode.
- [ ] Keep the implementation independent of macOS NetworkExtension/utun APIs. Use
  Linux-supported cgroup v2, nftables, packet marks and policy routing only after
  validating kernel, systemd and AdGuard CLI interactions.
- [ ] Add unit/integration tests for both modes, empty lists, duplicate apps, browsers,
  Flatpak, D-Bus apps, child processes, concurrent apps, route changes, DNS, failure
  rollback and persistence.
- [ ] Debian 13/Cinnamon manual acceptance: verify selected apps use VPN while others
  remain direct; then reverse the mode and verify all apps use VPN except listed ones.
  Confirm real external IP and DNS behavior for both classes of applications.
- [ ] Document unsupported cases and never claim split tunneling complete based only
  on UI state or successful helper commands.

Acceptance criterion: a user can choose either of AdGuard's two app-routing modes
without understanding AUTO/SCRIPT or manually preparing a route script; the status
reports the effective mode and actual routing, and both modes pass real traffic tests.

### SCRIPT creation timeout and validation — user reproduction (2026-12-25)

The user reports the GUI message:
`create-route-script: Команда выполняется слишком долго`.
The existing file `~/.local/share/adguardvpn-cli/setup_routes.sh` is 113 bytes and
contains a syntactically valid 5-line script:
```sh
#!/bin/sh

ip route add 0.0.0.0/1 dev $1
ip route add 128.0.0.0/1 dev $1
ip -6 route add 2000::/3 dev $1 || true
```
Its mode is 0664 (not executable). This proves that the CLI wrote a small route
script before the GUI reported a timeout; it does not prove the CLI completed all
post-creation work or that the script is valid for the user's live routing topology.

- [x] Inspect the exact route-script creation code and timeout handling in the current
  branch; preserve full stdout/stderr and distinguish timeout from CLI nonzero exit.
- [x] Treat CLI exit 124 as an incomplete operation and preserve the original stdout/stderr.
  Never infer successful creation from a file that happens to exist after timeout.
- [x] Leave any file found after timeout byte-for-byte and permission-for-permission unchanged;
  do not chmod, rewrite, delete or rerun the creation command.
- [x] Never rerun creation automatically and never overwrite an existing path.
- [ ] After timeout, inspect the existing object with lstat/no-follow semantics; reject
  symlinks, non-regular files, empty/truncated files and unsafe ownership/permissions.
- [ ] Verify the official CLI contract for whether it invokes the script through a
  shell or requires the executable bit. Do not infer this from the file's shebang.
- [ ] Validate the generated route commands against the official CLI's expected
  argument contract and current TUN interface; do not assume `sh -n` proves routes
  are correct or that the sample split-default routes are safe on every host.
- [ ] Only accept a file after contract-level checks; if uncertain, leave it untouched
  and show a copyable diagnostic with the exact stage and CLI output.
- [x] Add tests for timeout after file creation proving exact content and permissions remain
  unchanged, timeout with no file, and refusing to modify a partial/unknown script.
- [ ] Continue expanding negative cases for symlink, non-regular file and ownership.
- [ ] Add tests for timeout with no file, pre-existing
  file, symlink, non-regular file, empty/truncated file, permission mismatch,
  non-zero exit and successful completion.
- [ ] Debian 13/CLI 1.9.4 integration: confirm command duration, actual resulting mode,
  invocation semantics, executable requirement and live route behavior.

### Copyable program messages — user requirement (2026-12-25)

Every user-visible message that may be needed for support or search must be selectable
or copyable, including inline status/error labels, confirmation and error dialogs,
CLI diagnostics, logs and multi-line output.

- [x] Provide a consistent right-click **Копировать сообщение** action where a message
  is not naturally selectable.
- [x] Provide **Копировать всё** in long-message, error and diagnostic dialogs; copy
  the complete untruncated original text, including CLI stdout/stderr and stage info.
- [x] Attach right-click copy behavior to modal confirmation/warning dialogs in the
  Applications, DNS, Program, Settings and Help tabs; cover all current Gtk.MessageDialog
  call sites with a regression test.
- [ ] Ensure copy actions work for transient notifications, validation errors, status
  panels, backup/restore, DNS, connection, routing and update messages.
- [ ] Add automated UI/helper tests for exact clipboard payload and multiline content.
- [ ] Manually verify copy/paste into a text editor, support ticket and web search on
  Debian 13/Cinnamon; ensure secrets/passwords are never included in copied output.

Acceptance criterion: the user can copy the exact full diagnostic text from any
program message without retyping or taking a screenshot; secrets remain redacted.


## macOS distribution research correction — GitHub Releases (2026-12-28)

- [x] Review the official AdGuardTeam/AdGuardVPNForMac GitHub Releases page, not only the knowledge base and product website.
- [x] Record the three release-page download channels: standalone release, TestFlight beta, standalone beta.
- [x] Correct terminology: official docs describe two product editions (standalone and Mac App Store); GitHub Releases is an additional acquisition/release channel that offers stable standalone and beta links, not a third independent networking architecture.
- [ ] When comparing feature behavior, review stable and beta release notes, including current 2.11.x security/stability updates and historical exclusions improvements; distinguish released behavior from beta-only changes.
- [ ] Verify app exclusions can represent background/system/command-line executables and reflect supported identifier semantics in the Linux catalog design.
- [ ] Keep Linux implementation independent of macOS networking APIs and validate every claimed behavior on Debian.

Source: https://github.com/AdguardTeam/AdGuardVPNForMac/releases


## Selected-app routing: direct-path safety gate (2026-12-28)

- [x] Inspect all live IPv4/IPv6 routes in all tables before releasing a selected app.
- [x] Refuse selected-app routing if the main table contains broad routes through TUN
  (including 0.0.0.0/1, 128.0.0.0/1 or 2000::/3); these can send unselected traffic
  through VPN despite per-app cgroup marks.
- [x] Require confirmed direct IPv4 and IPv6 default routes in the main table before
  claiming unselected applications remain outside VPN.
- [x] Add planner regression tests for full-tunnel routes and missing direct defaults.
- [x] Prepare selected-app SCRIPT by backing up only the exact stock CLI template
  and atomically replacing it with a no-op script; refuse unknown/custom scripts.
- [x] Verify the backup is exclusive, mode 0600, owned by the current user, and that
  the replacement is executable and idempotent.
- [x] DNS preflight verifies that active resolver addresses match CLI configuration
  and rejects local DNS stubs; selected-app DNS packets rely on cgroup marking and
  the helper's fail-closed TUN output guard rather than the global main-table route.
- [ ] On Debian 13, inspect actual route JSON before/after connecting and verify the
  guard blocks the user's currently reported full-tunnel route script.
- [x] Provide a safe GUI-managed selected-app SCRIPT baseline: only the exact known
  stock CLI template is backed up (exclusive mode 0600) and atomically replaced with
  a no-op script; unknown/custom scripts are refused without modification.
- [ ] Add a user-facing restore action for the original route script backup and verify
  restore semantics, original mode metadata and failure rollback.
- [ ] Implement and verify the inverse policy (VPN for all except listed apps) as a
  separate routing model; do not infer it from the selected-app cgroup launcher.
- [ ] Verify direct and VPN paths for IPv4, IPv6, DNS, UDP/QUIC and local-network traffic.

## 2026-12-28 follow-up audit — route-script inspection hardening

- [x] Replace the path-based route-script read/syntax-check sequence with a no-follow file-descriptor read; validate owner, regular-file type, non-empty content and owner execute permission before accepting the script.
- [x] Run `/bin/sh -n` against the bytes already read from the verified descriptor, avoiding a second path lookup and symlink/replace race.
- [x] Open candidate files non-blocking before fstat so a FIFO or other non-regular object cannot hang the GUI during inspection.
- [x] Add regression tests proving symlinks are rejected without following or changing their targets and FIFOs are rejected without blocking.
- [x] Add a user-facing «Восстановить исходный route script» action on the Applications tab. The action stops VPN, returns routing mode to AUTO, then atomically restores the exact stock script and its recorded original permission bits; it refuses custom scripts, corrupted metadata and legacy content-only backups whose original mode is unknown.
- [x] Store private checksummed mode metadata beside the content backup (both mode 0600); validate owner, type, permissions, size, hash, UID and mode range before restore; fsync the restored file and containing directory.
- [x] Add regression tests for exact mode/content restoration, legacy-backup refusal, tampered metadata refusal, idempotent preparation and safe AUTO/disconnect ordering. GitHub Actions passed all 263 tests on Python 3.11 and 3.13 and the Python compile/check workflow; exact Debian package build and live Debian 13 GUI acceptance remain separate release gates.
- [x] Update in-app Help, browser Help and troubleshooting instructions for the restore action and the refusal to guess original permissions for legacy backups.
- [ ] Complete the timeout test matrix: empty/truncated file, unsafe owner/permissions, non-zero exit, success and partial object; verify no mutation after timeout.
- [ ] Verify the official AdGuard VPN CLI 1.9.4 script invocation contract and actual route argument/interface behavior on Debian 13.
- [ ] Finish the two independent app-routing policies (VPN only for listed apps; VPN for all except listed apps). Do not expose the inverse mode before its process/cgroup/nftables/policy-routing design and live traffic tests are complete.
- [ ] Complete remaining DNS ownership, helper/Polkit, backup create/list/restore, server switching, favorites, domain exclusions, GUI startup, copyable diagnostics, mouse-wheel and 1366x768/small-window acceptance tests.
- [ ] Inspect and test the exact final Debian package on Debian 13/Cinnamon. CI success alone does not close any live-system item.

Audit note: the route-script status check previously used lstat followed by a separate path.open and path-based shell syntax check. The sequence could follow a symlink or inspect a different file after the initial lstat. This follow-up removes that path race. It does not validate the live routing semantics of the script and does not implement backup restoration.


## Loopback and runtime DNS health (2026-12-28)

- [x] Preserve loopback TCP/UDP for protected applications so local IPC/services are not broken by the non-TUN egress guard.
- [x] Block loopback UDP/TCP DNS and DoT/DoQ ports (53/853) before allowing other loopback traffic, preventing common local DNS stubs from forwarding outside the app cgroup.
- [x] Keep loopback exception before the non-TUN drop rule and require the helper to verify its presence and ordering.
- [x] Re-run DNS preflight while each protected application is active; cancel the protected scope if resolver state becomes unsafe or changes to a local stub.
- [x] Add tests for loopback rule ordering/verification and DNS health failure cancellation.
- [x] Confirm tests pass in CI on Python 3.11 and 3.13 (run 52338799319; both jobs passed).
- [ ] Test local loopback services and DNS changes during a live selected-app session on Debian 13.

## macOS distribution-channel research (2026-12-29)

- [x] Record the third official download location identified by the project owner: the AdGuardTeam/AdGuardVPNForMac GitHub Releases page publishes a downloadable DMG asset (latest checked: v2.11.3, published 2026-12-28).
- [x] Distinguish a download source from a distinct product edition: the release page labels its asset as the standalone build and separately links the standalone release channel, TestFlight beta and standalone beta. Do not claim that the GitHub DMG has different app-exclusion capabilities from the website standalone build without a build-level comparison.
- [x] Keep the repository's stated status clear: the macOS app is closed-source; GitHub is its public bug tracker, not source code for the Linux wrapper.

## macOS parity gaps to keep explicit

- [x] Document that current Linux mode is app-inclusive routing launched from the GUI, not automatic routing of already-running applications.
- [x] Document D-Bus activation, independent website-mode, and inverse app-exclusion limitations.
- [ ] Decide whether selected-app launch should be integrated into per-user desktop entries so normal menu launches use the protected cgroup without a GUI handoff.
- [ ] Design D-Bus activation support without moving an already-running process after its first packet.
- [ ] Design a separate inverse "VPN for all except selected apps" policy and test it independently.
- [ ] Decide whether website rules should be independent of application rules, matching macOS's app/site policy matrix.

## Secondary TUN table policy audit (2026-12-28)

- [x] Inspect every IPv4/IPv6 route table containing an AdGuard TUN route, not only the table with its default route.
- [x] Reject any unmarked policy rule that selects a TUN-bearing non-main table; this prevents a second policy table from capturing unselected traffic.
- [x] Add a regression test for a non-default TUN route table with an unmarked rule.
- [x] Confirm the additional regression test passes in CI (run 52338423483; Python 3.11 and 3.13 passed; Python checks run 52338423720 passed).
- [ ] Verify the actual CLI's SCRIPT-mode table/rule layout on Debian 13 before enabling selected-app routing.

## IPv6 and global policy-rule safety (2026-12-28)

- [x] Reject unmarked policy rules that target the AdGuard VPN route table; otherwise unselected traffic could be captured despite an otherwise safe main table.
- [x] Allow hosts with no physical IPv6 default route without inventing a direct IPv6 path; unselected IPv6 has no fallback, while selected apps use the verified VPN-table IPv6 default.
- [x] Accept explicit unreachable/blackhole/prohibit defaults as fail-closed outcomes.
- [x] Add tests for missing physical IPv6 default and an unmarked global rule to the VPN table.
- [x] Confirm the new planner tests pass in GitHub Actions (run 52338255019; Python 3.11 and 3.13 passed).
- [ ] Verify actual Debian 13 route/rule JSON formats and traffic behavior, including no-IPv6-gateway networks.

## Main-table route isolation hardening (2026-12-28)

- [x] Reject every main-table route through the AdGuard TUN, not only default or broad split routes. Even a narrow route would send some traffic from unselected applications through VPN.
- [x] Add a regression test for a narrow IPv4 route through TUN.
- [x] Document the stricter include-mode isolation requirement and the related WhoisThat/Amnezia implementation references.
- [ ] Confirm planner tests pass in CI.
- [ ] Inspect actual Debian 13 `ip -j route show table main` output in SCRIPT mode and confirm no legitimate AdGuard setup route is incorrectly rejected.
- [ ] Decide and test explicit IPv6 fail-closed behavior for hosts without a physical IPv6 default route; do not synthesize a route until its interaction with AdGuard CLI and NetworkManager is proven.

## Per-application routing verification hardening (2026-12-28)

- [x] Verify the complete fwmark selector, including its mask, rather than accepting a matching mark value alone.
- [x] Refuse verification if any foreign rule overlaps the protected application's mark, if the exact owned rule is duplicated, or if an existing fwmark cannot be parsed.
- [x] Add regression tests for a broadened mask, duplicate exact rule, and overlapping broad rule.
- [x] Confirm the updated tests pass in GitHub Actions on Python 3.11 and 3.13 (run 52338138410; both jobs passed).
- [ ] Validate on Debian 13 that a changed/overlapping ip rule causes launch verification to fail closed and does not permit traffic outside the TUN.

## Third-party Linux split-tunneling review (2026-12-28)

- [x] Compare AdGuard macOS selected-app semantics with the Linux implementation boundary.
- [x] Review MIT-licensed `byway` process monitoring, cgroup-v2, nftables, fwmark policy routing, route monitoring and reconciliation patterns.
- [x] Review `wgsplit` inclusive/exclusive policy and privileged-daemon architecture; record GPL-2.0-only incompatibility and do not copy its source code into this GPL-3.0-or-later project.
- [x] Record which reliability patterns apply to the current launch-scoped selected-app mode and which belong to the separate inverse policy.
- [ ] Implement and test route-state reconciliation/cleanup against live AdGuard CLI changes without touching foreign nftables or policy-routing objects.
- [ ] Complete live Debian 13 tests for at least two simultaneous selected applications, direct traffic from unselected applications, IPv4, IPv6, DNS, UDP/QUIC, app exit, VPN reconnect and helper failure.
- [ ] Design and validate the inverse “VPN for all except selected apps” policy separately; process discovery must not allow initial packets to escape before policy placement.

Research is documented in `docs/REFERENCE_SOURCES.md` and `docs/process-split-tunneling.md`. No third-party daemon or runtime dependency has been added. CI/unit tests do not constitute Debian live-traffic acceptance.


## Route-script directory permission safety regression (2026-12-29)

- [x] Add a read-only preflight for the complete user-owned path
  `~/.local/share/adguardvpn-cli` before invoking the official
  `adguardvpn-cli config create-route-script` command.
- [x] Reject symlink/non-directory path components, unexpected owners,
  group/other-writable directories, and directories without owner write/search
  permissions; report the exact path and mode.
- [x] Never run `chmod`, `chown`, recursive permission changes, or automatic
  permission repair on the user's home, XDG directories, or official CLI data.
- [x] Add regression tests proving an unsafe directory is left byte-for-byte
  and permission-for-permission unchanged and the official CLI command is not run.
- [ ] Run the complete Python test suite and compile checks in CI on Python 3.11
  and 3.13.
- [ ] Verify on Debian 13 that the preflight reports the exact offending
  directory without changing it and that the official CLI remains independently
  usable.
- [ ] Verify selected-app routing with at least two concurrent applications,
  direct traffic from an unselected application, DNS, IPv4/IPv6, UDP/QUIC,
  D-Bus limitations, VPN disconnect/reconnect and cleanup.
- [ ] Do not deliver a Debian package until the above checks and all existing
  release gates pass.

Safety note: the user's previously reported `~/.local/share/adguardvpn-cli`
was owned by the correct user but had mode `0775`; the group-write bit was
reported as rejected by the official CLI. The GUI must diagnose this state,
not silently repair it. The owner/group and permissions must remain untouched
unless the user performs a separately explained manual repair.


## D-Bus single-instance detection hardening (2026-12-29)

- [x] Check the canonical `/proc/PID/exe` target as well as `comm` and
  `cmdline` when detecting an already-running native application.
- [x] Add a regression test for a desktop-entry executable symlink whose
  canonical process binary has a different name (Telegram-like packaging).
- [x] Preserve the fail-closed behavior: an existing instance is refused
  rather than receiving a D-Bus activation request outside the protected scope.
- [ ] Verify on Debian 13 with Telegram fully closed and already running;
  confirm that the first protected launch starts inside its own scope and a
  second launch is refused without starting an out-of-scope copy.
- [ ] Verify other single-instance apps and wrappers; keep unsupported launch
  models clearly diagnosed rather than silently bypassing the cgroup gate.

## Static analysis: duplicate dictionary keys and Ruff (2026-12-29)

- [x] Add a repository-level Ruff configuration in `pyproject.toml`.
- [x] Run `ruff check` automatically in GitHub Actions for pull requests.
- [x] Explicitly retain Pyflakes rule `F601` for repeated literal dictionary keys
  (also covered by the selected `F` rule family).
- [ ] Keep the duplicate-key regression check enabled; do not suppress `F601`
  globally or for `services/split_tunnel_privileged.py`.
- [ ] Review every new Ruff finding and fix the underlying code where practical;
  add a narrowly scoped documented exception only when required by framework
  behavior (for example GTK's `gi.require_version()` import ordering).
- [ ] Confirm the latest PR commit passes Ruff, Python compilation, unit tests
  on Python 3.11 and 3.13, and Debian package build.
- [ ] Before release, review the final diff for duplicate literal keys and
  accidental broad lint suppressions.

Acceptance criterion: a repeated literal key such as `"cgroup_path"` in one
dictionary causes the GitHub Actions lint job to fail; the check remains active
for future changes.

## D-Bus launcher wrapper fail-closed handling (2026-12-29)

- [x] Resolve common GNU `env` desktop-entry prefixes before checking the
  canonical executable, including environment assignments and ordinary PATH lookup.
- [x] Compare script path arguments as well as `/proc/PID/exe`, so executable
  scripts launched through a shebang interpreter can be recognized.
- [x] Reject shell/interpreter/launcher wrappers whose real application identity
  cannot be established safely; explain that protected launch is unsupported
  instead of treating the wrapper as the application.
- [x] Add regression tests for an existing app launched through `env` and for
  fail-closed rejection of a shell wrapper.
- [ ] Confirm latest CI passes Ruff, compile checks, all unit tests on Python
  3.11/3.13, and Debian package build.
- [ ] On Debian 13/Cinnamon, test real desktop entries using `env`, shell
  wrappers, scripts and D-Bus activation; confirm supported direct launches
  enter the protected scope and unsupported forms are clearly refused.
- [ ] Verify Telegram and at least one other single-instance application both
  when fully closed and already running; no activation may escape the scope.

## Second independent code audit: lifecycle, settings, backup, DNS and multi-app (2026-12-29)

Review of the seven auditor findings against the current source:

1. **Connect hang / inherited PIPE**
   - [x] Current `core.commands.launch_cli_connect()` uses `subprocess.Popen` with stdout/stderr redirected to a dedicated log file, not PIPE; it confirms connection using bounded `status` polling and does not wait for EOF.
   - [x] Connect/disconnect/location switching share a non-blocking process-wide lifecycle lock in `core.commands`.
   - [ ] Live-test connect on Debian 13 with the installed official CLI; verify no hang, timeout diagnostics and recovery after a slow/failed start.

2. **Concurrent connect/disconnect**
   - [x] The shared lifecycle lock rejects a second connect/disconnect while an operation is in flight; location switching holds the re-entrant lock over the complete transaction.
   - [ ] Stress-test rapid GUI clicks and simultaneous actions from Connection and Program tabs; verify UI controls and CLI state remain consistent.

3. **Backup module**
   - [x] The auditor's narrow observation is correct: `services/backup.py` is an empty stub.
   - [x] Backup/list/restore/update functionality is implemented elsewhere in `services/program_privileged.py`, called through `services/program_manager.py` and dedicated Polkit helpers; it is not accurate to say the whole feature is only a stub.
   - [ ] Remove the unused empty module or consolidate the implementation so the project has one clear backup entry point.
   - [ ] Complete Debian 13 acceptance for create, list, checksum validation, restore and automatic rollback point; ensure backup files appear in the GUI.

4. **Settings tab**
   - [x] The tab is not a pure placeholder: it persists startup status refresh, location refresh and location-cache preferences, with save, defaults and restart actions.
   - [ ] Treat it as a limited first implementation, not a complete settings page; decide which missing user-facing settings (including language, if intended here) belong in this tab and document the scope.

5. **Multiple protected applications**
   - [x] The current implementation is not limited to one app in its design: the Applications tab supports multi-selection and per-app launches; the privileged helper allocates independent nftables tables, fwmarks, policy rules and state per scope. Unit tests cover two independent app policies and priority collision handling.
   - [ ] Live-test Chrome + Telegram simultaneously on Debian 13, plus an unselected app; verify each selected app uses the VPN, the unselected app stays direct, and stopping one app does not remove the other's rules.

6. **DNS provider catalogue**
   - [x] The catalogue is not limited to test profiles: it contains AdGuard DNS, Google Public DNS, Cloudflare, Quad9, OpenDNS and custom IPv4/IPv6 resolver entry.
   - [x] The actual limitation is transport: the current implementation supports plain DNS over UDP/TCP port 53; encrypted-only resolver endpoints (DoH/DoT/DoQ) are deliberately excluded.
   - [ ] Validate all catalogue profiles and custom IPv4/IPv6 addresses on Debian 13; keep encrypted-DNS support clearly documented as out of scope until implemented.

7. **Custom CLI installation paths**
   - [x] Read-only CLI discovery can find an executable through PATH or the standard `/opt/adguardvpn_cli/adguardvpn-cli` fallback.
   - [x] The privileged update/backup/restore helper is explicitly hard-coded to `/opt/adguardvpn_cli`; custom install roots are not supported for those operations.
   - [ ] Either implement a securely validated configurable installation root shared by discovery and the privileged helper, or clearly disable/explain update/backup/restore for non-standard installations. Do not silently operate on a different CLI installation.

**Audit disposition:** findings 1, 2 and 5 are stale if read as claims that the current source has no implementation; they remain open for live Debian acceptance. Finding 3 is partly correct (empty unused module, but working implementation elsewhere). Finding 4 is overstated (limited functional settings exist). Finding 6 is incorrect as stated; the real limitation is plain-DNS transport. Finding 7 is confirmed.


## Third independent audit: module completeness, translations and Debian packaging (2026-12-29)

The following observations and recommendations were received from an independent review. Keep every item visible in the release checklist, including items that turn out to be stale, already fixed, optional, or not release-blocking.

1. **Modules reported as stubs: backup.py, settings.py, diagnostics.py, network.py**
   - [ ] Inspect each named module on the current PR head and record whether it is empty, partial, unused, or fully implemented elsewhere.
   - [ ] For every confirmed empty/unused stub, either remove it safely or document why it remains; avoid duplicate or misleading service entry points.
   - [ ] For every partial module, list the missing behavior and link it to the relevant feature acceptance criteria.
   - [ ] Verify diagnostics and network modules have clear callers and meaningful runtime behavior; do not infer completeness from the filename or existence of a UI tab.
   - [ ] Preserve the more precise prior findings: services/backup.py was found to be an empty stub while backup operations exist elsewhere; the Settings tab has limited persisted preferences and is not a pure placeholder. Recheck against the exact current head.

2. **Duplicate "cgroup_path" key in the apply state dictionary**
   - [x] The duplicate literal key reported earlier was removed from the state dictionary.
   - [x] Keep Ruff/Pyflakes F601 enabled in pyproject.toml and GitHub Actions so repeated literal dictionary keys fail CI.
   - [ ] Re-scan the current apply state dictionary and final diff before release; do not add a broad lint suppression.
   - [ ] If the auditor means a different/current occurrence, capture its exact file/line and add a focused regression test.

3. **Russian error strings embedded directly in code; recommendation to use gettext**
   - [ ] Inventory user-visible error/status strings across core, services and UI modules; distinguish UI text from logs, protocol values, CLI output and developer diagnostics.
   - [ ] Route user-visible strings through the project's gettext translation mechanism, with stable message IDs and a documented extraction/update workflow.
   - [ ] Ensure Russian and fallback-language catalogs cover errors, validation messages, dialogs, notifications and status text consistently.
   - [ ] Add tests for translation lookup, missing-message fallback and formatting arguments; ensure untranslated strings never crash or display raw broken keys.
   - [ ] Verify language switching and packaged translation catalogs on Debian 13/Cinnamon. Do not mark gettext migration complete based only on replacing a few visible strings.

4. **Debian copyright/license text: canonical GPL-3.0-or-later**
   - [ ] Review debian/copyright against DEP-5 machine-readable format and exact source-file copyright holders/years.
   - [ ] Ensure the license stanza uses the canonical GPL-3.0-or-later identifier and complete canonical license text or the appropriate Debian common-license reference, as applicable.
   - [ ] Check that project metadata, README, Help, source headers and Debian copyright consistently state GPL-3.0-or-later without implying AdGuard authorship or endorsement.
   - [ ] Run licensecheck/appropriate license audit and lintian on built source and binary packages; resolve license/copyright warnings before release.
   - [ ] Inspect the final package's installed copyright file and confirm all included third-party material is attributed and license-compatible.

5. **Debian packaging recommendations: debian/watch, lintian overrides and related metadata (non-critical unless release tooling requires them)**
   - [ ] Decide whether an upstream release-monitoring source exists and whether debian/watch can accurately track the actual upstream release/tag scheme; if not, document why it is omitted.
   - [ ] Run current lintian against source and binary packages; record all tags and severity.
   - [ ] Add debian/*.lintian-overrides only for intentional, justified tags, with a narrow per-tag explanation; never suppress warnings wholesale or add empty overrides pre-emptively.
   - [ ] Review other applicable Debian metadata and packaging quality recommendations, including source format, rules, changelog, copyright, dependencies, maintainer scripts and desktop integration.
   - [ ] Keep optional packaging polish separate from release-blocking correctness/security defects, but do not drop these recommendations from the checklist.
   - [ ] Build and inspect the final Debian package and verify its metadata and maintainer scripts on Debian 13.

**Audit disposition:** the duplicate-key issue was already fixed and is guarded by F601, but must be rechecked at release. Backup/settings observations retain the more precise findings from the previous audit. The gettext, canonical copyright/license and packaging-tooling recommendations remain open until inspected and verified. This entry records the audit; it does not itself authorize implementation or a release.


## Fourth independent audit: release-critical lifecycle, integration, routing and packaging (2026-12-29)

This audit supplied an explicit priority order. Preserve all ten recommendations, even where current source already contains part of the implementation or the recommendation overlaps an earlier audit. A checked source implementation is not equivalent to successful Debian acceptance.

### Critical before any release

1. **Connect lifecycle — non-blocking launcher and no inherited PIPE**
   - [x] Earlier source review recorded that core.commands.launch_cli_connect() starts the CLI with stdout/stderr redirected to a dedicated log file, then uses bounded status polling rather than waiting for PIPE EOF.
   - [ ] Re-open checklist §8 and the exact release-candidate source; verify the connect worker cannot inherit a PIPE that remains open in the child process tree and cannot block GTK waiting for EOF.
   - [ ] Verify bounded startup/status polling, timeout handling, process cleanup and recovery after partial/failed connection on a real Debian 13 system.
   - [ ] Treat the auditor's report as a critical release gate until the exact candidate and live behavior are verified; do not mark complete solely from the earlier code review.

2. **In-flight guard / button debounce**
   - [x] A shared non-blocking lifecycle lock was previously recorded for connect, disconnect and location switching.
   - [ ] Verify every UI entry point (Connection, Program, keyboard shortcuts and any menu action) uses the same lifecycle guard and cannot start conflicting operations.
   - [ ] Add/complete UI-level disable/debounce and clear busy feedback while an operation is in flight; prevent double-submit without hiding lock contention or swallowing errors.
   - [ ] Add tests for rapid repeated clicks and simultaneous connect/disconnect/location actions; assert one operation runs and UI/CLI state converges correctly.

3. **Clean Debian 13 integration acceptance**
   - [ ] Prepare a clean Debian 13 test environment and record exact OS, kernel, desktop, CLI and package versions.
   - [ ] Install the built .deb from a clean state; verify dependencies, desktop launcher/menu, upgrade and removal behavior.
   - [ ] Exercise Polkit authorization, denial, cancellation, timeout and helper failure paths.
   - [ ] Test split tunneling with at least two simultaneous protected applications, plus an unselected application; verify real traffic paths, DNS, IPv4/IPv6, UDP/QUIC and isolation.
   - [ ] Test native and Flatpak applications, including desktop-entry variants and D-Bus/single-instance behavior; unsupported cases must fail closed with actionable diagnostics.
   - [ ] Test disconnect, VPN reconnect, application exit, helper crash, GUI crash and system reboot; verify cleanup and no stale nftables, policy rules, cgroups or DNS state.
   - [ ] Attach test logs/results and exact package SHA-256 to the release record. CI and mocked unit tests do not substitute for this acceptance.

4. **Backup module and restore integrity**
   - [x] Previous audit found services/backup.py to be an empty stub, while backup/list/restore/update code exists in services/program_privileged.py and is called through program-manager/Polkit paths.
   - [ ] Consolidate the implementation behind one clear, non-stub backup service/API or remove the misleading empty module without breaking callers.
   - [ ] Verify backup creation, listing, metadata, checksum/hash verification, restore, rollback-on-failure and recovery from interrupted operations.
   - [ ] Retain and test path-traversal, symlink-escape, unexpected-file-type, corrupt-archive and archive-size protections in the privileged helper.
   - [ ] Ensure restore is restricted to the validated installation root, does not overwrite user CLI configuration/credentials, and preserves a rollback point until the restored CLI passes validation.
   - [ ] Complete end-to-end create/list/verify/restore/rollback tests on Debian 13 and verify the GUI displays the resulting backups correctly.

5. **Settings tab completeness**
   - [x] Earlier audit found working persisted preferences for startup status refresh, location refresh and location-cache behavior; the tab is limited, not wholly empty.
   - [ ] Define and document the intended Settings scope and distinguish implemented controls from placeholders.
   - [ ] Implement or explicitly defer each required setting; remove inert controls and ensure every visible control saves, validates, applies and reports errors.
   - [ ] Verify persistence across application restart, reboot and package upgrade, including malformed/unwritable configuration handling without destructive permission repair.
   - [ ] Add automated tests and complete GTK acceptance on Debian 13 at 1366x768 and smaller supported window sizes.

### Important

6. **Multiple simultaneous protected applications — shared session/refcount**
   - [x] Existing source review recorded independent per-application nftables tables, fwmarks, policy rules and state, with unit coverage for two independent policies.
   - [ ] Audit whether common routing infrastructure (VPN session, shared nftables chains/base rules, route monitors, DNS guard and helper lifecycle) is shared safely across concurrent scopes.
   - [ ] Introduce or verify reference counting/ownership for shared routing resources: starting another protected app must not duplicate or replace shared state; stopping one app must not tear down resources still needed by another.
   - [ ] Define behavior for concurrent start/stop, partial setup failure, app crash, VPN disconnect/reconnect and stale-state reconciliation.
   - [ ] Add deterministic concurrency/failure-injection tests and live-test at least two applications simultaneously on Debian 13.

7. **systemd-resolved compatibility**
   - [ ] Review the current resolver preflight and identify exactly which systemd-resolved configurations are rejected and why.
   - [ ] Design safe support for systemd-resolved where the resolver topology and ownership can be verified; do not bypass DNS-leak protection or overwrite administrator-managed settings.
   - [ ] Handle stub resolvers, per-link DNS, split DNS, routing domains, DNSSEC and resolved's symlink-managed resolv.conf modes explicitly; support only configurations whose behavior can be validated.
   - [ ] Preserve the current fail-closed behavior for unknown/unsafe resolver topologies and explain the specific incompatibility to the user.
   - [ ] Add tests using fake resolver state plus Debian 13 integration tests for supported and unsupported systemd-resolved configurations, rollback and VPN disconnect.

8. **GPL-3.0-or-later text and Debian Maintainer metadata**
   - [ ] Complete the canonical GPL-3.0-or-later licensing text/reference in debian/copyright using valid DEP-5 format and verify all source/third-party attributions.
   - [ ] Review Debian Maintainer metadata and set a valid project-maintained Maintainer field/contact rather than leaving placeholder or inaccurate metadata; do not invent an address.
   - [ ] Keep project license statements consistent across package metadata, README, Help and source headers.
   - [ ] Run lintian and license checks against the final source and binary packages; inspect the installed copyright file.

### Desirable

9. **gettext instead of hardcoded Russian UI/error strings**
   - [ ] Continue the previous audit's full inventory of user-visible strings and migrate them to gettext message catalogs.
   - [ ] Include errors from core/services, dialogs, validation, notifications, status labels and Help; do not translate protocol constants, CLI output or developer-only log identifiers blindly.
   - [ ] Add extraction/update instructions, Russian and fallback catalogs, formatting/fallback tests, and packaged-catalog tests.
   - [ ] Verify runtime language switching and missing-translation behavior on Debian 13/Cinnamon.

10. **More integration tests with fake runners**
   - [ ] Inventory subprocess/CLI/systemd/ip/nft/Polkit boundaries and identify which already use injectable runners/fakes.
   - [ ] Extend fake-runner tests for command ordering, arguments, stdout/stderr, exit codes, timeouts, process lifecycle, partial failure and cleanup.
   - [ ] Add deterministic tests for backup/restore, DNS/resolver state, routing refcounts, concurrent lifecycle operations and privileged-helper responses.
   - [ ] Keep fake-runner tests separate from real Debian integration acceptance; both are required for confidence.
   - [ ] Avoid tests that merely assert mocks were called; assert externally observable state transitions, safety invariants and absence of unintended mutations.

**Priority disposition:** items 1–5 are release-blocking acceptance gates; items 6–8 are important engineering/package requirements; items 9–10 are desirable quality improvements. Existing implementation notes from prior audits are retained, but no item is considered release-complete without its listed verification. Recording this audit does not itself authorize code changes, merging or publication.


## Fifth focused review: connect hang, process lifecycle and shared UI controls (2026-12-29)

The following proposal explains a specific failure mode and proposes a safer connect lifecycle. Preserve it as a separate review entry even though earlier audits already recorded a partial non-blocking implementation. Do not treat prior source notes as proof that every requirement is satisfied.

### Root cause reported by the review

The review identifies `core/commands.py` → `run_cli()` as a potential source of hangs when it invokes a long-lived/forking `adguardvpn-cli connect` command through `subprocess.run()` with `stdout=PIPE`, `stderr=STDOUT` and a long timeout. If the CLI forks and a child inherits the pipe's write end, the parent can continue waiting for EOF even after the VPN has connected. The resulting timeout does not prove that the VPN connection failed.

- [ ] Inspect the exact current release-candidate implementation of `run_cli()` and every call site; identify whether any connect path still uses `subprocess.run()`/PIPE or otherwise waits for inherited pipe EOF.
- [ ] Keep ordinary CLI commands on the normal bounded capture path where appropriate; isolate long-lived/forking connect behavior in a dedicated launcher rather than globally changing all command execution.
- [ ] Verify the dedicated connect launcher uses `subprocess.Popen`, `stdin=DEVNULL`, and redirects stdout/stderr to a dedicated log file (not PIPE); it must not wait for the forked/long-lived process to exit.
- [ ] Verify the launcher reports only that process creation was initiated; process creation or a successful Popen return must never be treated as proof that VPN is connected.
- [ ] Determine success/failure only through short, bounded CLI `status` polls, with a documented polling interval and overall startup deadline.
- [ ] Distinguish connecting, connected, failed, and indeterminate/timed-out states. After a timeout, re-check actual CLI status where safe; do not infer disconnected solely from the timeout and do not blindly issue a duplicate connect.
- [ ] Ensure log creation, permissions, rotation/size limits and write failures are handled safely; logging failure must not cause the GTK main loop to block.
- [ ] Verify partial startup, child exit, CLI error, status-command timeout, GUI closure during connection and recovery/retry behavior without orphaning or misreporting processes.

### Shared in-flight lifecycle and UI behavior

- [x] Earlier source reviews recorded a shared non-blocking lifecycle lock for connect, disconnect and location switching in `core.commands`; retain this implementation note.
- [ ] Verify the same lifecycle guard covers every entry point: Connection tab, “Программа AdGuard” tab, keyboard shortcuts, menus and any other connect/disconnect/server-switch action.
- [ ] Ensure the guard is held for the complete state-changing operation, including server-switch transactions, but is released after the operation reaches a terminal or explicitly indeterminate state; it must not remain held for the entire time the VPN is connected.
- [ ] Add/verify UI-level in-flight state: disable or debounce conflicting controls, show clear busy/progress feedback, and restore controls on every success, failure, cancellation and exception path.
- [ ] Ensure lock contention is reported to the user as an operation already in progress, not silently swallowed or misreported as a CLI failure.
- [ ] Add tests for rapid repeated clicks and simultaneous operations from both tabs and other entry points; assert only one conflicting lifecycle operation runs and all UI surfaces converge on the same actual CLI state.
- [ ] Verify both tabs display consistent connection state after success, timeout, failure, external CLI disconnect and GUI restart.

### Acceptance criteria

- [ ] Connect never blocks the GTK main loop waiting for EOF from a pipe inherited by a forked CLI child.
- [ ] Connect initiation is non-blocking; actual success is determined only by bounded status checks.
- [ ] Timeout is represented as an unknown/indeterminate outcome unless a subsequent status check establishes the real state; no unsafe duplicate connect is triggered.
- [ ] Connect/disconnect/location changes are mutually guarded across all UI entry points, with visible busy feedback and reliable cleanup of the in-flight state.
- [ ] “Подключение” and “Программа AdGuard” use the same lifecycle implementation and show the same actual VPN state.
- [ ] Complete automated tests and live Debian 13 acceptance before release; record CLI/package versions and diagnostic logs.

**Disposition:** the reported PIPE/fork mechanism is technically plausible and the earlier source review already recorded a Popen/log-file/status-polling implementation. This entry therefore requires verification against the exact candidate source and real Debian 13 behavior, not an assumption that the implementation is absent or complete. It supplements (does not replace) the earlier lifecycle findings in the second and fourth audits. Recording this review does not authorize code changes, merging or publication.


## Sixth focused review: proposed `core/vpn.py` launcher + polling rewrite (2026-12-29)

The proposal supplied a replacement-style `VPNService` implementation that injects a launcher, starts `connect`, polls `status`, uses a local `_busy` flag, and directly invokes the short-lived runner for disconnect. Preserve this proposal and its review findings even where they overlap the earlier connect-lifecycle audits.

### Comparison with the current branch source

The current branch already has a different orchestration path:
- `VPNService.connect()` delegates to `connect_cli_location()`.
- `connect_cli_location()` owns the shared re-entrant lifecycle lock, checks current state, safely handles an existing session/location switch, invokes `launch_cli_connect()`, polls status, and verifies the requested location.
- `disconnect()` delegates to `disconnect_cli()`, which uses the same shared lock and confirms the resulting state through status polling.

The proposed rewrite must not replace this path until the following regressions and design questions are resolved.

### Findings against the supplied proposal

- [ ] **Do not introduce a second independent polling loop by default.** Determine whether the injected launcher already performs bounded status polling. If it does, the proposed `VPNService.connect()` would poll twice and create conflicting timeout semantics. Define one owner for launch, polling, timeout and final-state classification.
- [ ] **Retain the shared lifecycle lock.** The proposed instance-local `self._busy` flag is not thread-safe, is not shared across multiple `VPNService` instances, and does not coordinate Connection/Program tabs or other entry points. Use the existing process-wide lifecycle guard or a single shared orchestration service.
- [ ] **Preserve location-switch transaction semantics.** The supplied implementation launches a new `connect -l CITY` without first safely resolving an existing connection. It must not bypass the existing disconnect/confirm/connect transaction, and must verify that the actual connected location matches the requested location.
- [ ] **Preserve disconnect confirmation.** The proposed `disconnect()` merely returns the runner's command result. It does not poll status to confirm disconnection, distinguish logged-out/disconnected/unknown states, or reconcile the tracked launcher process.
- [ ] **Do not rely on English-only substring parsing.** The proposed `is_connected()` regex can misclassify output, does not robustly handle ANSI/control sequences or localized CLI output, and its negative substring check is not a complete state parser. Reuse tested status parsing and fail closed on unknown output.
- [ ] **Do not infer a terminal failure from arbitrary status text.** The proposed authorization/error substring scan may be locale- and version-dependent. Define explicit CLI failure signals and otherwise retain an indeterminate state until the deadline and final status check.
- [ ] **Check the GTK execution context.** The proposed loop calls `time.sleep()` and synchronous status commands. Establish whether `VPNService.connect()` can run on the GTK main thread; if so, move orchestration to a worker/asynchronous task and marshal UI updates safely. The UI must remain responsive during polling and timeout.
- [ ] **Handle launcher outcomes consistently.** Validate the accepted return contract; accepting `None` as a success code can hide an invalid launcher response. Distinguish process creation, CLI startup failure, connected, disconnected, and indeterminate outcomes.
- [ ] **Handle polling errors and time budgets.** Bound each status call within the overall deadline; avoid an 8–10 second status call overrunning the remaining connect budget. Define behavior for repeated status errors, empty output, cancellation, and GUI closure.
- [ ] **Preserve process/log lifecycle safeguards.** Reuse the current safe log handling and process tracking; do not introduce a second log location or unbounded log, and do not kill a possibly successful background service merely because the wrapper timed out.
- [ ] **Keep dependency injection useful.** Add deterministic fake-runner/launcher tests for launch failure, immediate connected status, delayed connection, wrong location, already-connected state, switch failure, status timeout/error, disconnect confirmation, lock contention, and concurrent calls.

### Acceptance criteria

- [ ] There is one authoritative VPN lifecycle implementation shared by all UI entry points.
- [ ] Connect and disconnect are serialized across service instances and tabs; a local per-instance flag is not the sole guard.
- [ ] Existing-session and location-switch behavior is preserved and verified against actual CLI status.
- [ ] Success is reported only after status confirms connection to the requested location; disconnect success is reported only after status confirms disconnection.
- [ ] Unknown or timed-out state is reported as indeterminate and does not trigger an unsafe duplicate connect.
- [ ] GTK remains responsive throughout launch, polling, timeout, cancellation and error handling.
- [ ] Automated tests cover the above state transitions and real Debian 13 acceptance verifies the behavior with the installed CLI.

**Disposition:** the proposal's high-level goal (launcher plus status-based confirmation) is sound, but the supplied replacement implementation is not safe to adopt as written. It duplicates responsibilities already implemented in `core.commands`, weakens the shared lock and disconnect/location-switch semantics, and may block GTK if called synchronously. Prefer retaining and tightening the existing shared lifecycle path rather than introducing a parallel `VPNService` lifecycle. This is a review/checklist entry only; no source code, Debian installation, package, PR merge or release is changed by this entry.


## Seventh focused review: Connection tab in-flight button locking (2026-12-29)

The proposal adds a local `set_busy()` helper and routes Connect/Disconnect through `run_async()`, restoring button sensitivity in `operation_done()`. Compare it with the current branch before applying: `modules/connection.py` already contains a related implementation using `vpn_action_buttons`, `set_vpn_actions_enabled()`, and a worker-thread `run_async()`.

### Current source observations

- The Connection tab currently disables the regular Connect button, Disconnect button, and the favorite-connect button while a connect/disconnect operation is running.
- The worker catches exceptions and converts them to a nonzero result tuple; the GTK callback is scheduled through `GLib.idle_add()`, so the callback's widget updates are marshalled to the GTK main context.
- `operation_done()` currently re-enables the VPN action buttons, displays the command output, and starts an asynchronous status refresh.
- The regular location-list refresh and status-refresh buttons are not included in the disabled action group. This may be intentional: status refresh is useful while an operation is pending, and location-list loading does not itself mutate VPN lifecycle state.
- The favorite-connect action uses the same completion path and is already included in the action-button group.

### Findings and required checks

- [ ] **Do not add a duplicate busy mechanism without consolidating the existing one.** Reuse or rename `vpn_action_buttons` / `set_vpn_actions_enabled()` consistently; avoid having two independent button-state helpers with potentially divergent membership.
- [ ] **Keep every VPN-mutating action in the group.** Verify regular Connect, Disconnect, favorite Connect, server switching, and any additional Connection-tab actions are disabled/debounced during a lifecycle operation. Reconcile this UI guard with the shared process-wide lifecycle lock; button sensitivity is not a substitute for that lock.
- [ ] **Verify cleanup on every path.** The current worker catches exceptions raised by `operation()`, but explicitly test thread creation/start failure, callback scheduling failure, callback exceptions, cancellation, and window closure. Ensure controls cannot remain disabled indefinitely and that a stale callback cannot overwrite a newer operation's UI state.
- [ ] **Preserve GTK thread affinity.** All GTK widget reads/writes, dialogs, and status updates must occur on the GTK main context. Worker code should perform only controller/CLI work and return plain data.
- [ ] **Do not disable useful read-only controls automatically.** Decide explicitly whether list refresh and status refresh remain available during connect/disconnect. If allowed, ensure their results cannot overwrite the visible “Connecting…”/“Disconnecting…” progress indication with stale status; distinguish progress from independently refreshed actual CLI state.
- [ ] **Make result semantics truthful.** A zero command exit code is not by itself proof that VPN reached the requested state. Completion messaging must reflect the controller's verified lifecycle result; then refresh actual CLI status. Preserve an explicit indeterminate/timeout result rather than displaying “Команда выполнена” as success.
- [ ] **Handle callback payloads defensively.** Validate the result shape before unpacking `code, output`; report malformed/unknown results safely and still restore UI state.
- [ ] **Avoid overlapping status refreshes.** The completion-triggered refresh and any user-triggered refresh should not race to display stale results. Use a generation/request token or another deterministic ordering rule if needed.
- [ ] **Test rapid repeated clicks and cross-tab operations.** Verify that a disabled button cannot be bypassed by keyboard/menu/favorite actions, and that operations started from the Program tab or another entry point are reflected in this tab's busy state where practical. The shared lifecycle guard remains authoritative.
- [ ] **Add automated GTK/controller tests** with a fake worker/GLib scheduler for success, CLI failure, exception, timeout/indeterminate outcome, rapid clicks, worker-start failure, and stale status callbacks; retain live Debian 13 acceptance for actual GTK responsiveness and CLI behavior.

### Acceptance criteria

- [ ] Exactly one clear UI busy-state mechanism covers every VPN-mutating action in the Connection tab.
- [ ] Conflicting actions cannot be initiated twice through mouse, keyboard, favorites, or alternate UI entry points; the shared lifecycle lock remains the final guard.
- [ ] Every terminal path restores the correct controls without touching GTK from a worker thread.
- [ ] Read-only refresh behavior is deliberate and cannot produce misleading or stale progress/status text.
- [ ] UI reports success only after the controller's status-based verification; failures and indeterminate outcomes remain distinguishable.
- [ ] Automated tests and live Debian 13 verification pass before release.

**Disposition:** the proposal's direction is sound, but it is largely already present in the current `modules/connection.py`. Do not paste it as a replacement. Tighten the existing implementation around cleanup edge cases, result semantics, refresh ordering and complete action coverage, while preserving the shared lifecycle lock in `core.commands`. This is a checklist/review entry only; no source code, Debian installation, package, PR merge or release is changed by this entry.


## Eighth focused review: Program tab VPN lifecycle must share VPNService (2026-12-29)

The proposal requires the “Запустить VPN” / “Остановить VPN” controls in `modules/program.py` to use the same `VPNService.connect()` / `VPNService.disconnect()` lifecycle as the Connection tab, rather than introducing a separate direct CLI execution path. The current branch was inspected before recording this item.

### Actual current implementation (important correction to the proposal's assumption)

- `modules/program.py` currently wires the start/stop buttons to `program_manager.connect` and `program_manager.disconnect` through the asynchronous `run_cli_action()` wrapper.
- However, `services/program_manager.py` does **not** implement connect/disconnect by directly calling `_run([executable, "connect"...])`. Both functions resolve the CLI path and call `_vpn_service(executable).connect()` / `disconnect()`.
- `_vpn_service()` constructs `VPNService(runner=runner, cli_path=executable)`; its runner closure delegates short CLI calls to `_run()`.
- `VPNService.connect()` delegates to the shared `connect_cli_location()`, and `VPNService.disconnect()` delegates to the shared `disconnect_cli()`. These use the same module-level re-entrant lifecycle lock and the safe connect launcher/status-confirmation path in `core.commands`.
- Thus, the connect/disconnect operations themselves do not run the long-lived `connect` process through `subprocess.run(..., stdout=PIPE)`. The program manager's `_run()` uses PIPE for bounded short-lived commands such as `status`, which is a separate and appropriate use if timeouts remain bounded.
- The Program tab already runs these operations in a worker thread and disables its lifecycle buttons through `run_cli_action(..., lifecycle_buttons)`, restoring them in the completion callback.

### Findings and required checks

- [ ] **Preserve the current shared delegation.** Do not replace `program_manager.connect/disconnect` with direct `_run()` calls or direct `subprocess.run()` invocations. Keep both Program-tab operations delegated to the same `VPNService` lifecycle used by the Connection tab.
- [ ] **Decide whether to expose VPNService directly in the UI or retain the program_manager facade.** A thin facade is acceptable if it only resolves the official CLI path, constructs the shared service, and delegates; avoid duplicate lifecycle logic in `program_manager`.
- [ ] **Prove the connect command uses the dedicated launcher.** Add/retain tests that verify Program-tab connect reaches `connect_cli_location()` / `launch_cli_connect()`, and never executes the long-lived `connect` command via `program_manager._run()` / PIPE.
- [ ] **Prove cross-tab serialization.** Connection and Program tabs may construct separate `VPNService` instances and runner closures, but both must reach the same process-wide lifecycle lock. Test simultaneous connect/disconnect attempts across the two paths and assert only one lifecycle operation proceeds.
- [ ] **Preserve verified outcomes.** Program-tab success must continue to mean status-confirmed connection/disconnection, not merely a zero exit status from a launcher or CLI command. Keep timeout/indeterminate outcomes distinct.
- [ ] **Keep UI busy-state handling aligned.** Program-tab start/stop controls must be disabled while a lifecycle operation is in flight, restored on every completion/error path, and must not imply that disabling local buttons replaces the shared lock. Check the same behavior in Connection tab and ensure both views converge on actual CLI status.
- [ ] **Audit the generic `run_cli_action()` wrapper.** It is also used for update-check/update actions; ensure lifecycle-specific busy state and feedback do not accidentally disable or mislabel unrelated operations, and handle worker creation/callback exceptions without leaving buttons disabled.
- [ ] **Keep GTK updates on the main context.** The worker may call the controller/service but must not read or modify GTK widgets; all callbacks and status refreshes must be scheduled on the GTK main context.
- [ ] **Retain bounded PIPE use only for short commands.** Verify status/metadata calls have appropriate per-call timeouts and cannot make the overall lifecycle deadline unbounded; do not globally remove PIPE from ordinary short-lived CLI commands merely because connect needs a file-backed Popen launcher.

### Acceptance criteria

- [ ] Program-tab start/stop and Connection-tab connect/disconnect use one authoritative lifecycle implementation and one shared process-wide lock.
- [ ] The long-lived CLI connect process is launched by the dedicated Popen/log/status-polling path, never by `subprocess.run()` with PIPE.
- [ ] Disconnect is status-confirmed through the same shared lifecycle path.
- [ ] Concurrent attempts from the two tabs are serialized and the losing request receives a clear “operation already in progress” result.
- [ ] Both tabs show truthful, convergent status after success, failure, timeout, external CLI changes and GUI restart.
- [ ] Automated cross-path tests and live Debian 13 acceptance pass before release.

**Disposition:** the user's architectural requirement is correct, but the suspected direct PIPE-based connect implementation is not present in the inspected branch. The current `program_manager.connect/disconnect` functions are thin facades over `VPNService` and the shared `core.commands` lifecycle. Retain this delegation and add regression tests/complete the UI busy-state audit; do not rewrite working delegation solely to remove the facade. Checklist/review only: no source code, Debian installation, package, PR merge or release changed.


## Ninth focused review: post-patch VPN lifecycle acceptance scenarios (2026-12-29)

The proposed test matrix covers normal connect, duplicate clicks, Polkit cancellation, already-connected state, disconnect responsiveness and connect logging. Preserve all scenarios, but align expectations with the current source contracts and log path.

### Scenario-by-scenario review

- [ ] **Ordinary connect:** verify status becomes connected within the documented startup budget on the target Debian 13 system and GTK remains responsive throughout. “A few seconds” is a desired UX target, not a hard guarantee across networks/servers; record actual elapsed time and CLI version. Success must be based on status confirmation, not process creation or exit code alone.
- [ ] **Repeated clicks:** verify the second conflicting lifecycle operation is rejected and no duplicate connect process is started. The current shared lifecycle lock returns `code == 1` with an “operation already in progress” message; the proposal's `code == 3` is not the current contract. Do not change the numeric code without defining and testing a stable result-code contract across both tabs and all callers. UI-level disabled buttons should normally prevent the second click; test the lock directly as well.
- [ ] **Polkit cancellation:** verify cancellation is surfaced as a clear non-success result, the UI does not claim that VPN is connected, and all relevant buttons are restored. Confirm status afterward because a cancellation/error from the initiating command must not be confused with the actual VPN state. Test cancellation in both Connection and Program tabs.
- [ ] **Already connected:** verify an initial status check recognizes the existing connection and avoids starting another connect process. For a requested location, verify the existing location is compared correctly; a different requested location must follow the guarded switch transaction, not be treated as “already connected” to the requested server.
- [ ] **Disconnect:** verify the command does not hang the GTK main loop, actual disconnection is confirmed by subsequent status checks, and timeout/unknown status remains distinguishable from success. Measure elapsed time; “quick” is a UX goal, not permission to skip confirmation.
- [ ] **Log output:** current source writes connect output to `~/.local/state/adguard-vpn-desktop/vpn-connect.log` (constant `_CONNECT_LOG` in `core/commands.py`), not the proposed `connect.log`. Verify this exact current path, file mode/ownership, safe handling of symlinks and pre-existing directory state, bounded size/rotation, and useful output on success, failure and timeout. Do not silently change the path or weaken file safety merely to match the proposal's filename. If a rename is desired, first assess compatibility with support instructions and existing diagnostics.
- [ ] **Log path safety:** current source creates the parent directory and calls `os.chmod(parent, 0o700)`; this needs a separate security review because it mutates permissions of an existing directory. Never apply permission changes recursively or to the user's home/XDG/official CLI data directories. For the log directory, validate ownership/type/mode before use and fail safely rather than silently changing pre-existing user directory permissions.

### Additional cross-tab and failure-path tests

- [ ] Run the same connect, duplicate-operation, Polkit-cancel, already-connected and disconnect scenarios through both Connection and Program tabs; verify both reach the same shared lifecycle lock and status-confirmation code.
- [ ] Test worker-thread creation failure, callback scheduling/handling failure, GUI close during operation, status command timeout, missing CLI, malformed/empty status output and an operation that reaches connected state only after several polls.
- [ ] Verify the UI restores controls after every terminal outcome, including indeterminate timeout, and does not display stale refresh output over a newer progress/status state.
- [ ] Verify the connect process is not killed blindly after timeout; a subsequent status check must establish actual state before any retry.
- [ ] Capture test evidence: Debian release, desktop environment, package version, official CLI version/build ID, selected location, operation duration, result code/message, status output and relevant log excerpt. Redact account identifiers, tokens and other secrets.

### Acceptance criteria

- [ ] The normal connect path is non-blocking for GTK and reports success only after status confirms the requested state.
- [ ] Duplicate lifecycle operations are prevented by the shared lock; the externally visible busy result is documented and consistent (currently code 1 unless a deliberate contract change is approved).
- [ ] Polkit cancellation and all other failures restore UI controls and never masquerade as success.
- [ ] Already-connected state does not spawn a redundant connect process; location switching remains transactional and verified.
- [ ] Disconnect is asynchronous from GTK's perspective and reports success only after status confirms disconnection.
- [ ] Connect logs are present at the current documented path, safely created/validated, bounded, and useful for support without exposing secrets.
- [ ] Both tabs pass the same automated lifecycle tests and live Debian 13 acceptance.

**Disposition:** retain the six proposed scenarios as release acceptance tests, correcting the duplicate-operation expectation from code 3 to the current code 1 unless the result-code contract is intentionally redesigned. Correct the log path to the current `vpn-connect.log`; any rename requires a separate compatibility decision. The current log-directory permission mutation is flagged for review and must not be generalized to user or official CLI data directories. Checklist/review only; no source code, Debian installation, package, PR merge or release changed.


## Implementation record: VPN lifecycle and connect-log hardening (2026-12-29)

Implemented on the existing PR branch after the ninth focused review. This section records the actual source changes and the remaining acceptance gates.

### Changes made

- [x] Keep Program tab connect/disconnect routed through the existing shared `VPNService`; no duplicate lifecycle implementation was introduced.
- [x] Replace unconditional `chmod(0o700)` / `fchmod(0o600)` in connect-log creation with descriptor-based path validation. Directory traversal uses directory file descriptors and `O_NOFOLLOW`; existing path components are checked for directory type, ownership where under the user's home, and unsafe write permissions. The private application log directory must already be private; missing directories are created restrictively.
- [x] Validate the log file as a regular file owned by the current user with no group/other permissions before truncating it. Existing unsafe files, symlinks, and unsafe directories are rejected; their permissions and contents are not silently repaired or overwritten.
- [x] Read failure log excerpts through the same no-follow validation path.
- [x] Preserve the current log path `~/.local/state/adguard-vpn-desktop/vpn-connect.log`; no support-path rename was made.
- [x] On a failed disconnect command, query status once. If disconnected is confirmed, treat the operation as idempotently complete; otherwise return the command failure immediately instead of consuming the full 20-second polling budget after a rejected/failed command.
- [x] Keep the shared process-wide lifecycle lock and current busy result code `1`; do not change it to the proposed but undocumented `3`.
- [x] In Connection tab, invalidate stale status refresh callbacks when a connect/disconnect starts; disable the status refresh button during the operation; restore all lifecycle controls on completion and on worker-thread startup failure.
- [x] In Program tab, invalidate stale VPN status callbacks during lifecycle operations and restore lifecycle controls on worker-thread startup failure. Preserve callback result shapes for installation and backup-list refresh paths so startup/worker exceptions do not crash their callbacks.
- [x] Add regression coverage for unsafe parent permissions remaining unchanged, unsafe existing log file remaining unmodified, symlink log rejection, connect cancellation, duplicate-operation busy code, fast Polkit/rejected-disconnect handling, and idempotent disconnect.

### Verification status

- [x] GitHub Actions Ruff lint, Python compilation and full unit-test job passed on the updated PR branch.
- [x] Python unit-test matrix passed on Python 3.11 and 3.13.
- [x] Debian package build completed successfully on source commit `47311c302f6af327d90a9a3a7896931404884189`; GitHub Actions uploaded the `adguard-vpn-desktop-deb` artifact.
- [ ] Live Debian 13/Cinnamon verification remains required: ordinary connect timing and GUI responsiveness; real Polkit cancellation; already-connected behavior; disconnect timing; log path/mode/ownership and log contents; Connection and Program tabs; repeat-click and cross-tab contention.
- [ ] Verify on the user's actual account whether the existing `~/.local/state/adguard-vpn-desktop` directory is already private (mode 700). If it is not, the new code will refuse to write the log and explain that it did not alter permissions. Any manual permission correction remains a separate user-approved action.

**Safety boundary:** no changes were made to Debian, the official AdGuard VPN CLI, user data directories or system permissions. No package was installed, no release was published, and PR #23 remains unmerged.

### Final CI/package verification (2026-12-29)

- [x] Ruff lint, compileall and the complete `tests.yml` job passed on source commit `47311c302f6af327d90a9a3a7896931404884189`.
- [x] Python test matrix passed on Python 3.11 and 3.13.
- [x] Debian package build and artifact upload passed on the same source commit.
- [x] Downloaded and inspected the CI artifact without installing it. It contains `adguard-vpn-desktop_0.2.29_all.deb`; package metadata reports version `0.2.29`, architecture `all`, package `adguard-vpn-desktop`.
- [x] Package archive contains 100 filesystem entries; expected executable launcher and helper files are executable. `dpkg-deb -I` and `dpkg-deb -c` completed successfully.
- [x] Artifact SHA-256 (GitHub artifact ZIP): `f253847051e8ebf90fd746eb020214f09fa5bb7dd7cf1d83d308d58a72d2efed`.
- [x] Extracted package SHA-256: `262ae497858fd151fe126d53cc2eecacf48cb4620339dc9651010d524527354c`.
- [ ] Live installation and operation on the user's Debian 13/Cinnamon machine remains untested and must be performed only after the user chooses to install/test the package.

**Important:** a successful package build and metadata inspection do not prove runtime behavior on Debian. The artifact has not been installed, and no system or user directories were modified.
