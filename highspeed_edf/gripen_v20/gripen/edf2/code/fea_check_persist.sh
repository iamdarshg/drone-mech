#!/bin/bash
# Does /tmp persist between `wsl -- bash -lc` invocations? And where can we work?
set -u
echo "PERSIST-MARKER $(date +%s) $$" > /tmp/persist_test.txt
echo "--- wrote /tmp/persist_test.txt ---"
ls -la /tmp/persist_test.txt 2>&1
echo "--- /tmp/fp from the previous invocation ---"
ls -d /tmp/fp 2>&1 || echo "MISSING: /tmp does not persist"
echo "--- is /mnt/d writable? ---"
T=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2/fea
mkdir -p "$T" && echo "OK $T" && touch "$T/.wt" && echo "touch ok" && rm -f "$T/.wt"
echo "--- df of /mnt/d ---"
df -h /mnt/d | tail -1