# Research sources: Debian networking, NetworkManager and AdGuard VPN DNS

This file is a project research bibliography. It is intentionally **not included in the Debian installation package**. It records public documentation reviewed for DNS behavior, network-interface management, macOS app-exclusion semantics and Linux split-tunneling engineering.

## Debian networking and DNS

- https://www.debian.org/doc/manuals/debian-reference/ch05 — Debian Reference, chapter 5: explains hostname resolution through NSS and `/etc/resolv.conf`, desktop NetworkManager usage, and the distinction between NetworkManager and legacy `ifupdown` / `/etc/network/interfaces`.
- https://wiki.debian.org/resolv.conf — Debian Wiki: explains that NetworkManager normally manages `/etc/resolv.conf`, including when DHCP client settings exist, and documents how DHCP-provided DNS and manually configured DNS can be controlled in a NetworkManager connection profile.
- https://wiki.debian.org/NetworkConfiguration — Debian Wiki: describes interface naming, DHCP-based interface setup, and the different configuration paths used by NetworkManager and ifupdown.
- https://www.debian.org/doc/manuals/debian-handbook/sect.network-config.en.html — Debian Administrator's Handbook, section 8.2: describes desktop NetworkManager connections, DHCP-based Ethernet setup, and the relationship with `/etc/network/interfaces`.
- https://www.debian.org/releases/trixie/releasenotes — Debian 13 (trixie) Release Notes: notes that `systemd-resolved` is a separate package in Debian 13 and is not the default resolver unless the system is configured to use it.

## NetworkManager behavior

- https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/NetworkManager.conf.html — NetworkManager configuration reference: documents DNS processing modes (`default`, `dnsmasq`, `systemd-resolved`, `none`) and how NetworkManager publishes DNS from active connections to the system resolver.
- https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nmcli.html — `nmcli` reference: distinguishes persistent connection-profile changes from `nmcli device modify`, which changes the currently active device configuration temporarily and does not save those changes in the profile; documents `device reapply`.
- https://networkmanager.pages.freedesktop.org/NetworkManager/NetworkManager/nm-settings-nmcli.html — NetworkManager connection-settings reference: documents `ipv4.ignore-auto-dns` and `ipv6.ignore-auto-dns`; when enabled for automatic addressing, DNS servers and search domains supplied automatically (for example by DHCP) are ignored in favor of explicitly configured values.
- https://manpages.debian.org/trixie/network-manager/nm-settings.5 — Debian trixie manual for NetworkManager settings: describes `ignore-auto-dns` for automatically configured IPv4/IPv6 connections.
- https://manpages.debian.org/trixie/network-manager/nmcli.1.en.html — Debian trixie `nmcli` manual: documents temporary active-device modifications and the `device reapply` operation.

## AdGuard VPN CLI

- https://adguard-vpn.com/kb/en/adguard-vpn-for-linux/features/dns-settings/ — Official AdGuard VPN for Linux DNS settings: documents `config set-dns` and `config set-change-system-dns on/off`; notes that turning system DNS changes off leaves system DNS unchanged and DNS requests may bypass the VPN tunnel, and that these commands are inactive in SOCKS5 mode.
- https://github.com/AdguardTeam/AdGuardVPNCLI/issues/99 — AdGuard VPN CLI issue #99: developer discussion about system DNS setup on Linux/systemd and behavior when a public system resolver is configured. This discussion must not be generalized to private LAN resolvers without testing.
- https://adguard-vpn.com/kb/en/adguard-vpn-for-linux/features/vpn-modes/ — Official AdGuard VPN Linux TUN/SOCKS5 documentation: explains that TUN creates a virtual Layer-3 interface and changes routing, while SOCKS5 does not change system routes or DNS by itself.
- https://adguard-vpn.com/kb/adguard-vpn-for-linux/features/traffic-routing-modes/ — Official Linux routing-mode guide (AUTO/SCRIPT/NONE), documents SCRIPT route scripts and the `create-route-script` command.

## AdGuard VPN for macOS — application and website exclusions

- https://adguard-vpn.com/kb/adguard-vpn-for-mac/features/exclusions/ — Official macOS VPN Exclusions guide. Describes the default “all except listed” behavior, the alternative “only listed” behavior, app/site lists, popular service categories, browser handling and import/export of lists.
- https://adguard-vpn.com/en/support/vpn_for_mac/app_works_question/app_selective.html — Official step-by-step guide for VPN only in selected Mac applications; explains that the browser must be added explicitly in selective app mode.
- https://adguard-vpn.com/en/support/vpn_for_mac/app_works_question/app_exception.html — Official step-by-step guide for excluding a Mac application from VPN; excluding a browser bypasses every site opened in that browser.
- https://adguard-vpn.com/kb/general/vpn-modes-exclusions/ — Official explanation of General and Selective modes, independent app and website modes, and the four combinations of app/site routing behavior.
- https://github.com/AdguardTeam/AdGuardVPNForMac/releases — Official macOS release history. Release notes are product UX/behavior evidence, not source code or a Linux implementation API.
- https://github.com/AdguardTeam/AdGuardVPNForMac/releases/tag/v2.11.3 — The GitHub release published 2026-12-28 exposes the official `AdGuardVPN-2.11.3.dmg` asset (SHA-256 `171e44d26a1bc961617642f40ae85a530507dbcd0f9f489bbb64ed30a1892703`). Its release text also links the standalone release channel, TestFlight beta and standalone beta. This is a third official download location alongside the website and Mac App Store, but the DMG is the standalone macOS build—not evidence of a third independent feature edition. The repository README explicitly says the app is closed-source and GitHub is used as a public bug tracker.

