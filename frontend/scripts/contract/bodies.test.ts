// @vitest-environment node
// The bodies the frontend sends against the ones the backend takes: a field
// one side has and the other lacks, a field sent as a type or a null the
// backend does not take, a required field the frontend may leave out, and a
// body only one side has, or one that may go missing.
import { describe, expect, it } from "vitest";
import { collectOf, ref, takes } from "./fixture-program";
import type { OpenApi, Schema } from "./openapi";

// `RowIn` takes `a`, a string it requires, and `b`, a string or null it does not.
const ROW_IN: Schema = {
  type: "object",
  properties: {
    a: { type: "string" },
    b: { anyOf: [{ type: "string" }, { type: "null" }] },
  },
  required: ["a"],
};
const spec = (
  operation: object = { requestBody: takes(ref("RowIn")) },
  rowIn: Schema = ROW_IN,
): OpenApi => ({
  paths: { "/rows": { post: { responses: {}, ...operation } } },
  components: { schemas: { RowIn: rowIn } },
});

/** The findings when `send` (a call's options) is posted by
 *  `save(${params})`, with `RowIn` typed so. */
const sending = (
  send: string,
  rowIn = "a: string; b?: string | null",
  { params = "row: RowIn", contract = spec() } = {},
) =>
  collectOf(
    {
      "src/lib/schemas/rows.ts": `export interface RowIn { ${rowIn} }`,
      "src/lib/api/rows.ts": `
        import { request } from "./client";
        import type { RowIn } from "../schemas/rows";
        const post = <T>(body: T) => ({ method: "POST", body });
        const held = { a: "x", b: null, extra: 1 };
        export const save = (${params}) => request<void>("/rows", ${send});`,
    },
    contract,
  ).map((f) => `${f.kind} ${f.key}${f.detail ? `: ${f.detail}` : ""}`);
const POST = `{ method: "POST", body: row }`;

