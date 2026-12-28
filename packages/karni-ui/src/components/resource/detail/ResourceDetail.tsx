import { protectedFileLinkFor } from "../protected-file";
import { HEADING_TAGS, nextHeadingLevel, type HeadingLevel } from "../../../lib/heading";
import { useIsFetching, useQueryClient } from "@tanstack/react-query";
import * as React from "react";
import { AuthContext } from "../../../auth/provider";
import { karniKeys } from "../../../hooks/keys";
import type { ResourceItemParams } from "../../../hooks/types";
import { useResourceItem } from "../../../hooks/useResourceItem";
import { detailPath } from "../../../hooks/params";
import { useResourceMutations } from "../../../hooks/useResourceMutations";
import { cn } from "../../../lib/cn";
import { registerComponentRole } from "../../../lib/roles";
import type { FieldDef, FieldGroupDef, FieldGroupLayout } from "../../../schema/types";
import { useOptionalKarniClient } from "../../../schema/provider";
import { useSchema } from "../../../schema/useSchema";
import { describeError } from "../../../states/describe-error";
import { ErrorState, type ErrorSlotProps } from "../../../states/ErrorState";
import { useDelayedFlag, useOnlineStatus } from "../../../states/hooks";
import { PendingButton } from "../../../states/PendingButton";
import { MarkdownView } from "../../markdown/markdown-view";
import { Modal, ModalClose } from "../../modal/modal";
import { Button } from "../../primitives/button";
import { CheckIcon, SearchIcon } from "../../primitives/icons";
import { Skeleton } from "../../primitives/skeleton";
import { partitionAuditFields } from "../audit-fields";
import { displayLabel, personName, relationLabel } from "../displayLabel";
import { RecordLink } from "../record-links";
import { EmptyValue } from "../empty-value";
import { chosenGroups, chosenLayout, groupFields, GroupedFields } from "../field-groups";
import { humanizeValue } from "../form/prepare";
import { isMarkdownField } from "../markdown-field";
import { singularNoun } from "../nouns";
import { formatMoneyValue, formatNumberValue } from "../number-value";
import { offlineError, useRetryUnlessClientError, useRetryWhenOnline } from "../query-state";
import { evaluateAccess } from "../table/access";
import { TreeBreadcrumb, type TreeBreadcrumbProps } from "../tree/TreeBreadcrumb";
import {
  DefaultRelated,
  RelatedTabs,
  type ResourceDetailRelated,
  type ResourceDetailRelatedProps,
  type ResourceDetailRelatedTab,
} from "./related";
import {
  DefaultTransitions,
  TransitionConfirm,
  TransitionFailure,
  askFirst,
  stateLabel,
  transitionError,
  transitionTargets,
  type ResourceDetailTransitionOptions,
  type ResourceDetailTransitionTarget,
  type ResourceDetailTransitionsProps,
} from "./transitions";
import {
  DefaultRowActions,
  answerUrl,
  openRowActions,
  rowActionAsks,
  rowActionError,
  type ResourceDetailRowAction,
  type ResourceDetailRowActionOptions,
  type ResourceDetailRowActionsProps,
} from "./row-actions";

export type {
  ResourceDetailRelated,
  ResourceDetailRelatedProps,
  ResourceDetailRelatedTab,
  ResourceDetailRowAction,
  ResourceDetailRowActionOptions,
  ResourceDetailRowActionsProps,
  ResourceDetailTransitionOptions,
  ResourceDetailTransitionTarget,
  ResourceDetailTransitionsProps,
};

registerComponentRole("detail-view", "ResourceDetail");

type Item = Record<string, unknown>;

export interface ResourceDetailFieldOverride {
  label?: string;
  hidden?: boolean;
  render?: (value: unknown, item: Record<string, unknown>) => React.ReactNode;
}

/** What the `Loading` slot receives. */
export interface ResourceDetailLoadingProps {
  /** The domain fields the record will show, in order. Undefined while the schema loads. */
  fields: readonly FieldDef[] | undefined;
  /** The audit fields of the "Record" group. Undefined while the schema loads. */
  auditFields: readonly FieldDef[] | undefined;
  /** True once loading has taken longer than SLOW_AFTER_MS (500ms): show the placeholder now. */
  slow: boolean;
}

/** What the `Error` slot receives: ErrorSlotProps plus the `back` prop. */
export interface ResourceDetailErrorProps extends ErrorSlotProps {
  /** The way out of the screen (the `back` prop). */
  back?: React.ReactNode;
}

/** What the `NotFound` slot receives (the backend answered 404). */
export interface ResourceDetailNotFoundProps {
  error: unknown;
  /** The resource in words, singular: "event". */
  resourceLabel: string;
  back?: React.ReactNode;
}

/** What the `Deleted` slot receives, after a delete from this view succeeded. */
export interface ResourceDetailDeletedProps {
  item: Item;
  resourceLabel: string;
  back?: React.ReactNode;
}

/** What the `EmptyValue` slot receives: a visible field with no value. */
export interface ResourceDetailEmptyValueProps {
  field: FieldDef;
}

/** What the `DeleteDialog` slot receives: the confirmation before a delete. */
export interface ResourceDetailDeleteDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  item: Item;
  /** displayLabel(item): "Launch party". */
  itemLabel: string;
  resourceLabel: string;
  onConfirm: () => void;
  /** True while the delete request runs. */
  pending: boolean;
  /** The failed attempt's error (null before an attempt and while one runs). */
  error: unknown;
}

/**
 * The replaceable parts of ResourceDetail. Pass any subset as `slots`.
 * `defaultResourceDetailSlots` holds Karni's own, to wrap them.
 */
