// Walks a TypeScript type and the backend schema it mirrors side by side —
// arrays to their items, records to their values, each field to its own —
// and notes, per field of each backend schema, whether the frontend declares
// it, per declared field, whether the backend has it, and where the two
// disagree on what a value is: a list, an object, which scalar (a string, a
// number, a boolean), and whether it can be null. An answer is the backend's
// to send and the frontend's to read; a request body is the other way round,
// and there a field the backend requires must not be one the frontend may
// leave out.
import { dirname } from "node:path";
import ts from "typescript";
import { isOpaque, refName, type OpenApi, type Schema } from "./openapi";
import { elementOf, rootsOf, typeId } from "./types";

export interface Pairing {
  /** `Schema.field`, each field of a paired backend schema -> whether some
   *  frontend type declares it. */
  declared: Map<string, boolean>;
  /** A declared field's property symbols -> the backend schemas that lack it. */
  phantom: Map<ts.Symbol, Set<string>>;
  /** Where a frontend type and the backend disagree on a value (the field,
   *  `ItemRead.tags`, or the operation, `GET /api/v1/items`) -> how. */
  mismatched: Map<string, string>;
  /** The `Schema.field`s a request body must carry. */
  required: Set<string>;
  /** The `Schema.field`s a request body declares but may leave out (`?`,
   *  `undefined`), in at least one of the shapes it may have. */
  leftOut: Set<string>;
}

/** Which way a value goes: an answer the backend sends and the frontend
 *  reads, or a request body the frontend sends and the backend takes. */
export type Direction = "answer" | "body";

interface Member {
  name?: string;
  schema: Schema;
}

export function createPairing(): Pairing {
  return {
    declared: new Map(),
    phantom: new Map(),
    mismatched: new Map(),
    required: new Set(),
    leftOut: new Set(),
  };
}

