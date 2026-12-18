# ADGuard VPN Desktop

Open-source GTK desktop interface for **AdGuard VPN CLI** on Linux. This is a community GUI wrapper, not the official AdGuard desktop application, and is not affiliated with AdGuard.

**Before every release:** follow the mandatory [release completeness and regression checklist](docs/RELEASE_CHECKLIST.md). A release is blocked until all required tabs and features are implemented and verified.

## Current implementation

- AdGuard VPN CLI connection, disconnection, status and location selection.
- **Program AdGuard** tab: detect the CLI and its version, check updates with the vendor command, update with an automatic pre-update backup, create and list installation backups, and restore a selected version with an automatic rollback point.
- Last-known-good VPN location cache: saved locations appear immediately; refresh runs asynchronously and empty/failed responses never erase the previous list.
- Read-only discovery of network interfaces, IP addresses and NetworkManager device state.
- Applications catalog for Debian and Flatpak desktop entries, case-insensitive prefix search, custom executable paths and persistent selection.
- Per-application **Launch through VPN** action using a gated systemd user scope: the target process is held until routing rules are installed and independently verified.
- Narrow root helper invoked through pkexec and a dedicated polkit action.
- VPN status watcher. If the CLI disconnects or changes TUN interface, the application scope is stopped.
- DNS preflight: the active /etc/resolv.conf must exactly match the AdGuard VPN CLI resolver file, and each resolver address must route through the active TUN.
- nftables guards mark the selected app's sockets and DNS packets to the verified CLI resolver addresses. Marked app traffic and those DNS requests are dropped if their output interface is not the active TUN.
- Debian package metadata and CI package-build workflow.

## Important limitations

- Only **one protected application at a time** is currently supported. Concurrent Chrome and Telegram sessions need a shared routing-session/refcount design.
- D-Bus-activatable applications and already-running instances are refused to avoid forwarding requests to processes outside the protected cgroup.
- Local DNS stub resolvers such as systemd-resolved/dnsmasq are refused until their upstream servers can be verified safely.
- The VPN watcher polls CLI status. If the GUI supervisor remains alive, it terminates the app on disconnect; kernel egress guards remain as the fail-closed backstop if the TUN route disappears.
- The DNS preflight is deliberately strict. If system DNS is not set to the AdGuard VPN CLI resolver addresses and routed through TUN, the app is not launched.
- The package build is exercised in GitHub Actions, but installation and real traffic tests have not yet been performed on Debian 13. Do not treat split tunneling as production-ready until those tests pass.
- The DNS tab still has limited operations restricted to explicitly allowlisted test profiles; it is not general-purpose NetworkManager DNS management.
- Program update, backup and restore currently support the vendor's standard `/opt/adguardvpn_cli` installation only; custom install paths are not yet supported by these operations.
- Real Debian 13 integration tests for the program-management tab, including polkit and archive restoration, remain mandatory before release.

## Third-party project review

The project now documents a review of four existing community implementations and the design decisions taken from them in [docs/COMPONENT_REVIEW.md](docs/COMPONENT_REVIEW.md). In 0.2.5, the adopted implementation is last-known-good location caching, inspired by the location-refresh strategy in the DMS plugin; 0.2.6 adds the Program AdGuard tab with update checks and guarded backup/rollback. No third-party source code, screenshots or icons are copied. The other projects are credited as design references; their licenses and technical suitability are documented in the review.

Reviewed projects:
- [SpazzRabbit/adguardvpn-gui](https://github.com/SpazzRabbit/adguardvpn-gui) — MIT; desktop UI and location-picker design.
- [bernardopg/dms-adguard-vpn-plugin](https://github.com/bernardopg/dms-adguard-vpn-plugin) — MIT; parser/service separation and resilient location refresh.
- [supersunho/docker-adguardvpn-cli](https://github.com/supersunho/docker-adguardvpn-cli) — no repository license declared in inspected metadata; supervisor and kill-switch design reference only.
- [pablo-chitaksa/adguardvpn-cli-gui](https://github.com/pablo-chitaksa/adguardvpn-cli-gui) — GPL-3.0; minimal Tkinter GUI and About disclaimer reference.

## Split-tunneling design constraint

AdGuard VPN CLI provides TUN/SOCKS modes, tunnel routing modes (AUTO, SCRIPT, NONE) and domain exclusions through site-exclusions. Domain exclusions are not a per-process application selector. The process-aware routing in this project is a separate Linux mechanism layered on top of the CLI.

See the [AdGuard VPN for Linux settings documentation](https://adguard-vpn.com/kb/adguard-vpn-for-linux/settings/) and [exclusions documentation](https://adguard-vpn.com/kb/adguard-vpn-for-linux/exclusions/).

## Architecture

- core/: CLI integration and application logic.
- modules/: user-facing features.
- services/: operating-system integration.
- ui/: GTK interface.
- i18n/: translations.
- docs/: documentation.
- tests/: automated tests.

The UI must not execute privileged operating-system commands directly. Privileged operations are restricted to the fixed helper and validated arguments.

## Safety

- Network interface discovery and DNS preflight are read-only.
- DNS firewall guards apply only to the active protected-app session and the resolver addresses verified before launch.
- Existing nftables tables are never adopted or overwritten.
- Helper-owned routing state is stored with restrictive permissions and removed after the protected application exits.
- Never commit credentials, private keys or local DNS snapshots.

## License

The project is intended to use **GPL-3.0-or-later**. See Debian copyright metadata; the canonical full license text should be included before release.

See [README.ru.md](README.ru.md) for Russian.


## VPN connection reliability — follow-up work

A GUI connection hang has been observed and is under investigation. The root
cause is not yet confirmed. One plausible cause is that the CLI starts a
long-lived background process which inherits the GUI worker's captured
stdout/stderr PIPE; the worker can then wait for pipe EOF even after the VPN
has connected. Repeated clicks may also start competing CLI operations.

The planned correction is to use a dedicated non-blocking launcher for the
long-lived connection process, redirect its output to a controlled log (not
an inherited PIPE), close its stdin, handle desktop authorization visibly,
and verify success through separate bounded status polls. Connection, favorite
server, and Program-tab actions must share this lifecycle and reject duplicate
in-flight requests. The CLI 1.8.3 -y/--yes option answers CLI confirmation
questions; it does not bypass sudo/polkit authentication.

This is a documented follow-up, not a claim that the fix is already
implemented or verified. See
[the release checklist](docs/RELEASE_CHECKLIST.md), section 8.


## Debian 13 DNS, DHCP and NetworkManager

The design and safety requirements for DNS management are documented in [NETWORKMANAGER_DHCP_DNS.md](docs/NETWORKMANAGER_DHCP_DNS.md). It covers DHCP-provided gateway DNS, multiple active interfaces, IPv4/IPv6 and NetworkManager. This is research and an implementation requirement, not a claim that general-purpose DNS management is already available. The DNS tab remains limited to test profiles until implementation and real-system verification are complete.

All consulted external sources and concise descriptions are collected in [RESEARCH_SOURCES.md](docs/RESEARCH_SOURCES.md). This is a source-project document and must be excluded from the Debian package.


The DNS tab includes a read-only NetworkManager inventory for active profiles, DHCP and IPv4/IPv6 DNS, per-device DNS, and `/etc/resolv.conf`. It does not modify network state. Temporary DNS writes remain deliberately disabled until a tested runtime-only apply/restore lifecycle is available.
