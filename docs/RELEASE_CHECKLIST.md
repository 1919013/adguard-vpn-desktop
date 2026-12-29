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
- [ ] Настройки — real settings controls; no placeholder page.
- [ ] Информация об ADGuard — product/version/license/attribution information.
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

- [x] Debian package builds from a clean checkout in GitHub Actions (PR head `d5901945b0081dbdd88013781de23bf7e5724df5`).
- [x] Inspected package contents: multi-scope helper/session/runtime/launch-gate modules, polkit client/policy, desktop launcher, helper executables, and help document are present. Service-unit requirements remain to be confirmed against real installation.
- [ ] Dependencies and maintainer scripts are valid for Debian 13.
- [ ] Install, upgrade, downgrade/rollback, and purge paths are tested.
- [ ] GUI starts from the Debian application menu as a normal user.
- [ ] Privileged actions request authorization only when required.
- [ ] No development paths, test fixtures, secrets, or unintended files enter the package.

## 6. Automated and real-system testing

- [x] Python unit tests pass in GitHub Actions (PR head `d5901945b0081dbdd88013781de23bf7e5724df5`).
- [x] Python compile/static checks pass in GitHub Actions; extracted packaged Python tree also passes `compileall`.
- [ ] UI smoke test verifies the required tabs and labels exist.
- [ ] Backup/restore tests cover valid, corrupt, truncated, and malicious archives.
- [x] GitHub Actions Debian package build completes successfully and artifact is present (run `52540101390`, artifact `18152353444`).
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
- [x] Exact Debian package artifact downloaded and inspected; ZIP and `.deb` SHA-256 recorded below.
- [ ] Release notes describe implemented functionality and known limitations accurately.
- [ ] Version, Debian changelog, package metadata, and release tag agree.
- [ ] Responsive-window requirements are verified on the documented screen-size matrix.

**Current audit note (2026-12-08):** the current main branch now contains the
“Программа AdGuard” tab and its program-management service. However,
services/backup.py is still only a module docstring and the Settings tab remains
a placeholder. The responsive window implementation now derives its initial
size from the monitor work area and includes pure geometry unit tests, but GTK
runtime behavior and the required real-screen matrix have not yet been verified.
These unchecked items block a release. Do not mark the release complete until
the remaining implementation and real Debian 13 tests are finished.


## 8. VPN connection lifecycle and GUI hang regression (new)

The Connection tab and the “Программа AdGuard” tab must use one shared, safe
connection lifecycle. The current GUI hang is not yet conclusively attributed
to one cause. The evidence is consistent with the CLI starting a long-lived
background process whose inherited stdout/stderr keep a Python PIPE open; the
GUI worker then waits for EOF even though the VPN may already be connected.
Multiple rapid clicks can also start competing CLI operations.

- [ ] Replace the blocking connect call that captures stdout/stderr with a
  dedicated launcher suitable for a long-lived/background CLI operation.
- [ ] Do not leave a PIPE inherited by the background VPN process. Redirect
  output to a controlled log file (or /dev/null where appropriate), and set
  stdin=DEVNULL so the child cannot wait for input from a hidden terminal.
- [ ] Keep GTK responsive: start the operation outside the GTK main loop and
  return control to the window immediately.
- [ ] Handle authorization explicitly and visibly through the supported
  desktop authorization mechanism (polkit/pkexec as appropriate). Never rely
  on a hidden terminal password prompt. The CLI -y/--yes flag only answers
  CLI confirmation questions; it does not bypass sudo/polkit authentication.
- [ ] After launching, verify connection state using separate short, bounded
  status calls. Do not wait for the long-lived connect --no-fork process
  to exit as the signal that connection succeeded.
- [ ] Define bounded polling, timeout, cancellation, and clear error states:
  authorization denied/cancelled, CLI missing, backend unavailable, timeout,
  already connected, and connection failed.
