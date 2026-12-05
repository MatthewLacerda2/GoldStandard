// Every locale carries every key: the third direction, between the locale
// files themselves. `ask.ts` can only check a key the code names in full; a
// key reached through a template head (t(`items.columns.${column}`)) or kept
// in `KEPT` is checked here, as is every other. A key one locale lacks shows
// its users the fallback language (`fallbackLng`, src/i18n/index.ts).
//
// Plural forms are compared by their base, not by suffix: each language has
// its own plural categories (CLDR, through `Intl.PluralRules`), so en holds
// `items.count_one` and `_other` where pt and es also need `_many`. So:
//   1. a plain key, or a plural group by its base, that one locale holds is
//      held by every locale; cardinal (`_one`) and ordinal (`_ordinal_one`)
//      groups are told apart, as i18next asks for each with its own option;
//   2. a locale's plural group holds every category its language uses. The
//      language is the file's name (`pt.json` is `pt`), as in i18next's
//      `resources`. A form the language never uses (`_zero` in en, which
//      i18next accepts for a count of 0) is not asked for, nor reported.
import { basename } from "node:path";
import { leafKeys, PLURAL_SUFFIX, type Locale } from "./find";

/** A key, and the locale files lacking it. */
export interface Gap {
  key: string;
  locales: string[];
}

/** The forms of one plural group a locale holds. */
interface Plural {
  base: string;
  type: Intl.PluralRuleType;
  categories: Set<string>;
}

/** A locale's keys as they are compared: plain keys as themselves, plural
 *  variants gathered under their group's name (`items.count (plural)`). */
function unitsOf(tree: unknown): Map<string, Plural | undefined> {
  const units = new Map<string, Plural | undefined>();
  for (const leaf of leafKeys(tree)) {
    const match = PLURAL_SUFFIX.exec(leaf);
    if (match === null) {
      units.set(leaf, undefined);
      continue;
    }
    const base = leaf.slice(0, match.index);
    const type = match[1] ? "ordinal" : "cardinal";
    const name = `${base} (${type === "ordinal" ? "ordinal " : ""}plural)`;
    const plural = units.get(name) ?? { base, type, categories: new Set() };
    plural.categories.add(match[2]);
    units.set(name, plural);
  }
  return units;
}

/** The key of one plural form: `items.count` + `many` -> `items.count_many`. */
const formKey = ({ base, type }: Plural, category: string) =>
  `${base}_${type === "ordinal" ? "ordinal_" : ""}${category}`;

/** Every key some locale lacks, by rules 1 and 2, with the locales lacking it. */
export function gapsIn(locales: Locale[]): Gap[] {
  const gaps = new Map<string, string[]>();
  const lacks = (key: string, file: string) =>
    gaps.set(key, [...(gaps.get(key) ?? []), file]);
  const held = locales.map(({ file, tree }) => ({
    file,
    units: unitsOf(tree),
  }));
  const every = new Set(held.flatMap(({ units }) => [...units.keys()]));
  for (const name of every) {
    for (const { file, units } of held) if (!units.has(name)) lacks(name, file);
  }
  for (const { file, units } of held) {
    const language = basename(file, ".json");
    for (const plural of units.values()) {
      if (plural === undefined) continue;
      const rules = new Intl.PluralRules(language, { type: plural.type });
      for (const category of rules.resolvedOptions().pluralCategories) {
        if (!plural.categories.has(category)) {
          lacks(formKey(plural, category), file);
        }
      }
    }
  }
  return [...gaps].map(([key, lacking]) => ({ key, locales: lacking }));
}
