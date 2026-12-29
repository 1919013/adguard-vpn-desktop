# ADGuard VPN Desktop

Open-source GTK desktop wrapper for **AdGuard VPN CLI** on Linux. This is a community project, not the official AdGuard desktop application, and is not affiliated with AdGuard.

**Before every release:** follow the [release completeness and regression checklist](docs/RELEASE_CHECKLIST.md). A green CI build does not prove that the application works safely on a real Debian system.

## Implemented in development branch 0.2.31

- AdGuard VPN CLI connection, disconnection, status and location selection, including safe server switching with disconnect confirmation, one shared lifecycle lock and verification of the actual selected location.
- Last-known-good location cache and persistent per-user Favorites: saved servers appear immediately, survive restart/reboot, and remain visible when the live server list is unavailable; favorites missing from the last successful list are labeled.
- Program AdGuard tab: CLI detection, version, build ID and calculated SHA-256 of the executable, update checks, update with pre-update backup, installation backup/list/restore with rollback point, and VPN connect/disconnect via CLI.
- Read-only discovery of network interfaces, IP addresses and NetworkManager device state.
- Debian/Flatpak application catalog, search, custom executable paths and simultaneous protected launch of several applications. The Applications tab now keeps AUTO, DNS ON/OFF and a one-confirmation SCRIPT preparation action together; it disconnects VPN if needed, creates the official route script when absent, restores wrapper-owned temporary DNS, enables Change system DNS and switches to SCRIPT. The AUTO button on the same page also disconnects automatically before restoring whole-system routing. The user reconnects VPN afterward.
- DNS & Protection tab: provider/mode selection, temporary NetworkManager DNS, restoration and diagnostics; explicit confirmed CLI Change system DNS ON/OFF controls with restore-before-ON sequencing and read-back verification.
- Plain-DNS provider catalog: AdGuard DNS (default/non-filtering/family), Google Public DNS, Cloudflare (standard/security/family), Quad9 (security/unsecured), and OpenDNS.
- Fixed privileged helper and polkit authorization; original DNS settings are stored in a root-owned mode-0600 state file. Saved NetworkManager profiles are not modified.
- Temporary nftables guard drops classic UDP/TCP DNS port 53 outside loopback and the active VPN TUN; a watchdog monitors VPN state and retries restoration.
- “About AdG GUI” tab with project purpose, version, license and author attribution.
- Every tab now has a short purpose description below its heading; long tab labels wrap to two lines to keep navigation compact.
- Dedicated Language tab persists the choice; Russian is complete, while the English translation is currently partial (tab names and purpose descriptions).
- Applications tab integrates native AdGuard VPN CLI site exclusions for exact domains and wildcard domain zones in the General exclusion list; it does not change the active VPN mode automatically.
- Settings tab with three persisted options: check VPN status at startup, refresh VPN locations at startup, and keep the last-known-good location cache. Save, reset-to-defaults and save-and-restart controls are provided.
- User settings are stored under ~/.config/adguard-vpn-desktop/settings.json with restrictive directory/file permissions.
- In-app help and browser-openable HTML documentation, including the author attribution and feature limitations.
- Work-area-aware window sizing and scrollable tab pages.
- Debian/Cinnamon menu launcher uses the installed /usr/bin/adguard-vpn-desktop wrapper with Terminal=false; no interactive terminal is required.
- Package upgrade safely migrates the known legacy per-user Terminal=true Cinnamon launcher to a `.legacy.bak` backup without overwriting unrelated entries.

## Limitations and release status

