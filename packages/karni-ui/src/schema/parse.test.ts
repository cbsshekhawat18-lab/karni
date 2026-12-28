/**
 * Parsing suite (contract "Schema client" + D1 + D9).
 *
 * Runs against BOTH schema documents:
 * - the handwritten MSW fixture (tests/msw/openapi.ts) — always,
 * - the Python side's generated testapp snapshot (tests/fixtures/
 *   schema.testapp.json) — when present (D9), skipped with a pointer when not.
 */
import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { openApiFixture, openApiFixtureWithAuthMode } from "../../tests/msw/openapi";
import {
  parseColumnSets,
  parseFieldGroups,
  parseOpenApi,
  parseOwnerExtension,
  parseRowActions,
  rowActionOpen,
} from "./parse";
import type { FieldDef, ResourceSchema } from "./types";

function fieldOf(schema: ResourceSchema, name: string): FieldDef {
  const field = schema.fields.find((candidate) => candidate.name === name);
  expect(field, `field "${name}" should exist on ${schema.resource}`).toBeDefined();
  return field as FieldDef;
}

describe("parseOpenApi — handwritten fixture", () => {
  const parsed = parseOpenApi(openApiFixture);
  const events = parsed.resources["events"];

  it("registers every x-karni-resource and the root auth mode", () => {
    expect(Object.keys(parsed.resources).sort()).toEqual(["events", "tags", "users", "venues"]);
    expect(parsed.authMode).toBe("jwt");
  });

  it("parses the session variant's auth mode", () => {
    expect(parseOpenApi(openApiFixtureWithAuthMode("session")).authMode).toBe("session");
  });

  it("derives the five operations with their paths", () => {
    expect(events).toBeDefined();
    if (events === undefined) return;
    expect(events.operations.list?.path).toBe("/api/events/");
    expect(events.operations.create?.method).toBe("post");
    expect(events.operations.detail?.path).toBe("/api/events/{id}/");
    expect(events.operations.update?.method).toBe("patch");
    expect(events.operations.remove?.method).toBe("delete");
  });

  it("parses the dashboard declaration of a list operation (x-karni-dashboard)", () => {
    expect(events?.dashboard).toEqual({
      label: "Events",
      order: 0,
      total: true,
      newDays: 7,
      dateField: "created_at",
      by: "status",
      values: ["draft", "published"],
      counts: [{ label: "Public", params: { is_public: true } }],
      recent: 3,
      columns: ["title", "status"],
    });
    expect(parsed.resources["venues"]?.dashboard).toBeUndefined();
  });

  it("records declared list query params, the expand enum, and hasSearch", () => {
    const list = events?.operations.list;
    expect(list).toBeDefined();
    if (list === undefined) return;
    expect([...list.queryParams].sort()).toEqual([
      "category",
      "created_at__gte",
      "expand",
      "is_public",
      "ordering",
      "organizer",
      "page",
      "page_size",
      "search",
      "status",
      "venue",
    ]);
    expect(list.expandEnum).toEqual(["organizer", "venue", "tags"]);
    expect(list.hasSearch).toBe(true);
  });

  it("takes required from the CREATE request body only (D1)", () => {
    if (events === undefined) return;
    // The response component's required array lists id/status/created_at too;
    // none of them may leak into `required`.
    const required = events.fields.filter((field) => field.required).map((field) => field.name);
    expect(required.sort()).toEqual(["starts_at", "title"]);
  });

  it("maps scalar kinds, maxLength and min/max", () => {
    if (events === undefined) return;
    const title = fieldOf(events, "title");
    expect(title.kind).toBe("string");
    expect(title.maxLength).toBe(200);
    expect(title.label).toBe("Title");

    expect(fieldOf(events, "description").kind).toBe("text"); // no maxLength → TextField
    expect(fieldOf(events, "starts_at").kind).toBe("datetime");
    expect(fieldOf(events, "is_public")).toMatchObject({ kind: "boolean", required: false });

    const capacity = fieldOf(events, "capacity");
    expect(capacity).toMatchObject({ kind: "integer", nullable: true, min: 0, max: 10000 });

    expect(fieldOf(events, "contact_email").format).toBe("email");
    expect(fieldOf(events, "metadata").kind).toBe("json"); // `{}` any-schema
  });

  it("resolves allOf-$ref enums with siblings (status → read-only enum)", () => {
    if (events === undefined) return;
    const status = fieldOf(events, "status");
    expect(status.kind).toBe("enum");
    expect(status.enumValues).toEqual(["draft", "published"]);
    expect(status.readOnly).toBe(true);
    expect(status.writeOnly).toBe(false);
  });

  it("maps oneOf [XEnum, NullEnum] → nullable enum without null member", () => {
    if (events === undefined) return;
    const category = fieldOf(events, "category");
    expect(category.kind).toBe("enum");
    expect(category.nullable).toBe(true);
    expect(category.enumValues).toEqual(["conference", "meetup", "workshop"]);
  });

  it('maps oneOf [XEnum, BlankEnum] → enum excluding "" (D1)', () => {
    if (events === undefined) return;
    const priority = fieldOf(events, "priority");
    expect(priority.kind).toBe("enum");
    expect(priority.enumValues).toEqual(["low", "high"]);
    expect(priority.nullable).toBe(false);
  });

  it("derives relations from x-karni-relation with their pk value type", () => {
    if (events === undefined) return;
    const organizer = fieldOf(events, "organizer");
    expect(organizer.kind).toBe("relation");
    expect(organizer.relation).toEqual({ resource: "users", many: false });
    expect(organizer.relationValueType).toBe("integer");
    expect(organizer.nullable).toBe(true);

    expect(fieldOf(events, "venue").relation).toEqual({ resource: "venues", many: false });

    const tags = fieldOf(events, "tags");
    expect(tags.kind).toBe("relation");
    expect(tags.relation).toEqual({ resource: "tags", many: true });
    expect(tags.relationValueType).toBe("integer");
  });

  it("marks a protected file field from x-karni-storage", () => {
    const doc = structuredClone(openApiFixture) as unknown as {
      components: { schemas: Record<string, { properties?: Record<string, object> }> };
    };
    const storage = { protected: true, max_size: 1000, content_types: [], thumbnails: [] };
    for (const schema of Object.values(doc.components.schemas)) {
      const poster = schema.properties?.["poster"];
      if (poster !== undefined && schema.properties !== undefined) {
        schema.properties["poster"] = { ...poster, "x-karni-storage": storage };
      }
    }
    const marked = fieldOf(parseOpenApi(doc).resources["events"] as ResourceSchema, "poster");
    expect(marked.protected).toBe(true);
    // a file field without the extension, or with protected false, is a plain link
    expect(fieldOf(events as ResourceSchema, "poster").protected).toBeUndefined();
  });

  it("marks kind file from the request side's format: binary (D1)", () => {
    if (events === undefined) return;
    const poster = fieldOf(events, "poster");
    expect(poster.kind).toBe("file"); // response side is format: uri (display URL)
    expect(poster.nullable).toBe(true);
    expect(poster.readOnly).toBe(false);
  });

  it("flags readOnly for flagged-or-response-only, writeOnly for request-only", () => {
    if (events === undefined) return;
    expect(fieldOf(events, "id").readOnly).toBe(true); // flagged
    expect(fieldOf(events, "created_at").readOnly).toBe(true); // flagged + response-only
    const note = fieldOf(events, "internal_note");
    expect(note.writeOnly).toBe(true); // flagged + request-only
    expect(note.readOnly).toBe(false);
    expect(note.maxLength).toBe(500);
  });

  it("keeps response declaration order and appends request-only fields", () => {
    if (events === undefined) return;
    const names = events.fields.map((field) => field.name);
    expect(names.indexOf("id")).toBe(0);
    expect(names.indexOf("title")).toBeLessThan(names.indexOf("status"));
    expect(names.indexOf("internal_note")).toBe(names.length - 1); // request-only → appended
    expect(events.fields.map((field) => field.order)).toEqual(
      events.fields.map((_, index) => index),
    );
  });

  it("treats resources without a create op as fully read-only (D1)", () => {
    const users = parsed.resources["users"];
    expect(users).toBeDefined();
    if (users === undefined) return;
    expect(users.operations.create).toBeUndefined();
    expect(users.fields.length).toBeGreaterThan(0);
    expect(users.fields.every((field) => field.readOnly)).toBe(true);
    expect(users.fields.every((field) => !field.required)).toBe(true);
  });
});

