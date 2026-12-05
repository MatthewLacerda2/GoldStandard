// @vitest-environment node
// An ESLint directive comment, `eslint-enable` aside, says why, after ` -- `.
// The rule is the community plugin's `require-description`, so this holds the
// wiring rather than the rule: it lints text through the real
// `eslint.config.ts`, as each kind of file the config covers.
import { join } from "node:path";
import { ESLint } from "eslint";
import { beforeAll, describe, expect, it } from "vitest";

const FRONTEND = join(import.meta.dirname, "..");
const RULE = "@eslint-community/eslint-comments/require-description";

const eslint = new ESLint({ cwd: FRONTEND });

/** The lines `RULE` flags in `code`, linted as if it were the file `path`. */
async function flagged(code: string, path: string): Promise<number[]> {
  const [result] = await eslint.lintText(code, {
    filePath: join(FRONTEND, path),
  });
  return (result?.messages ?? [])
    .filter((message) => message.ruleId === RULE)
    .map((message) => message.line);
}

// Tracked files, so the type-aware parser finds each in a TypeScript project.
const PATHS = [
  "src/main.tsx",
  "scripts/check-contract.ts",
  "eslint-rules/index.ts",
  "eslint.config.ts",
];

// The first lint of each project builds its TypeScript program, which takes
// longer than a test's default timeout.
beforeAll(async () => {
  await Promise.all(PATHS.map((path) => flagged("", path)));
}, 60_000);

describe.each(PATHS)("a directive comment in %s", (path) => {
  it.each([
    ["a bare disable", "/* eslint-disable */\nexport const x = 1;"],
    [
      "a rule disabled for the next line",
      "// eslint-disable-next-line no-console\nconsole.log(1);",
    ],
    ["a rule disabled on its line", "console.log(1); // eslint-disable-line"],
    [
      "a rule turned off by inline config",
      "/* eslint local/no-marker-comment: off */\nexport const x = 1;",
    ],
    ["a global declared", "/* global appVersion */\nexport const x = 1;"],
  ])("fails without a reason: %s", async (_, code) => {
    expect(await flagged(code, path)).toEqual([1]);
  });

  it.each([
    [
      "a rule disabled for the next line",
      "// eslint-disable-next-line no-console -- the CLI prints\nconsole.log(1);",
    ],
    [
      "a rule turned off by inline config",
      "/* eslint no-console: off -- the CLI prints */\nconsole.log(1);",
    ],
    ["an enable, which only restores rules", "/* eslint-enable */\n"],
  ])(
    "passes with a reason, or with nothing to explain: %s",
    async (_, code) => {
      expect(await flagged(code, path)).toEqual([]);
    },
  );

  it("fails a bare file-wide disable, though it silences what follows", async () => {
    // A file-wide disable silences the rule too, but not on its own line, so
    // the file still fails: on line 3, not on the bare comment below it.
    const code =
      "// eslint-disable-next-line no-console\nconsole.log(1);\n" +
      "/* eslint-disable */\n// eslint-disable-next-line no-console\n";
    expect(await flagged(code, path)).toEqual([1, 3]);
  });
});
