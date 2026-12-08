# Architecture

## Application layers

- `core/` — bounded command execution and AdGuard VPN CLI adapters/parsers.
- `modules/` — GTK feature tabs and their controllers.
- `services/` — Linux integration: location cache, preferences, desktop catalog,
  NetworkManager DNS, routing inspection/planning, Polkit clients, privileged
  helpers, process launch gate and VPN watcher.
- `ui/` — GTK window, notebook registration, dialogs and styles.
- `data/polkit-1/actions/` — narrowly scoped Polkit action declarations.
- `tools/` — installed command entry points for the GUI and privileged helpers.
- `systemd/` — DNS recovery monitor unit.
- `docs/` — user/developer documentation and release gates.
- `tests/` — unit tests for parsers, planners, helpers, cache and controllers.

## Privilege boundary

The GTK process does not run arbitrary privileged shell commands. Operations
that change NetworkManager runtime DNS, process routing or the installed CLI
program files use fixed helper entry points via `pkexec`/Polkit. Helpers validate
operation names and arguments, maintain narrowly scoped state and avoid
overwriting unrelated NetworkManager connections, nftables tables or ip rules.

## Runtime workflows

- Connection tab talks to the vendor CLI and retains a last-known-good location
  cache, refreshing asynchronously.
- Applications tab uses a gated systemd user scope. The application process is
  held until TUN, routes and DNS are checked, helper-owned routing objects are
  applied and independently verified. A VPN watcher cancels the launch if the
  tunnel is lost or changes.
- DNS tab has a temporary runtime override workflow for active physical
  NetworkManager devices plus a separate allowlisted test-profile workflow.
- Program tab manages only the vendor CLI installation, not this GTK wrapper.
  Backups exclude user credentials and VPN configuration; restore requires the
  VPN disconnected and creates a rollback point.
- Settings currently persists only the GUI's disconnect-confirmation preference.
- Network Interfaces is read-only; its device checkboxes are informational.

## Verification boundary

Unit tests and CI package builds do not prove runtime behavior on every Linux
desktop. Polkit, NetworkManager reapply, VPN-loss recovery, systemd scopes,
nftables cgroup matching, IPv4/IPv6 routing and Flatpak behavior require
integration tests on the target Debian release.
