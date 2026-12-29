# Process-aware split tunneling on Linux

## Goal and current implementation

The Applications tab can launch several **different** selected desktop applications
through AdGuard VPN at the same time. Each launch runs in its own transient
systemd user scope. The complete process tree inherits that scope's cgroup, so
the policy applies to the app and its child processes rather than only to the
desktop launcher.

A second concurrent instance of the same desktop application is refused.
Already-running applications are refused because a single-instance app could
forward the request to a process outside the protected cgroup. The preflight
checks both the command name and the canonical `/proc/PID/exe` target, so
desktop-entry executable symlinks (for example, a launcher alias whose real
binary has a different name) do not evade the already-running check. For entries
marked `DBusActivatable=true`, the launcher deliberately executes the parsed
desktop-entry `Exec` argv directly as the gated scope's child; it does not send
an activation request to the session bus. The process is held by the gate worker
until the per-app cgroup and routing rules have been verified, then execs the
application in place. This avoids the session bus choosing an out-of-scope
process. If the app's direct `Exec` itself forwards to an existing process,
or uses an unrecognised wrapper, the app must remain unsupported until its
process identity can be verified safely. The launcher can resolve ordinary GNU
`env` prefixes and environment assignments. Shells, language interpreters and
activation/launcher wrappers whose child process cannot be identified
unambiguously are refused with a diagnostic; they are not treated as ordinary
direct executables.
Flatpak apps are supported only when they can be started as a new scoped
process; real Flatpak acceptance is still required.

## Per-application routing model

For every protected application, the runtime:

1. Confirms the official AdGuard VPN CLI is connected in TUN mode.
2. Requires CLI routing mode SCRIPT and `Change system DNS: on`. It reads the
   current configuration and does not change it.
3. Inspects the active VPN route table and requires default IPv4 and IPv6 routes
   through the currently active TUN interface.
4. Verifies that the system resolver uses the DNS upstream configured by the
   CLI and that the resolver addresses route through the active TUN.
5. Starts the application in a dedicated transient systemd user scope and waits
   for a handshake from the process inside that scope.
6. Assigns a deterministic, application-specific packet mark. A dedicated
   nftables table marks packets from that cgroup; a matching `ip rule` sends
   those packets to the verified AdGuard VPN route table.
7. Installs an output guard that drops marked packets if they try to leave
   through an interface other than the active VPN TUN. Loopback is allowed
   for local IPC and local services, but UDP/TCP DNS and DoT/DoQ ports 53/853
   on loopback are dropped before that exception. The helper verifies the
   ordering of all these rules. The DNS health check is repeated while the app
   runs, so a resolver change to a local stub also cancels the protected
   session rather than silently moving DNS outside the app cgroup.
   Only after the helper independently verifies the live nftables and
   policy-routing objects does the launch gate release the application process.

Every application owns its own nftables table, fwmark, policy rule and root-owned
state file. Different apps therefore coexist without overwriting one another.
Stopping VPN routing for one app removes only that app's objects; the process
continues running and its traffic returns to the ordinary system route. When an
app exits, its exact policy is cleaned up. A failed cleanup retains the state
needed for a safe retry rather than deleting an uncertain record.

The per-application DNS check is read-only: it verifies that the active resolver
matches the CLI-configured upstream and refuses local DNS stubs whose upstream
queries would originate outside the app cgroup. It deliberately does not require
the system-wide route to the DNS server to use TUN. The app's cgroup mark routes
its DNS packets through the VPN table, and the privileged output guard drops
marked packets if they try to leave through another interface.

