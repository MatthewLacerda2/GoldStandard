// The frontend's dead-code gate (`bun run deadcode`, run by
// `make front-deadcode`). Four checks, each reported even when another fails:
//   1. knip (`knip.ts`): files, exports and dependencies nothing uses;
//   2. knip again, without the tests (`--production`): files, exports and
//      dependencies only a test uses;
//   3. the tags knip skips an export for (`deadcode/keep.ts`): only the keep
//      tag, with a reason, on an export one of those runs would report
//      without it;
//   4. the locale keys nothing reads, and the keys the code asks for that a
//      locale lacks (`check-i18n-keys.ts`).
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { judgeTags, reportedExports, taggedExports } from "./deadcode/keep";

const NAME = "check-deadcode";
const FRONTEND = join(import.meta.dirname, "..");
const KNIP = join(FRONTEND, "node_modules", ".bin", "knip");

const run = (command: string, args: string[]) =>
  spawnSync(command, args, { cwd: FRONTEND, stdio: "inherit" }).status === 0;

// Tag hints are off: check 3 judges the `@keep` tags, reasons included.
const KNIP_ARGS = ["--no-config-hints", "--no-tag-hints"];

function knip(): boolean {
  if (run(KNIP, KNIP_ARGS)) return true;
  console.error(
    "\nDelete what knip names: the file, the `export` (or the whole symbol, if nothing in" +
      " its file uses it either), or the dependency (`bun remove <name>`). An export that" +
      " stays on purpose says why on itself: `/** @keep <why> */`. A file a tool reaches" +
      " that knip does not see is an entry in knip.ts, with the reason.\n",
  );
  return false;
}

function testOnly(): boolean {
  if (run(KNIP, [...KNIP_ARGS, "--production"])) return true;
  console.error(
    "\nWhat knip names above, only a test uses: no app page, script or rule runs it, so" +
      " its test proves nothing. Delete it with the test that exercises it, or use it" +
      " where it was meant to be used. A dependency only a test imports moves to" +
      " devDependencies. A file that exists to serve tests (a shared fixture) is a" +
      " `!<file>!` line in knip.ts's project, with the reason.\n",
  );
  return false;
}

/** The exports one knip run (`extra` its flags) would report untagged. */
function wouldReport(extra: string[]): Set<string> | string {
  const knipRun = spawnSync(
    KNIP,
    [
      ...["--no-config-hints", "--no-exit-code", "--reporter", "json"],
      ...["--include", "exports,types", "--tags", "+keep", ...extra],
    ],
    { cwd: FRONTEND, encoding: "utf8" },
  );
  const reported = reportedExports(knipRun.stdout ?? "");
  return typeof reported === "string"
    ? `${reported}\n${knipRun.stderr ?? ""}`
    : reported;
}

function tags(): boolean {
  // Knip asked for the kept exports only, in both runs: those a run would
  // report untagged, unused or used only by a test.
  const excusing = new Set<string>();
  for (const reported of [wouldReport([]), wouldReport(["--production"])]) {
    if (typeof reported === "string") {
      console.error(`${NAME}: ${reported}`);
      return false;
    }
    reported.forEach((key) => excusing.add(key));
  }
  // Every TypeScript file knip can read: tracked, or new and not ignored.
  const listed = spawnSync(
    "git",
    ["ls-files", "--cached", "--others", "--exclude-standard", "*.ts", "*.tsx"],
    { cwd: FRONTEND, encoding: "utf8" },
  );
  const sources = listed.stdout
    .split("\n")
    .filter(Boolean)
    .map((file) => ({
      file,
      text: readFileSync(join(FRONTEND, file), "utf8"),
    }));
  const wrong = judgeTags(taggedExports(sources), excusing);
  for (const line of wrong) console.error(`${NAME}: ${line}`);
  if (wrong.length === 0) return true;
  console.error(
    "\nAn export that stays on purpose says why on itself, once: `/** @keep <why> */`." +
      " Delete a keep tag on an export something imports now, and any @public, @beta or" +
      " @alias: knip skips those with no reason asked.\n",
  );
  return false;
}

const results = [
  knip(),
  testOnly(),
  tags(),
  run("bun", ["scripts/check-i18n-keys.ts"]),
];
if (results.includes(false)) process.exit(1);