export interface ResourceDetailSlots {
  /** The field placeholders while the record loads (the header is ResourceDetail's own). */
  Loading: React.ComponentType<ResourceDetailLoadingProps>;
  /** Any failure but a 404: offline, server error, 403, ... */
  Error: React.ComponentType<ResourceDetailErrorProps>;
  /** The backend answered 404: the record does not exist or is outside the user's scope. */
  NotFound: React.ComponentType<ResourceDetailNotFoundProps>;
  /** A visible field whose value is empty. */
  EmptyValue: React.ComponentType<ResourceDetailEmptyValueProps>;
  /** The delete confirmation. */
  DeleteDialog: React.ComponentType<ResourceDetailDeleteDialogProps>;
  /** Shown in place of the record once it is deleted from this view. */
  Deleted: React.ComponentType<ResourceDetailDeletedProps>;
  /** The lifecycle buttons of one StateField (see the `transitions` prop). */
  Transitions: React.ComponentType<ResourceDetailTransitionsProps>;
  /** The declared row actions open for the record (see the `rowActions` prop). */
  RowActions: React.ComponentType<ResourceDetailRowActionsProps>;
  /** The path above a node of a tree resource (see the `breadcrumb` prop). */
  Breadcrumb: React.ComponentType<TreeBreadcrumbProps>;
  /** The related tabs (see the `related` prop): one ResourceTable per tab. */
  Related: React.ComponentType<ResourceDetailRelatedProps>;
}

/** Links for the breadcrumb of a tree resource's record. */
export type ResourceDetailBreadcrumbOptions = Pick<TreeBreadcrumbProps, "href" | "onNavigate">;

export interface ResourceDetailProps {
  /**
   * The level of the page title (`title`). Default 2, the level under a page's
   * `<h1>`. The field groups and the record block take the next level when a
   * title shows, and this level when none does.
   */
  headingLevel?: HeadingLevel;
  resource: string;
  id: string | number;
  fields?: Record<string, ResourceDetailFieldOverride>;
  /** Appended below the field list (e.g. a child <ResourceTable>), even while the record loads. */
  sections?: ReadonlyArray<React.ReactNode>;
  /**
   * A tab per reverse relation, each a ResourceTable of the
   * related rows filtered to this record: `related={["deals", "people"]}`.
   * A name is the relation's name, its resource, or `resource.field` when two
   * relations lead to one resource (the backend publishes them as
   * `x-karni-related`). An object sets the tab's label and table props.
   */
  related?: ReadonlyArray<string | ResourceDetailRelated>;
  expand?: readonly string[];
  /** The heading. A function receives the loaded record. A placeholder stands in until then. */
  title?: React.ReactNode | ((item: Item) => React.ReactNode);
  /** Shown in the header next to Edit and Delete. A function receives the loaded record. */
  actions?: React.ReactNode | ((item: Item) => React.ReactNode);
  /** The resource in words, singular, for messages ("Couldn't find this event"). Default: from `resource`. */
  resourceLabel?: string;
  /** A way back (a link or button to the list), shown when the record is missing, fails or is deleted. */
  back?: React.ReactNode;
  /** Shows an Edit button that calls this with the record. */
  onEdit?: (item: Item) => void;
  /** Whether the user may edit this record (the role, the record's state). Default true. */
  canEdit?: boolean | ((item: Item) => boolean);
  /** Shows a Delete button, which asks for confirmation first. */
  enableDelete?: boolean;
  /** Whether the user may delete this record. Default true. */
  canDelete?: boolean | ((item: Item) => boolean);
  /** Called after a confirmed delete succeeded (navigate away from here). */
  onDeleted?: (item: Item) => void;
  /**
   * Lifecycle buttons for a StateField (`x-karni-transitions` in the schema):
   * one per state the record's current state may move to, shown when the API
   * lets this user write the field. A click PATCHes the field, and a move into
   * a terminal state asks first. Default true. `false` hides them, and an
   * object tunes them (fields, button labels, which moves ask, who may).
   */
  transitions?: boolean | ResourceDetailTransitionOptions;
  /** Called after a lifecycle move succeeded, with the record as the server returned it. */
  onTransition?: (item: Item, field: string, target: string) => void;
  /**
   * Buttons for the declared row actions (`x-karni-actions`, karni.yaml
   * `actions:`): one per action the record's state allows and its `by` rule
   * does not refuse this user. A click posts `<resource>/<id>/<name>/`. An
   * answer with a `url` (a payment's checkout page) opens it, and the record
   * reloads otherwise. Default true. `false` hides them, and an object tunes
   * them (names, labels, which ask first, what happens after).
   */
  rowActions?: boolean | ResourceDetailRowActionOptions;
  /**
   * On a tree resource (`x-karni-tree`), the path from the root
   * to this record above it, from `ancestors/`. Default true. `false` hides
   * it, and an object gives its ancestors links (`href`, `onNavigate`).
   */
  breadcrumb?: boolean | ResourceDetailBreadcrumbOptions;
  /** Replace parts of the view: Loading, Error, NotFound, EmptyValue, DeleteDialog, Deleted. */
  slots?: Partial<ResourceDetailSlots>;
  /**
   * The groups the fields show in, as sections or tabs. Default:
   * the model's `Karni.field_groups` (`x-karni-field-groups`). The fields in no
   * group come last, under "Other". `false` shows one list.
   */
  fieldGroups?: false | readonly FieldGroupDef[];
  /** `"sections"` or `"tabs"`. Default: the model's `field_group_layout`. */
  groupLayout?: FieldGroupLayout;
  className?: string;
}