For the "VPN only for selected apps" policy, the planner verifies that the
main routing table retains direct IPv4 and IPv6 default routes and contains no
route through the AdGuard TUN at all. This is intentionally stricter than only
rejecting broad routes such as 0.0.0.0/1, 128.0.0.0/1 or 2000::/3: even a narrow
main-table route through TUN would send some destinations from unselected
applications into the VPN. A global, unmarked policy rule targeting any
routing table that contains a route through the AdGuard TUN is also rejected,
not only rules targeting the table with the TUN default. IPv4 requires a verified direct default
(or an explicit unreachable/blackhole default). For IPv6, a verified direct
default is accepted; an explicit unreachable/blackhole default is accepted;
and a completely absent main-table IPv6 default is also safe because
unselected IPv6 has no fallback route. Selected applications still use the
separately verified VPN-table IPv6 default via their per-app fwmark rule.
This does not create or modify any system route. A local DNS-stub/forwarder is
refused by the current DNS preflight because its upstream requests would
originate outside the app's cgroup and could not be attributed safely to the
selected application.

This strictness follows the include/exclude distinction documented by other
Linux clients: the route policy must define the fate of all unselected traffic,
not merely the presence of a protected application's route.

## System-wide AUTO versus selected-app SCRIPT

AdGuard VPN CLI documents AUTO as system-wide automatic routing and SCRIPT as
user-defined routing. They are different routing models:

- In AUTO, all system applications use the VPN. This is the user's current
  working system-wide behavior.
- In SCRIPT, the user's route script defines the VPN route table and how normal
  system traffic is handled. The desktop wrapper adds marked policy rules for
  selected app scopes.

The Applications tab provides explicit, confirmed AUTO and SCRIPT controls.
The wrapper never changes modes automatically as a side effect of launching an
application. The explicit **Prepare SCRIPT** action requires TUN and
`Change system DNS: on`, disconnects the VPN, and prepares the route script.
If the file exactly matches the known stock CLI template, the wrapper first
creates an exclusive mode-0600 backup
`setup_routes.sh.adguard-vpn-desktop.bak`, then atomically replaces the stock
full-tunnel route commands with a small no-op script. This leaves the main route
table direct; the cgroup/nftables policy sends only selected application traffic
through the AdGuard VPN route table. Unknown/custom scripts are never rewritten.
If CLI creation times out, the file is left untouched; a later explicit
preparation can adapt it only if it exactly matches the known stock template.
Mode changes are refused while a protected application session remains active;
after preparation the user reconnects manually. Returning to AUTO is also explicit and confirmed.

AUTO already routes all apps, so adding per-app marks on top of it would not
provide selected-app-only behavior. The user must deliberately choose SCRIPT
and configure a route script appropriate for their desired system-wide baseline
before using per-app controls.

The GUI's temporary NetworkManager DNS feature requires
`Change system DNS: off`; protected application launch requires it on. These
features cannot be active together. The DNS & Protection tab now provides
explicit, confirmed CLI ON/OFF controls. Before transferring ownership, it
checks the wrapper's temporary DNS state; if active, it restores the original
NetworkManager activation and removes only the wrapper-owned guard/state, then
verifies the CLI value with `config show`. Unknown state or restore failure
blocks the transition. The independent restore action remains available.

