#!/usr/bin/env python3
"""Retype a named patch in constant/polyMesh/boundary, by LINE, and prove it.

The previous attempt used a regex that assumed `{` sat at the matched position and
silently changed 0 blocks, leaving `aircraft` as `type patch`. That is harmless
for potentialFoam (no wall functions) and fatal for simpleFoam, which aborts in
nutWallFunction::checkType() with "Current patch type is patch".

So this does the edit structurally: find the line that is exactly the patch name,
then the next non-blank line must be `{`, then find the `type` line before the
closing brace at the same depth, and replace only that. It prints the before and
after and exits non-zero if the patch was not found or not changed.
"""
import re
import sys

path, patch, want = sys.argv[1], sys.argv[2], sys.argv[3]
lines = open(path).read().split("\n")

start = None
for i, ln in enumerate(lines):
    if ln.strip() == patch:
        start = i
        break
if start is None:
    print(f"FAIL: patch {patch!r} not found in {path}")
    sys.exit(2)

j = start + 1
while j < len(lines) and not lines[j].strip():
    j += 1
if lines[j].strip() != "{":
    print(f"FAIL: expected '{{' after patch {patch!r}, got {lines[j]!r}")
    sys.exit(2)

# walk to the matching close brace, tracking depth
depth = 0
end = None
for k in range(j, len(lines)):
    depth += lines[k].count("{") - lines[k].count("}")
    if depth == 0:
        end = k
        break
if end is None:
    print(f"FAIL: unbalanced braces for patch {patch!r}")
    sys.exit(2)

tidx = None
for k in range(j, end):
    if re.match(r"^\s*type\s+", lines[k]):
        tidx = k
        break
if tidx is None:
    print(f"FAIL: no 'type' inside patch {patch!r}")
    sys.exit(2)

before = lines[tidx].strip()
indent = re.match(r"^(\s*)", lines[tidx]).group(1)
lines[tidx] = f"{indent}type            {want};"
after = lines[tidx].strip()

open(path, "w").write("\n".join(lines))
print(f"patch {patch!r} (lines {start + 1}..{end + 1}): {before}  ->  {after}")
sys.exit(0 if before != after else 3)
