// @vitest-environment node
import { describe, expect, it } from "vitest";
import type { Locale } from "./find";
import { parityOf } from "./parity";

const locales = (trees: Record<string, unknown>): Locale[] =>
  Object.entries(trees).map(([language, tree]) => ({
    file: `${language}.json`,
    tree,
  }));
/** The gaps, as `key: locales`, with nothing unshared. */
const gapsIn = (trees: Record<string, unknown>) =>
  parityOf(locales(trees), {}).gaps.map(
    ({ key, locales: lacking }) => `${key}: ${lacking.join(", ")}`,
  );

describe("parityOf", () => {
  it("names a key one locale lacks, and only the locales lacking it", () => {
    const columns = { name: "N", status: "S" };
    expect(
      gapsIn({
        en: { columns },
        pt: { columns: { name: "N" } },
        es: { columns },
      }),
    ).toEqual(["columns.status: pt.json"]);
  });

  it("names a plural group by its base when a locale has none of its forms", () => {
    expect(
      gapsIn({ en: { count_one: "1", count_other: "n" }, pt: { title: "T" } }),
    ).toEqual(["count (plural): pt.json", "title: en.json"]);
  });

  it("names each plural form a locale's own language uses and it lacks", () => {
    const counted = { count_one: "1", count_other: "n" };
    expect(gapsIn({ en: counted, pt: counted, es: counted })).toEqual([
      "count_many: pt.json, es.json",
    ]);
    expect(gapsIn({ en: counted, pt: { count_one: "1" } })).toEqual([
      "count_many: pt.json",
      "count_other: pt.json",
    ]);
  });

  it("passes en one/other against pt one/many/other, and a _zero only one has", () => {
    expect(
      gapsIn({
        en: { count_zero: "0", count_one: "1", count_other: "n" },
        pt: { count_one: "1", count_many: "m", count_other: "n" },
      }),
    ).toEqual([]);
  });

  it("passes keys that only look plural: steps one and two, a status other", () => {
    const wizard = { step_one: "First", step_two: "Second" };
    const status = { status_draft: "Draft", status_other: "Other" };
    expect(gapsIn({ en: { wizard, status }, pt: { wizard, status } })).toEqual(
      [],
    );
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
    const pt = { place_one: "1", place_many: "m", place_other: "n" };
    expect(gapsIn({ en, pt })).toEqual(["place (ordinal plural): pt.json"]);
    const { place_ordinal_few: _few, ...short } = en;
    expect(gapsIn({ en: short })).toEqual(["place_ordinal_few: en.json"]);
  });

  it("tells a plain key from a plural group of the same base", () => {
    const pt = { count_one: "1", count_many: "m", count_other: "n" };
    expect(gapsIn({ en: { count: "c" }, pt })).toEqual([
      "count: pt.json",
      "count (plural): en.json",
    ]);
  });

  it("excuses a key, one form, or a namespace UNSHARED names", () => {
    const trees = locales({
      en: { a: { title: "T" }, b: "B", count_one: "1", count_other: "n" },
      pt: {
        a: { title: "T", greeting_male: "Bem-vindo" },
        count_one: "1",
        count_other: "n",
      },
    });
    const unshared = {
      a: "pt greets by gender; en has one greeting",
      b: "en only: a hint pt does not show",
      count_many: "pt's many form is written later",
    };
    expect(parityOf(trees, unshared)).toEqual({
      gaps: [],
      staleUnshared: [],
      unnamed: [],
    });
  });

  it("excuses by a base only the group missing whole, never its forms", () => {
    const counted = { count_one: "1", count_other: "n" };
    const trees = locales({
      en: counted,
      pt: { count_one: "1", count_many: "m" },
      es: {},
    });
    const { gaps } = parityOf(trees, { count: "es counts nothing yet" });
    expect(
      gaps.map(({ key, locales: lacking }) => `${key}: ${lacking}`),
    ).toEqual(["count_other: pt.json"]);
  });

  it("reports an entry that excuses nothing, and one without a reason though it excuses", () => {
    const trees = locales({ en: { a: "A", b: "B" }, pt: {} });
    const unshared = { a: "en only", b: " ", gone: "excuses nothing" };
    const { gaps, staleUnshared } = parityOf(trees, unshared);
    expect(gaps).toEqual([]);
    expect(staleUnshared).toEqual(["b", "gone"]);
  });

  it("takes a key the code asks for with a count as a plural group, though it holds only other", () => {
    const trees = locales({ en: { count_other: "n" } });
    expect(parityOf(trees, {}).gaps).toEqual([]);
    expect(parityOf(trees, {}, new Set(["count"])).gaps).toEqual([
      {
        key: "count_one",
        locales: ["en.json"],
        plural: { base: "count", whole: false },
      },
    ]);
  });

  it("names a locale file that is named for no known language, and skips its plural forms", () => {
    const counted = { count_one: "1", count_other: "n" };
    const { gaps, unnamed } = parityOf(
      locales({ en: counted, pt_BR: counted, xx: counted }),
      {},
    );
    expect(unnamed).toEqual(["pt_BR.json", "xx.json"]);
    expect(gaps).toEqual([]);
  });
});