describe("parseOpenApi — resilience", () => {
  it("returns an empty registry for malformed documents", () => {
    expect(parseOpenApi(null).resources).toEqual({});
    expect(parseOpenApi("nonsense").resources).toEqual({});
    expect(parseOpenApi({ paths: 7 }).resources).toEqual({});
    expect(parseOpenApi({ "x-karni-auth-mode": "carrier-pigeon" }).authMode).toBeUndefined();
  });

  it("lands unsupported constructs as kind unknown instead of crashing", () => {
    const doc = {
      openapi: "3.0.3",
      paths: {
        "/api/widgets/": {
          get: {
            "x-karni-resource": "widgets",
            responses: {
              "200": {
                content: {
                  "application/json": {
                    schema: {
                      type: "object",
                      properties: {
                        results: {
                          type: "array",
                          items: {
                            type: "object",
                            properties: {
                              id: { type: "integer", readOnly: true },
                              shape: { oneOf: [{ type: "object" }, { type: "string" }] },
                              warp: { type: "wormhole" },
                              dangling: { $ref: "#/components/schemas/Missing" },
                            },
                          },
                        },
                      },
                    },
                  },
                },
              },
            },
          },
        },
      },
    };
    const widgets = parseOpenApi(doc).resources["widgets"];
    expect(widgets).toBeDefined();
    if (widgets === undefined) return;
    expect(fieldOf(widgets, "shape").kind).toBe("unknown");
    expect(fieldOf(widgets, "warp").kind).toBe("unknown");
    // A dangling $ref resolves to {} — indistinguishable from drf-spectacular's
    // JSONField "any" schema, so it lands as json (still never a crash).
    expect(fieldOf(widgets, "dangling").kind).toBe("json");
    expect(fieldOf(widgets, "id").kind).toBe("integer");
  });

  it("degrades gracefully without x-karni-relation (plain fields)", () => {
    const doc = {
      openapi: "3.0.3",
      paths: {
        "/api/posts/": {
          get: {
            "x-karni-resource": "posts",
            responses: {
              "200": {
                content: {
                  "application/json": {
                    schema: {
                      type: "object",
                      properties: {
                        results: {
                          type: "array",
                          items: {
                            type: "object",
                            properties: { author: { type: "integer", nullable: true } },
                          },
                        },
                      },
                    },
                  },
                },
              },
            },
          },
        },
      },
    };
    const posts = parseOpenApi(doc).resources["posts"];
    expect(posts).toBeDefined();
    if (posts === undefined) return;
    const author = fieldOf(posts, "author");
    expect(author.kind).toBe("integer"); // no extension → plain field
    expect(author.relation).toBeUndefined();
  });
});