function fileBasename(url: string): string {
  const withoutQuery = url.split(/[?#]/, 1)[0] ?? url;
  const segments = withoutQuery.split("/").filter((segment) => segment !== "");
  return segments[segments.length - 1] ?? url;
}

function formatDate(value: string): string {
  const match = /^(\d{4})-(\d{2})-(\d{2})/.exec(value);
  if (match !== null) {
    const date = new Date(Number(match[1]), Number(match[2]) - 1, Number(match[3]));
    return date.toLocaleDateString();
  }
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleDateString();
}

function formatDateTime(value: string): string {
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString();
}

function RelationEntry({ value, field }: { value: unknown; field?: FieldDef }): React.ReactElement {
  if (value !== null && typeof value === "object") {
    const row = value as Record<string, unknown>;
    return (
      <RecordLink resource={field?.relation?.resource} row={row}>
        {field !== undefined ? relationLabel(field, row) : displayLabel(row)}
      </RecordLink>
    );
  }
  return <code className="rounded bg-muted px-1 py-0.5 font-mono text-xs">{String(value)}</code>;
}

function RelationValue({ value, field }: { value: unknown; field?: FieldDef }): React.ReactElement {
  if (Array.isArray(value)) {
    return (
      <span className="flex flex-wrap gap-1.5">
        {value.map((entry, index) => (
          <span
            key={index}
            className="inline-flex items-center rounded-sm bg-secondary px-1.5 py-0.5 text-xs text-secondary-foreground"
          >
            <RelationEntry value={entry} field={field} />
          </span>
        ))}
      </span>
    );
  }
  return <RelationEntry value={value} field={field} />;
}

function isEmpty(value: unknown): boolean {
  return (
    value === undefined ||
    value === null ||
    value === "" ||
    (Array.isArray(value) && value.length === 0)
  );
}

/** Default value renderer per field kind, overridable per field via `fields`. */
function DefaultValue(props: {
  field: FieldDef;
  value: unknown;
  Empty: React.ComponentType<ResourceDetailEmptyValueProps>;
  item?: unknown;
}): React.ReactElement {
  const { field, value, Empty, item } = props;
  if (isEmpty(value)) return <Empty field={field} />;
  const row =
    item !== null && typeof item === "object" ? (item as Readonly<Record<string, unknown>>) : null;
  const money = formatMoneyValue(field, value, row);
  if (money !== null) return <>{money}</>;
  // A person (x-karni-user), expanded: their name, never the id.
  if (field.person === true && typeof value === "object" && !Array.isArray(value)) {
    return <>{personName(value as Record<string, unknown>)}</>;
  }
  // A MarkdownField: formatted, sanitized HTML (raw HTML in it shows as text).
  if (isMarkdownField(field)) return <MarkdownView source={String(value)} />;
  switch (field.kind) {
    case "boolean":
      return <>{value ? "Yes" : "No"}</>;
    case "date":
      return <>{formatDate(String(value))}</>;
    case "datetime":
      return <>{formatDateTime(String(value))}</>;
    case "enum":
      return <>{field.enumLabels?.[String(value)] ?? humanizeValue(String(value))}</>;
    case "relation":
      return <RelationValue value={value} field={field} />;
    case "file": {
      const Protected = protectedFileLinkFor(field);
      if (Protected !== null) {
        return (
          <Protected
            href={String(value)}
            className="rounded-sm font-medium text-primary underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
          />
        );
      }
      return (
        <a
          href={String(value)}
          target="_blank"
          rel="noreferrer"
          className="rounded-sm font-medium text-primary underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2"
        >
          {fileBasename(String(value))}
        </a>
      );
    }
    case "json":
      return (
        <pre className="overflow-x-auto rounded-md bg-muted p-3 text-xs">
          {JSON.stringify(value, null, 2)}
        </pre>
      );
    case "number":
    case "integer":
      return <>{typeof value === "number" ? formatNumberValue(field, value) : String(value)}</>;
    case "array":
      return <>{Array.isArray(value) ? value.map(String).join(", ") : String(value)}</>;
    default:
      return <>{String(value)}</>;
  }
}

function DefaultEmptyValue(): React.ReactElement {
  return <EmptyValue />;
}

// loading

/** Rows drawn before the schema has loaded (it usually is: the schema is fetched once per app). */
const PLACEHOLDER_ROWS = 5;
const VALUE_WIDTHS = ["w-48", "w-64", "w-32", "w-56", "w-40"] as const;

function valueWidth(field: FieldDef | undefined, index: number): string {
  switch (field?.kind) {
    case "boolean":
      return "w-10";
    case "number":
    case "integer":
      return "w-16";
    case "date":
      return "w-24";
    case "datetime":
      return "w-40";
    default:
      return VALUE_WIDTHS[index % VALUE_WIDTHS.length] ?? "w-48";
  }
}

/** One placeholder row, the same height as a DetailRow with one line of text. */
function RowPlaceholder(props: {
  field: FieldDef | undefined;
  index: number;
  muted: boolean;
}): React.ReactElement {
  const { field, index, muted } = props;
  const bar = muted ? "my-0.5 h-3" : "my-0.5 h-4";
  return (
    <div className={cn("grid grid-cols-1 gap-1 sm:grid-cols-3 sm:gap-4", muted ? "py-2" : "py-3")}>
      <div>
        <Skeleton className={cn(bar, muted ? "w-20" : "w-24")} />
      </div>
      <div className="sm:col-span-2">
        {field?.kind === "json" && !muted ? (
          <Skeleton className="h-16 w-full" />
        ) : (
          <Skeleton className={cn(bar, valueWidth(field, index))} />
        )}
      </div>
    </div>
  );
}

/**
 * The default `Loading` slot: the record's own layout (one row per field the
 * schema declares, then the "Record" group), drawn only once loading is
 * slow so a fast load never flashes it. The space is held from the start.
 */
function DefaultLoading({
  fields,
  auditFields,
  slow,
}: ResourceDetailLoadingProps): React.ReactElement {
  const domain: ReadonlyArray<FieldDef | undefined> =
    fields ?? Array.from({ length: PLACEHOLDER_ROWS }, () => undefined);
  return (
    <div
      className={cn("space-y-6", !slow && "invisible")}
      aria-hidden="true"
      data-testid="resource-detail-skeleton"
    >
      <div className="[&>*+*]:border-t [&>*+*]:border-border">
        {domain.map((field, index) => (
          <RowPlaceholder key={field?.name ?? index} field={field} index={index} muted={false} />
        ))}
      </div>
      {auditFields !== undefined && auditFields.length > 0 ? (
        <div className="rounded-md border border-border bg-muted-subtle px-4 py-2">
          <div className="py-1">
            <Skeleton className="my-0.5 h-3 w-14" />
          </div>
          <div className="[&>*+*]:border-t [&>*+*]:border-border">
            {auditFields.map((field, index) => (
              <RowPlaceholder key={field.name} field={field} index={index} muted />
            ))}
          </div>
        </div>
      ) : null}
    </div>
  );
}

// unhappy states

function DefaultError({ back, ...props }: ResourceDetailErrorProps): React.ReactElement {
  return <ErrorState {...props} actions={back} />;
}

const QUIET_PANEL =
  "flex w-full flex-col items-center gap-2 rounded-lg border border-border bg-muted-subtle px-6 py-8 text-center";

/**
 * A 404. Karni answers 404 both for a record that does not exist and for one
 * outside the user's scope, so the words never say it exists.
 */
function DefaultNotFound({ resourceLabel, back }: ResourceDetailNotFoundProps): React.ReactElement {
  return (
    <div role="alert" data-error-kind="not-found" className={QUIET_PANEL}>
      <SearchIcon className="mb-1 h-8 w-8 text-muted-foreground" />
      <p className="text-base font-semibold text-foreground">
        Couldn&apos;t find this {resourceLabel}
      </p>
      <p className="max-w-128 text-sm text-muted-foreground">
        The link may be wrong, or the {resourceLabel} may have been deleted or not shared with you.
      </p>
      {back !== undefined && back !== null ? (
        <div className="mt-2 flex flex-wrap items-center gap-2">{back}</div>
      ) : null}
    </div>
  );
}

function DefaultDeleted({ resourceLabel, back }: ResourceDetailDeletedProps): React.ReactElement {
  return (
    <div className={QUIET_PANEL}>
      <CheckIcon className="mb-1 h-8 w-8 text-muted-foreground" />
      <p className="text-base font-semibold text-foreground">The {resourceLabel} was deleted</p>
      {back !== undefined && back !== null ? (
        <div className="mt-2 flex flex-wrap items-center gap-2">{back}</div>
      ) : null}
    </div>
  );
}

function DefaultDeleteDialog(props: ResourceDetailDeleteDialogProps): React.ReactElement {
  const { open, onOpenChange, itemLabel, resourceLabel, onConfirm, pending, error } = props;
  const errorRef = React.useRef<HTMLDivElement>(null);
  const failed = error !== null && error !== undefined;
  // A failed delete moves focus to what went wrong (the button it was on is disabled meanwhile).
  React.useEffect(() => {
    if (failed) errorRef.current?.focus();
  }, [failed, error]);
  return (
    <Modal
      open={open}
      onOpenChange={onOpenChange}
      title={`Delete this ${resourceLabel}?`}
      description={
        <>
          <span className="font-medium text-foreground">{itemLabel}</span> will be deleted. This
          can&apos;t be undone.
        </>
      }
      footer={
        <>
          <ModalClose asChild>
            <Button variant="outline" disabled={pending}>
              Cancel
            </Button>
          </ModalClose>
          <PendingButton
            variant="destructive"
            pending={pending}
            pendingLabel="Deleting…"
            onClick={onConfirm}
          >
            Delete
          </PendingButton>
        </>
      }
    >
      {failed ? (
        <ErrorState
          ref={errorRef}
          tabIndex={-1}
          variant="inline"
          className="rounded-md border border-destructive-border bg-destructive-subtle p-3 focus:outline-none"
          error={error}
          context={{ action: "delete", resource: `this ${resourceLabel}` }}
        />
      ) : null}
    </Modal>
  );
}

/** Karni's own slots, exported so a project can wrap one instead of rewriting it. */
export const defaultResourceDetailSlots: ResourceDetailSlots = {
  Loading: DefaultLoading,
  Error: DefaultError,
  NotFound: DefaultNotFound,
  EmptyValue: DefaultEmptyValue,
  DeleteDialog: DefaultDeleteDialog,
  Related: DefaultRelated,
  Deleted: DefaultDeleted,
  Transitions: DefaultTransitions,
  RowActions: DefaultRowActions,
  Breadcrumb: TreeBreadcrumb,
};

function DetailRow(props: {
  field: FieldDef;
  item: Record<string, unknown>;
  override: ResourceDetailFieldOverride | undefined;
  muted: boolean;
  Empty: React.ComponentType<ResourceDetailEmptyValueProps>;
}): React.ReactElement {
  const { field, item, override, muted, Empty } = props;
  const value = item[field.name];
  // Long-form markdown reads across the whole width, under its label.
  const wide = isMarkdownField(field) && override?.render === undefined;
  return (
    <div
      className={cn(
        "grid grid-cols-1 gap-1",
        !wide && "sm:grid-cols-3 sm:gap-4",
        muted ? "py-2 text-xs" : "py-3 text-sm",
      )}
      data-karni-field={field.name}
    >
      <dt className="font-medium text-muted-foreground">{override?.label ?? field.label}</dt>
      <dd
        className={cn(
          !wide && "sm:col-span-2",
          muted ? "text-muted-foreground" : "text-foreground",
        )}
      >
        {override?.render !== undefined ? (
          override.render(value, item)
        ) : (
          <DefaultValue field={field} value={value} Empty={Empty} item={item} />
        )}
      </dd>
    </div>
  );
}

/** The lifecycle fields of this record that show buttons, with their targets. */
function lifecycleControls(
  fields: readonly FieldDef[],
  item: Item,
  options: ResourceDetailTransitionOptions,
  mayUpdate: () => boolean,
): Array<{ field: FieldDef; current: string; targets: ResourceDetailTransitionTarget[] }> {
  const chosen = fields.filter(
    (field) =>
      field.transitions !== undefined &&
      (options.fields === undefined || options.fields.includes(field.name)),
  );
  if (chosen.length === 0 || !mayUpdate()) return [];
  const found: Array<{
    field: FieldDef;
    current: string;
    targets: ResourceDetailTransitionTarget[];
  }> = [];
  for (const field of chosen) {
    const entry = transitionTargets(field, item, options);
    if (entry !== null) found.push({ field, ...entry });
  }
  return found;
}

function allowed(rule: boolean | ((item: Item) => boolean) | undefined, item: Item): boolean {
  if (rule === undefined) return true;
  return typeof rule === "function" ? rule(item) : rule;
}

/** The fields a row shows: readable, known, not hidden by an override, and present in the payload. */
function shownFields(
  fields: readonly FieldDef[],
  overrides: Record<string, ResourceDetailFieldOverride> | undefined,
  item: Item | undefined,
): readonly FieldDef[] {
  return fields.filter(
    (field) =>
      !field.writeOnly &&
      field.kind !== "unknown" &&
      overrides?.[field.name]?.hidden !== true &&
      // A field the role may not read is absent from the payload: no row, no dash, no hint.
      (item === undefined || field.name in item),
  );
}

/**
 * Schema-driven read view of one row: every readable field, labelled and formatted.
 *
 * Contract "ResourceDetail": a definition list of every non-writeOnly field
 * the payload carries, with domain fields first (schema order), then the audit
 * fields (AUDIT_FIELDS: id, created_at, updated_at, created_by, updated_by)
 * in a visually muted "Record" group. A field the role may not read
 * (`Karni.field_roles`) is absent from the per-role schema and the payload,
 * so it has no row at all. A visible field with no value shows EmptyValue
 * (a dash, read as "empty"). Relations render through displayLabel when the
 * object is expanded (the field is in `expand`), else as the raw id in <code>.
 *
 * States: a placeholder in the record's own layout while it loads (drawn
 * after 500ms, the header in place from the start). A 404 shows "Couldn't
 * find this <resource>", and Karni also answers 404 for a record outside the
 * user's scope. Everything else shows describeError's words, with "Try again"
 * when it can help (it refetches the schema too when that failed). Offline
 * says so and reloads when the connection returns.
 *
 * A MarkdownField shows formatted and sanitized (MarkdownView), across the
 * width. A model with `Karni.field_groups` shows its domain fields in those
 * groups, as sections or tabs, the fields in no group last.
 *
 * Escape hatches: per-field `fields` overrides (label/hidden/render, audit
 * fields included), appended `sections`, the title/actions header, the
 * `canEdit`/`canDelete` predicates, `fieldGroups` / `groupLayout`, and
 * `slots` for every state.
 */
export function ResourceDetail(props: ResourceDetailProps): React.ReactElement {
  const {
    resource,
    id,
    headingLevel = 2,
    fields,
    sections,
    related,
    expand,
    title,
    actions,
    resourceLabel,
    back,
    onEdit,
    canEdit,
    enableDelete = false,
    canDelete,
    onDeleted,
    transitions = true,
    onTransition,
    rowActions = true,
    breadcrumb = true,
    slots,
    fieldGroups,
    groupLayout,
    className,
  } = props;
  const Slots: ResourceDetailSlots = { ...defaultResourceDetailSlots, ...slots };
  const label = resourceLabel ?? singularNoun(resource);
  const recordHeadingId = React.useId();
  const queryClient = useQueryClient();
  const online = useOnlineStatus();
  const retry = useRetryUnlessClientError();

  const schemaResult = useSchema(resource);
  const schemaFetching = useIsFetching({ queryKey: karniKeys.schema() }) > 0;
  const { remove, update } = useResourceMutations(resource);
  const auth = React.useContext(AuthContext);
  const authStatus = auth?.status;
  const authUser = auth?.user ?? null;
  const identity = React.useMemo(
    () => (authStatus === undefined ? null : { status: authStatus, user: authUser }),
    [authStatus, authUser],
  );
  // lifecycle moves: the one asking for confirmation, the one saving, the last failure
  const [asking, setAsking] = React.useState<{ field: string; target: string } | null>(null);
  const [moving, setMoving] = React.useState<{ field: string; target: string } | null>(null);
  const [moveFailure, setMoveFailure] = React.useState<{
    field: FieldDef;
    target: string;
    error: unknown;
  } | null>(null);
  const [moved, setMoved] = React.useState("");
  // row actions: the one asking for confirmation, the one running, the last failure.
  // Without a KarniProvider (a page rendered from its own data) there are none.
  const client = useOptionalKarniClient();
  const [askingAction, setAskingAction] = React.useState<string | null>(null);
  const [running, setRunning] = React.useState<string | null>(null);
  const [actionFailure, setActionFailure] = React.useState<{
    label: string;
    error: unknown;
  } | null>(null);
  // The people the record points at are expanded too, so they show by name.
  const people = React.useMemo<readonly string[]>(() => {
    const schema = schemaResult.data;
    const allowed = schema?.operations.detail?.expandEnum ?? schema?.operations.list?.expandEnum;
    if (schema === undefined || allowed === undefined) return [];
    return schema.fields
      .filter((field) => field.person === true && allowed.includes(field.name))
      .map((field) => field.name);
  }, [schemaResult.data]);
  const params: ResourceItemParams | undefined = React.useMemo(() => {
    const wanted = [...new Set([...(expand ?? []), ...people])];
    return wanted.length > 0 ? { expand: wanted } : undefined;
  }, [expand, people]);
  // Ask once the schema says which people to expand (it is cached after the first page).
  const schemaSettled = schemaResult.data !== undefined || schemaResult.error != null;
  const itemQuery = useResourceItem(resource, id, params, {
    retry,
    // Once deleted here, the record is gone: do not ask for it again.
    enabled: !remove.isSuccess && schemaSettled,
  });

  const [deleteOpen, setDeleteOpen] = React.useState(false);
  const deletedRef = React.useRef<HTMLDivElement>(null);
  const deletedItem = remove.isSuccess ? itemQuery.data : undefined;
  const deleted = deletedItem !== undefined;
  React.useEffect(() => {
    if (deleted) deletedRef.current?.focus();
  }, [deleted]);
  // Closing the confirmation without deleting returns focus to the Delete
  // button (the dialog has no Radix trigger of its own to return it to).
  const deleteButtonRef = React.useRef<HTMLButtonElement>(null);
  const wasOpen = React.useRef(false);
  React.useEffect(() => {
    const closed = wasOpen.current && !deleteOpen;
    wasOpen.current = deleteOpen;
    if (!closed || remove.isSuccess) return undefined;
    const timer = setTimeout(() => deleteButtonRef.current?.focus(), 0);
    return () => clearTimeout(timer);
  }, [deleteOpen, remove.isSuccess]);

  const schema = schemaResult.data;
  const item = itemQuery.data;
  const schemaError = schema === undefined ? schemaResult.error : undefined;
  const itemError = itemQuery.error;
  // While a delete runs, the resource is refetched and this record 404s: that is the delete, not an error.
  const deleting = remove.isPending || remove.isSuccess;
  const blockingItemError =
    !deleting &&
    itemError !== null &&
    itemError !== undefined &&
    (item === undefined || !describeError(itemError).retryable);
  const error = schemaError != null ? schemaError : blockingItemError ? itemError : undefined;
  const loading = schema === undefined || item === undefined;
  const offline = error === undefined && loading && (!online || itemQuery.fetchStatus === "paused");
  const slow = useDelayedFlag(loading && error === undefined && !offline);

  const retryAll = React.useCallback((): void => {
    if (schemaResult.error != null && schemaResult.data === undefined) {
      void queryClient.refetchQueries({ queryKey: karniKeys.schema() });
    }
    if (itemQuery.error != null || itemQuery.data === undefined) void itemQuery.refetch();
  }, [queryClient, schemaResult.error, schemaResult.data, itemQuery]);
  useRetryWhenOnline(error, retryAll);
  const retrying = itemQuery.isFetching || schemaFetching;

  if (deletedItem !== undefined) {
    return (
      <div
        ref={deletedRef}
        tabIndex={-1}
        role="status"
        className={cn("focus:outline-none", className)}
      >
        <Slots.Deleted item={deletedItem} resourceLabel={label} back={back} />
      </div>
    );
  }

  if (error !== undefined) {
    if (error === itemError && describeError(error).kind === "not-found") {
      return (
        <div className={className}>
          <Slots.NotFound error={error} resourceLabel={label} back={back} />
        </div>
      );
    }
    return (
      <div className={className}>
        <Slots.Error
          error={error}
          context={{ action: "view", resource: `this ${label}` }}
          onRetry={retryAll}
          retrying={retrying}
          back={back}
        />
      </div>
    );
  }

  if (offline) {
    return (
      <div className={className}>
        <Slots.Error
          error={offlineError()}
          context={{ action: "view", resource: `this ${label}` }}
          onRetry={retryAll}
          retrying={false}
          back={back}
        />
      </div>
    );
  }

  const domainAndAudit =
    schema !== undefined
      ? partitionAuditFields(shownFields(schema.fields, fields, item))
      : undefined;
  const mayEdit = onEdit !== undefined && canEdit !== false;
  const mayDelete = enableDelete && canDelete !== false;
  const transitionOptions: ResourceDetailTransitionOptions | null =
    transitions === false ? null : transitions === true ? {} : transitions;
  const lifecycle =
    transitionOptions !== null && schema !== undefined && item !== undefined && !deleting
      ? lifecycleControls(schema.fields, item, transitionOptions, () =>
          schema.operations.update === undefined
            ? false
            : evaluateAccess(schema.operations.update.access, identity, item) !== false,
        )
      : [];
  const actionOptions: ResourceDetailRowActionOptions | null =
    rowActions === false ? null : rowActions === true ? {} : rowActions;
  const openActions =
    actionOptions !== null &&
    client !== null &&
    schema !== undefined &&
    item !== undefined &&
    !deleting
      ? openRowActions(schema, item, identity, actionOptions)
      : [];
  const hasLifecycle = lifecycle.length > 0 || openActions.length > 0;
  const hasHeader =
    title !== undefined || actions !== undefined || mayEdit || mayDelete || hasLifecycle;

  const runAction = (action: ResourceDetailRowAction): void => {
    if (item === undefined || client === null) return;
    setAskingAction(null);
    setActionFailure(null);
    setMoved("");
    setRunning(action.name);
    client
      .request<unknown>(`${detailPath(resource, id)}${action.name}/`, { method: "POST", body: {} })
      .then((answer) => {
        setRunning(null);
        if (actionOptions?.onDone?.(item, action.name, answer) === true) return;
        const url = answerUrl(answer);
        if (url !== null) {
          window.location.assign(url);
          return;
        }
        setMoved(`${action.label}: done.`);
        void queryClient.invalidateQueries({ queryKey: karniKeys.resource(resource) });
      })
      .catch((failure: unknown) => {
        setRunning(null);
        setActionFailure({ label: action.label, error: failure });
      });
  };
  const askedAction = openActions.find((action) => action.name === askingAction);
  const askedActionField =
    askedAction === undefined || schema === undefined
      ? undefined
      : schema.fields.find((field) => field.name === schema.rowActions?.[askedAction.name]?.field);

  const move = (field: FieldDef, target: string): void => {
    if (item === undefined) return;
    setAsking(null);
    setMoveFailure(null);
    setMoved("");
    setMoving({ field: field.name, target });
    update.mutate(
      { id, values: { [field.name]: target } },
      {
        onSuccess: (saved) => {
          setMoving(null);
          setMoved(`${field.label} changed to ${stateLabel(field, target)}.`);
          onTransition?.(saved, field.name, target);
        },
        onError: (failure) => {
          setMoving(null);
          setMoveFailure({ field, target, error: failure });
        },
      },
    );
  };
  const askedFor =
    asking === null ? undefined : lifecycle.find((entry) => entry.field.name === asking.field);
  const askedTarget = askedFor?.targets.find((target) => target.value === asking?.target);

  const TitleHeading = HEADING_TAGS[headingLevel];
  const sectionLevel = title === undefined ? headingLevel : nextHeadingLevel(headingLevel);
  const SectionHeading = HEADING_TAGS[sectionLevel];
  const header = hasHeader ? (
    <div className="flex flex-wrap items-center justify-between gap-3">
      {title === undefined ? (
        <div />
      ) : typeof title === "function" ? (
        item === undefined ? (
          <div className="py-1">
            {/* Narrow enough on a phone to share the line with the buttons, as a short title does. */}
            <Skeleton className={cn("h-5 w-32 sm:w-48", !slow && "invisible")} />
          </div>
        ) : (
          <TitleHeading className="text-lg font-semibold tracking-tight">
            {title(item)}
          </TitleHeading>
        )
      ) : (
        <TitleHeading className="text-lg font-semibold tracking-tight">{title}</TitleHeading>
      )}
      {actions !== undefined || mayEdit || mayDelete || hasLifecycle ? (
        <div className="flex flex-wrap items-center gap-2">
          {item === undefined ? (
            <>
              {typeof actions === "function" ? (
                <Skeleton className={cn("h-10 w-24", !slow && "invisible")} />
              ) : (
                actions
              )}
              {mayEdit ? <Skeleton className={cn("h-10 w-16", !slow && "invisible")} /> : null}
              {mayDelete ? <Skeleton className={cn("h-10 w-20", !slow && "invisible")} /> : null}
            </>
          ) : (
            <>
              {lifecycle.map((entry) => (
                <Slots.Transitions
                  key={entry.field.name}
                  field={entry.field}
                  item={item}
                  current={entry.current}
                  currentLabel={stateLabel(entry.field, entry.current)}
                  targets={entry.targets}
                  pending={moving?.field === entry.field.name ? moving.target : null}
                  onMove={(target) => {
                    const chosen = entry.targets.find((candidate) => candidate.value === target);
                    if (chosen === undefined) return;
                    if (askFirst(transitionOptions?.confirm, chosen)) {
                      setAsking({ field: entry.field.name, target });
                    } else {
                      move(entry.field, target);
                    }
                  }}
                />
              ))}
              {openActions.length > 0 ? (
                <Slots.RowActions
                  item={item}
                  actions={openActions}
                  pending={running}
                  onRun={(name) => {
                    const chosen = openActions.find((candidate) => candidate.name === name);
                    if (chosen === undefined) return;
                    // The question names the state it moves to: an action without one runs at once.
                    const field = schema?.rowActions?.[name]?.field;
                    const askable =
                      chosen.to !== null &&
                      schema?.fields.some((candidate) => candidate.name === field) === true;
                    if (askable && rowActionAsks(actionOptions?.confirm, chosen)) {
                      setAskingAction(name);
                    } else {
                      runAction(chosen);
                    }
                  }}
                />
              ) : null}
              {typeof actions === "function" ? actions(item) : actions}
              {onEdit !== undefined && mayEdit && allowed(canEdit, item) ? (
                <Button variant="outline" onClick={() => onEdit(item)}>
                  Edit
                </Button>
              ) : null}
              {mayDelete && allowed(canDelete, item) ? (
                <Button
                  ref={deleteButtonRef}
                  variant="outline"
                  onClick={() => {
                    remove.reset();
                    setDeleteOpen(true);
                  }}
                >
                  Delete
                </Button>
              ) : null}
            </>
          )}
        </div>
      ) : null}
    </div>
  ) : null;

  const breadcrumbLinks: ResourceDetailBreadcrumbOptions =
    typeof breadcrumb === "object" ? breadcrumb : {};
  const path =
    breadcrumb !== false &&
    schema?.tree !== undefined &&
    schema.operations.ancestors !== undefined ? (
      <Slots.Breadcrumb
        resource={resource}
        id={id}
        item={item}
        resourceLabel={{ singular: label }}
        {...breadcrumbLinks}
      />
    ) : null;
  // The path sits close above the title, not a section apart.
  const top =
    path !== null && header !== null ? (
      <div className="space-y-2">
        {path}
        {header}
      </div>
    ) : (
      (path ?? header)
    );

  const appended =
    sections !== undefined && sections.length > 0 ? (
      <div className="space-y-6">
        {sections.map((section, index) => (
          <div key={index}>{section}</div>
        ))}
      </div>
    ) : null;

  if (item === undefined || domainAndAudit === undefined) {
    const placeholder =
      schema !== undefined
        ? partitionAuditFields(shownFields(schema.fields, fields, undefined))
        : undefined;
    return (
      <div className={cn("space-y-6", className)} aria-busy="true">
        <span role="status" aria-label="Loading details" className="sr-only">
          {slow ? `Loading this ${label}…` : ""}
        </span>
        {top}
        <Slots.Loading fields={placeholder?.domain} auditFields={placeholder?.audit} slow={slow} />
        {appended}
      </div>
    );
  }

  const { domain, audit } = domainAndAudit;
  const grouped = groupFields(domain, chosenGroups(fieldGroups, schema));
  const fieldList = (shown: readonly FieldDef[]): React.ReactElement => (
    <dl className="[&>*+*]:border-t [&>*+*]:border-border">
      {shown.map((field) => (
        <DetailRow
          key={field.name}
          field={field}
          item={item}
          override={fields?.[field.name]}
          muted={false}
          Empty={Slots.EmptyValue}
        />
      ))}
    </dl>
  );

  return (
    <div className={cn("space-y-6", className)}>
      {top}
      <span role="status" className="sr-only">
        {moved}
      </span>
      {actionFailure !== null ? (
        <TransitionFailure
          title={`Couldn't ${actionFailure.label.toLowerCase()} this ${label}`}
          message={rowActionError(actionFailure.error)}
        />
      ) : null}
      {moveFailure !== null ? (
        <TransitionFailure
          title={`Couldn't mark this ${label} as ${stateLabel(moveFailure.field, moveFailure.target)}`}
          message={transitionError(moveFailure.error, moveFailure.field.name)}
        />
      ) : null}
      {grouped === null ? (
        fieldList(domain)
      ) : (
        <GroupedFields
          layout={chosenLayout(groupLayout, schema)}
          as="section"
          headingLevel={sectionLevel}
          label={`${humanizeValue(label)} details`}
          panels={grouped.map((group) => ({
            key: group.key,
            label: group.label,
            content: fieldList(group.fields),
          }))}
        />
      )}
      {audit.length > 0 ? (
        <section
          aria-labelledby={recordHeadingId}
          className="rounded-md border border-border bg-muted-subtle px-4 py-2"
        >
          <SectionHeading
            id={recordHeadingId}
            className="py-1 text-xs font-medium uppercase tracking-wide text-muted-foreground"
          >
            Record
          </SectionHeading>
          <dl className="[&>*+*]:border-t [&>*+*]:border-border">
            {audit.map((field) => (
              <DetailRow
                key={field.name}
                field={field}
                item={item}
                override={fields?.[field.name]}
                muted
                Empty={Slots.EmptyValue}
              />
            ))}
          </dl>
        </section>
      ) : null}
      {related !== undefined && related.length > 0 && schema !== undefined && !deleting ? (
        <RelatedTabs
          requested={related}
          schema={schema}
          item={item}
          id={id}
          identity={identity}
          resourceLabel={label}
          Related={Slots.Related}
        />
      ) : null}
      {appended}
      {askedFor !== undefined && askedTarget !== undefined ? (
        <TransitionConfirm
          open
          onOpenChange={(open) => {
            if (!open && moving === null) setAsking(null);
          }}
          resourceLabel={label}
          field={askedFor.field}
          currentLabel={stateLabel(askedFor.field, askedFor.current)}
          target={askedTarget}
          pending={moving !== null}
          onConfirm={() => move(askedFor.field, askedTarget.value)}
        />
      ) : null}
      {askedAction !== undefined && askedActionField !== undefined && askedAction.to !== null ? (
        <TransitionConfirm
          open
          onOpenChange={(open) => {
            if (!open && running === null) setAskingAction(null);
          }}
          resourceLabel={label}
          field={askedActionField}
          currentLabel={stateLabel(askedActionField, String(item[askedActionField.name] ?? ""))}
          target={{
            value: askedAction.to,
            label: stateLabel(askedActionField, askedAction.to),
            action: askedAction.label,
            terminal: askedAction.terminal,
          }}
          pending={running !== null}
          onConfirm={() => runAction(askedAction)}
        />
      ) : null}
      {mayDelete ? (
        <Slots.DeleteDialog
          open={deleteOpen}
          onOpenChange={(open) => {
            if (!remove.isPending) setDeleteOpen(open);
          }}
          item={item}
          itemLabel={displayLabel(item)}
          resourceLabel={label}
          pending={remove.isPending}
          error={remove.error}
          onConfirm={() =>
            remove.mutate(id, {
              onSuccess: () => {
                setDeleteOpen(false);
                onDeleted?.(item);
              },
            })
          }
        />
      ) : null}
    </div>
  );
}
