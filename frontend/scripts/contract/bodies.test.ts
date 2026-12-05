// @vitest-environment node
// The bodies the frontend sends against the ones the backend takes, each call
// and each shape a body may have on its own: a required field it lacks or may
// leave out, a field it sends that the backend lacks, a field sent as a type
// or a null the backend does not take, and a body only one side has, or one
// that may go missing.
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

const lines = (findings: { kind: string; key: string; detail?: string }[]) =>
  findings.map((f) => `${f.kind} ${f.key}${f.detail ? `: ${f.detail}` : ""}`);

/** The findings when `send` (a call's options) is posted by
 *  `save(${params})`, with `RowIn` typed so; `more` adds to the module. */
const sending = (
  send: string,
  rowIn = "a: string; b?: string | null",
  { params = "row: RowIn", contract = spec(), more = "" } = {},
) =>
  lines(
    collectOf(
      {
        "src/lib/schemas/rows.ts": `export interface RowIn { ${rowIn} }`,
        "src/lib/api/rows.ts": `
        import { request } from "./client";
        import type { RowIn } from "../schemas/rows";
        const post = <T>(body: T) => ({ method: "POST", body });
        const held = { a: "x", b: null, extra: 1 };
        export const save = (${params}) => request<void>("/rows", ${send});
        ${more}`,
      },
      contract,
    ),
  );
const POST = `{ method: "POST", body: row }`;
/** How a finding about `save`'s body is keyed. */
const SAVE = "lib/api/rows.ts#save body";
const ABSENT =
  "the backend requires it, and the body does not carry it: the request is refused (422)";
const LEFT_OUT =
  "the backend requires it, and the body may leave it out: such a request is refused (422)";

