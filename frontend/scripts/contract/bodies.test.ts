// @vitest-environment node
// The bodies the frontend sends against the ones the backend takes: a field
// one side has and the other lacks, a field sent as another type or null, a
// required field the frontend may leave out, and a body only one side has.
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

/** The findings when `send` (a call's options) is posted, with `RowIn` typed so. */
const sending = (send: string, rowIn = "a: string; b?: string | null") =>
  collectOf(
    {
      "src/lib/schemas/rows.ts": `export interface RowIn { ${rowIn} }`,
      "src/lib/api/rows.ts": `
        import { request } from "./client";
        import type { RowIn } from "../schemas/rows";
        const post = <T>(body: T) => ({ method: "POST", body });
        export const save = (row: RowIn) => request<void>("/rows", ${send});`,
    },
    spec(),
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
      "phantom lib/schemas/rows.ts#RowIn.c: not in RowIn",
    ]);
  });

  it("is red when a field is sent as another type, or null as never taken", () => {
    expect(sending(POST, "a: number; b?: string | null")).toEqual([
      "mismatched RowIn.a: sent as a number, taken as a string",
    ]);
    expect(sending(POST, "a: string | null; b?: string | null")).toEqual([
      "mismatched RowIn.a: sent as a string or null, taken as a string",
    ]);
  });

  it("is red when a field the backend requires may be left out", () => {
    const leftOut =
      "mismatched RowIn.a: may be left out, and the backend requires it";
    expect(sending(POST, "a?: string; b?: string | null")).toEqual([leftOut]);
    expect(sending(POST, "a: string | undefined; b?: string | null")).toEqual([
      leftOut,
    ]);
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
});
