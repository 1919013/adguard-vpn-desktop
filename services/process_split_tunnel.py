"""Linux process-routing primitives used by the split-tunnel runtime.

This module discovers cgroup-v2 support, builds safe systemd-scope argv,
validates process cgroups and constructs nftables/policy-routing arguments.
It does not itself execute privileged commands or mutate host routing state.
"""