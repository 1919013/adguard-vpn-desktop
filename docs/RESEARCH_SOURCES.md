# Research source register

Project-only research register for ADGuard VPN Desktop. This file belongs in
the source repository and must not be installed by the Debian package.
For each source, the URL and a concise description explain why it was used.

## Debian and NetworkManager DNS behavior

1. Debian Reference, Chapter 5 — Network setup
   https://www.debian.org/doc/manuals/debian-reference/ch05
   Debian reference for name resolution, `/etc/resolv.conf`, desktop
   NetworkManager and alternative network management with systemd-networkd.

2. Debian Wiki — resolv.conf
   https://wiki.debian.org/resolv.conf
   Explains Debian resolver-file ownership and common NetworkManager
   integration patterns, including automatic DHCP DNS versus manual DNS.

3. Debian trixie manpage — nm-settings-nmcli(5)
   https://manpages.debian.org/trixie/network-manager/nm-settings-nmcli.5.en.html
   Debian 13 reference for NetworkManager connection properties, including
   `ipv4.ignore-auto-dns` and related DNS settings.

4. NetworkManager Reference — nm-settings-nmcli
   https://networkmanager.dev/docs/api/latest/nm-settings-nmcli.html
   Documents how ignore-auto-dns controls automatically received DNS/search
   domains and how DNS priority orders servers from active connections.

5. NetworkManager Reference — D-Bus settings
   https://www.networkmanager.dev/docs/api/latest/nm-settings-dbus.html
   Documents D-Bus settings and DNS priority, including negative-priority
   exclusion behavior across active connections.

6. NetworkManager Reference — IPv4 settings
   https://www.networkmanager.dev/docs/api/latest/settings-ipv4.html
   Details per-connection IPv4 DNS and DNS priority, useful for understanding
   how multiple active links contribute resolver settings.

## AdGuard VPN CLI behavior

7. AdGuard VPN for Linux — Settings
   https://adguard-vpn.com/kb/adguard-vpn-for-linux/settings/
   Vendor documentation for Linux CLI settings and supported tunnel/routing
   modes; primary source for claims about supported CLI behavior.

8. AdGuard VPN for Linux — Exclusions
   https://adguard-vpn.com/kb/adguard-vpn-for-linux/exclusions/
   Vendor documentation for site/domain exclusions, which are not equivalent
   to selecting arbitrary desktop processes.

## Community implementation/design references

9. SpazzRabbit/adguardvpn-gui
   https://github.com/SpazzRabbit/adguardvpn-gui
   MIT community GUI reviewed for desktop interaction, connection states,
   location selection and favorites. No code or assets are copied.

10. bernardopg/dms-adguard-vpn-plugin
    https://github.com/bernardopg/dms-adguard-vpn-plugin
    MIT plugin reviewed for parser/service separation, resilient location
    refresh and retention of the last successful location list.

11. supersunho/docker-adguardvpn-cli
    https://github.com/supersunho/docker-adguardvpn-cli
    Container supervisor reviewed for health checks and fail-closed design.
    No repository license was declared in the inspected metadata; no code
    is reused.

12. pablo-chitaksa/adguardvpn-cli-gui
    https://github.com/pablo-chitaksa/adguardvpn-cli-gui
    GPL-3.0 proof of concept reviewed for a minimal connect/disconnect flow
    and About disclaimer; implementation is not reused.

## Maintenance rule

Add each external documentation page, specification, repository or technical
article consulted for project implementation. Include its URL and a concise
one- or two-sentence description. Keep this register out of the Debian
installation manifest.

13. NetworkManager D-Bus API — ActiveConnection
    https://networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.Connection.Active.html
    Documents the active connection object and its applied connection state.
    Relevant to implementing a runtime-only change without editing the
    persistent saved profile.

14. NetworkManager D-Bus API — Settings.Connection.Update2
    https://networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.Settings.Connection.html
    Documents Update2 flags and update behavior for saved connection settings.
    Must be evaluated carefully against runtime-only semantics; do not assume
    a generic connection update is temporary.

15. NetworkManager D-Bus API — Device.GetAppliedConnection and Reapply
    https://networkmanager.dev/docs/api/latest/gdbus-org.freedesktop.NetworkManager.Device.html
    Documents the read-only applied-connection snapshot, its version ID, and
    the constraints on reapplying active settings. Used for DNS-only snapshot
    extraction and to plan (but not enable) future version-guarded updates.

16. NetworkManager CLI — nmcli manual
    https://networkmanager.dev/docs/api/latest/nmcli.html
    Reference for terse output, escaping, connection inspection and device
    operations. Used for the current read-only inventory only; persistent
    connection modify commands are not used by the new inventory service.


17. systemd — busctl manual
    https://www.freedesktop.org/software/systemd/man/latest/busctl.html
    Documents read-only D-Bus introspection used to inspect the NetworkManager
    Device interface. The application uses it to verify method availability;
    it does not invoke NetworkManager mutation methods.

18. GNOME GIO — D-Bus connection API
    https://docs.gtk.org/gio/iface.DBusConnection.html
    Documents the synchronous D-Bus method-call API used to read
    NetworkManager's applied connection settings with a bounded timeout.
    The application extracts only an explicit DNS-property allowlist and
    discards the remaining settings without logging or persisting them.
