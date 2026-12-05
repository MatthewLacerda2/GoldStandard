// The i18n part of the dead-code gate (`bun run deadcode`, run by
// `make front-deadcode`): both directions between `src/` and
// `src/i18n/locales/*.json`, and between the locales, each reported even when
// another fails:
//   1. every locale key is read somewhere in `src/` (`i18n-keys/find.ts` says
//      what counts as a read). Knip judges files, exports and dependencies; it
//      never opens the locale JSON;
//   2. every key `src/` asks for is in every locale (`i18n-keys/ask.ts` says
//      what counts as an ask). i18next shows a key it cannot find as the key;
//   3. every locale carries every key another one does, and every plural form
//      its language uses (`i18n-keys/parity.ts`): a key one locale lacks is
//      shown in the fallback language, however the code reaches it.
// A test file is neither: a key only a test asks for is shown to nobody.
import { readdirSync, readFileSync } from "node:fs";
import { join, relative } from "node:path";
import { asksIn, missingFrom } from "./i18n-keys/ask";
import { isReader, judge, pluralBase, readsIn } from "./i18n-keys/find";
import { parityOf, type Gap } from "./i18n-keys/parity";

const NAME = "check-i18n-keys";
const FRONTEND = join(import.meta.dirname, "..");
const SRC = join(FRONTEND, "src");
const LOCALES = join(SRC, "i18n", "locales");
const LOCALES_DIR = `${relative(FRONTEND, LOCALES)}/`;

/** Keys read in a way the check cannot see (`find.ts` lists the forms), each
 *  with its reason. An entry is a key or a namespace (`"items.status"` keeps
 *  every key under it). An entry without a reason, or that excuses nothing,
 *  is reported, so the list stays true. */
const KEPT: Readonly<Record<string, string>> = {};

/** Keys not every locale carries (`i18n-keys/parity.ts`), each with its
 *  reason: a form or a context only one language has. An entry is a key or
 *  one plural form (`"items.count_many"`), a namespace (`"items.status"`
 *  excuses every key under it), or a plural group's base (`"items.count"`),
 *  which excuses the group missing whole, not its forms one by one. An entry
 *  without a reason, or that excuses nothing, is reported, as in `KEPT`. */
const UNSHARED: Readonly<Record<string, string>> = {};

const locales = readdirSync(LOCALES)
  .filter((name) => name.endsWith(".json"))
  .map((file) => ({
    file,
    tree: JSON.parse(readFileSync(join(LOCALES, file), "utf8")) as unknown,
  }));
const sources = readdirSync(SRC, { recursive: true, encoding: "utf8" })
  .filter(isReader)
  .map((path) => ({
    file: path,
    text: readFileSync(join(SRC, path), "utf8"),
  }));

/** Check 1's findings: the keys nothing reads, the wrong `KEPT` entries. */
const { unused, staleKept } = judge(locales, readsIn(sources), KEPT);

function everyKeyRead(): boolean {
  for (const { key, files } of unused) {
    console.error(`${NAME}: ${key} (${files.join(", ")}) is read nowhere`);
  }
  for (const key of staleKept) {
    console.error(
      `${NAME}: KEPT names "${key}" without a reason, or it excuses nothing (read now, or in no locale) — give the reason or delete the entry.`,
    );
  }
  if (unused.length + staleKept.length === 0) return true;
  console.error(
    `\nDelete each unread key from every locale file in ${LOCALES_DIR}, or read it` +
      " in code. A key read in a way this check cannot see goes in KEPT" +
      " (scripts/check-i18n-keys.ts) with the reason.\n",
  );
  return false;
}

/** Check 2's findings: every key the code asks for that a locale lacks. */
const asks = asksIn(sources);
const missing = missingFrom(locales, asks);

function everyAskHad(): boolean {
  for (const { key, head, files, locales: lacking } of missing) {
    const asked = head ? `a key under ${key}…` : key;
    console.error(
      `${NAME}: ${asked} (asked for in ${files.join(", ")}) is missing from ${lacking.join(", ")}`,
    );
  }
  if (missing.length === 0) return true;
  console.error(
    `\nAdd each missing key to every locale file named, in ${LOCALES_DIR}, or fix the` +
      " call to ask for a key that exists. i18next shows a key it cannot find as the key" +
      " itself, or in the fallback language.\n",
  );
  return false;
}

/** Whether check 2 already named this gap, so it is said once: the key, the
 *  base of a group missing whole, or a head above it, lacking in the same
 *  locales. */
const askedFor = ({ key: gapKey, plural, locales: lacking }: Gap) =>
  missing.some(
    ({ key, head, locales: asked }) =>
      lacking.every((file) => asked.includes(file)) &&
      (head
        ? gapKey.startsWith(key)
        : key === gapKey || (plural?.whole === true && key === plural.base)),
  );

/** Whether check 1 already named this gap: a key nothing reads wants
 *  deleting, not adding. A plural gap goes by its group's forms. */
const unread = new Set(unused.map(({ key }) => key));
const unreadBases = new Set(unused.map(({ key }) => pluralBase(key)));
const readNowhere = ({ key, plural }: Gap) =>
  unread.has(key) || (plural !== undefined && unreadBases.has(plural.base));

function everyLocaleAlike(): boolean {
  const counted = new Set(
    asks.filter((ask) => ask.counted && !ask.head).map(({ key }) => key),
  );
  const { gaps, staleUnshared, unnamed } = parityOf(locales, UNSHARED, counted);
  const said = gaps.filter((gap) => !askedFor(gap) && !readNowhere(gap));
  for (const file of unnamed) {
    console.error(
      `${NAME}: ${file} is named for no language Intl.PluralRules knows, so its plural forms` +
        " go unchecked — name the file for its language, as i18next's resources do (pt-BR.json).",
    );
  }
  for (const { key, locales: lacking } of said) {
    console.error(`${NAME}: ${key} is missing from ${lacking.join(", ")}`);
  }
  for (const entry of staleUnshared) {
    console.error(
      `${NAME}: UNSHARED names "${entry}" without a reason, or it excuses nothing (every locale has it now, or none) — give the reason or delete the entry.`,
    );
  }
  if (gaps.length + staleUnshared.length + unnamed.length === 0) return true;
  if (said.length + staleUnshared.length + unnamed.length === 0) return false;
  console.error(
    `\nEvery locale carries every key another one has, and every plural form its own` +
      " language uses (Intl.PluralRules: en one/other, pt and es one/many/other). For each" +
      ` key named, add it, translated, to the locale files named, in ${LOCALES_DIR}; or,` +
      " after a rename, delete it where it is stale. A plural group, `key (plural)`, is its" +
      " forms `key_one`, `key_other`, ... A key not every locale needs goes in UNSHARED" +
      " (scripts/check-i18n-keys.ts) with the reason.\n",
  );
  return false;
}

const results = [everyKeyRead(), everyAskHad(), everyLocaleAlike()];
if (results.includes(false)) process.exit(1);
console.log(
  `${NAME}: ${locales.length} locales, ${sources.length} source files, every key read, every key asked for there, and every locale alike.`,
);