export function pair(
  checker: ts.TypeChecker,
  spec: OpenApi,
  type: ts.Type,
  schema: Schema,
  /** What the schema is called when it has no name of its own: the operation. */
  label: string,
  into: Pairing,
  direction: Direction = "answer",
): void {
  const seen = new Set<string>();
  const components = spec.components?.schemas ?? {};
  const sides = SIDES[direction];

  const parts = (t: ts.Type): ts.Type[] =>
    t.isUnion()
      ? t.types.flatMap(parts)
      : t.flags & (ts.TypeFlags.Null | ts.TypeFlags.Undefined)
        ? []
        : [t];
  const isObject = (t: ts.Type) =>
    !!(t.flags & ts.TypeFlags.Object) || t.isIntersection();

  const resolve = (s: Schema) => resolveSchema(components, s);

  const walk = (t: ts.Type, s: Schema, at: string) => {
    const members = resolve(s);
    if (members.length === 0) return;
    // Each field's own verdict, before a pair already walked is skipped.
    const ours = tsValues(checker, t, direction);
    const theirs = schemaValues(components, s);
    const kinds = kindsDiffer(ours, theirs, sides);
    const differ = kinds ?? scalarsDiffer(ours, theirs, direction);
    if (differ) into.mismatched.set(at, differ);
    if (kinds) return;
    const owners = members.map((m) => m.name ?? at);
    const key = `${typeId(t)}>${owners.join("|")}`;
    if (seen.has(key)) return;
    seen.add(key);
    const owner = [...new Set(owners)].join(" | ");
    if (members.some((m) => isOpaque(m.schema))) return;
    const tsParts = parts(t).filter(isObject);
    if (tsParts.length === 0) return;

    // Arrays and records: their items, as one schema however many members
    // (`list[A] | list[B]` is a list of `A | B`).
    const items = members.flatMap((m) =>
      m.schema.type === "array" && m.schema.items ? [m.schema.items] : [],
    );
    if (items.length > 0) {
      for (const part of tsParts) {
        const each = elementOf(checker, part);
        if (each) walk(each, { anyOf: items }, `${owner}[]`);
      }
      return;
    }
    const values = members.flatMap(({ schema: m }) =>
      !m.properties && typeof m.additionalProperties === "object"
        ? [m.additionalProperties]
        : [],
    );
    for (const part of values.length > 0 ? tsParts : []) {
      const index = part.getStringIndexType();
      if (index) walk(index, { anyOf: values }, `${owner}{}`);
    }
    const objects = members.filter((m) => m.schema.properties);
    if (objects.length === 0) return;

    // An answer's member is compared with the frontend's types that look
    // most like it: `Token | Challenge` on both sides pairs member with
    // member, and `FileRow | FolderRow` read from the folders' endpoint is a
    // `FolderRow`. A body may be any of its shapes, so every one is compared,
    // and a field counts as sent only when each of them declares it.
    const body = direction === "body";
    const candidates = tsParts.filter((part) => !elementOf(checker, part));
    const declaredSomewhere = new Map<string, ts.Symbol[]>();
    for (const m of objects) {
      const fields = m.schema.properties!;
      const overlap = (part: ts.Type) =>
        checker.getPropertiesOfType(part).filter((p) => p.getName() in fields)
          .length;
      const best = Math.max(0, ...candidates.map(overlap));
      const compared = body
        ? candidates
        : candidates.filter((c) => overlap(c) === best);
      const declared = new Map<string, ts.Symbol[]>();
      for (const part of compared) {
        for (const prop of checker.getPropertiesOfType(part)) {
          declared.set(prop.getName(), [
            ...(declared.get(prop.getName()) ?? []),
            prop,
          ]);
        }
      }
      // A body with no field of its own (`Record<string, string>`) still
      // sends none of the ones the backend requires.
      if (declared.size === 0 && !body) continue;
      const sender = m.name ?? at;
      for (const [field, fieldSchema] of Object.entries(fields)) {
        const props = declared.get(field) ?? [];
        const fieldKey = `${sender}.${field}`;
        // An answer's field is declared when some type reads it; a body's,
        // only when every shape it may be sent as carries it.
        const now = body
          ? compared.length > 0 &&
            compared.every((c) => c.getProperty(field) !== undefined)
          : props.length > 0;
        const before = into.declared.get(fieldKey);
        into.declared.set(
          fieldKey,
          before === undefined ? now : body ? before && now : before || now,
        );
        for (const prop of props)
          walk(checker.getTypeOfSymbol(prop), fieldSchema, fieldKey);
        // A body that may leave out a field the backend requires is refused
        // (422). An answer's `required` is not compared: FastAPI writes every
        // field of a response model, defaults included, whatever it says.
        if (m.schema.required?.includes(field)) into.required.add(fieldKey);
        if (body && props.some((prop) => mayBeLeftOut(checker, prop)))
          into.leftOut.add(fieldKey);
      }
      for (const [field, props] of declared)
        declaredSomewhere.set(field, props);
    }
    // A field the frontend declares that no member has, unless one of them
    // takes any field (`extra="allow"`).
    if (objects.some((m) => !!m.schema.additionalProperties)) return;
    for (const [field, props] of declaredSomewhere) {
      if (objects.some((m) => field in m.schema.properties!)) continue;
      for (const prop of props) {
        for (const root of rootsOf(checker, prop)) {
          const set = into.phantom.get(root) ?? new Set<string>();
          set.add(owner);
          into.phantom.set(root, set);
        }
      }
    }
  };

  walk(type, schema, label);
}

/** An answer the frontend reads as nothing (`void`, `unknown`), or a body it
 *  sends typed as nothing: every field of the schema is one no frontend type
 *  declares, unless another request's type declares it. Turning
 *  `request<Row>` into `request<unknown>` must not quiet the gate. */
export function discard(
  spec: OpenApi,
  schema: Schema,
  label: string,
  into: Pairing,
): void {
  const components = spec.components?.schemas ?? {};
  const seen = new Set<Schema>();
  const visit = (s: Schema, at: string) => {
    for (const m of resolveSchema(components, s)) {
      if (seen.has(m.schema) || isOpaque(m.schema)) continue;
      seen.add(m.schema);
      const owner = m.name ?? at;
      const { items, properties, additionalProperties: values } = m.schema;
      if (m.schema.type === "array" && items) visit(items, `${owner}[]`);
      else if (!properties && typeof values === "object")
        visit(values, `${owner}{}`);
      for (const field of Object.keys(properties ?? {})) {
        if (m.schema.required?.includes(field))
          into.required.add(`${owner}.${field}`);
        into.declared.set(
          `${owner}.${field}`,
          into.declared.get(`${owner}.${field}`) ?? false,
        );
      }
    }
  };
  visit(schema, label);
}