describe("a request body", () => {
  it("is green when it mirrors the one the backend takes", () => {
    expect(sending(POST)).toEqual([]);
    // As the code types it: built by a helper, or `undefined` spelled out.
    expect(sending(`post(row)`)).toEqual([]);
    expect(sending(POST, "a: string; b?: string | null | undefined")).toEqual(
      [],
    );
  });

  it("is red when one side has a field the other lacks", () => {
    expect(sending(POST, "a: string")).toEqual(["unsent RowIn.b"]);
    expect(sending(POST, "a: string; b?: string | null; c: number")).toEqual([
      "phantom lib/schemas/rows.ts#RowIn.c body: not in RowIn",
    ]);
  });

  it("built as an object literal names the field it sends that the backend lacks", () => {
    expect(
      sending(`{ method: "POST", body: { a: row.a, b: null, extra: 1 } }`),
    ).toEqual(["phantom lib/api/rows.ts#save.body.extra body: not in RowIn"]);
    expect(sending(`{ method: "POST", body: held }`)).toEqual([
      "phantom lib/api/rows.ts#held.extra body: not in RowIn",
    ]);
  });

  it("is red when a field is sent as another type, or null as never taken", () => {
    expect(sending(POST, "a: number; b?: string | null")).toEqual([
      "mismatched RowIn.a body: sent as a number, taken as a string",
    ]);
    expect(sending(POST, "a: string | null; b?: string | null")).toEqual([
      "mismatched RowIn.a body: sent as a string or null, taken as a string",
    ]);
  });

  it("is green when it sends less than the backend takes", () => {
    // `b` only ever null, where a string or null is taken.
    expect(sending(`{ method: "POST", body: { a: row.a, b: null } }`)).toEqual(
      [],
    );
    // A number where a decimal takes a number or a string.
    const decimal: Schema = {
      ...ROW_IN,
      properties: {
        ...ROW_IN.properties,
        a: { anyOf: [{ type: "number" }, { type: "string" }] },
      },
    };
    const contract = spec(undefined, decimal);
    expect(sending(POST, "a: number; b?: string | null", { contract })).toEqual(
      [],
    );
  });

  it("is red when a field the backend requires may be left out", () => {
    const leftOut =
      "mismatched RowIn.a body: may be left out, and the backend requires it";
    expect(sending(POST, "a?: string; b?: string | null")).toEqual([leftOut]);
    expect(sending(POST, "a: string | undefined; b?: string | null")).toEqual([
      leftOut,
    ]);
  });

  it("keeps its findings apart from the answer's for a model used both ways", () => {
    const both = spec({
      requestBody: takes(ref("RowIn")),
      responses: {
        "200": { content: { "application/json": { schema: ref("RowIn") } } },
      },
    });
    const findings = collectOf(
      {
        "src/lib/schemas/rows.ts": `export interface RowIn { a?: number; b?: string | null }`,
        "src/lib/api/rows.ts": `
          import { request } from "./client";
          import type { RowIn } from "../schemas/rows";
          export const save = (row: RowIn) => request<RowIn>("/rows", { method: "POST", body: row });`,
        "src/use.ts": `
          import { save } from "./lib/api/rows";
          export const show = async () => { const r = await save({}); return [r.a, r.b]; };`,
      },
      both,
    ).map((f) => `${f.kind} ${f.key}: ${f.detail}`);
    expect(findings).toEqual([
      "mismatched RowIn.a: read as a number, sent as a string",
      "mismatched RowIn.a body: sent as a number, taken as a string",
    ]);
  });

  it("pairs through a tag on its type when the path is built out of sight", () => {
    const outOfSight = (tag: string) =>
      collectOf(
        {
          "src/lib/schemas/rows.ts": `${tag}\nexport interface RowIn { a: number; zzz: string }`,
          "src/lib/api/rows.ts": `
            import { request } from "./client";
            import type { RowIn } from "../schemas/rows";
            const at = (path: (n: number) => string) => (row: RowIn) =>
              request<void>(path(1), { method: "POST", body: row });
            export const save = at((n) => \`/rows/\${n}\`);`,
        },
        spec(),
      )
        .map((f) => `${f.kind} ${f.key}`)
        .filter((line) => line.endsWith(" body") || line.startsWith("unsent"));
    expect(outOfSight("/** @backend RowIn */")).toEqual([
      "mismatched RowIn.a body",
      "phantom lib/schemas/rows.ts#RowIn.zzz body",
      "unsent RowIn.b",
    ]);
    expect(outOfSight("")).toEqual(["unpaired lib/api/rows.ts#at body"]);
  });

  it("typed as nothing sends no field", () => {
    expect(sending(`{ method: "POST", body: row as unknown }`)).toEqual([
      "unsent RowIn.a",
      "unsent RowIn.b",
    ]);
  });
});

describe("a body only one side has", () => {
  const post = (operation: object, send: string) =>
    collectOf(
      {
        "src/lib/api/rows.ts": `
          import { request } from "./client";
          export const save = () => request<void>("/rows", ${send});`,
      },
      spec(operation),
    ).map((f) => `${f.kind} ${f.key}: ${f.detail}`);

  it("is red when the request sends one the backend does not take", () => {
    expect(post({}, `{ method: "POST", body: { a: "x" } }`)).toEqual([
      "mismatched POST /rows body: sent, and the backend takes no JSON body",
    ]);
  });

  it("is red when the backend requires one the request does not send", () => {
    const required = { requestBody: takes(ref("RowIn")) };
    expect(post(required, `{ method: "POST" }`)).toEqual([
      "mismatched POST /rows body: not sent, and the backend requires one",
    ]);
    const optional = { requestBody: takes(ref("RowIn"), false) };
    expect(post(optional, `{ method: "POST" }`)).toEqual([]);
  });

  it("is red when the backend requires one the request may leave undefined", () => {
    const params = "row?: RowIn";
    expect(sending(POST, undefined, { params })).toEqual([
      "mismatched POST /rows body: may be undefined or null, and the backend requires one",
    ]);
    const contract = spec({ requestBody: takes(ref("RowIn"), false) });
    expect(sending(POST, undefined, { params, contract })).toEqual([]);
  });
});
