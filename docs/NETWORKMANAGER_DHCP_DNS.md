# NetworkManager, DHCP and DNS safety design (Debian 13)

Status: research/design only. General-purpose NetworkManager DNS switching is
not yet implemented. The current DNS tab remains limited to its explicitly
allowlisted test profiles until implementation and real Debian 13 tests pass.

## 1. DHCP DNS is independent of DHCP addressing

A connection using `ipv4.method=auto` or `ipv6.method=auto` can receive
addresses, routes, gateways, DNS servers and search domains automatically.
NetworkManager's `ipv4.ignore-auto-dns` and `ipv6.ignore-auto-dns` control
whether automatically received DNS/search values are used. When true,
automatically received DNS/search values for that family are ignored and
manually configured values are used instead. This does not itself disable
DHCP addressing, but changing a saved profile is persistent and must not be
used as an undocumented temporary override.

## 2. Multiple active interfaces

Ethernet and Wi-Fi can both be active and contribute DNS. NetworkManager's
DNS priority orders DNS contributions across active connections: lower
numeric values have higher priority. Negative values have special exclusion
semantics and can exclude DNS from connections with higher numeric priority.
This is powerful but unsafe to change without enumerating every active
connection and preserving the previous values. IPv4 and IPv6 must be examined
separately. Never assume the default-route interface is the only DNS source.

## 3. Required behavior for ADGuard VPN Desktop

Before any future general DNS write operation:

1. Discover every active NetworkManager connection and device: UUID, type,
   IPv4/IPv6 methods, DHCP/RA state, auto-DNS flags, manual DNS, search
   domains, DNS priorities, routes and gateways.
2. Identify who owns `/etc/resolv.conf` and detect the active DNS backend:
   NetworkManager default handling, systemd-resolved, resolvconf, dnsmasq,
   or another local stub/forwarder.
3. Do not replace a local stub resolver's upstream blindly.
4. Save a complete, versioned snapshot before changes. Preserve IPv4 and
   IPv6 independently, including search domains, DHCP/RA behavior, routes,
   gateways and per-connection priorities.
5. Prefer a verified runtime-only change scoped to the active connection or
   device. Do not persistently edit saved connection profiles for a temporary
   VPN session.
6. If runtime-only apply/restore cannot be verified on the installed
   NetworkManager version, refuse the write rather than guessing.
7. Verify the effective resolver list after applying and verify that each
   intended resolver is routed through the expected VPN TUN.
8. Restore the exact prior state after VPN disconnect, GUI exit, helper
   failure, NetworkManager reconnect, DHCP renewal and reboot recovery.
9. Detect connections activated while protection is enabled. Either safely
   include them or stop claiming DNS protection; never silently leave a new
   interface contributing an unprotected resolver.
10. If restoration fails, report it clearly and provide a safe recovery path.
    A successful command exit alone is not proof of correct DNS state.

## 4. What must not be done

- Do not disable DHCP just to set DNS.
- Do not overwrite `/etc/resolv.conf` directly when a resolver manager owns it.
- Do not persistently set `ignore-auto-dns` without explicit consent and a
  reversible saved-state design.
- Do not change routes, gateways, address methods or DHCP options as a side
  effect of a DNS operation.
- Do not assume IPv4 settings cover IPv6.
- Do not assume the first active interface is the only DNS source.
- Do not claim that blocking port 53 prevents DoH or DoT, which can use other
  ports.

## 5. DHCP gateway DNS and VPN DNS

When a router supplies its address as DNS through DHCP, NetworkManager may
include that resolver in the effective DNS configuration. If the product
requires all system DNS to use the VPN resolver, it must account for every
active connection contributing DNS. Simply appending the VPN resolver may
leave the gateway resolver available and permit queries to bypass the VPN,
depending on resolver ordering and routing.

The correct implementation depends on the active DNS backend and topology.
With NetworkManager's default DNS handling, auto-DNS flags and DNS priority
affect which servers are contributed. With systemd-resolved or another
caching plugin, per-link DNS routing domains and split-DNS behavior also
matter. Detect the backend; do not assume one universal implementation.

## 6. Safe development and test plan

- Read-only inventory first; no system DNS mutation during discovery.
- Unit tests for multiple active connections, DHCP-provided IPv4 DNS,
  DHCPv6/RA DNS, multiple search domains, mixed priorities, and a secondary
  interface becoming active while VPN is on.