- [ ] Add an in-flight guard/debounce so repeated clicks cannot start
  concurrent connect/disconnect operations. Disable or otherwise safely gate
  conflicting controls until the operation completes.
- [ ] Ensure Connection-tab connect, favorite-server connect, and Program-tab
  “Запустить VPN” use the same lifecycle and cannot race each other.
- [ ] Reconcile the CLI PID file with the actual process tree: the PID file may
  identify a sudo wrapper rather than the final adguardvpn-cli process.
  Never kill a process based only on an assumed PID relationship.
- [ ] On timeout or cancellation, check actual CLI/VPN state before cleanup;
  do not leave orphaned launchers or terminate an already working tunnel.
- [ ] Add automated tests with a fake runner/process tree for inherited pipes,
  long-running child processes, wrapper PID vs CLI PID, duplicate clicks,
  timeout, cancellation, and already-connected responses.
- [ ] On Debian 13, manually test connect/disconnect from both tabs, successful
  and cancelled authorization, slow/unavailable backend, repeated clicks,
  and recovery after a timeout. Record observed results; CI alone is not enough.
- [ ] Update Help and release notes to describe the actual behavior and known
  limitations only after implementation and real-system verification.

**Diagnostic status:** CLI 1.8.3 supports connect -y/--yes. The hang cause
remains a hypothesis, not a confirmed root cause. Do not describe this fix as
implemented until the above checks pass.


## 9. NetworkManager, DHCP and DNS coexistence (Debian 13)

Read `docs/NETWORKMANAGER_DHCP_DNS.md` before enabling general DNS changes.

- [ ] Inventory every active NetworkManager connection, not only the default route: device, UUID, IPv4/IPv6 method, DHCP/RA state, auto-DNS flags, manual DNS, search domains, DNS priority, routes and gateways.
- [ ] Detect the active resolver backend and ownership of `/etc/resolv.conf`; detect local stub resolvers such as systemd-resolved/dnsmasq.
- [ ] Preserve DHCP and router-advertisement address, route and gateway behavior. DNS changes must not disable DHCP or rewrite unrelated settings.
- [ ] Handle DHCP-provided gateway DNS explicitly. Do not leave an unprotected gateway resolver contributing DNS while claiming full VPN DNS protection.
- [ ] Inspect and preserve IPv4 and IPv6 DNS independently, including automatically received search domains.
- [ ] Account for multiple active interfaces (Ethernet + Wi-Fi) and DNS priority interactions. Test a secondary interface connecting while VPN is on.
- [ ] Prefer verified runtime-only changes. Do not persistently modify saved NetworkManager profiles for temporary VPN DNS changes.
- [ ] Capture a complete pre-change snapshot and restore exact prior state after disconnect, crash, helper failure, reconnect, DHCP renewal and reboot.
- [ ] Verify effective DNS after apply and restore; verify resolver routes through the intended TUN and test IPv4 and IPv6 traffic.
- [ ] Refuse unsafe or unknown resolver backends rather than guessing.
- [ ] Test on real Debian 13 with wired and wireless interfaces individually and simultaneously; record tcpdump/tshark evidence.
- [ ] Document that DNS port-53 protection does not cover DoH/DoT on other ports.
- [ ] Keep research sources and concise descriptions in `docs/RESEARCH_SOURCES.md`; ensure that file is excluded from the Debian package.


### 9.1. Read-only NetworkManager inventory implementation