## Third-party Linux split-tunneling research (reviewed 2026-12-28)

- https://github.com/dannyota/byway — MIT-licensed per-app VPN bypass prototype. Reviewed cgroup-v2 process placement, nftables packet marking, fwmark policy routing, proc-connector exec monitoring, startup scan, periodic reconciliation, route monitoring and cleanup. Its main direction is bypassing VPN for configured apps; its process-monitor/recovery patterns are useful references.
- https://github.com/dannyota/byway/blob/master/procmon.go — proc-connector exec events and initial process scan to close the subscribe/scan race; includes recovery scans after event-buffer overflow.
- https://github.com/dannyota/byway/blob/master/reconcile.go — periodic verification/reconciliation of cgroup, nftables and policy-routing state after external changes.
- https://github.com/kvunoff/whoisthat — MIT-licensed Linux VPN client with cgroup-v2 application include/exclude routing, transient systemd scopes, policy routing, and a separate DNS treatment for each split mode. Its documentation is especially useful for the distinction between routing selected apps into TUN and bypassing TUN for selected apps; it also documents that a system DNS proxy outside the app cgroup is not automatically protected by per-app routing.
- https://docs.tuqise.com/usage/split-tunnel — WhoisThat split-tunneling guide: documents include/exclude semantics, systemd scope launch, DNS limitations, and fail-safe behavior.
- https://docs.tuqise.com/architecture/networking — WhoisThat kernel networking: documents cgroup-v2 nftables matching, fwmark policy routing, route re-application on reconnect, and the use of an explicit unreachable IPv6 default when no physical IPv6 gateway exists.
- https://github.com/amnezia-vpn/amnezia-client/pull/2560 — Amnezia VPN Linux cgroup-based per-app split-tunneling draft (open, unmerged; the PR's fork and upstream repository metadata report GPL-3.0). The patch uses cgroup-v2/iptables packet marking, fwmark policy routing and MASQUERADE to bypass the VPN for selected processes. Its implementation scans `/proc` every two seconds and moves matching already-running PIDs into a cgroup; that post-launch discovery has an initial-packet race, so this project deliberately keeps launch-time scope placement instead. The draft also contains fixed routing-table/mark assumptions and shell-based rule management, which are not copied. Treat it as architectural evidence, not a verified release implementation.
- https://github.com/brokechubb/wgsplit — GPL-2.0 WireGuard split-tunneling manager. Reviewed its privileged-daemon/Unix-socket architecture and inclusive/exclusive policy model. Its code is not copied: GPL-2.0-only code must not be combined with this GPL-3.0-or-later project without compatible relicensing.

### Application to this project

For “VPN only for selected apps”, retain launch-time isolation in a dedicated systemd user scope: child processes inherit the cgroup, nftables marks only that cgroup's sockets, and fwmark policy routing sends those packets to the dynamically discovered AdGuard VPN route table. This avoids the first-packet race of discovering and moving an already-running process. The proc-connector pattern is more relevant to the inverse “VPN for all except selected apps” policy and future support for pre-existing processes.

Adopt reliability concepts, not fixed configuration: subscribe-then-scan discovery where monitoring is needed; recovery scans after event loss; periodic reconciliation of project-owned nftables and routing objects; route-change monitoring; strict ownership checks; and teardown/recovery tests. Do not hardcode byway's interface, table or mark values. No third-party daemon or runtime dependency is added; the official AdGuard VPN CLI remains the transport.

## Project-specific engineering note

The current GUI DNS helper uses `nmcli device modify` for active Ethernet/Wi-Fi devices, setting explicit DNS servers and `ignore-auto-dns=yes` temporarily. It separately snapshots selected DNS properties from the connection profile. The profile is not intentionally edited.

This design is materially different from AdGuard VPN CLI's `Change system DNS` mechanism. The two mechanisms must not be assumed to coordinate automatically. In particular, if DHCP or the router supplies DNS, the project must prove that the temporary override wins while active and that the original automatically supplied DNS returns correctly after restore, DHCP lease renewal, link reconnect, VPN disconnect, watchdog recovery and reboot.

The existing helper's snapshot currently reads profile DNS fields (`ipv4.dns`, `ipv4.ignore-auto-dns`, `ipv4.dns-priority`, and IPv6 equivalents), not a complete snapshot of the effective live DNS state supplied by DHCP/RA. The helper also does not currently snapshot DNS search domains. Treat DHCP/RA restoration and split-DNS/search-domain preservation as open integration-test requirements, not as verified behavior.

No NetworkManager profile, `/etc/resolv.conf`, DHCP client configuration or system resolver configuration should be permanently changed as part of this research note.