// D9 snapshot guard: one generated snapshot per key type of the testapp models

const SNAPSHOTS = [
  { keys: "uuid", file: "schema.testapp.json" },
  { keys: "bigint", file: "schema.testapp.bigint.json" },
] as const;

describe.each(SNAPSHOTS)("parseOpenApi — generated testapp snapshot, $keys keys (D9)", (snap) => {
  const snapshotPath = join(process.cwd(), "tests", "fixtures", snap.file);
  const snapshotPresent = existsSync(snapshotPath);

  it.skipIf(!snapshotPresent)(
    "parses the testapp Event resource with the pinned field facts " +
      `(${snap.file} absent? copy it from packages/karni tests/api/fixtures — ` +
      "see tests/fixtures/README.md)",
    () => {
      const parsed = parseOpenApi(JSON.parse(readFileSync(snapshotPath, "utf8")));

      const event = Object.values(parsed.resources).find((resource) =>
        resource.fields.some((field) => field.name === "internal_note"),
      );
      expect(
        event,
        `expected a resource with an internal_note field (testapp Event); ` +
          `found resources: ${Object.keys(parsed.resources).join(", ")}`,
      ).toBeDefined();
      if (event === undefined) return;

      const status = fieldOf(event, "status");
      expect(status.kind).toBe("enum");
      expect(status.readOnly).toBe(true); // read_only via APIMeta
      expect(status.enumValues).toBeDefined();
      expect(status.enumValues?.length).toBeGreaterThan(0);
      expect(status.default).toBeUndefined(); // read-only: nothing to prefill

      const isPublic = fieldOf(event, "is_public");
      expect(isPublic.default).toBe(true); // the model default, for create forms

      const capacity = fieldOf(event, "capacity");
      expect(capacity.kind).toBe("integer");
      expect(capacity.nullable).toBe(true);

      const organizer = fieldOf(event, "organizer");
      expect(organizer.kind).toBe("relation");
      expect(organizer.relation?.many).toBe(false);
      expect(organizer.relationValueType).toBe("uuid"); // the user model keeps UUIDs

      const venue = fieldOf(event, "venue");
      expect(venue.kind).toBe("relation");
      expect(venue.relation?.many).toBe(false);
      expect(venue.relationValueType).toBe(snap.keys === "uuid" ? "uuid" : "integer");

      // Tag has no viewset in the testapp, so the backend omits
      // x-karni-relation (B13: unrouted target) — tags must degrade to a
      // plain array field, never crash or guess.
      const tags = fieldOf(event, "tags");
      expect(tags.kind).toBe("array");
      expect(tags.relation).toBeUndefined();

      const note = fieldOf(event, "internal_note");
      expect(note.writeOnly).toBe(true);
      expect(note.readOnly).toBe(false);

      expect(fieldOf(event, "title").required).toBe(true);
      const id = fieldOf(event, "id");
      expect(id.readOnly).toBe(true);
      expect(id.kind).toBe(snap.keys === "uuid" ? "string" : "integer");
      // The primary key is never a derived filter (?id__gte= would walk integer keys).
      expect(event.operations.list?.queryParams).not.toContain("id");
      expect(event.operations.list?.queryParams).not.toContain("id__gte");
      expect(event.operations.list?.queryParams).toContain("venue");

      // x-karni-related: the venue's events, filtered by ?venue=.
      expect(parsed.resources["venues"]?.related).toEqual([
        {
          name: "events",
          resource: "events",
          field: "venue",
          param: "venue",
          key: "id",
          label: "Events",
        },
      ]);
    },
  );
});

