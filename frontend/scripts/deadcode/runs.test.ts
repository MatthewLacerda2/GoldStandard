// @vitest-environment node
import { describe, expect, it } from "vitest";
import { KNIP_RUNS, keptExports } from "./runs";

const json = (...names: string[]) =>
  JSON.stringify({
    issues: [
      { file: "src/a.ts", exports: names.map((name) => ({ name })), types: [] },
    ],
  });

describe("KNIP_RUNS", () => {
  it("runs knip with every use counted, then without the tests", () => {
    expect(KNIP_RUNS.map(({ flags }) => flags)).toEqual([[], ["--production"]]);
  });
});

describe("keptExports", () => {
  it("excuses what any run would report, the test-only run's included", () => {
    const report = (flags: string[]) =>
      flags.includes("--production")
        ? json("unused", "testOnly")
        : json("unused");
    expect(keptExports(KNIP_RUNS, report)).toEqual(
      new Set(["src/a.ts#unused", "src/a.ts#testOnly"]),
    );
  });

  it("says so when a run did not answer", () => {
    const report = (flags: string[]) => (flags.length > 0 ? "" : json());
    expect(keptExports(KNIP_RUNS, report)).toMatch(/^knip could not run: /);
  });
});
