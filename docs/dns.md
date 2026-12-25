# DNS and protection

## Three separate DNS mechanisms

The project must keep these mechanisms distinct:

1. **AdGuard VPN CLI system DNS** — the official CLI has its own upstream setting (`config set-dns <address>`) and the `Change system DNS` switch (`config set-change-system-dns on|off`). AdGuard documents that with the switch off, system DNS remains unchanged and DNS requests may bypass the VPN tunnel. These are CLI-owned settings.
2. **ADGuard VPN Desktop temporary DNS** — the GUI's DNS tab currently uses NetworkManager to apply a temporary DNS choice to active physical Ethernet/Wi-Fi devices. It does not intentionally edit the persistent connection profiles.
3. **VPN TUN** — a virtual interface used to route VPN traffic. It is not the physical network interface and is not the source of the router/DHCP DNS configuration.

Do not assume the CLI system-DNS mechanism and the GUI NetworkManager mechanism automatically coordinate. There must be one clearly defined DNS owner during a session, or an explicitly tested integration that prevents one component overwriting the other's settings.

## How Debian obtains DNS

On a typical Debian desktop, NetworkManager manages Ethernet and Wi-Fi connections. An active connection may receive DNS servers and search domains automatically from DHCP (IPv4), DHCPv6, or router advertisements (IPv6). The router itself may be advertised as the DNS server (for example, a private LAN address).

NetworkManager normally combines DNS information from active connections and publishes it through the configured DNS backend. Depending on the system, that may update `/etc/resolv.conf`, feed `systemd-resolved`, or use another configured DNS plugin. Debian 13 does not install or enable `systemd-resolved` as the default resolver on every system.

For an automatically configured connection, NetworkManager's `ipv4.ignore-auto-dns` / `ipv6.ignore-auto-dns` controls whether automatically received DNS servers and search domains are ignored. When enabled, only explicitly configured DNS values are used for that family. This setting must not be changed persistently without an explicit user-approved design.

## Current GUI implementation and DHCP caveat

The privileged helper currently:

- discovers active Ethernet/Wi-Fi devices dynamically;
- records the active device name, type and connection UUID; it no longer snapshots profile DNS addresses as a restoration recipe;
- uses `nmcli device modify` to temporarily set the chosen DNS servers on the active device and set `ignore-auto-dns=yes` for IPv4/IPv6;
- verifies the active device DNS and system name resolution;
- keeps a root-owned rollback state and watchdog;
- restores each still-matching active connection with `nmcli device reapply`, asking NetworkManager to reapply the current active profile and its current DHCP/RA-derived state instead of replaying old DNS IP addresses;
- after successful reapply and connection-UUID verification, removes the temporary VPN-only DNS egress guard and clears the recovery state; it then checks system name resolution separately and reports a warning if the restored resolver is still unavailable. A failed reapply or failed guard removal retains state for watchdog retry.

NetworkManager documents `nmcli device modify` as a temporary change to the active device configuration, not saved in the persistent profile. It documents `nmcli device reapply` as an attempt to apply the active connection's current configuration to the device. This is the selected restoration mechanism: it avoids restoring stale DNS addresses captured before a DHCP lease renewal. The helper matches the original active connection UUID again after reapply and does not apply the old state to a replacement connection.

**Remaining integration risk:** command-level and mocked tests cannot prove the behavior of every NetworkManager version, DHCP client, DHCPv6/RA source or resolver backend. The actual Debian 13 tests below remain mandatory, especially lease renewal and changed router DNS while the temporary override is active. Search domains and routing domains must also be checked in the effective resolver state on the target system.

A router/DHCP DNS address such as `192.168.x.x` is a private resolver on the local network. It is not equivalent to a public resolver such as a public DNS provider. Do not infer its behavior from AdGuard's note about public system resolvers.

## Required safe behavior

- Keep the persistent NetworkManager connection profile unchanged unless the user explicitly approves a separate persistent configuration feature.
- Record the active connection identity (UUID) and restore through NetworkManager's current active profile; do not replay stale DNS addresses captured before DHCP/RA renewal.
- During the temporary override, ignore automatic DNS only for the active session/family where the selected DNS override is actually applied. Preserve address, gateway, routes, DHCP operation, IPv6 SLAAC/DHCPv6 and connection identity.
- On restore, run `nmcli device reapply` for the same active connection UUID. Once the original NetworkManager configuration is restored and the project's guard is removed, clear the recovery state; run the resolver health probe separately. A resolver warning must not leave the VPN-only guard blocking a private router/DHCP DNS server. If reapply or guard removal fails, retain recovery state and retry through the watchdog.
- Handle DHCP lease renewal, router DNS changes, Wi-Fi roam, Ethernet/Wi-Fi activation/deactivation, device disappearance, profile replacement, VPN disconnect, CLI crash, watchdog restart and reboot.
- If the original connection is disconnected or replaced, do not apply stale settings to a different connection that happens to reuse the same interface name. Reconcile by connection UUID and current device identity.
- Keep the DNS egress guard active until DNS restoration is verified. If restoration fails, report it and keep recovery state for the watchdog; do not silently remove protection.
- Do not modify `/etc/resolv.conf`, `/etc/NetworkManager/conf.d`, `/etc/network/interfaces`, DHCP client configuration, or persistent NetworkManager profiles as an implicit side effect.
- Verify IPv4 and IPv6 independently. Do not report DNS protection as complete merely because one family resolves successfully.
- Distinguish classic DNS (UDP/TCP 53) from DoH, DoT and DoQ; the current port-53 guard does not cover encrypted DNS transports.

