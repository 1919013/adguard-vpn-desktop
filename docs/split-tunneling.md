# Split tunneling and domain exclusions

The Applications tab supports launching several different selected applications
through VPN simultaneously. Each app receives an independent systemd scope and
cgroup; all protected apps share one helper-owned nftables table, packet mark,
policy-routing rule and root-owned state file. Adding or stopping one app rebuilds
the shared output chain while preserving the other active scopes. The shared rule
and table are removed only after the last scope is gone. A second instance of the
same app, already-running apps and D-Bus-activated apps are refused.

Per-application routing remains a preview until routing, DNS and IPv6 behavior
have been verified on the target Debian system. See
[the process split-tunneling design](process-split-tunneling.md) for the security
model, AUTO/SCRIPT compatibility and required manual acceptance.

## Domain exclusions

The Applications tab uses the official AdGuard VPN CLI native site-exclusions
feature. It does not resolve names itself and does not synthesize kernel routes
from DNS answers.

Rules are added to the CLI's **General** exclusion list:

- Exact host, for example `example.com`: matches that exact domain name.
- Domain-zone suffix, for example `.ru`: the wrapper passes the wildcard pattern
  `*.ru` to the CLI.
- Internationalized suffix, for example `.рф`: the wrapper converts the label to
  IDNA/punycode and passes `*.xn--p1ai`.

The CLI's documented wildcard syntax is `*.domain.com`. Acceptance of broad
public-suffix patterns such as `*.ru` and `*.xn--p1ai` must be verified with the
installed AdGuard VPN CLI version before treating those rules as confirmed.

Examples of the native CLI syntax:

```sh
adguardvpn-cli site-exclusions add example.com --for-mode general
adguardvpn-cli site-exclusions add "*.ru" --for-mode general
adguardvpn-cli site-exclusions show --for-mode general
adguardvpn-cli site-exclusions remove "*.ru" --for-mode general
```

The CLI keeps separate General and Selective exclusion lists. For bypass behavior,
**General mode must be active**: VPN is used for domains except those in the
exclusion list. In Selective mode, only listed domains use the VPN, so entries in
the General list are saved but do not provide the requested bypass. The wrapper
shows the current mode and never changes it automatically.

The wrapper passes arguments directly without a shell. It normalizes case and
trailing dots, rejects URL/path/port input and user-supplied wildcard syntax, and
converts IDN labels to punycode. Exact-host rules do not automatically include
subdomains; use an explicit domain-zone wildcard rule when that behavior is wanted.

The actual matching and traffic treatment are implemented by the installed
AdGuard VPN CLI. They must be verified with real traffic on Debian 13, including
the target CLI version, DNS behavior, IPv4/IPv6, domain redirects and the active
General/Selective mode. Do not infer success solely from the CLI accepting a rule.
