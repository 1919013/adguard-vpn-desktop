# Research sources: Debian networking, NetworkManager and AdGuard VPN DNS

This file is a project research bibliography. It is intentionally **not included in the Debian installation package**. It records public documentation reviewed for DNS behavior and network-interface management.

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

## Project-specific engineering note

The current GUI DNS helper uses `nmcli device modify` for active Ethernet/Wi-Fi devices, setting explicit DNS servers and `ignore-auto-dns=yes` temporarily. It separately snapshots selected DNS properties from the connection profile. The profile is not intentionally edited.

This design is materially different from AdGuard VPN CLI's `Change system DNS` mechanism. The two mechanisms must not be assumed to coordinate automatically. In particular, if DHCP or the router supplies DNS, the project must prove that the temporary override wins while active and that the original automatically supplied DNS returns correctly after restore, DHCP lease renewal, link reconnect, VPN disconnect, watchdog recovery and reboot.

The existing helper's snapshot currently reads profile DNS fields (`ipv4.dns`, `ipv4.ignore-auto-dns`, `ipv4.dns-priority`, and IPv6 equivalents), not a complete snapshot of the effective live DNS state supplied by DHCP/RA. The helper also does not currently snapshot DNS search domains. Treat DHCP/RA restoration and split-DNS/search-domain preservation as open integration-test requirements, not as verified behavior.

No NetworkManager profile, `/etc/resolv.conf`, DHCP client configuration or system resolver configuration should be permanently changed as part of this research note.


## AdGuard VPN CLI route script (checked 2026-12-24)

- https://adguard-vpn.com/kb/adguard-vpn-for-linux/features/traffic-routing-modes/ — Official AdGuard documentation for AUTO/SCRIPT/NONE routing. It documents the CLI command `adguardvpn-cli config create-route-script`, SCRIPT behavior and sample Linux route rules. The Russian translation currently shows a pluralized command spelling in one place; the English documentation and official CLI README use the singular `create-route-script`, which is the command used by this project.
- https://github.com/AdguardTeam/AdGuardVPNCLI — Official AdGuard VPN CLI README lists `config create-route-script` as the route-script creation command.


## AdGuard VPN for macOS — application and website exclusions (reviewed 2026-12-28)

- https://adguard-vpn.com/kb/adguard-vpn-for-mac/features/exclusions/ — Official macOS VPN Exclusions guide. Describes the default “all except listed” behavior, the alternative “only listed” behavior, app/site lists, popular service categories, browser handling and import/export of lists.
- https://adguard-vpn.com/en/support/vpn_for_mac/app_works_question/app_selective.html — Official step-by-step guide for VPN only in selected Mac applications; explains that the browser must be added explicitly in selective app mode.
- https://adguard-vpn.com/en/support/vpn_for_mac/app_works_question/app_exception.html — Official step-by-step guide for excluding a Mac application from VPN; excluding a browser bypasses VPN for every website opened in that browser.
- https://adguard-vpn.com/kb/general/vpn-modes-exclusions/ — Official explanation of General and Selective modes, independent app and website modes, and the four combinations of app/site routing behavior.
- https://adguard-vpn.com/kb/ru/adguard-vpn-for-mac/ — Russian macOS product guide and overview of exclusions.
- https://adguard-vpn.com/en/versions/mac/release.html — Official macOS release history; documents newer support for adding background/system/command-line executables to exclusions and subnet exclusions.
- https://adguard-vpn.com/en/blog/adguard-vpn-v2-1.html — Product announcement explaining the unified Apps/Websites Exclusions section and selective app mode.

### Linux implementation boundary

These sources describe user-facing semantics and behavior, not an implementation API. macOS uses Apple-specific networking facilities; Linux must implement equivalent semantics with its own process/cgroup, nftables and policy-routing architecture. The project must not claim parity until both modes pass live traffic tests on Debian.


## AdGuard VPN CLI routing scripts (rechecked 2026-12-28)

- https://adguard-vpn.com/kb/adguard-vpn-for-linux/features/traffic-routing-modes/ — Official Linux routing-mode guide (AUTO/SCRIPT/NONE), documents that SCRIPT executes a user-supplied script on tunnel state changes, gives the `create-route-script` command and Linux route examples. It states that the CLI-created script should have proper permissions; the user's mode-0664 file after timeout is therefore evidence that creation may have been interrupted before permission finalization.
- https://adguard-vpn.com/kb/ru/adguard-vpn-for-linux/features/traffic-routing-modes/ — Russian version of the same guide; currently documents plural spelling `create-routes-script` in the command example, so command spelling should remain version-tested.
- https://adguard-vpn.com/kb/adguard-vpn-for-linux/features/vpn-modes/ — Official TUN/SOCKS5 behavior and distinction between transparent packet routing and proxy configuration.


## AdGuard VPN for macOS — GitHub Releases channel (checked 2026-12-28)

- https://github.com/AdguardTeam/AdGuardVPNForMac/releases — official AdGuardTeam GitHub Releases page. The release entries provide three download paths: standalone stable/release channel, TestFlight beta, and standalone beta channel. This is an additional release/distribution channel for the standalone macOS product, not evidence of a third independent networking architecture or product edition.
- The official release page identifies the project as closed-source and says GitHub is used as a public issue tracker and to show development progress. Release notes are nevertheless useful primary evidence of shipped user-facing behavior.
- Release 2.11 (7 Dec 2026) describes independent app/site exclusions, pagination of long exclusion lists (50 domains per page), protected settings, and shared-core stability work. Releases 2.11.1/2.11.2 add security/stability fixes. Treat these as product UX and maintenance references; do not copy macOS implementation details into Linux.
- Older release notes (2.9.1) should be reviewed for adding system/background/command-line executables to app exclusions before finalizing the Linux app-catalog requirements.

### Distribution terminology

The official product documentation distinguishes the Mac App Store edition from the standalone edition. The GitHub Releases page is a third practical way to obtain builds, including the standalone beta; it is not a third separately engineered edition. Keep these distinctions explicit in future research and user-facing explanations.
