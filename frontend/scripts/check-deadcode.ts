// The frontend's dead-code gate (`bun run deadcode`, run by
// `make front-deadcode`). Four checks, each reported even when another fails:
//   1. knip (`knip.ts`): files, exports and dependencies nothing uses;
//   2. knip again, without the tests (`--production`): files, exports and
//      dependencies only a test uses (both runs: `deadcode/runs.ts`);
//   3. the tags knip skips an export for (`deadcode/keep.ts`): only the keep
//      tag, with a reason, on an export one of those runs would report
//      without it;
//   4. the locale keys nothing reads, the keys the code asks for that a
//      locale lacks, and the keys one locale has that another lacks
//      (`check-i18n-keys.ts`).
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { judgeTags, taggedExports } from "./deadcode/keep";
import { KNIP_RUNS, keptExports } from "./deadcode/runs";

const NAME = "check-deadcode";
const FRONTEND = join(import.meta.dirname, "..");
const KNIP = join(FRONTEND, "node_modules", ".bin", "knip");

const run = (command: string, args: string[]) =>
  spawnSync(command, args, { cwd: FRONTEND, stdio: "inherit" }).status === 0;

// Tag hints are off: check 3 judges the `@keep` tags, reasons included.
const KNIP_ARGS = ["--no-config-hints", "--no-tag-hints"];

function knip({ flags, fix }: (typeof KNIP_RUNS)[number]): boolean {
  if (run(KNIP, [...KNIP_ARGS, ...flags])) return true;
  console.error(`\n${fix}\n`);
  return false;
}

function tags(): boolean {
  // Knip asked for the kept exports only: those a run would report untagged.
  let stderr = "";
  const excusing = keptExports(KNIP_RUNS, (flags) => {
    const knipRun = spawnSync(
      KNIP,
      [
        ...["--no-config-hints", "--no-exit-code", "--reporter", "json"],
        ...["--include", "exports,types", "--tags", "+keep", ...flags],
      ],
      { cwd: FRONTEND, encoding: "utf8" },
    );
    stderr = knipRun.stderr ?? "";
    return knipRun.stdout ?? "";
  });
  if (typeof excusing === "string") {
    console.error(`${NAME}: ${excusing}\n${stderr}`);
    return false;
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
  ...KNIP_RUNS.map(knip),
  tags(),
  run("bun", ["scripts/check-i18n-keys.ts"]),
];
if (results.includes(false)) process.exit(1);