## Required Debian 13 integration tests

1. DHCPv4 supplies the router's private DNS address; apply GUI DNS, renew DHCP lease while active, restore with `nmcli device reapply`, and verify the current router DNS returns.
2. DHCPv4 supplies a DNS address that changes during lease renewal; verify the new lease DNS, not the pre-override snapshot, is active after restore.
3. DHCPv6 and IPv6 router advertisements supply DNS; verify current DNS and search/routing domains after reapply on restore.
4. Static DNS configured in a NetworkManager profile; verify exact preservation.
5. Two active physical connections (Ethernet and Wi-Fi) with different DNS sources; verify both and their independent restoration.
6. One physical interface disconnected/reconnected or Wi-Fi roamed while the temporary DNS is active.
7. VPN disconnect, CLI crash, watchdog restart, application crash and system reboot.
8. Verify effective resolver state and actual DNS packets with packet capture; test IPv4 and IPv6 separately.
9. Test with `systemd-resolved` absent, active with stub `/etc/resolv.conf`, and NetworkManager's default resolver integration where available.
10. Test the GUI DNS feature with AdGuard CLI `Change system DNS` on and off; establish and document a single-owner policy and ensure there is no race or last-writer-wins failure.

## References

See [REFERENCE_SOURCES.md](REFERENCE_SOURCES.md) for the Debian, NetworkManager and AdGuard documentation reviewed for this design.


## DNS ownership rule and resolver recovery (0.2.19)

The GUI must not compete with the official CLI for ownership of system DNS.
Before applying a GUI-selected provider, the controller reads `adguardvpn-cli config show`
and requires `Change system DNS: off`. If the setting is on, missing, or cannot
be read, the GUI refuses to modify NetworkManager.

The DNS & Protection tab provides explicit, confirmed buttons for
`adguardvpn-cli config set-change-system-dns off|on`. The current CLI value is
displayed separately from the wrapper's temporary DNS status. Before a change,
the controller inspects the wrapper state. If temporary DNS is active and the
CLI setting is being transferred, it restores the original NetworkManager
activation and removes only the wrapper-owned guard/state; it then verifies
that temporary DNS is inactive, changes the CLI setting and reads it back.
Unknown state, failed restoration, CLI errors or read-back mismatch block a
success result. The **restore** operation remains available regardless of the
CLI setting.

During restoration, each still-matching NetworkManager activation is reapplied
and its connection UUID is checked. Once all required reapply operations succeed,
the temporary VPN-only port-53 guard is removed and the recovery state is cleared.
A subsequent `getent` check is reported separately as resolver health. If the
resolver still cannot resolve names, the UI warns the user, but does not keep a
VPN-only firewall rule that could block a restored private DHCP/router DNS server
on the physical LAN. A failed `nmcli device reapply`, changed/ambiguous
connection identity, or failure to remove the project's own guard still keeps
the recovery state for watchdog retry.

This separation prioritizes restoring the user's original network path while
remaining explicit that name resolution may still need diagnosis. It does not
claim that DNS is healthy merely because NetworkManager reapply succeeded.


**Compatibility note:** the Applications/split-tunneling validation requires
the CLI's `Change system DNS: on`, while the GUI temporary DNS tab requires it
to be off. These features cannot be active together. Version 0.2.23 provides
separate, confirmed controls to transfer ownership; it does not switch the
setting silently. Debian 13 testing must still verify the complete lifecycle
with DHCP/router DNS, VPN reconnect/disconnect and watchdog recovery.


## Watchdog status handling and transaction locking (0.2.21)

The DNS watchdog must distinguish three outcomes from `adguardvpn-cli status`:

- **Connected:** a recognized connected status with a TUN interface. Keep the active DNS transaction while the recorded TUN still matches.
- **Disconnected:** an explicit CLI disconnected status. Restore the current NetworkManager configuration for the recorded connection UUIDs, remove only the project's DNS guard, and clear the recovery state after successful restoration.
- **Unknown:** a timeout, non-zero CLI exit, missing executable, invalid user/session context, or output that cannot be parsed. Unknown is not equivalent to disconnected. Keep the recovery state, retain or re-establish the DNS guard, and retry on the next watchdog cycle.

A connected VPN reporting a different TUN interface is also a reason to restore the transaction bound to the previous tunnel. This prevents the old DNS configuration from being treated as protected by a different VPN session.

The state lock uses a root-owned regular file with mode 0600 and non-blocking `flock`. A busy lock means another GUI/helper transaction is in progress; the watchdog quietly skips that cycle. It is not a corrupt lock. Invalid type, ownership, or inability to obtain a safe lock remains an explicit error. The lock file's existence alone does not mean that a process holds the lock; kernel flock ownership is authoritative.

The helper returns DNS apply success only after NetworkManager DNS verification, resolver probe, persistence of phase `active`, and installation of the app-owned nftables guard. The GUI displays the helper's confirmed result, not merely successful process launch. These unit-level guarantees still require live Debian 13 validation under the actual systemd service sandbox and NetworkManager environment.