// The schema with its `$ref`s followed and its nulls dropped: the members it
// may be, each under its component name when it has one.
function resolveSchema(
  components: Record<string, Schema>,
  s: Schema,
  name?: string,
): Member[] {
  if (s.$ref) {
    const target = components[refName(s.$ref)];
    return target ? resolveSchema(components, target, refName(s.$ref)) : [];
  }
  const union = s.anyOf ?? s.oneOf;
  if (union) {
    return union
      .filter((m) => m.type !== "null")
      .flatMap((m) => resolveSchema(components, m));
  }
  if (s.allOf?.length === 1) return resolveSchema(components, s.allOf[0], name);
  return [{ name, schema: s }];
}

// What a value may be, on either side.
type Value =
  "string" | "number" | "boolean" | "bigint" | "null" | "list" | "object";
type Kind = "list" | "object" | "scalar";

// In the order a finding names them.
const VALUES: Record<Value, { name: string; kind?: Kind }> = {
  string: { name: "a string", kind: "scalar" },
  number: { name: "a number", kind: "scalar" },
  boolean: { name: "a boolean", kind: "scalar" },
  bigint: { name: "a bigint", kind: "scalar" },
  list: { name: "a list", kind: "list" },
  object: { name: "an object", kind: "object" },
  null: { name: "null" },
};
const SCALAR_OR_NULL = new Set<Value>([
  "string",
  "number",
  "boolean",
  "bigint",
  "null",
]);
const KIND_NAMES: Record<Kind, string> = {
  list: "a list",
  object: "an object",
  scalar: "a scalar",
};

/** How a finding words each side: the frontend's first, the backend's second. */
const SIDES: Record<Direction, readonly [string, string]> = {
  answer: ["read as", "sent as"],
  body: ["sent as", "taken as"],
};

// How the two sides differ when no kind is both: an answer read as one object
// that is a list, a field read as an object that is a string. `undefined`
// when they agree, or when either side says nothing (`any`, `unknown`, a
// schema with no type).
function kindsDiffer(
  ours: Set<Value> | undefined,
  theirs: Set<Value> | undefined,
  [frontend, backend]: readonly [string, string],
): string | undefined {
  if (!ours || !theirs) return undefined;
  const kinds = (values: Set<Value>) =>
    new Set([...values].flatMap((v) => VALUES[v].kind ?? []));
  const read = kinds(ours);
  const sent = kinds(theirs);
  if (read.size === 0 || [...read].some((kind) => sent.has(kind)))
    return undefined;
  const names = (set: Set<Kind>) =>
    [...set].map((kind) => KIND_NAMES[kind]).join(" or ");
  return `${frontend} ${names(read)}, ${backend} ${names(sent)}`;
}

// How the two sides differ in their scalars and null: a field read as a
// number that is sent as a string, or read as a string that may be sent as
// null. An answer's type mirrors the backend's model, so the two must say the
// same thing, not merely overlap. A body may be narrower than what the
// backend takes (`b: null` where it takes a string or null; a number where a
// decimal takes a number or a string): the backend accepts it all the same.
function scalarsDiffer(
  ours: Set<Value> | undefined,
  theirs: Set<Value> | undefined,
  direction: Direction,
): string | undefined {
  if (!ours || !theirs) return undefined;
  const [frontend, backend] = SIDES[direction];
  const order = Object.keys(VALUES) as Value[];
  const scalars = (set: Set<Value>) =>
    order.filter((v) => set.has(v) && SCALAR_OR_NULL.has(v));
  const fits =
    direction === "body"
      ? scalars(ours).every((v) => theirs.has(v))
      : scalars(ours).join() === scalars(theirs).join();
  if (fits) return undefined;
  const names = (set: Set<Value>) =>
    order
      .filter((v) => set.has(v))
      .map((v) => VALUES[v].name)
      .join(" or ");
  return `${frontend} ${names(ours)}, ${backend} ${names(theirs)}`;
}

