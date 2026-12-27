/**
 * ResourceDetail's row action buttons: one per declared action open for the record.
 *
 * A viewset's `row_actions` (karni.yaml `actions:`) publish `x-karni-actions`
 * in the schema: the states each action runs from and who may run it. A
 * button shows when the record's state is one of them and the `by` rule does
 * not refuse the signed-in user. A click posts `<resource>/<id>/<name>/`.
 * An answer with a `url` (a payment's checkout page) sends the browser there.
 * Any other answer reloads the record. The server checks the state and the
 * role again.
 *
 * Internal to @karni/ui. The public surface is ResourceDetail's `rowActions`
 * prop and its `RowActions` slot.
 */
import * as React from "react";
import { KarniApiError } from "../../../schema/client";
import { rowActionOpen } from "../../../schema/parse";
import type { FieldDef, ResourceSchema, RowActionDef } from "../../../schema/types";
import { describeError } from "../../../states/describe-error";
import { PendingButton } from "../../../states/PendingButton";
import { humanizeValue } from "../form/prepare";
import { evaluateAccess, type AccessIdentity } from "../table/access";

type Item = Record<string, unknown>;

/** Experimental. Tunes the row action buttons. `rowActions={false}` on ResourceDetail hides them. */
export interface ResourceDetailRowActionOptions {
  /** Only these actions, in this order. Default: every declared action, in the schema's order. */
  names?: readonly string[];
  /** Button text per action, e.g. `{ pay: "Pay now" }`. Default: the name in words ("Pay"). */
  labels?: Readonly<Record<string, string>>;
  /**
   * Actions that ask before running. Default: the ones that move the record
   * into a state nothing leaves (a cancel). `true` asks for every action,
   * `false` for none.
   */
  confirm?: boolean | readonly string[];
  /**
   * Called with the server's answer after an action ran. Return `true` to
   * handle it yourself. Default: an answer with a `url` opens that address
   * (a checkout page), and the record reloads otherwise.
   */
  onDone?: (item: Item, name: string, answer: unknown) => boolean | undefined;
}

/** One action a record may run, as the `RowActions` slot receives it. */
export interface ResourceDetailRowAction {
  /** The action's name ("pay"). */
  name: string;
  /** The button text ("Pay", or `labels[name]`). */
  label: string;
  /** The state it moves the record to, or null (the viewset's own method). */
  to: string | null;
  /** The record cannot leave that state afterwards. */
  terminal: boolean;
}

/** What the `RowActions` slot receives: the record's open actions. */
export interface ResourceDetailRowActionsProps {
  item: Item;
  actions: readonly ResourceDetailRowAction[];
  /** Runs one (after the confirmation, when the action asks for one). */
  onRun: (name: string) => void;
  /** The action running, or null. */
  pending: string | null;
}

/** The default `RowActions` slot: a button per action, the first as the main one. */
export function DefaultRowActions(props: ResourceDetailRowActionsProps): React.ReactElement {
  const { actions, onRun, pending } = props;
  const main = actions.find((action) => !action.terminal)?.name;
  return (
    <div role="group" aria-label="Actions" className="contents">
      {actions.map((action) => (
        <PendingButton
          key={action.name}
          variant={action.name === main ? "default" : "outline"}
          pending={pending === action.name}
          pendingLabel="Working…"
          disabled={pending !== null}
          data-row-action={action.name}
          onClick={() => onRun(action.name)}
        >
          {action.label}
        </PendingButton>
      ))}
    </div>
  );
}

function stateField(schema: ResourceSchema, action: RowActionDef): FieldDef | undefined {
  return action.field === null
    ? undefined
    : schema.fields.find((field) => field.name === action.field);
}

/** The declared actions the record may run now, for this user. */
export function openRowActions(
  schema: ResourceSchema,
  item: Item,
  identity: AccessIdentity | null,
  options: ResourceDetailRowActionOptions,
): ResourceDetailRowAction[] {
  const declared = schema.rowActions;
  if (declared === undefined) return [];
  const names = options.names ?? Object.keys(declared);
  const found: ResourceDetailRowAction[] = [];
  for (const name of names) {
    const action = declared[name];
    if (action === undefined) continue;
    if (rowActionOpen(schema, name, item) === false) continue;
    if (action.by !== null && evaluateAccess(action.by, identity, item) === false) continue;
    const transitions = stateField(schema, action)?.transitions;
    found.push({
      name,
      label: options.labels?.[name] ?? humanizeValue(name),
      to: action.to,
      terminal: action.to !== null && (transitions?.[action.to] ?? []).length === 0,
    });
  }
  return found;
}

/** Whether running `action` asks first. */
export function rowActionAsks(
  confirm: ResourceDetailRowActionOptions["confirm"],
  action: ResourceDetailRowAction,
): boolean {
  if (confirm === undefined) return action.terminal;
  if (typeof confirm === "boolean") return confirm;
  return confirm.includes(action.name);
}

/** The address an action's answer sends the browser to (`{"url": ...}`), else null. */
export function answerUrl(answer: unknown): string | null {
  if (typeof answer !== "object" || answer === null || Array.isArray(answer)) return null;
  const url = (answer as Record<string, unknown>)["url"];
  if (typeof url !== "string" || url === "") return null;
  // An absolute http(s) address, or a path of this site (never "//host").
  return /^(https?:\/\/|\/(?!\/))/.test(url) ? url : null;
}

/** The server's own words for a refused action (its `detail`), else describeError's. */
export function rowActionError(error: unknown): string {
  if (error instanceof KarniApiError && typeof error.data === "object" && error.data !== null) {
    const detail = (error.data as Record<string, unknown>)["detail"];
    if (typeof detail === "string" && detail.trim() !== "") {
      return detail.replace(/\s*See https?:\/\/\S+\s*$/, "").replace(/^[A-Z]+\d+:\s*/, "");
    }
  }
  const described = describeError(error, { action: "change", resource: "this record" });
  return `${described.title}. ${described.description}`;
}
