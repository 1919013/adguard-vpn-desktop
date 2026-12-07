# DNS and protection

The DNS tab exposes two separate mechanisms.

## Temporary system DNS

The runtime mode reads the DNS upstream addresses from the official AdGuard VPN CLI resolver file. It requires a confirmed active TUN interface and verifies that every upstream is routed through that tunnel before requesting elevated privileges.

A dedicated Polkit helper temporarily overrides DNS on active physical Ethernet/Wi-Fi devices only. It does not modify persistent NetworkManager connection profiles. Before reporting success, the application checks the active resolver, route selection and a real DNS query to the configured upstreams.

A systemd recovery monitor watches the VPN state and restores the previous runtime DNS settings after VPN loss, service shutdown or a subsequent boot. Restoration is guarded by the NetworkManager connection UUID so a newly connected network is not blindly overwritten. If restoration cannot be verified, the recovery state is retained for another attempt.

## Test-profile tools

The backup, dry-run, apply and restore controls remain a separate development/testing workflow. They are restricted to the explicitly allowlisted test profiles and do not target everyday user profiles.

Reading resolver configuration alone is not a DNS leak test. The runtime protection mode requires route verification and successful DNS probes.