Official references:
- [AdGuard VPN CLI traffic routing modes](https://adguard-vpn.com/kb/adguard-vpn-for-linux/features/traffic-routing-modes/)
- [AdGuard VPN CLI TUN and SOCKS5 modes](https://adguard-vpn.com/kb/adguard-vpn-for-linux/features/vpn-modes/)
- [AdGuard VPN CLI exclusions](https://adguard-vpn.com/kb/adguard-vpn-for-linux/features/exclusions/)

The Linux CLI's documented native Exclusions feature manages domain lists; the
per-process routing described here is implemented by this desktop wrapper using
Linux cgroups, nftables and policy routing. Do not confuse the two features.

## macOS behavior parity and current Linux limits

AdGuard VPN for macOS exposes application and website routing as independent
choices. This Linux wrapper currently implements only the **inclusive
application-routing primitive** ("VPN only for selected apps"). It is not yet
full feature parity:

- The selected-app list is persistent, but an app must be launched from this
  GUI's protected-launch action. A pre-existing process is refused; it is not
  silently migrated after it has already sent traffic.
- D-Bus-activatable desktop entries are started by direct `Exec` argv inside
  the gated systemd scope, not through session-bus activation. Existing
  instances remain refused to prevent single-instance handoff outside the
  scope. Apps whose direct `Exec` still delegates to an existing process need
  app-specific acceptance or must remain unsupported.
- Domain exclusions are managed separately through the official CLI's General
  exclusions. They are not yet a second, independent per-app website policy
  equivalent to the macOS app/site matrix.
- The inverse application policy ("VPN for all apps except selected") is not
  implemented. It requires a separate system-wide process-classification and
  fail-closed design; it must not be represented as a UI-only mode switch.

These limitations must remain visible in Help and the release checklist until
the corresponding behavior has real Debian acceptance tests.

## Application catalog and persistence

`services/desktop_applications.py` scans system and per-user desktop-entry
locations, including Flatpak exports. It honours hidden entries and user-level
overrides, parses `Exec` into argv without invoking a shell, identifies Flatpak
launchers and records D-Bus-activatable entries so they can be started through
their direct `Exec` command inside the gated scope. Custom paths must point to an
existing executable file.

`services/application_selection.py` stores selected desktop IDs and custom
executable paths atomically under the user's XDG configuration directory
(default `~/.config/adguard-vpn-desktop/applications.json`, mode `0600`).
This saved list is the user's selection; live routing state exists only while
the corresponding protected process is running.

## Security and verification status

The privileged helper accepts only fixed operations and validated arguments;
it does not accept arbitrary shell commands, nftables snippets or user-supplied
filesystem paths. It refuses to adopt a foreign nftables table or conflicting
fwmark/priority. State files are root-owned and mode 0600 in a root-owned
0700 directory. Per-app removal verifies exact ownership before deleting the
policy rule and nftables table.

Automated tests cover independent per-app tables/state, two distinct policy
rules, verification, isolated removal, and the explicit distinction between
normal cleanup and a user-requested removal while the app remains running.
These tests do not replace live-system acceptance.

Required manual verification on Debian 13/Cinnamon:
- launch at least two different native applications and verify both use the VPN
  simultaneously;
- stop routing for one app and confirm the other remains protected;
- close one app and verify only its rules/state are removed;
- verify unselected applications retain the intended non-VPN route in SCRIPT
  mode;
- test IPv4, IPv6, DNS, QUIC/UDP and VPN endpoint reachability;
- test VPN disconnect/reconnect, TUN replacement, GUI exit, app crash, logout
  and reboot cleanup;
- test at least two Flatpak applications where their launch model permits a
  fresh scoped process;
- confirm AUTO system-wide routing remains unchanged unless the user manually
  changes the official CLI configuration.

Do not mark multi-application routing production-ready until these live tests
pass on the target Debian installation.


## Third-party implementation review — 2026-12-28

The Linux implementation was compared with two independent projects:

- `byway` (MIT): cgroup-v2 process membership, nftables marking, fwmark policy routing, proc-connector monitoring, subscribe-then-scan startup, periodic reconciliation and route monitoring.
- `wgsplit` (GPL-2.0): privileged routing daemon separated from its UI by a Unix-socket API, with inclusive and exclusive policy concepts.

For the current inclusive/selected-app mode, keep the existing transient systemd-scope approach rather than adopting a global process watcher: the app is placed in its cgroup before its first network operation, and descendants inherit the scope. Moving a process after observing an exec event can leak its initial packets before the move. The byway proc-connector/reconciler techniques are candidates for the future inverse policy, but that policy needs a separate design because it must classify ordinary processes by default and handle system services, session services, D-Bus activation, process races and daemon restarts.

Reliability items derived from the review: reconcile only explicitly owned nftables/policy objects; detect route changes; recover from missed process events if a watcher is introduced; verify exact live state before releasing a process; and test cleanup/recovery after app exit, helper crash, VPN reconnect and reboot. Never copy fixed interface/table/mark assumptions from examples: discover AdGuard's active TUN and route table each time. No third-party source code or daemon is currently incorporated; the MIT and GPL-2.0 licensing distinction is recorded in `docs/REFERENCE_SOURCES.md`.

This review does not change the runtime acceptance status. The mode remains unverified on the target Debian 13 machine until real IPv4, IPv6, DNS and UDP/QUIC traffic tests pass.
