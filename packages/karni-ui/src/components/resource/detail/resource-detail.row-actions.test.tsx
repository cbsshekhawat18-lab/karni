/**
 * ResourceDetail's row action buttons (x-karni-actions): the actions the
 * record's state allows and the `by` rule does not refuse, a POST on click,
 * the checkout page an answer names, and the server's words on a refusal.
 */
import { QueryClient, type UseQueryResult } from "@tanstack/react-query";
import { render as renderUi, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { http, HttpResponse } from "msw";
import * as React from "react";
import { afterEach, beforeEach, describe, expect, it, vi, type Mock } from "vitest";
import { server } from "../../../../tests/msw/server";
import { AuthContext, type AuthContextValue } from "../../../auth/provider";
import type { KarniUser } from "../../../auth/types";
import type { ResourceItemParams } from "../../../hooks/types";
import { useResourceItem } from "../../../hooks/useResourceItem";
import { createKarniClient } from "../../../schema/client";
import { KarniProvider } from "../../../schema/provider";
import type { FieldDef, ResourceSchema } from "../../../schema/types";
import { useSchema, type UseSchemaResult } from "../../../schema/useSchema";
import { eventFields, eventRecord, eventSchema } from "../form/fixtures";
import { ResourceDetail } from "./ResourceDetail";
import { answerUrl } from "./row-actions";

vi.mock("../../../schema/useSchema", () => ({ useSchema: vi.fn() }));
vi.mock("../../../hooks/useResourceItem", () => ({ useResourceItem: vi.fn() }));

type Row = Record<string, unknown>;
const mockUseSchema = useSchema as unknown as Mock<(resource: string) => UseSchemaResult>;
const mockUseResourceItem = useResourceItem as unknown as Mock<
  (resource: string, id: string | number, params?: ResourceItemParams) => UseQueryResult<Row>
>;

/** A booking: pending → confirmed → cancelled, the state read-only (actions move it). */
const statusField: FieldDef = {
  name: "status",
  label: "Status",
  kind: "enum",
  required: false,
  readOnly: true,
  writeOnly: false,
  nullable: false,
  order: 5,
  enumValues: ["pending", "confirmed", "cancelled"],
  transitions: { pending: ["confirmed", "cancelled"], confirmed: ["cancelled"], cancelled: [] },
};
const memberField: FieldDef = {
  name: "member",
  label: "Member",
  kind: "string",
  required: false,
  readOnly: false,
  writeOnly: false,
  nullable: true,
  order: 20,
};

const schema: ResourceSchema = {
  ...eventSchema,
  fields: [...eventFields.map((f) => (f.name === "status" ? statusField : f)), memberField],
  rowActions: {
    pay: { from: ["pending"], to: null, field: "status", by: { owned: "member" }, requires: [] },
    cancel: {
      from: ["pending", "confirmed"],
      to: "cancelled",
      field: "status",
      by: { any: [{ owned: "member" }, { role: ["staff"] }] },
      requires: [],
    },
    confirm: {
      from: ["pending"],
      to: "confirmed",
      field: "status",
      by: { role: ["staff"] },
      requires: [],
    },
  },
};

const MEMBER: KarniUser = { id: 1, email: "ada@example.com", roles: ["customer"] };
const pending: Row = { ...eventRecord, status: "pending", member: 1 };

function auth(user: KarniUser): AuthContextValue {
  return {
    user,
    roles: user.roles,
    status: "authenticated",
    login: () => Promise.resolve({ ok: true, user }),
    logout: () => Promise.resolve(),
    refresh: () => Promise.resolve(),
    adoptTokens: () => Promise.resolve(),
  };
}

function render(ui: React.ReactElement, user: KarniUser = MEMBER) {
  const client = createKarniClient({ baseUrl: "http://karni.test/api" });
  const queryClient = new QueryClient({ defaultOptions: { mutations: { retry: false } } });
  return renderUi(
    <KarniProvider client={client} queryClient={queryClient}>
      <AuthContext.Provider value={auth(user)}>{ui}</AuthContext.Provider>
    </KarniProvider>,
  );
}

function loaded(data: Row): UseQueryResult<Row> {
  return {
    data,
    isLoading: false,
    error: null,
    refetch: vi.fn(),
  } as unknown as UseQueryResult<Row>;
}

const assign = vi.fn();

beforeEach(() => {
  mockUseSchema.mockReturnValue({ data: schema, isLoading: false, error: undefined });
  mockUseResourceItem.mockReturnValue(loaded(pending));
  assign.mockReset();
  vi.stubGlobal("location", { ...window.location, assign });
});

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("ResourceDetail row actions", () => {
  it("offers the actions the state allows and the rule does not refuse", () => {
    render(<ResourceDetail resource="events" id={1} />);
    const group = screen.getByRole("group", { name: "Actions" });
    const names = within(group)
      .getAllByRole("button")
      .map((button) => button.textContent);
    expect(names).toEqual(["Pay", "Cancel"]); // confirm is the staff's
  });

  it("shows none once the state allows none", () => {
    mockUseResourceItem.mockReturnValue(loaded({ ...pending, status: "cancelled" }));
    render(<ResourceDetail resource="events" id={1} />);
    expect(screen.queryByRole("group", { name: "Actions" })).not.toBeInTheDocument();
  });

  it("opens the checkout page a pay answer names", async () => {
    const user = userEvent.setup();
    const posted: string[] = [];
    server.use(
      http.post("*/api/events/1/pay/", ({ request }) => {
        posted.push(request.url);
        return HttpResponse.json({ payment: "p-1", url: "https://pay.example/cs_1" });
      }),
    );
    render(<ResourceDetail resource="events" id={1} />);
    await user.click(screen.getByRole("button", { name: "Pay" }));
    await waitFor(() => expect(assign).toHaveBeenCalledWith("https://pay.example/cs_1"));
    expect(posted).toHaveLength(1);
  });

  it("asks before a move nothing leaves, then posts it and says so", async () => {
    const user = userEvent.setup();
    let calls = 0;
    server.use(
      http.post("*/api/events/1/cancel/", () => {
        calls += 1;
        return HttpResponse.json({ ...pending, status: "cancelled" });
      }),
    );
    render(<ResourceDetail resource="events" id={1} />);
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    const dialog = await screen.findByRole("dialog");
    expect(calls).toBe(0);
    await user.click(within(dialog).getByRole("button", { name: "Cancel" }));
    await waitFor(() => expect(calls).toBe(1));
    expect(await screen.findByText("Cancel: done.")).toHaveAttribute("role", "status");
    expect(assign).not.toHaveBeenCalled();
  });

  it("shows the server's words when it refuses", async () => {
    const user = userEvent.setup();
    server.use(
      http.post("*/api/events/1/pay/", () =>
        HttpResponse.json(
          { code: "E997", detail: "E997: Booking 1 is paid already. See https://x.example/e997" },
          { status: 409 },
        ),
      ),
    );
    render(<ResourceDetail resource="events" id={1} />);
    await user.click(screen.getByRole("button", { name: "Pay" }));
    const alert = await screen.findByRole("alert");
    expect(alert).toHaveTextContent("Booking 1 is paid already.");
    expect(alert).not.toHaveTextContent("E997");
  });

  it("rowActions={false} hides them, and onDone takes the answer", async () => {
    const { unmount } = render(<ResourceDetail resource="events" id={1} rowActions={false} />);
    expect(screen.queryByRole("group", { name: "Actions" })).not.toBeInTheDocument();
    unmount();
    const user = userEvent.setup();
    server.use(http.post("*/api/events/1/pay/", () => HttpResponse.json({ url: "/paid" })));
    const onDone = vi.fn(() => true);
    render(<ResourceDetail resource="events" id={1} rowActions={{ onDone }} />);
    await user.click(screen.getByRole("button", { name: "Pay" }));
    await waitFor(() => expect(onDone).toHaveBeenCalledWith(pending, "pay", { url: "/paid" }));
    expect(assign).not.toHaveBeenCalled();
  });
});

describe("answerUrl", () => {
  it("takes an http(s) address or a path of this site, nothing else", () => {
    expect(answerUrl({ url: "https://pay.example/x" })).toBe("https://pay.example/x");
    expect(answerUrl({ url: "/bookings/1" })).toBe("/bookings/1");
    expect(answerUrl({ url: "//elsewhere.example" })).toBeNull();
    expect(answerUrl({ url: "javascript:alert(1)" })).toBeNull();
    expect(answerUrl({ status: "ok" })).toBeNull();
  });
});
