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
//      `resources`; a name `Intl.PluralRules` does not know is reported. A
//      form the language never uses (`_zero` in en, which i18next accepts for
//      a count of 0) is not asked for, nor reported.
// A key whose name only looks plural is not a group. It is one when the code
// asks for its base with a `count` (`ask.ts`), or the locales together hold
// its `other` form (every language uses `other`) and one more:
// `wizard.step_one` and `_two` are two steps, `items.status_other` beside
// `items.status_draft` is a status, each compared as a plain key.
//
// A key not every locale needs (a form only one language has, say) goes in
// `UNSHARED` (check-i18n-keys.ts) with the reason. An entry excuses the gap
// it names exactly (`a.title`, one form `a.count_many`), every gap under a
// namespace (`a`), or a plural group missing whole, by its base (`a.count`);
// a base does not excuse the group's forms one by one.
import { basename } from "node:path";
import { leafKeys, PLURAL_SUFFIX, type Locale } from "./find";

/** A key some locales lack. A plural group's gap says its base, and whether
 *  the group is missing whole (`a.count (plural)`) or one form of it. */
export interface Gap {
  key: string;
  locales: string[];
  plural?: { base: string; whole: boolean };
}

/** The gaps, the `unshared` entries that are wrong (no reason, or excusing
 *  nothing), and the locale files whose name is no language. */
export interface Parity {
  gaps: Gap[];
  staleUnshared: string[];
  unnamed: string[];
}

/** One plural form: `a.count_many` is `a.count`, cardinal, `many`. */
interface Form {
  base: string;
  type: Intl.PluralRuleType;
  category: string;
}

/** The forms of one plural group a locale holds. */
interface Plural {
  base: string;
  type: Intl.PluralRuleType;
  categories: Set<string>;
}

/** The plural form a key is named as, when it is named as one. */
function formOf(key: string): Form | undefined {
  const match = PLURAL_SUFFIX.exec(key);
  if (match === null) return undefined;
  const type = match[1] ? "ordinal" : "cardinal";
  return { base: key.slice(0, match.index), type, category: match[2] };
}

const groupOf = ({ base, type }: { base: string; type: string }) =>
  `${base} (${type === "ordinal" ? "ordinal " : ""}plural)`;

/** The key of one plural form: `a.count` + `many` -> `a.count_many`. */
const formKey = ({ base, type }: Plural, category: string) =>
  `${base}_${type === "ordinal" ? "ordinal_" : ""}${category}`;

/** The plural groups the locales together hold: those the code counts, and
 *  any with `other` and one more form. */
function pluralGroups(leaves: string[][], counted: Set<string>): Set<string> {
  const forms = new Map<string, { base: string; categories: Set<string> }>();
  for (const key of leaves.flat()) {
    const form = formOf(key);
    if (form === undefined) continue;
    const group = forms.get(groupOf(form)) ?? {
      base: form.base,
      categories: new Set(),
    };
    forms.set(groupOf(form), group);
    group.categories.add(form.category);
  }
  const groups = [...forms].filter(
    ([, { base, categories }]) =>
      counted.has(base) || (categories.has("other") && categories.size > 1),
  );
  return new Set(groups.map(([group]) => group));
}

/** A locale's keys as they are compared: plain keys as themselves, the forms
 *  of a plural group gathered under its name (`a.count (plural)`). */
function unitsOf(leaves: string[], groups: Set<string>) {
  const units = new Map<string, Plural | undefined>();
  for (const key of leaves) {
    const form = formOf(key);
    const group = form && groupOf(form);
    if (form === undefined || group === undefined || !groups.has(group)) {
      units.set(key, undefined);
      continue;
    }
    const { base, type, category } = form;
    const plural = units.get(group) ?? { base, type, categories: new Set() };
    plural.categories.add(category);
    units.set(group, plural);
  }
  return units;
}

/** Whether `Intl.PluralRules` knows the language a locale file is named for. */
function known(language: string): boolean {
  try {
    return Intl.PluralRules.supportedLocalesOf([language]).length > 0;
  } catch {
    return false; // Not a language tag at all: `pt_BR`.
  }
}

/** Whether an `unshared` entry excuses a gap: by its exact key, a namespace
 *  above it, or, for a group missing whole, its base. */
const excuses = (entry: string, { key, plural }: Gap) =>
  key === entry ||
  key.startsWith(`${entry}.`) ||
  (plural?.whole === true && plural.base === entry);

/** Every key some locale lacks, by rules 1 and 2, less what `unshared`
 *  excuses. `counted` holds the keys the code asks for with a `count`. */
export function parityOf(
  locales: Locale[],
  unshared: Readonly<Record<string, string>>,
  counted: Set<string> = new Set(),
): Parity {
  const found = new Map<string, Gap>();
  const lacks = (key: string, file: string, plural?: Gap["plural"]) => {
    const gap = found.get(key) ?? { key, locales: [], plural };
    gap.locales.push(file);
    found.set(key, gap);
  };
  const leaves = locales.map(({ tree }) => leafKeys(tree));
  const groups = pluralGroups(leaves, counted);
  const held = locales.map(({ file }, i) => ({
    file,
    language: basename(file, ".json"),
    units: unitsOf(leaves[i], groups),
  }));
  const every = new Map(held.flatMap(({ units }) => [...units]));
  for (const [name, plural] of every) {
    for (const { file, units } of held) {
      if (units.has(name)) continue;
      lacks(name, file, plural && { base: plural.base, whole: true });
    }
  }
  const unnamed = held.filter(({ language }) => !known(language));
  for (const { file, language, units } of held) {
    if (unnamed.some((locale) => locale.file === file)) continue;
    for (const plural of units.values()) {
      if (plural === undefined) continue;
      const rules = new Intl.PluralRules(language, { type: plural.type });
      for (const category of rules.resolvedOptions().pluralCategories) {
        if (plural.categories.has(category)) continue;
        lacks(formKey(plural, category), file, {
          base: plural.base,
          whole: false,
        });
      }
    }
  }
  const excusing = new Set<string>();
  const gaps = [...found.values()].filter((gap) => {
    const entry = Object.keys(unshared).find((e) => excuses(e, gap));
    if (entry !== undefined) excusing.add(entry);
    return entry === undefined;
  });
  const staleUnshared = Object.entries(unshared)
    .filter(([entry, why]) => !excusing.has(entry) || !/\w/.test(why))
    .map(([entry]) => entry);
  return { gaps, staleUnshared, unnamed: unnamed.map(({ file }) => file) };
}