- [ ] Verify the DNS tab's “Проверить все подключения” button lists all active Ethernet/Wi-Fi connections and their UUIDs/devices.
- [ ] Verify IPv4 and IPv6 DHCP methods, ignore-auto-dns flags, configured DNS/search domains and DNS priorities are displayed for each active profile.
- [ ] Verify per-device effective IP4/IP6 DNS, gateways and addresses are displayed.
- [ ] Verify DHCP4/DHCP6 option details and NetworkManager D-Bus device object paths are visible where provided.
- [ ] Verify read-only D-Bus introspection confirms the expected signatures of `GetAppliedConnection` and `Reapply` for each active device; confirm no D-Bus mutation methods are called.
- [ ] Verify `GetAppliedConnection` is called only for active devices with a validated NetworkManager device path and matching active connection UUID.
- [ ] Verify the applied snapshot exposes only UUID, version ID, IPv4/IPv6 DNS addresses, auto-DNS flags, search domains and DNS priorities.
- [ ] Verify legacy `aay` DNS byte arrays and structured `dns-data` addresses are decoded correctly for IPv4 and IPv6.
- [ ] Verify unrelated settings, VPN secrets, passwords, tokens and full applied-connection dictionaries never reach logs, UI output or persistent storage.
- [ ] Verify UUID mismatch, invalid object path, unavailable system bus, D-Bus timeout and malformed DNS values fail safely without changing network state.
- [ ] Verify resolver-file symlink/target, nameservers, search domains and loopback/link-local stub detection.
- [ ] Verify multiple active interfaces and DNS mismatch warnings on Debian 13.
- [ ] Confirm the inventory action is read-only (no profile changes, no resolv.conf writes).
- [ ] Keep temporary DNS apply/restore blocked until the NetworkManager D-Bus applied-connection lifecycle and exact rollback are implemented and tested.
- [ ] Ensure full applied-connection settings (potentially containing credentials) are never logged or displayed; audit before persistence.
- [ ] Test DHCP/RA lease renewal while protection is active and ensure rollback does not reinstate expired DHCP DNS servers.


## 10. Concurrent per-application split tunneling (audit 2026-12-29)

The intended behavior is to allow multiple independently launched applications to
use one active AdGuard VPN TUN session at the same time. Each application has its
own systemd scope/cgroup and nftables cgroup match; all protected applications
share one fwmark, one policy-routing rule, and one routing table. An already
running process must not be adopted into a scope. D-Bus-activatable applications
remain unsupported and must be rejected clearly.

### Architecture and implementation requirements

- [x] Convert privileged helper state from one top-level scope to a versioned
  `scopes[]` collection. Preserve or safely reconcile existing single-scope
  state; never silently overwrite an old or partially applied state.
- [ ] Add validated helper operations `add-scope` and `remove-scope`. Adding
  a scope must require an active session and match its TUN interface, DNS
  servers, routing table, mark, and rule priority.
- [x] Keep one common fwmark, one `ip rule`, and one routing table for the
  session. Do not create per-application tables or marks for this use case.
- [x] Rebuild the owned nftables output chain transactionally when a scope is
  removed; do not delete nftables rules by handle. Rebuild must preserve all
  shared DNS-marking rules as well as every remaining application cgroup rule.
- [x] Make privileged state transitions safe against concurrent helper calls
  from multiple GUI instances/processes using an OS-level lock around
  read/modify/write and kernel changes.
- [x] Validate that requested cgroup scopes belong to the authorized caller's
  user session; do not let the privileged helper operate on an arbitrary
  user's cgroup merely because the path is syntactically valid.
- [x] Add a session manager with per-application lifecycle records and
  begin/end/stop operations. Retain session state when cleanup fails; do not
  report a scope as removed until the helper confirms it.
- [x] Stop-routing for one application removes only that application's
  scope rule while leaving the application process running and every other
  protected application routed through VPN (unit-tested helper/session path).
- [x] Full session teardown removes the shared nftables table and policy
  rule only after the final scope is removed. VPN-loss behavior still needs
  real-host validation.
- [x] Check that every joining scope uses the same live TUN, DNS set, routing
  table, mark, and priority as the existing session; reject mismatches.
- [x] Make runtime stop events, completion events, errors, and watcher state
  per application or session-owned.
- [x] Extend the launch gate for concurrent independent scopes. Per-unit
  duplicate protection replaces the process-lifetime global lock.
- [x] Provide a verified-ready callback after rules have been independently
  checked and before the application is released to run. The UI marks an
  application active only after that point.
