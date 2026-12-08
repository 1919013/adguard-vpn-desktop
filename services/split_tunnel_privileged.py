"""Narrow, fail-closed root helper used by the GUI through Polkit.

The helper accepts only fixed operations and validated scope/routing values.
It does not accept arbitrary shell commands, nft snippets, or user file paths.
It is installed as the dedicated pkexec entry point for process routing.
"""