describe("a request body", () => {
  it("is green when it mirrors the one the backend takes", () => {
    expect(sending(POST)).toEqual([]);
    // As the code types it: built by a helper, or `undefined` spelled out.
    expect(sending(`post(row)`)).toEqual([]);
    expect(sending(POST, "a: string; b?: string | null | undefined")).toEqual(
      [],
    );
  });

  it("is red when one side has a field the other lacks, unless the backend can go without it", () => {
    expect(sending(POST, "b?: string | null")).toEqual([
      `unsent ${SAVE} RowIn.a: ${ABSENT}`,
    ]);
    // `b` is optional: a body may leave it out (a partial update does).
    expect(sending(POST, "a: string")).toEqual([]);
    expect(sending(`{ method: "POST", body: { a: row.a } }`)).toEqual([]);
    expect(sending(POST, "a: string; b?: string | null; c: number")).toEqual([
      "phantom lib/schemas/rows.ts#RowIn.c body: not in RowIn",
    ]);
  });

  it("is judged call by call: another call sending a field covers none of this one's", () => {
    // `edit` leaves out `a`, which the backend requires; `save` sending it
    // says nothing of `edit`, whose request is refused.
    const more = `export const edit = () => request<void>("/rows", { method: "POST", body: { b: "x" } });`;
    expect(sending(POST, undefined, { more })).toEqual([
      `unsent lib/api/rows.ts#edit body RowIn.a: ${ABSENT}`,
    ]);
  });

  it("is judged shape by shape: each one a union may be sent as", () => {
    // `RowIn` requiring `c` as well: a `Short` is sent without it.
    const rowIn: Schema = {
      ...ROW_IN,
      properties: { ...ROW_IN.properties, c: { type: "string" } },
      required: ["a", "c"],
    };
    const contract = spec(undefined, rowIn);
    const more = `
      export interface Full { a: string; b?: string | null; c: string }
      export interface Short { a: string }`;
    expect(
      sending(POST, undefined, { params: "row: Full | Short", contract, more }),
    ).toEqual([`unsent ${SAVE} RowIn.c: ${ABSENT}`]);
    expect(
      sending(
        `{ method: "POST", body: f ? { a: "1", c: "2" } : { a: "1" } }`,
        undefined,
        { params: "f: boolean", contract },
      ),
    ).toEqual([`unsent ${SAVE} RowIn.c: ${ABSENT}`]);
  });

  it("with no field of its own carries none the backend requires", () => {
    for (const send of [
      `{ method: "POST", body: dict }`,
      `{ method: "POST", body: row as unknown as Record<string, string> }`,
    ])
      expect(
        sending(send, undefined, {
          params: "row: RowIn, dict: Record<string, string>",
        }),
        send,
      ).toEqual([`unsent ${SAVE} RowIn.a: ${ABSENT}`]);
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
      `mismatched ${SAVE} RowIn.a: sent as a number, taken as a string`,
    ]);
    expect(sending(POST, "a: string | null; b?: string | null")).toEqual([
      `mismatched ${SAVE} RowIn.a: sent as a string or null, taken as a string`,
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
    const leftOut = `unsent ${SAVE} RowIn.a: ${LEFT_OUT}`;
    expect(sending(POST, "a?: string; b?: string | null")).toEqual([leftOut]);
    expect(sending(POST, "a: string | undefined; b?: string | null")).toEqual([
      leftOut,
    ]);
  });

  it("names both when a required field may be left out and is mistyped too", () => {
    expect(sending(POST, "a?: number; b?: string | null")).toEqual([
      `mismatched ${SAVE} RowIn.a: sent as a number, taken as a string`,
      `unsent ${SAVE} RowIn.a: ${LEFT_OUT}`,
    ]);
  });

  it("sends a Date as the string JSON makes of it", () => {
    expect(sending(POST, "a: Date; b?: string | null")).toEqual([]);
    expect(sending(POST, "a: string; b?: Date | null")).toEqual([]);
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
    );
    expect(lines(findings)).toEqual([
      `mismatched ${SAVE} RowIn.a: sent as a number, taken as a string`,
      "mismatched RowIn.a: read as a number, sent as a string",
      `unsent ${SAVE} RowIn.a: ${LEFT_OUT}`,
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
        .filter((line) => line.includes(" body"));
    expect(outOfSight("/** @backend RowIn */")).toEqual([
      "mismatched lib/api/rows.ts#at body RowIn.a",
      "phantom lib/schemas/rows.ts#RowIn.zzz body",
    ]);
    expect(outOfSight("")).toEqual(["unpaired lib/api/rows.ts#at body"]);
  });

  it("typed as nothing sends no field, nor do options typed as nothing", () => {
    expect(sending(`{ method: "POST", body: row as unknown }`)).toEqual([
      `unsent ${SAVE} RowIn.a: ${ABSENT}`,
    ]);
    // `any` options are no proof the body was left out: a body typed as nothing.
    expect(
      sending(`{ ...init, method: "POST" }`, undefined, {
        params: "init: any",
      }).filter((line) => line.includes(" body ")),
    ).toEqual([`unsent ${SAVE} RowIn.a: ${ABSENT}`]);
  });

  it("is read from each shape a union of options may have", () => {
    // `{ ...init, method }` with `init` one of two shapes, one carrying no body.
    const params = `init: { body: RowIn } | { tag: string }`;
    expect(
      sending(`{ ...init, method: "POST" }`, "a: number; b?: string | null", {
        params,
      }),
    ).toEqual([
      `mismatched ${SAVE} POST /rows: may be undefined or null, and the backend requires one`,
      `mismatched ${SAVE} RowIn.a: sent as a number, taken as a string`,
    ]);
  });
});

describe("a body only one side has", () => {
  const post = (operation: object, send: string, method = "POST") =>
    lines(
      collectOf(
        {
          "src/lib/api/rows.ts": `
          import { request } from "./client";
          export const save = () => request<void>("/rows", ${send.replace("POST", method)});`,
        },
        spec(operation),
      ),
    );

  it("is red when the request sends one the backend does not take", () => {
    expect(post({}, `{ method: "POST", body: { a: "x" } }`)).toEqual([
      `mismatched ${SAVE} POST /rows: sent, and the backend takes no JSON body`,
    ]);
  });

  it("is red when the backend requires one the request does not send", () => {
    const required = { requestBody: takes(ref("RowIn")) };
    expect(post(required, `{ method: "POST" }`)).toEqual([
      `mismatched ${SAVE} POST /rows: not sent, and the backend requires one`,
    ]);
    const optional = { requestBody: takes(ref("RowIn"), false) };
    expect(post(optional, `{ method: "POST" }`)).toEqual([]);
  });

  it("is red when the backend requires one the request may leave undefined", () => {
    const params = "row?: RowIn";
    expect(sending(POST, undefined, { params })).toEqual([
      `mismatched ${SAVE} POST /rows: may be undefined or null, and the backend requires one`,
    ]);
    const contract = spec({ requestBody: takes(ref("RowIn"), false) });
    expect(sending(POST, undefined, { params, contract })).toEqual([]);
  });

  it("names both when a required body may be missing and is mistyped too", () => {
    expect(
      sending(`{ method: "POST", body: text }`, undefined, {
        params: "text: string | undefined",
      }),
    ).toEqual([
      `mismatched ${SAVE} (POST /rows): sent as a scalar, taken as an object`,
      `mismatched ${SAVE} POST /rows: may be undefined or null, and the backend requires one`,
    ]);
  });

  it("says to add the route when the request's own path and method meet none", () => {
    const [finding] = post(
      {},
      `{ method: "POST", body: { a: "x" } }`,
      "PATCH",
    ).filter((line) => line.startsWith("unpaired lib/api/rows.ts#save body"));
    expect(finding).toBe(
      "unpaired lib/api/rows.ts#save body: no backend operation for PATCH /rows: add the route, or tag the body's type if the path is built out of sight",
    );
  });
});