- [x] Replace the UI's single `launching`, `active_app_id`, and
  `stop_requested` state with per-application sets/maps.
- [x] Keep explicit limitations visible: only fresh launches are supported;
  already-running instances cannot be adopted; D-Bus activation remains
  unsupported.

### Required automated acceptance tests

- [ ] Verify lifecycle/refcount transitions `0 → 1 → 2 → 1 → 0`.
- [ ] Launch two fake applications concurrently; verify both cgroup rules exist
  and share the same mark, table, and policy rule.
- [ ] Stop or exit the first application; verify the second application's
  routing remains active and its rule remains present.
- [ ] Stop routing for one still-running application; verify only its scope
  rule is removed and the process remains alive.
- [ ] Remove the final scope; verify the shared nftables table, owned policy
  rule, and state are removed and independently confirmed absent.
- [ ] Verify duplicate scope rejection, mismatched TUN/DNS/table/priority
  rejection, idempotent repeated stop/removal, and safe handling of stale
  or malformed state.
- [ ] Exercise concurrent add/remove requests and injected failures between
  nftables updates and state-file commits; verify recovery never loses track
  of installed kernel rules.
- [ ] Verify VPN loss cancels all protected launches, cleans every scope,
  and does not let one watcher or cleanup operation remove another app's
  active routing prematurely.
- [ ] Verify a failed stop/removal leaves an accurate error state and retains
  enough ownership metadata for a safe retry.
- [ ] Test two real applications on Debian 13, including independent stop,
  normal exit, VPN disconnect, and relaunch after cleanup. Record actual
  results; do not infer success from mocked tests alone.

### Audit findings against current main-branch sources

- [ ] `services/split_tunnel_privileged.py` currently stores one top-level
  `scope/level/cgroup_path`; verification and full removal are single-scope.
- [ ] `services/polkit_split_tunnel.py` currently exposes only
  `apply/verify/remove`; client and helper CLI need matching new operations.
- [ ] `services/split_tunnel_runtime.py` currently has one set of mutable
  stop/completion/error fields per runtime instance and performs stale-table
  cleanup before each launch; this must become per-launch/session-aware.
- [ ] `modules/applications.py` currently uses one `launching` flag,
  `active_app_id`, and one stop flag; it cannot represent concurrent apps.
- [ ] `services/split_tunnel_launch_gate.py` is an additional required patch
  omitted from the proposed file list: it holds a non-blocking global lock
  for the entire application lifetime, so a second app is rejected even if
  the helper and UI are changed. Its stop/cleanup path must become per-scope.
- [ ] `services/split_tunnel_session.py` does not yet exist on the inspected
  main branch and must be added.
- [ ] The helper's current full `remove()` refuses to remove rules while its
  scope contains processes. The new per-scope removal semantics must explicitly
  support the user-requested operation “stop VPN routing but keep the app
  running”; full-session teardown and single-scope stop are not interchangeable.
- [ ] No implementation or Debian runtime test is considered complete until
  helper, polkit client/policy/package integration, session, launch gate,
  runtime, UI, and tests are updated together.


### Implementation progress — draft PR #24 (2026-12-29)

Implemented on branch `feature/concurrent-split-tunnel` for review; not merged or released.

