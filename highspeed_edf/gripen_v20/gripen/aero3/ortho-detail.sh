#!/bin/bash
O=/root/aero/ortho
echo "=== relaxation factors per arm ==="
for a in base corr10 lim; do
  echo -n "  $a: "
  awk '/^relaxationFactors/{f=1} f' "$O/$a/system/fvSolution" | tr -d '\n' | sed 's/  */ /g' | cut -c1-140
  echo
done

echo
echo "=== when does continuity first exceed 1.0, and where does bounding k start ==="
for a in base corr10 lim; do
  echo "-- $a"
  awk '/^Time = /{t=$3} /sum local =/{split($0,p,"sum local = "); v=p[2]+0; if(v>1.0 && !done){print "  first continuity >1 at t="t" (sum local="p[2]")"; done=1}}' "$O/$a/log.simpleFoam"
  awk '/^Time = /{t=$3} /bounding k/{if(!b){print "  first bounding-k at t="t; b=1} n++} END{print "  total bounding-k: "n}' "$O/$a/log.simpleFoam"
  awk '/^Time = /{t=$3} /bounding omega/{if(!b){print "  first bounding-omega at t="t; b=1}}' "$O/$a/log.simpleFoam"
  echo -n "  final sum local: "
  grep 'sum local' "$O/$a/log.simpleFoam" | tail -1 | sed 's/.*sum local = //' | cut -d, -f1
done

echo
echo "=== per-step continuity around the onset, base arm (t=8..16) ==="
awk '/^Time = /{t=$3} /sum local =/{if(t>=8 && t<=16){split($0,p,"sum local = "); print "  t="t"  "p[2]}}' "$O/base/log.simpleFoam"
echo "=== same window, corr10 ==="
awk '/^Time = /{t=$3} /sum local =/{if(t>=8 && t<=16){split($0,p,"sum local = "); print "  t="t"  "p[2]}}' "$O/corr10/log.simpleFoam"
echo "=== same window, lim ==="
awk '/^Time = /{t=$3} /sum local =/{if(t>=8 && t<=16){split($0,p,"sum local = "); print "  t="t"  "p[2]}}' "$O/lim/log.simpleFoam"