- Snapshot/restore tests for empty/absent properties, IPv4-only, IPv6-only
  and dual-stack connections.
- Fault injection for helper crash, NetworkManager restart, reconnect,
  DHCP renewal and failed restoration.
- Real Debian 13 tests with Ethernet and Wi-Fi separately and simultaneously.
- Capture DNS traffic with tcpdump/tshark and verify IPv4 and IPv6 paths.
- Confirm DNS uses the expected VPN route and restoration returns to the
  DHCP/gateway DNS after disconnect.
- Keep DoH/DoT limitations explicit in UI and help.

## 7. Project-specific baseline to preserve

Previously inspected on the project owner's Debian 13 system:
- NetworkManager managed `Wired connection 1` on `enp1s0` and Wi-Fi
  profile `DOD` on `wlp2s0`.
- Both profiles used automatic addressing; `ignore-auto-dns` was false,
  so DHCP-provided DNS was accepted.
- The observed system resolver configuration used `192.168.17.3`.
- systemd-resolved was not active/available in that inspection.

These are historical observations, not hard-coded assumptions. Discover
current state on every run.

## References

See [RESEARCH_SOURCES.md](RESEARCH_SOURCES.md) for the source register.

## 8. Current implementation status

The first implementation step is present in `services/networkmanager_dns.py`:
read-only inventory of active connections, per-profile IPv4/IPv6 DHCP and
DNS properties, per-device effective DNS, and resolver-file ownership/path.
The DNS tab exposes this through “Проверить все подключения”. It reports
loopback/link-local resolver stubs and mismatches between per-link DNS and
`/etc/resolv.conf`.

No general-purpose DNS write path is enabled. Both temporary apply and
restore deliberately fail closed. In addition to read-only D-Bus introspection,
the inventory now calls `Device.GetAppliedConnection` for an active device
when its object path and connection UUID are confirmed. The response is reduced
in memory to a strict allowlist: connection UUID, version ID, IPv4/IPv6 DNS
addresses (including legacy byte-array and structured `dns-data` forms),
`ignore-auto-dns`, DNS search domains and DNS priorities. The complete applied
settings dictionary is never returned to the UI, logged or persisted. A UUID
mismatch or D-Bus error rejects the snapshot. The existing allowlisted
test-profile manager remains separate.

This is still read-only discovery, not a runtime update/restore lifecycle.
The D-Bus version ID is retained as diagnostic metadata only; no `Reapply`,
`Update2`, saved-profile modification or resolver-file write is performed.
Do not enable general DNS writes until a separate implementation safely merges
only approved DNS properties into fresh live settings, handles version races,
new links, DHCP/RA renewals and backend-specific split DNS, and passes
automated plus real Debian 13 integration tests.

### D-Bus feasibility note

The documented candidate is `Device.GetAppliedConnection` followed by a
version-guarded `Device.Reapply`. The first method returns the currently
applied settings plus a version ID; Reapply can reject a stale version ID,
which helps detect concurrent changes. However, NetworkManager documents
that Reapply supports only certain setting changes. The API documentation
does not by itself prove that every DNS property combination is accepted on
the Debian 13 NetworkManager build. Therefore implementation must first run
a controlled integration test on disposable/test connections and confirm
that changing IPv4/IPv6 DNS and auto-DNS flags is accepted, effective, and
reversible. If not, keep the write path disabled. See references 13–15 in
`RESEARCH_SOURCES.md`.


## 9. Snapshot privacy and DHCP renewal semantics

The `GetAppliedConnection` method returns the applied connection settings structure together with a version identifier. Treat the complete settings structure as potentially sensitive: do not write it to application logs, show it in the GTK interface, or persist it before auditing which properties and secrets can be present on the target NetworkManager version.

The read-only implementation now extracts only the DNS-related subset (IPv4/IPv6 DNS lists, auto-DNS flags, search domains and DNS priorities), along with UUID and version ID. The complete settings structure remains transient inside the D-Bus call and is discarded after extraction. A future writer must still obtain a fresh applied-connection structure immediately before each version-guarded `Reapply`; any merge must preserve unrelated live settings and credentials, verify the active connection UUID/device identity, and refuse stale or changed state.

DHCP renewals complicate rollback: blindly restoring a DNS list captured before a lease renewal may reinstate expired DHCP-provided servers. The implementation must distinguish manually configured DNS from DHCP/RA contributions and decide whether the correct baseline should be refreshed after a lease change. Until this is solved and tested, runtime writes remain disabled.