- Version 0.2.26 fixes backup listing by routing metadata reads through a dedicated read-only privileged helper. Only validated IDs, versions, timestamps and archive availability are returned; archive contents remain root-only. Manual create/list/restore testing is still required on Debian 13.
- Version 0.2.26 adds a compact Applications tab layout: 9 pt typography, reduced control/row spacing, collapsed domain exclusions by default and a smaller diagnostics viewport. Verify actual row count, readability, mouse-wheel scrolling and smaller-window behavior on Debian 13/Cinnamon before acceptance.
- Version 0.2.31 is an **integration preview** based on the 0.2.29 feature line. Python 3.11/3.13 CI passes 255 unit tests. The Debian package build and real Debian 13/Cinnamon acceptance remain open for concurrent traffic, cleanup retry, DNS/DHCP restoration, server switching, Polkit and desktop authorization.
- The Applications tab supports several different protected applications at the same time. Each gets its own systemd scope/cgroup, while all apps share one helper-owned nftables table, packet mark, policy-routing rule and root-owned state file. Adding or stopping one app rebuilds the shared output chain without removing other active scopes; the shared objects are removed only after the last app exits. A second instance of the same app, D-Bus activation and already-running instances are still refused. Multi-app live traffic and cleanup retry require Debian 13/Cinnamon acceptance.
- Program update/backup/restore support the standard /opt/adguardvpn_cli installation only. User settings and credentials are not included in installation backups.
- DNS apply requires a confirmed active VPN TUN and CLI `Change system DNS: off`; if the CLI setting is on or cannot be read, the GUI refuses to compete for system-DNS ownership. Resolver routes and DNS responses are checked before applying; failure triggers rollback.
- Mullvad is not listed: its published resolver IP endpoints are intended for DoH/DoT, while encrypted DNS transport is not implemented here.
- The DNS firewall protects only classic UDP/TCP port 53. It does not detect or block DoH, DoT, DoQ, browser secure DNS, or arbitrary encrypted DNS channels. It is not a complete DNS leak test.
- DNS recovery still needs real testing with DHCP-provided DNS, Ethernet and Wi-Fi separately and together, IPv4/IPv6, VPN loss, CLI crash, watchdog restart and reboot.
- English translation is incomplete: only navigation and tab-purpose descriptions are currently translated.
- Domain exclusions use the AdGuard VPN CLI General exclusion list; General mode must be active for bypass behavior. Wildcard acceptance for `.ru` and `.рф` must be confirmed on the installed CLI v1.9.3.
- Per-application routing requires TUN, CLI SCRIPT and `Change system DNS: on`. The Applications tab now offers confirmed AUTO/SCRIPT controls; switching requires VPN disconnected and an existing executable route script. The DNS tab offers confirmed CLI DNS ON/OFF controls and restores temporary NetworkManager DNS before transferring ownership to CLI. The two workflows remain mutually exclusive.
- Split tunneling, GTK behavior on small displays, polkit, backup/restore and package install/upgrade/purge require real Debian 13 tests.

## Third-party project review

The project documents the review of four community implementations and the design decisions taken from them in docs/COMPONENT_REVIEW.md. No third-party source code, screenshots or icons are copied.

- SpazzRabbit/adguardvpn-gui — MIT; desktop UI and location-picker reference: https://github.com/SpazzRabbit/adguardvpn-gui
- bernardopg/dms-adguard-vpn-plugin — MIT; parser/service separation and resilient location refresh: https://github.com/bernardopg/dms-adguard-vpn-plugin
- supersunho/docker-adguardvpn-cli — no license declared in inspected metadata; architecture reference only: https://github.com/supersunho/docker-adguardvpn-cli
- pablo-chitaksa/adguardvpn-cli-gui — GPL-3.0; simple GUI and About disclaimer reference: https://github.com/pablo-chitaksa/adguardvpn-cli-gui

## Architecture

- core/: CLI integration and application logic.
- modules/: user-facing features.
- services/: operating-system integration.
- ui/: GTK interface.
- i18n/: translations.
- docs/: documentation.
- tests/: automated tests.

Privileged operations are restricted to fixed helpers and validated arguments.

## License and attribution

GPL-3.0-or-later. The full license text is included in [LICENSE](LICENSE).

idea: Karpushin Viktor — https://t.me/Karpuschin

See [README.ru.md](README.ru.md) for Russian.

## VPN connection and server switching (0.2.17)

The Connection tab, favorite-server action and Program tab now use one shared
VPN lifecycle. The long-lived CLI connect process is launched without an
inherited stdout/stderr PIPE; output is redirected to a private user log and
stdin is closed. The GUI confirms connection through separate bounded status
checks rather than waiting for the background process to exit. Repeated
connect/disconnect actions are gated across both tabs. A new connect is refused
when CLI status is unavailable or ambiguous; the app never assumes that an
unknown state means disconnected.