const SCALARS: [ts.TypeFlags, Value][] = [
  [ts.TypeFlags.StringLike, "string"],
  [ts.TypeFlags.NumberLike, "number"],
  [ts.TypeFlags.BooleanLike, "boolean"],
  [ts.TypeFlags.BigIntLike, "bigint"],
];
const scalarOf = (type: ts.Type) =>
  SCALARS.find(([flags]) => type.flags & flags)?.[1];

// What a TypeScript type may be; `undefined` (left out of the JSON) is no
// value. `undefined` when it says nothing: `any`, `unknown`, a type parameter.
function tsValues(
  checker: ts.TypeChecker,
  type: ts.Type,
  direction: Direction,
): Set<Value> | undefined {
  const values = new Set<Value>();
  for (const part of type.isUnion() ? type.types : [type]) {
    if (part.flags & (ts.TypeFlags.Undefined | ts.TypeFlags.Void)) continue;
    // `JSON.stringify` sends a `Date` as its ISO string.
    const sentAsString = direction === "body" && isDate(part);
    const value = sentAsString ? "string" : tsValue(checker, part);
    if (!value) return undefined;
    values.add(value);
  }
  return values.size > 0 ? values : undefined;
}

function tsValue(checker: ts.TypeChecker, type: ts.Type): Value | undefined {
  if (type.flags & ts.TypeFlags.Null) return "null";
  if (elementOf(checker, type)) return "list";
  const scalar = scalarOf(type);
  if (scalar) return scalar;
  // A branded scalar (`string & { __brand: "Id" }`) is still a scalar.
  if (type.isIntersection())
    return type.types.map(scalarOf).find(Boolean) ?? "object";
  return type.flags & ts.TypeFlags.Object ? "object" : undefined;
}

// The standard library's `Date`: declared in TypeScript's own `lib` files.
const LIBRARY = dirname(ts.getDefaultLibFilePath({}));
function isDate(type: ts.Type): boolean {
  const decl = type.getSymbol()?.declarations?.[0];
  return (
    type.getSymbol()?.getName() === "Date" &&
    !!decl &&
    dirname(decl.getSourceFile().fileName) === LIBRARY
  );
}

// What a schema may be, nulls included, through its `$ref`s and unions.
function schemaValues(
  components: Record<string, Schema>,
  s: Schema,
  seen: ReadonlySet<string> = new Set(),
): Set<Value> | undefined {
  if (s.$ref) {
    const name = refName(s.$ref);
    const target = components[name];
    if (!target || seen.has(name)) return undefined;
    return schemaValues(components, target, new Set([...seen, name]));
  }
  const union = s.anyOf ?? s.oneOf;
  if (union) {
    const values = new Set<Value>();
    for (const member of union) {
      const more = schemaValues(components, member, seen);
      if (!more) return undefined;
      more.forEach((v) => values.add(v));
    }
    return values.size > 0 ? values : undefined;
  }
  if (s.allOf?.length === 1) return schemaValues(components, s.allOf[0], seen);
  const value = schemaValue(s);
  return value && new Set([value]);
}

function schemaValue(s: Schema): Value | undefined {
  const byType: Record<string, Value> = {
    string: "string",
    integer: "number",
    number: "number",
    boolean: "boolean",
    null: "null",
    array: "list",
    object: "object",
  };
  if (s.type) return byType[s.type];
  if (s.properties || typeof s.additionalProperties === "object")
    return "object";
  return undefined;
}

// Whether a request body may go without the field: `?`, or `undefined` among
// its types (`JSON.stringify` drops it).
function mayBeLeftOut(checker: ts.TypeChecker, prop: ts.Symbol): boolean {
  if (prop.flags & ts.SymbolFlags.Optional) return true;
  const type = checker.getTypeOfSymbol(prop);
  return (type.isUnion() ? type.types : [type]).some(
    (t) => !!(t.flags & ts.TypeFlags.Undefined),
  );
}
