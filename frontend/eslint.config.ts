import js from "@eslint/js";
import tseslint from "typescript-eslint";
import reactHooks from "eslint-plugin-react-hooks";
import betterTailwind from "eslint-plugin-better-tailwindcss";
import eslintComments from "@eslint-community/eslint-plugin-eslint-comments";
import local from "./eslint-rules/index";

// Classes that are legitimately not Tailwind utilities (e.g. structural hooks),
// so the color allowlist rule must not flag them as unregistered.
const NON_TAILWIND_CLASSES = ["^dark$", "^group($|/)", "^peer($|/)"];

// The two long-standing hooks rules, which we grade explicitly below. Every
// other rule the react-hooks preset enables is a React Compiler diagnostic.
const CLASSIC_HOOK_RULES = new Set([
  "react-hooks/rules-of-hooks",
  "react-hooks/exhaustive-deps",
]);

// React Compiler used to be one switch (`react-compiler/react-compiler`) in its
// own plugin; it now ships as individual rules inside eslint-plugin-react-hooks.
// The preset grades most of them as errors — we keep them advisory, the way the
// single switch was, so compiler feedback informs without blocking the gate.
const reactCompilerRules = Object.fromEntries(
  Object.keys(reactHooks.configs.flat["recommended-latest"].rules)
    .filter((rule) => !CLASSIC_HOOK_RULES.has(rule))
    .map((rule) => [rule, "warn"] as const),
);

export default tseslint.config(
  {
    ignores: ["dist/**", "node_modules/**", "src/routeTree.gen.ts"],
  },
  js.configs.recommended,
  ...tseslint.configs.recommended,
  // Every file ESLint lints: a directive comment (`eslint-disable*`,
  // `/* eslint <rule>: off */`, `/* global */`...) says why, after ` -- `, as
  // every other exception in the repository does
  // (`eslint-disable-next-line <rule> -- <why>`). `eslint-enable` only
  // restores rules, so it has nothing to explain.
  {
    plugins: { "@eslint-community/eslint-comments": eslintComments },
    rules: {
      "@eslint-community/eslint-comments/require-description": [
        "error",
        { ignore: ["eslint-enable"] },
      ],
    },
  },
  // App + plugin source.
  {
    files: ["**/*.{ts,tsx}"],
    // `projectService` gives the parser a TypeScript program, which is what the
    // promise rules below read types from. Every linted file is covered by
    // `tsconfig.json`'s `include`, so no file needs a project of its own.
    languageOptions: {
      parserOptions: {
        projectService: true,
        tsconfigRootDir: import.meta.dirname,
      },
    },
    plugins: {
      local,
      "react-hooks": reactHooks,
      "better-tailwindcss": betterTailwind,
    },
    settings: {
      "better-tailwindcss": {
        entryPoint: "src/styles.css",
      },
    },
    rules: {
      // --- Local house rules: all ERROR. ---
      "local/one-exported-component-per-file": "error",
      "local/no-arbitrary-text": "error",
      "local/no-legacy-text-scale": "error",
      "local/no-color-literal": "error",
      "local/no-hand-rolled-form-control": "error",
      "local/no-redundant-font-utility": "error",
      "local/no-untranslated-text": "error",
      // A comment promising work later: do it now, or file an issue.
      "local/no-marker-comment": "error",

      // --- Color allowlist via the real theme. ---
      "better-tailwindcss/no-unknown-classes": [
        "error",
        { ignore: NON_TAILWIND_CLASSES },
      ],

      // --- TypeScript hygiene. ---
      "@typescript-eslint/no-unused-vars": [
        "error",
        { argsIgnorePattern: "^_", varsIgnorePattern: "^_" },
      ],
      "@typescript-eslint/no-shadow": "error",
      "no-shadow": "off",

      // --- Promise handling (type-aware). An un-awaited promise is either a
      // bug or a deliberate fire-and-forget; these force it to say which. ---
      "@typescript-eslint/no-floating-promises": "error",
      "@typescript-eslint/no-misused-promises": "error",
      "@typescript-eslint/await-thenable": "error",

      // --- React hooks correctness. ---
      "react-hooks/rules-of-hooks": "error",
      "react-hooks/exhaustive-deps": "warn",

      // --- React Compiler diagnostics. ---
      ...reactCompilerRules,

      // --- File length, in lines of code: blank and comment lines are free. ---
      "max-lines": [
        "error",
        { max: 550, skipBlankLines: true, skipComments: true },
      ],
    },
  },
  // mock-*.ts files are exempt from max-lines.
  {
    files: ["**/mock-*.ts"],
    rules: { "max-lines": "off" },
  },
  // components/ui primitives are vendored shadcn code: exempt from the
  // design-system, one-component, and color-allowlist rules.
  {
    files: ["src/components/ui/**"],
    rules: {
      "local/one-exported-component-per-file": "off",
      "local/no-hand-rolled-form-control": "off",
      "local/no-arbitrary-text": "off",
      "local/no-legacy-text-scale": "off",
      "local/no-color-literal": "off",
      "local/no-redundant-font-utility": "off",
      "local/no-untranslated-text": "off",
      "better-tailwindcss/no-unknown-classes": "off",
    },
  },
  // ESLint rule sources, the gate scripts and their tests are Node modules,
  // not DOM/Tailwind code.
  {
    files: ["eslint-rules/**", "scripts/**"],
    rules: {
      "better-tailwindcss/no-unknown-classes": "off",
      "local/no-hand-rolled-form-control": "off",
      "local/no-color-literal": "off",
      "local/no-untranslated-text": "off",
    },
  },
);
