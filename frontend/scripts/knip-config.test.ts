// @vitest-environment node
// `knip.ts` run on a small project: what it must flag and what it must pass.
// Knip's own analysis is knip's to test; this pins the policy the config
// adds, and that the gate finds anything at all (an empty scan stays green).
import { execFileSync } from "node:child_process";
import {
  mkdirSync,
  mkdtempSync,
  realpathSync,
  rmSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join } from "node:path";
import { afterAll, describe, expect, it } from "vitest";

const FRONTEND = join(import.meta.dirname, "..");
const KNIP = join(FRONTEND, "node_modules", ".bin", "knip");

// The real path: knip loses imports under a symlinked temp dir (macOS /var).
const project = realpathSync(mkdtempSync(join(tmpdir(), "knip-config-")));
afterAll(() => rmSync(project, { recursive: true, force: true }));

const files: Record<string, string> = {
  // vitest, so knip's vitest plugin makes the tests entries, as in the repo.
  "package.json": `{ "name": "fixture", "type": "module", "devDependencies": { "vitest": "*" } }`,
  "scripts/run.ts": `import { used } from "./lib/used";\nused();\n`,
  "scripts/lib/used.ts": [
    "export function used() { return inFile(); }",
    "export function inFile() { return 1; }",
    "export function dead() {}",
    "/** @keep a reason */",
    "export function kept() {}",
    "export function testedOnly() {}",
  ].join("\n"),
  "scripts/lib/orphan.ts": "export const orphan = 1;\n",
  "scripts/lib/tested.ts": "export const tested = 1;\n",
  "scripts/lib/used.test.ts": [
    'import { used, testedOnly } from "./used";',
    'import { tested } from "./tested";',
    'import { createTester } from "../../eslint-rules/tester";',
    "used(); testedOnly(); createTester(tested);",
  ].join("\n"),
  "eslint-rules/tester.ts": "export const createTester = (n: number) => n;\n",
  "src/components/ui/primitive.tsx": "export const Part = 1;\n",
  // The house rules, which no eslint.config.ts here loads.
  "eslint-rules/index.ts": "export default {};\n",
};
for (const [path, text] of Object.entries(files)) {
  mkdirSync(dirname(join(project, path)), { recursive: true });
  writeFileSync(join(project, path), text);
}

interface Report {
  issues: { file: string; files: unknown[]; exports: { name: string }[] }[];
}
/** The files and exports knip reports, run as the gate runs it (`extra`). */
function knip(extra: string[] = []) {
  const report = JSON.parse(
    execFileSync(KNIP, [
      ...["--directory", project, "--config", join(FRONTEND, "knip.ts")],
      ...["--no-config-hints", "--no-exit-code", "--reporter", "json"],
      ...extra,
    ]).toString(),
  ) as Report;
  return {
    files: report.issues
      .filter((issue) => issue.files.length > 0)
      .map((issue) => issue.file),
    exports: report.issues.flatMap((issue) =>
      issue.exports.map((e) => `${issue.file}#${e.name}`),
    ),
  };
}
const { files: unusedFiles, exports: unusedExports } = knip();
const testOnly = knip(["--production"]);

describe("knip.ts", () => {
  it("flags a file nothing imports and an export nothing imports", () => {
    expect(unusedFiles).toEqual([
      "eslint-rules/index.ts",
      "scripts/lib/orphan.ts",
    ]);
    expect(unusedExports).toEqual(["scripts/lib/used.ts#dead"]);
  });

  it("passes a script, a ui primitive, an export used in its file and a @keep", () => {
    expect(unusedFiles).not.toContain("scripts/run.ts");
    expect(unusedFiles).not.toContain("src/components/ui/primitive.tsx");
    expect(unusedExports).not.toContain("scripts/lib/used.ts#inFile");
    expect(unusedExports).not.toContain("scripts/lib/used.ts#kept");
  });

  it("flags, without the tests, a file and an export only a test imports", () => {
    expect(testOnly.files).toEqual([
      "scripts/lib/orphan.ts",
      "scripts/lib/tested.ts",
    ]);
    expect(testOnly.exports).toEqual([
      "scripts/lib/used.ts#dead",
      "scripts/lib/used.ts#testedOnly",
    ]);
  });

  it("passes, without the tests, what a script uses and a test fixture knip.ts names", () => {
    expect(testOnly.exports).not.toContain("scripts/lib/used.ts#used");
    expect(testOnly.files).not.toContain("eslint-rules/tester.ts");
    // Its entry, as the run drops eslint.config.ts; the other run reports it.
    expect(testOnly.files).not.toContain("eslint-rules/index.ts");
    expect(testOnly.files).not.toContain("src/components/ui/primitive.tsx");
  });
});