- [x] Helper state format v2 with `scopes[]`, v1 single-scope state read compatibility, shared mark/table/priority, and helper CLI operations `add-scope` / `remove-scope`.
- [x] Cross-process helper serialization with `flock`; caller UID is read from `PKEXEC_UID` and checked against the requested cgroup path for mutating operations.
- [x] Scope removal rebuilds the owned output chain transactionally and restores common DNS-marking rules; final-scope removal tears down the shared policy rule and owned nftables table.
- [x] Added `services/split_tunnel_session.py` with independent app records and stop events.
- [x] Launch gate uses per-unit duplicate protection rather than a process-lifetime global launch lock; readiness callback follows independent rule verification.
- [x] Runtime and Applications tab now track per-app launch/active/stop state; already-running and D-Bus-activatable app limitations remain explicit.
- [x] Added helper multi-scope, session lifecycle, and launch-gate readiness tests.
- [x] GitHub Actions Python test matrix passed on Python 3.11 and 3.13 for the final PR head.
- [x] Python checks and the Python 3.11/3.13 test matrix passed on final PR head; transaction/recovery edge cases still require focused review.
- [x] Build the final PR-head Debian binary package in GitHub Actions (workflow `52540101390`; artifact `18152353444`).
- [x] Download and inspect the ZIP and embedded Debian package; package metadata is `adguard-vpn-desktop 0.2.30`, architecture `all`.
- [x] Confirm required concurrent split-tunnel modules and polkit/helper/desktop/help files are present in the package; extracted Python tree passes `compileall`.
- [x] ZIP SHA-256: `ed74198e1ca9ce80a0c6416be9c02729ae4c6eda6bad02aede6f85f9cf36087c`.
- [x] Debian package SHA-256: `1d644c29050bf25d52bb4333209fa60c95e3eb9f0b74f1af1331ff54e51a903f`.
- [x] Version mismatch from the earlier artifact is corrected in this build: Debian package metadata now reports `0.2.30`.
- [ ] Install that package on Debian 13; verify polkit helper installation, ownership, permissions, and actual pkexec behavior.
- [ ] Perform real-host two-application tests, independent stop, normal exit, VPN disconnect, DNS/IPv4/IPv6/UDP/QUIC behavior, and cleanup retry.
- [ ] Only after the above results should this change be considered release-ready.

Draft review: https://github.com/1919013/adguard-vpn-desktop/pull/24


### UI regression reported during 0.2.30 review — Favorites on Connection tab

- [ ] Restore the Favorites server list on the Connection tab; user reports that
  the list has disappeared.
- [ ] Trace whether the regression is in tab construction/layout, server-list
  loading, or persistence; do not assume favorites data was deleted.
- [ ] Verify existing saved favorites are loaded and displayed after application
  restart and package upgrade; adding/removing favorites must remain persistent.
- [ ] Verify the list remains visible at the supported 1366×768 window size and
  does not disappear when the Connection tab is rebuilt or VPN status changes.
- [ ] Add a regression test for favorites loading/rendering where practical and
  record a real Debian 13 GUI check before marking this item complete.
- Code inspection on 2026-12-29: `modules/connection.py` currently builds
  only the server-location combo, status and connect/disconnect controls; no
  favorites widget or favorites loading/rendering path is present in
  `build_connection_tab()`. The location cache is not a substitute for the
  user's favorites list.
- Status: confirmed omission in the PR branch; not yet fixed.


### Applications tab — Telegram launch button disabled

- [ ] Investigate Telegram's installed desktop entry and confirm whether
  `DBusActivatable=true` is the reason the "Запустить через VPN" button is
  disabled.
- [ ] The current UI deliberately disables launch for every D-Bus-activatable
  application and shows the tooltip "D-Bus activation пока не поддерживается";
  this is an implementation limitation, not a generic Telegram-specific error.
- [ ] Improve the UI explanation so the disabled state is clear without relying
  on hover; explain the limitation and avoid implying that selecting the app
  should activate the button.
- [ ] Assess a safe way to launch Telegram directly inside its protected
  systemd scope without handing off to an unsupported D-Bus activation path.
  Do not bypass the restriction unless the process/cgroup ownership and
  routing rules can be verified before the app starts.
- [ ] Test Telegram on Debian 13, including whether an already-running
  Telegram/D-Bus service is reused; record the result.
- Status: reported by user on 2026-12-29; current branch code explicitly
  disables the launch button when `app.dbus_activatable` is true.


### Applications tab — ChatGPT split-tunnel preflight rejects current CLI config