describe("parseOpenApi — import and export operations (karni.transfer)", () => {
  const doc = {
    paths: {
      "/api/things/": {
        get: { "x-karni-resource": "things", responses: {} },
        post: { responses: {} },
      },
      "/api/things/export/": {
        get: { parameters: [{ in: "query", name: "format" }], responses: {} },
      },
      "/api/things/import/": { post: { responses: {} } },
      "/api/plain/": { get: { "x-karni-resource": "plain", responses: {} } },
    },
  };
  const parsed = parseOpenApi(doc);

  it("records the export and import operations under the list path", () => {
    const things = parsed.resources["things"];
    expect(things?.operations.export?.path).toBe("/api/things/export/");
    expect(things?.operations.export?.queryParams).toEqual(["format"]);
    expect(things?.operations.import?.path).toBe("/api/things/import/");
    expect(things?.operations.import?.method).toBe("post");
  });

  it("leaves them undefined for a resource without them", () => {
    expect(parsed.resources["plain"]?.operations.export).toBeUndefined();
    expect(parsed.resources["plain"]?.operations.import).toBeUndefined();
  });
});

describe("parseOpenApi — enum choice labels", () => {
  function withStatusDescription(description: string) {
    const doc = structuredClone(openApiFixture) as typeof openApiFixture;
    const schemas = (doc as unknown as { components: { schemas: Record<string, unknown> } })
      .components.schemas;
    schemas["StatusEnum"] = { ...(schemas["StatusEnum"] as object), description };
    return parseOpenApi(doc);
  }

  it("turns drf-spectacular's choice list into labels and drops it from the help text", () => {
    const parsed = withStatusDescription("* `draft` - Draft\n* `published` - Published");
    const status = fieldOf(parsed.resources["events"] as ResourceSchema, "status");
    expect(status.enumLabels).toEqual({ draft: "Draft", published: "Published" });
    expect(status.description).toBeUndefined();
  });

  it("keeps the field's own help text next to the choice list", () => {
    const parsed = withStatusDescription(
      "Visibility of the event.\n\n* `draft` - Draft\n* `published` - Published",
    );
    const status = fieldOf(parsed.resources["events"] as ResourceSchema, "status");
    expect(status.enumLabels).toEqual({ draft: "Draft", published: "Published" });
    expect(status.description).toBe("Visibility of the event.");
  });
});

