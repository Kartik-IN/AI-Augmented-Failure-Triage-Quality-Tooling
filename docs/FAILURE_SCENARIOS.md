# Failure scenarios
| Scenario | Expected category | Safe investigation |
|---|---|---|
| Missing Python module | dependency | Check environment and declared requirements |
| Permission denied | permission | Inspect ownership and least privilege |
| Service startup failure | service_failure | Read unit and journal context |
| Disk exhaustion | disk_space | Inspect capacity; do not fill host disk |
| OOM termination | memory | Review limits and workload |
| DNS failure | network | Check resolver and network policy |
| Missing config | configuration | Validate required settings |
| Container startup | container_startup | Inspect image and runtime logs |
| Version conflict | dependency_conflict | Resolve constraints |
| Failed unit test | test_failure | Reproduce and add regression coverage |
| Database connection | database | Check service and endpoint |
| CI timeout | timeout | Find stalled dependency |

Fixtures are synthetic and do not alter the host.
# More scenarios
See `samples/` for isolated synthetic fixtures. They are text inputs only and do not modify host services, disks, permissions, containers, or memory.