- [ ] Investigate the reported ChatGPT launch error: split tunneling requires
  CLI `Mode: TUN`, `Routing Mode: SCRIPT`, and `Change system DNS: on`.
- [ ] Known prior user diagnostics showed routing mode `AUTO`; if still current,
  this alone explains the rejection because `read_cli_split_tunnel_config()`
  explicitly accepts only `SCRIPT`, even though ordinary whole-system VPN
  operation in `AUTO` may be connected and working.
- [ ] Do not weaken the fail-closed preflight or silently switch routing/DNS
  settings. First inspect actual `adguardvpn-cli config show` output and the
  CLI's supported configuration transitions for the installed version.
- [ ] Improve the error to report each parsed/detected value separately and
  identify the exact mismatch (including unrecognized output fields),
  rather than presenting one generic combined message.
- [ ] Provide a safe, simple UI path to the required TUN + SCRIPT + DNS-on
  configuration, with clear handling of an active VPN session and rollback.
- [ ] Verify ChatGPT launch and DNS/routing safety on Debian 13 after the
  configuration is corrected.
- Status: reported 2026-12-29; source confirms strict preflight parser. Earlier
  user diagnostics recorded `AUTO`; current live configuration not yet
  rechecked.


### UI regression reported during 0.2.30 review — backup list missing in Program tab

- [ ] Investigate the report that the backup list is not visible in the “Программа” tab.
- [x] Confirm the tab contains a backup selector, refresh action, and list-loading call; the selector is populated from `program_manager.list_backups_with_status()`.
- [ ] Check metadata-directory permissions and ownership. The unprivileged GUI reads `/var/lib/adguard-vpn-desktop/program-backups` directly; if it is `root:root` mode `0700`, the GUI cannot enumerate metadata even though privileged backup creation succeeded.
- [ ] Provide a least-privilege listing mechanism: expose validated, non-sensitive backup metadata to the user without making archive contents or restore operations writable/readable by unprivileged users. Do not make the backup directory world-readable or weaken archive protections.
- [ ] Ensure listing errors are visible and distinguish “no backups” from “permission denied”; verify refresh after creating a backup and after restarting the app.
- [ ] Test create/list/restore and permissions on Debian 13 with the actual installed package and pkexec helper.
- Status: reported 2026-12-29. Code inspection confirms list UI exists; likely permissions mismatch, not yet confirmed against the user's current machine. Not fixed.



### DNS tab — DNS providers and provider selector disappeared (2026-12-29)

- [ ] Restore the DNS provider list and the provider-selection control in the
  DNS & Protection tab; the user reports that both have disappeared.
- [ ] Preserve the supported provider choices and their correct IPv4/IPv6
  resolver addresses; do not replace the chooser with a hard-coded AdGuard
  address or a test-only profile list.
- [ ] Trace the regression across tab construction, DNS manager/provider
  definitions, settings persistence, and package contents. Determine whether
  the UI was replaced by an experimental read-only/test-profile workflow.
- [ ] Restore the normal user-facing DNS selection workflow without weakening
  the existing safety protections for NetworkManager, DHCP/RA, active
  connections, rollback, or DNS leak prevention.
- [ ] Ensure the selected provider is displayed, saved persistently, restored
  after restart/upgrade, and applied only through a verified safe operation.
- [ ] Add tests for provider enumeration, selection, persistence, IPv4/IPv6
  values, and safe apply/restore; verify the actual GTK tab on Debian 13 at
  1366×768.
- Code inspection of `modules/dns.py` on branch
  `feature/concurrent-split-tunnel` (2026-12-29): the current tab contains a
  hard-coded “DNS AdGuard: 46.243.231.30, 46.243.231.31” label and actions for
  test NetworkManager profiles. It exposes no provider list or provider
  selector. This confirms the reported UI omission in the inspected branch;
  the cause of the regression and the fate of prior provider settings still
  require tracing.
- Status: confirmed missing in branch source; not fixed. No DNS settings on
  the user's PC have been changed.
