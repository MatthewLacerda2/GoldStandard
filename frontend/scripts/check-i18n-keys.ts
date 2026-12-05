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
import { isReader, judge, readsIn } from "./i18n-keys/find";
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
 *  reason: a form or a context only one language has. An entry is a key, a
 *  namespace, or a plural group's base, and is held to a reason as `KEPT`. */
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

function everyKeyRead(): boolean {
  const { unused, staleKept } = judge(locales, readsIn(sources), KEPT);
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

/** Every key the code asks for that a locale lacks: check 2's findings. */
const missing = missingFrom(locales, asksIn(sources));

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

/** Whether check 2 already named this gap: the same key, lacking in the same
 *  locales, said once. */
const askedFor = ({ subject, locales: lacking }: Gap) =>
  missing.some(
    ({ key, head, locales: asked }) =>
      !head && key === subject && lacking.every((l) => asked.includes(l)),
  );

function everyLocaleAlike(): boolean {
  const { gaps, staleUnshared, unnamed } = parityOf(locales, UNSHARED);
  const unasked = gaps.filter((gap) => !askedFor(gap));
  for (const file of unnamed) {
    console.error(
      `${NAME}: ${file} is named for no language Intl.PluralRules knows, so its plural forms` +
        " go unchecked — name the file for its language, as i18next's resources do (pt-BR.json).",
    );
  }
  for (const { key, locales: lacking } of unasked) {
    console.error(`${NAME}: ${key} is missing from ${lacking.join(", ")}`);
  }
  for (const entry of staleUnshared) {
    console.error(
      `${NAME}: UNSHARED names "${entry}" without a reason, or it excuses nothing (every locale has it now, or none) — give the reason or delete the entry.`,
    );
  }
  if (gaps.length + staleUnshared.length + unnamed.length === 0) return true;
  if (unasked.length + staleUnshared.length + unnamed.length === 0)
    return false;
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
