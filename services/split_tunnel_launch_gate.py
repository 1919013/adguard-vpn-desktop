"""Fail-closed launch coordinator used by the Applications GTK tab.

The target process is held until its systemd scope is visible in cgroup v2 and
the caller has applied AND independently verified the routing policy.
"""