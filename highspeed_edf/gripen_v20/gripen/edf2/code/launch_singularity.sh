#!/bin/bash
# Detached singularity study: three mesh densities under the full five-load set.
# Per the wsl-batch-jobs rules: never inline through wsl.exe -- bash -c, detach with
# setsid + no shared stdio, one case dir per density, and write markers so the job's
# state is read from files rather than from a process table.
set -u

D=/mnt/d/ep-audit-evidence/push/drone-mech/highspeed_edf/gripen_v20/gripen/edf2
RUN="$D/fea/singularity"
mkdir -p "$RUN"
cp "$D/code/fea_singularity.py" "$RUN/"

LOG="$RUN/run.log"
: > "$LOG"
rm -f "$RUN/.done" "$RUN/FAILED" "$RUN/EXIT"

cd "$RUN" || exit 1
nohup setsid python3 fea_singularity.py > "$LOG" 2>&1 < /dev/null &
PID=$!
echo "detached singularity pid=$PID"
echo "$PID" > "$RUN/pid"
sleep 2
exit 0