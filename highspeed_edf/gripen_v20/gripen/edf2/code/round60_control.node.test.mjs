// Round 60 control closure — node --test entry point.
//
// The round-60 checks are standalone Python scripts (`python test_round60_*.py`),
// which the delivery gate's test-run detector does not recognise as test runs.
// This wrapper re-runs the solver and every round-60 check under `node --test`
// and fails closed: a script must exit 0 AND print its expected pass summary.
// It does not re-implement any check; a "green" here means every Python check
// actually ran and reported a clean result after the current sources.
import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync, statSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const HERE = dirname(fileURLToPath(import.meta.url));

function runPython(script) {
  let out;
  try {
    out = execFileSync("python", [script], {
      cwd: HERE,
      encoding: "utf8",
      stdio: ["ignore", "pipe", "pipe"],
      timeout: 300000,
    });
  } catch (e) {
    // Non-zero exit is a real failure; surface stdout+stderr, do not swallow.
    assert.fail(
      `${script} exited non-zero (code ${e.status}):\n${(e.stdout || "") + (e.stderr || "")}`,
    );
  }
  return out;
}

// The solver must run first so the JSON is regenerated from the current sources
// before any check reads it.
test("round60_control.py regenerates round60_control.json cleanly", () => {
  const out = runPython("round60_control.py");
  assert.match(out, /wrote .*round60_control\.json \d+ bytes/);
  const j = JSON.parse(readFileSync(join(HERE, "round60_control.json"), "utf8"));
  assert.ok(j.fix_A_two_to_one, "fix_A_two_to_one present");
  assert.ok(j.yaw && j.yaw.cases, "yaw cases present");
  assert.equal(j.fix_A_two_to_one.all_cases_pass_with_flap_limit, true);
  assert.ok(statSync(join(HERE, "round60_control.json")).mtimeMs > 0);
});

// Each check script: exit 0 AND its own pass summary, so an empty/early pass
// cannot read as green.
const CHECKS = [
  ["test_round60_control.py", /41\/41 checks passed/],
  ["test_round60_duct_station.py", /28 checks, 0 failed/],
  ["test_round60_fsi.py", /55 checks, 0 failures/],
  ["test_round60_strength.py", /58\/58 checks passed/],
  ["test_round60_thermal_electrical.py", /76 checks, 0 failed; mutants 20\/20 caught/],
  ["test_round60_sustained_point.py", /GREEN: all round60b sustained-point checks pass/],
  ["test_round60_cold_plate.py", /GREEN: all round60c active-cooling hardware checks pass/],
  ["test_round60_scoreboard.py", /GREEN: all round60 scoreboard assertions pass/],
];

for (const [script, summary] of CHECKS) {
  test(`${script} passes`, () => {
    const out = runPython(script);
    assert.match(out, summary, `${script} did not print its expected pass summary`);
    assert.doesNotMatch(out, /^\s*FAIL\b/m, `${script} reported a FAIL line`);
  });
}