If sudo authentication is required, the CLI receives a GTK askpass helper
through SUDO_ASKPASS so a graphical password prompt can be shown from the
desktop session. The password is not saved or written to the connection log.
The CLI -y/--yes option answers CLI confirmation questions; it does not bypass
sudo authentication.

This implementation still requires manual acceptance on Debian 13/Cinnamon,
including fresh and cached authorization, cancellation, wrong password,
disconnect/reconnect, backend timeout and repeated clicks. The earlier hang's
precise root cause has not been conclusively proven. See section 8 of the
[release checklist](docs/RELEASE_CHECKLIST.md).

## DNS integration diagnostics (0.2.17)

The CLI's `Change system DNS` option, the GUI's temporary NetworkManager DNS
feature, and the VPN TUN interface are separate mechanisms. The DNS tab's
provider selection changes only active physical Ethernet/Wi-Fi devices managed
by NetworkManager; the TUN interface is used to route the selected resolver
traffic through the VPN. Saved NetworkManager profiles are not edited.

The new read-only diagnostic reports whether systemd-resolved is active, how
`/etc/resolv.conf` is managed, current NetworkManager DNS values, and the
relevant AdGuard VPN CLI configuration/status. It does not restart services,
change resolver settings, or replace `/etc/resolv.conf`.

AdGuard's CLI developer has explained in
[issue #99](https://github.com/AdguardTeam/AdGuardVPNCLI/issues/99) that the
system DNS setting is supported in a systemd environment and that a public
system resolver may still be redirected by the CLI. Therefore the CLI warning
alone is not proof of a DNS leak; actual DNS traffic still requires testing. This upstream note concerns public resolvers and does not establish behavior for a private/local LAN DNS server; the GUI diagnostic identifies non-public resolver addresses.


Networking and DNS research sources are collected in [docs/REFERENCE_SOURCES.md](docs/REFERENCE_SOURCES.md); the DHCP/RA and NetworkManager DNS design notes are in [docs/dns.md](docs/dns.md). The reference bibliography is intentionally not included in the Debian installation package.


## 0.2.19 development fixes

- Parse ANSI-formatted AdGuard VPN CLI status before detecting the current server, so a connected session can enter the normal safe server-switch sequence.
- Enforce one system-DNS owner: GUI DNS changes are refused when CLI `Change system DNS` is on or cannot be verified. The CLI setting is never changed automatically.
- During restore, remove the temporary VPN-only DNS firewall guard after NetworkManager has successfully reapplied the original active connection and its UUID has been verified. Resolver health is then reported separately; a failing resolver probe no longer keeps a rule that can block private DHCP/router DNS on the physical network.
- Keep watchdog recovery state when NetworkManager reapply or removal of the project's firewall table fails.
- Raise the desktop sudo askpass dialog above the main window and focus the password field. The system Polkit dialog and sudo askpass remain distinct authorization mechanisms.

This branch still requires CI plus manual Debian 13/Cinnamon acceptance. In particular,
test the actual router DNS `192.168.17.3`, DHCP/RA renewal, VPN resource access,
server switching, and both password dialogs before calling the fixes accepted.


## DNS watchdog correction in 0.2.21

The watchdog now uses a tri-state VPN probe: connected, explicitly disconnected,
or unknown. Only a confirmed disconnect or a changed TUN triggers restoration.
CLI timeouts, non-zero exits and unrecognized output retain the runtime state and
DNS guard for retry. A normal flock collision with a GUI DNS operation is treated
as contention, not as a damaged lock file. See [DNS design](docs/dns.md),
[troubleshooting](docs/troubleshooting.md), and the
[release checklist](docs/RELEASE_CHECKLIST.md).

This is still a preview pending live Debian 13/Cinnamon verification, including
repeat apply/status cycles, transient CLI failures, disconnect/TUN-change recovery,
concurrent operations, router DNS and search-domain restoration.