describe("parseOpenApi: x-karni-honeypot", () => {
  function contactDoc(createExtensions: Record<string, unknown>): unknown {
    return {
      openapi: "3.0.3",
      paths: {
        "/api/contacts/": {
          get: { "x-karni-resource": "contacts", responses: {} },
          post: { operationId: "contacts_create", responses: {}, ...createExtensions },
        },
      },
    };
  }

  it("reads the honeypot field name off a public create", () => {
    const contacts = parseOpenApi(contactDoc({ "x-karni-honeypot": "homepage" })).resources[
      "contacts"
    ];
    expect(contacts?.operations.create?.honeypot).toBe("homepage");
    // Never a form field of its own: the name lives on the operation only.
    expect(contacts?.fields.map((field) => field.name)).not.toContain("homepage");
  });

  it("ignores a missing, empty or non-string extension", () => {
    for (const extension of [{}, { "x-karni-honeypot": "" }, { "x-karni-honeypot": 7 }]) {
      const contacts = parseOpenApi(contactDoc(extension)).resources["contacts"];
      expect(contacts?.operations.create?.honeypot).toBeUndefined();
    }
  });
});

describe("parseOpenApi — a StateField's lifecycle", () => {
  // What drf-spectacular emits for a StateField: the enum by $ref, the
  // lifecycle extensions next to it (karni.api.lifecycle).
  const doc = {
    openapi: "3.0.3",
    paths: {
      "/api/orders/": {
        get: {
          "x-karni-resource": "orders",
          parameters: [],
          responses: {
            "200": {
              content: {
                "application/json": {
                  schema: {
                    type: "object",
                    properties: {
                      results: { type: "array", items: { $ref: "#/components/schemas/Order" } },
                    },
                  },
                },
              },
            },
          },
        },
      },
    },
    components: {
      schemas: {
        StatusEnum: { type: "string", enum: ["draft", "confirmed", "cancelled"] },
        Order: {
          type: "object",
          properties: {
            id: { type: "integer", readOnly: true },
            status: {
              allOf: [{ $ref: "#/components/schemas/StatusEnum" }],
              "x-karni-transitions": {
                draft: ["confirmed", "cancelled"],
                confirmed: ["cancelled"],
                cancelled: [],
                broken: "not a list",
              },
              "x-karni-initial": ["draft"],
            },
          },
        },
      },
    },
  };

  it("keeps the transitions and initial states on the field, dropping malformed entries", () => {
    const status = parseOpenApi(doc).resources["orders"]?.fields.find(
      (field) => field.name === "status",
    );
    expect(status?.kind).toBe("enum");
    expect(status?.transitions).toEqual({
      draft: ["confirmed", "cancelled"],
      confirmed: ["cancelled"],
      cancelled: [],
    });
    expect(status?.initial).toEqual(["draft"]);
    const id = parseOpenApi(doc).resources["orders"]?.fields.find((field) => field.name === "id");
    expect(id?.transitions).toBeUndefined();
  });
});

