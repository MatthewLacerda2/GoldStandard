import type { KnipConfig } from "knip";

// The whole-program half of the dead-code gate (`scripts/check-deadcode.ts`,
// run by `make front-deadcode`): files nothing imports, exports nothing
// imports, and dependencies nothing uses. ESLint and tsc see one file at a
// time.
//
// Most entry points come from knip's plugins, which read this repo's own
// config: vite (index.html -> src/main.tsx), TanStack Router (the generated
// src/routeTree.gen.ts, which imports every file route, so a route file it
// does not list is reported), eslint (eslint.config.ts -> eslint-rules/),
// vitest (every *.test.ts) and package.json's scripts. An entry file's own
// exports are never reported; what it imports is followed.
//
// The gate runs knip twice. The second run, `knip --production`, starts only
// from the entries marked `!` here and the app's own (which the vite and
// router plugins mark), leaving out the tests and the tools' config files,
// and reports only within the project files marked `!`: what it finds is
// code only a test keeps alive, a path nothing runs, whose test proves
// nothing. Knip passes its command-line flags to this function.
const config: KnipConfig = ({ production, strict }) => ({
  entry: [
    // Run directly (`bun scripts/<name>.ts`), whether package.json names them
    // or not. Their helper modules in subfolders are judged like any other.
    "scripts/*.ts!",
    // The house ESLint rules. eslint.config.ts imports them, but the
    // production run (`--strict` implies it) drops every tool's config file,
    // so that run alone starts here: the other still reports the rules
    // unused once eslint.config.ts stops loading them.
    ...(production || strict ? ["eslint-rules/index.ts!"] : []),
    // Vendored shadcn primitives keep their whole API, the parts nothing uses
    // yet included, and so do the dependencies they import (lucide-react):
    // the template ships the set a page composes from (frontend/CLAUDE.md,
    // never hand-roll a control), added with `bunx shadcn add` and never
    // trimmed, so the next page finds `<Select>` there rather than rolling one.
    "src/components/ui/**!",
  ],
  // Every source file, as knip's default has it; the production run leaves
  // out the ones that exist to serve tests, which only tests import.
  project: [
    "**/*.{js,mjs,cjs,jsx,ts,tsx,mts,cts}!",
    // The RuleTester set-up every house rule's test shares.
    "!eslint-rules/tester.ts!",
    // The TypeScript program the contract gate's tests analyze.
    "!scripts/contract/fixture-program.ts!",
  ],
  // An export used in its own file is alive; whether it needs `export` is a
  // style question, not dead code.
  ignoreExportsUsedInFile: true,
  // The exception, written on the export itself with its reason:
  //   /** @keep <why nothing imports it yet, and why it stays> */
  // Knip reads a tag in any comment before an export, so
  // `scripts/check-deadcode.ts` fails every other spelling, a tag without a
  // reason, one on an export knip would not report anyway, and the tags knip
  // skips whatever this says (`@public`, `@beta`, `@alias`).
  tags: ["-keep"],
});

export default config;
