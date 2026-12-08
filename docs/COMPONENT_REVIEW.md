# Review of existing AdGuard VPN GUI projects

Reviewed on 2026-12-07. This is a design and implementation review, not a claim
that the projects are affiliated with ADGuard VPN Desktop.

## Findings and decisions

### 1. SpazzRabbit/adguardvpn-gui — MIT

Repository: https://github.com/SpazzRabbit/adguardvpn-gui

The strongest desktop-GUI reference. Its About screen and broader UI demonstrate
a clear product identity, explicit connection states, a location picker with
search/favorites, settings grouped by CLI capability, tray integration and
localization. Its architecture separates CLI adapters, parsers, state, services
and widgets.

**Adopt as design guidance:** explicit connection lifecycle states; a searchable
location selector; favorites; an About page that clearly says this is an
unofficial wrapper; keep GUI preferences separate from CLI-owned VPN settings.

**Do not copy wholesale:** it is a PySide6/Qt application while this project is
GTK 3. Porting its widget code would add an unnecessary toolkit dependency.
No source code or screenshot assets are copied in this release.

### 2. bernardopg/dms-adguard-vpn-plugin — MIT

Repository: https://github.com/bernardopg/dms-adguard-vpn-plugin

A mature plugin with useful operational patterns: pure CLI-output parsers,
separate service/state/UI layers, bounded status polling, much slower location
refresh, exponential backoff after failed location refreshes, and retention of
the last successful location list. It also documents idempotent connect actions
to avoid needless tunnel restarts.

**Adopted in this release:** last-known-good VPN location caching. A failed,
empty, or malformed refresh does not erase the previous usable list. Cache
writes use atomic replacement and restrictive file permissions.

**Design guidance for later work:** separate pure parsers from GTK widgets;
use bounded backoff for repeatedly failing CLI calls; make same-target connect
operations idempotent where the CLI semantics permit it.

### 3. supersunho/docker-adguardvpn-cli — no declared repository license found

Repository: https://github.com/supersunho/docker-adguardvpn-cli

This is a container supervisor, not a desktop GUI. Its valuable ideas are
explicit kill-switch states, leak tolerance policy, pre/post-VPN IP comparison,
bounded retries, health checks and separation of detection from side effects.

**Adopt as design guidance only:** explicit protection states and independent
verification. The container's process-termination policy is not suitable for a
desktop session, and its scripts are not copied. No repository license was
declared in the inspected repository metadata; therefore no code is reused.

### 4. pablo-chitaksa/adguardvpn-cli-gui — GPL-3.0

Repository: https://github.com/pablo-chitaksa/adguardvpn-cli-gui

A small Tkinter proof of concept. It demonstrates a minimal connect/disconnect
flow and a basic About disclaimer. However, it synchronously reads locations
and runs commands from the UI path, assumes fixed rows in CLI output, and
contains fragile status/error handling.

**Decision:** retain the idea of a visible About/disclaimer section, but do not
reuse its implementation. The current GTK project already has asynchronous
command execution and should preserve that architecture.

## Implemented in ADGuard VPN Desktop 0.2.5

- Added a last-known-good location cache under the user's XDG state directory.
- Existing cached locations are available immediately while a fresh CLI list is
  loaded asynchronously.
- Empty, invalid, failed or timed-out refreshes do not overwrite the cache.
- Cache data is validated, written atomically and stored with mode 0600; the
  containing directory is restricted to mode 0700 where supported.
- Added tests for round-tripping, invalid snapshots, corrupt data and file
  permissions.

No third-party source code, screenshots, icons or other assets are copied by
this change. The projects above are credited as references and inspiration.

## Follow-up UI direction

The 0.2.7 interface includes an Info tab with version, project authorship,
repository link, license and an explicit unofficial-wrapper disclaimer.
Remaining UI ideas for later iterations include a favorites filter, a compact
searchable location picker, tray integration and richer connection-state
indicators. These are recommendations, not features claimed as implemented.