describe("parseOpenApi — wide models", () => {
  // A MarkdownField, a blank email, and the list operation's layout extensions.
  const doc = {
    openapi: "3.0.3",
    paths: {
      "/api/products/": {
        get: {
          "x-karni-resource": "products",
          "x-karni-field-groups": {
            layout: "tabs",
            groups: [
              { label: "Overview", fields: ["name", "summary"] },
              { label: "", fields: ["contact"] },
              { label: "Again", fields: ["name"] },
              "not a group",
            ],
          },
          "x-karni-column-sets": {
            default: "missing",
            sets: [
              { name: "default", label: "Default", columns: ["name"] },
              { name: "financial_view", columns: ["name", "contact"] },
              { name: "empty", columns: [] },
            ],
          },
          responses: {
            "200": {
              content: {
                "application/json": {
                  schema: {
                    type: "object",
                    properties: {
                      results: { type: "array", items: { $ref: "#/components/schemas/Product" } },
                    },
                  },
                },
              },
            },
          },
        },
      },
    },
    components: {
      schemas: {
        Product: {
          type: "object",
          properties: {
            name: { type: "string", maxLength: 200 },
            summary: {
              oneOf: [
                { type: "string", format: "markdown" },
                { type: "string", maxLength: 0 },
              ],
              description: "What the product is.",
            },
            faq: { type: "string", format: "markdown" },
            contact: {
              oneOf: [
                { type: "string", format: "email", maxLength: 254 },
                { type: "string", maxLength: 0 },
              ],
            },
          },
        },
      },
    },
  };
  const products = parseOpenApi(doc).resources["products"];

  it("reads format markdown as text, blank or not", () => {
    expect(products && fieldOf(products, "faq")).toMatchObject({
      kind: "text",
      format: "markdown",
    });
    expect(products && fieldOf(products, "summary")).toMatchObject({
      kind: "text",
      format: "markdown",
      description: "What the product is.",
    });
  });

  it("reads a formatted string that may be blank as that string", () => {
    expect(products && fieldOf(products, "contact")).toMatchObject({
      kind: "string",
      format: "email",
      maxLength: 254,
    });
  });

  it("keeps the well-formed groups and sets, a field in one group only", () => {
    expect(products?.fieldGroups).toEqual({
      layout: "tabs",
      groups: [{ label: "Overview", fields: ["name", "summary"] }],
    });
    expect(products?.columnSets).toEqual({
      default: "default",
      sets: [
        { name: "default", label: "Default", columns: ["name"] },
        { name: "financial_view", label: "Financial view", columns: ["name", "contact"] },
      ],
    });
  });

  it("drops malformed extensions", () => {
    expect(parseFieldGroups({ groups: "x" })).toBeUndefined();
    expect(parseFieldGroups({ layout: "grid", groups: [{ label: "A", fields: ["a"] }] })).toEqual({
      layout: "sections",
      groups: [{ label: "A", fields: ["a"] }],
    });
    expect(parseColumnSets({ sets: [{ name: "", columns: ["a"] }] })).toBeUndefined();
    expect(parseColumnSets(null)).toBeUndefined();
  });
});

describe("x-karni-actions (row actions declared in karni.yaml)", () => {
  const actions = parseRowActions({
    ship: {
      from: ["paid"],
      to: "shipped",
      field: "status",
      by: { role: ["staff"] },
      requires: ["tracking"],
    },
    note: { from: [], to: null, field: null, by: null, requires: [] },
  });

  it("reads each action's states, field, rule and required fields", () => {
    expect(actions?.["ship"]).toEqual({
      from: ["paid"],
      to: "shipped",
      field: "status",
      by: { role: ["staff"] },
      requires: ["tracking"],
    });
    expect(parseRowActions(undefined)).toBeUndefined();
  });

  it("says whether an action runs on a row now, and nothing for one it does not declare", () => {
    const schema = { rowActions: actions };
    expect(rowActionOpen(schema, "ship", { status: "paid" })).toBe(true);
    expect(rowActionOpen(schema, "ship", { status: "pending" })).toBe(false);
    expect(rowActionOpen(schema, "note", { status: "pending" })).toBe(true);
    expect(rowActionOpen(schema, "refund", { status: "paid" })).toBeUndefined();
  });
});

describe("parseOpenApi — x-karni-label", () => {
  it("takes what people call the rows from the list operation, and nothing when it is absent", () => {
    const parsed = parseOpenApi({
      paths: {
        "/api/faqs/": {
          get: { "x-karni-resource": "faqs", "x-karni-label": "Questions (FAQ)", responses: {} },
        },
        "/api/tags/": { get: { "x-karni-resource": "tags", responses: {} } },
      },
    });
    expect(parsed.resources["faqs"]?.label).toBe("Questions (FAQ)");
    expect(parsed.resources["tags"]?.label).toBeUndefined();
  });
});

describe("parseOwnerExtension (x-karni-owner)", () => {
  it("reads the resource and the owner field", () => {
    expect(parseOwnerExtension({ resource: "deals", field: "salesperson" })).toEqual({
      resource: "deals",
      field: "salesperson",
    });
  });

  it("ignores a malformed value", () => {
    expect(parseOwnerExtension(true)).toBeUndefined();
    expect(parseOwnerExtension({ resource: "deals" })).toBeUndefined();
    expect(parseOwnerExtension({ resource: "", field: "salesperson" })).toBeUndefined();
  });
});
