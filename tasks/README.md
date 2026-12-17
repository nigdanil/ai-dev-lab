# Task manifests

The architect owns these immutable task specifications. Each manifest names an exact change allowlist and fixed acceptance command IDs. The runner must resolve command IDs through its trusted registry; manifest text is never a shell command. Run `python -m orchestrator list` to see the queue.

DEV-001 is the only initial implementation task.
