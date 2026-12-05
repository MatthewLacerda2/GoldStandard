// @vitest-environment node
import { describe, expect, it } from "vitest";
import type { Locale } from "./find";
import { gapsIn } from "./parity";

const locales = (trees: Record<string, unknown>): Locale[] =>
  Object.entries(trees).map(([language, tree]) => ({
    file: `${language}.json`,
    tree,
  }));

describe("gapsIn", () => {
  it("names a key one locale lacks, and only the locales lacking it", () => {
    const columns = { name: "N", status: "S" };
    expect(
      gapsIn(
        locales({
          en: { columns },
          pt: { columns: { name: "N" } },
          es: { columns },
        }),
      ),
    ).toEqual([{ key: "columns.status", locales: ["pt.json"] }]);
  });

  it("names a plural group by its base when a locale has none of its forms", () => {
    expect(
      gapsIn(
        locales({
          en: { count_one: "1", count_other: "n" },
          pt: { title: "T" },
        }),
      ),
    ).toEqual([
      { key: "count (plural)", locales: ["pt.json"] },
      { key: "title", locales: ["en.json"] },
    ]);
  });

  it("names each plural form a locale's own language uses and it lacks", () => {
    expect(
      gapsIn(
        locales({
          en: { count_one: "1", count_other: "n" },
          pt: { count_one: "1", count_other: "n" },
          es: { count_one: "1", count_other: "n" },
        }),
      ),
    ).toEqual([{ key: "count_many", locales: ["pt.json", "es.json"] }]);
  });

  it("passes en one/other against pt one/many/other, and a _zero only one has", () => {
    expect(
      gapsIn(
        locales({
          en: { count_zero: "0", count_one: "1", count_other: "n" },
          pt: { count_one: "1", count_many: "m", count_other: "n" },
        }),
      ),
    ).toEqual([]);
  });

  it("tells an ordinal group from a cardinal one, each by its own categories", () => {
    const en = {
      place_one: "1",
      place_other: "n",
      place_ordinal_one: "1st",
      place_ordinal_two: "2nd",
      place_ordinal_few: "3rd",
      place_ordinal_other: "nth",
    };
    expect(
      gapsIn(
        locales({
          en,
          pt: { place_one: "1", place_many: "m", place_other: "n" },
        }),
      ),
    ).toEqual([{ key: "place (ordinal plural)", locales: ["pt.json"] }]);
    const { place_ordinal_few: _few, ...short } = en;
    expect(gapsIn(locales({ en: short }))).toEqual([
      { key: "place_ordinal_few", locales: ["en.json"] },
    ]);
  });

  it("tells a plain key from a plural group of the same base", () => {
    expect(
      gapsIn(
        locales({
          en: { count: "c" },
          pt: { count_one: "1", count_many: "m", count_other: "n" },
        }),
      ),
    ).toEqual([
      { key: "count", locales: ["pt.json"] },
      { key: "count (plural)", locales: ["en.json"] },
    ]);
  });
});
