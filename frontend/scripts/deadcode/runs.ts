// The knip runs the dead-code gate makes (`scripts/check-deadcode.ts`). Each
// is judged on its own, and the keep-tag check reads every one of them: a
// keep tag excuses an export that any run would report without it.
import { reportedExports } from "./keep";

interface KnipRun {
  /** The flags this run adds to knip's. */
  flags: string[];
  /** What to do about a finding, printed when the run fails. */
  fix: string;
}

export const KNIP_RUNS: KnipRun[] = [
  {
    flags: [],
    fix:
      "Delete what knip names: the file, the `export` (or the whole symbol, if nothing in" +
      " its file uses it either), or the dependency (`bun remove <name>`). An export that" +
      " stays on purpose says why on itself: `/** @keep <why> */`. A file a tool reaches" +
      " that knip does not see is an entry in knip.ts, with the reason.",
  },
  {
    // Without the tests: what only a test uses.
    flags: ["--production"],
    fix:
      "What knip names above, only a test uses: no app page, script or rule runs it, so" +
      " its test proves nothing. Delete it with the test that exercises it, or use it" +
      " where it was meant to be used. A dependency only a test imports moves to" +
      " devDependencies. A file that exists to serve tests (a shared fixture) is a" +
      " `!<file>!` line in knip.ts's project, with the reason.",
  },
];

/**
 * `file#name` of every export some run in `runs` would report without its
 * keep tag, or why knip did not answer. `report` runs knip with a run's
 * flags, asked for the kept exports only, and returns its JSON report.
 */
export function keptExports(
  runs: KnipRun[],
  report: (flags: string[]) => string,
): Set<string> | string {
  const kept = new Set<string>();
  for (const { flags } of runs) {
    const reported = reportedExports(report(flags));
    if (typeof reported === "string") return reported;
    reported.forEach((key) => kept.add(key));
  }
  return kept;
}
