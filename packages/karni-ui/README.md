# @karni/ui

React components for Karni: schema-driven tables, forms, detail views and auth.

[![npm](https://img.shields.io/npm/v/@karni/ui)](https://www.npmjs.com/package/@karni/ui) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/cbsshekhawat18-lab/karni/blob/main/LICENSE) [![Docs](https://img.shields.io/badge/docs-online-FB5D08)](https://cbsshekhawat18-lab.github.io/karni/ui/)

Point it at a Karni API's OpenAPI schema and you get working tables, forms, detail views and auth, plus the themable primitives they are built from. These are its main features:

- **Resource components**: `ResourceTable`, `ResourceForm`, `ResourceDetail`,
  `ResourceSelect` render themselves from the backend schema (`/api/schema/`).
- **Hooks**: `useResourceList`, `useResourceItem`, `useResourceMutations`,
  `useSchema` on TanStack Query, with a shared `karniKeys` key factory.
- **Auth**: `AuthProvider`, `useAuth`, `AuthGuard`, `usePermission` for Karni's
  JWT or session auth modes.
- **Primitives**: Button, Input, Textarea, Select, Checkbox, Switch, Label,
  Tabs, DropdownMenu, Skeleton. They are Radix-based, token-themed, `forwardRef`
  and `className`-mergeable.

The package ships **dual ESM/CJS** output plus `.d.ts` files: `import` resolves
`dist/index.js`, `require()` resolves `dist/index.cjs` (same for
`@karni/ui/tailwind-preset`, whose CJS form exposes the preset as `.default`).
The `@karni/ui/eslint-plugin` export stays ESM-only (flat config). Peer
dependencies are resolved by your bundler or by Node.

## Install

```sh
npm install @karni/ui @tanstack/react-query@5 @tanstack/react-table@8 react-hook-form@7 @hookform/resolvers@^5.1 zod@^4.6.6
```

The versions in the command are the peer ranges. Without them npm installs each
package's latest major, which can be newer than `@karni/ui` supports
(`@tanstack/react-table` 9, for one), and the next install fails with ERESOLVE.

Peer dependencies: `react` / `react-dom` (18 or 19), `@tanstack/react-query` v5,
`@tanstack/react-table` v8, `react-hook-form` v7, and `zod` 4.6.6 or later with
`@hookform/resolvers` v5 (`zod` 3.23 or later with `@hookform/resolvers` v3 still works).
The project also needs `tailwindcss` (v3.4+ or v4) as a build tool. It is a
devDependency, which is how `karni new` sets it up. It compiles the classes the
components use and is never imported at runtime, so it is not a peer.

## Quick start

```tsx
import { AuthProvider, KarniProvider, ResourceTable, createKarniClient } from "@karni/ui";
import "@karni/ui/styles.css";

const client = createKarniClient({ baseUrl: "/api" });

export function App() {
  return (
    <KarniProvider client={client}>
      <AuthProvider>
        <ResourceTable resource="events" />
      </AuthProvider>
    </KarniProvider>
  );
}
```

`KarniProvider` creates a TanStack `QueryClient` when you do not pass one
(`queryClient` prop is the escape hatch). `AuthProvider` reads the auth mode from
the schema root (`x-karni-auth-mode`). Override it with `mode="jwt" | "session"`.

## Styling

Every visual value in every component resolves from a `--karni-*` CSS custom
property defined in `@karni/ui/styles.css`:

| Family             | What it holds                                                                                                                                                                                                                                                                                                                                                                                                                                            |
| ------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--karni-color-*`  | colours: background, foreground, card, popover, primary, secondary, muted, accent, destructive, border, input, ring, overlay, chart-1 … chart-5, and the derived `-foreground`, `-hover`, `-subtle` and `-border` shades                                                                                                                                                                                                                                 |
| `--karni-space-*`  | the spacing scale: `--karni-space-unit` (0.25rem), or any step `--karni-space-<n>` (`--karni-space-4` is 1rem)                                                                                                                                                                                                                                                                                                                                           |
| `--karni-radius-*` | `sm`, `md`, `lg`, `xl`, `full` (derived from `--karni-radius`)                                                                                                                                                                                                                                                                                                                                                                                           |
| `--karni-font-*`   | `sans`, `mono`, `size-xs` … `size-2xl` with `leading-*`, `weight-*`, `tracking-*`                                                                                                                                                                                                                                                                                                                                                                        |
| `--karni-shadow-*` | `sm`, `md`, `lg` (and bare `--karni-shadow`)                                                                                                                                                                                                                                                                                                                                                                                                             |
| other              | `--karni-z-*`, `--karni-opacity-*`, `--karni-duration` and `--karni-ease` (0ms under `prefers-reduced-motion`), `--karni-border-width*`, `--karni-ring-*`, `--karni-table-max-height` (ResourceTable's scroll box), `--karni-tree-indent` and `--karni-tree-max-height` (TreeView), `--karni-board-max-height` (ResourceBoard), `--karni-calendar-*` (ResourceCalendar), `--karni-search-*` (GlobalSearch) and `--karni-storefront-width` (FamilyLayout) |

The Tailwind preset maps its scales onto these properties, so `bg-primary`,
`p-4` or `rounded-md`, in a component or in your own code, reads them. Import
the stylesheet once, then wire Tailwind (3.4 or later) so the classes exist in
your build. The rule `karni/no-style-literals` (in the ESLint plugin) and a
test that compiles every component class keep literals out of the library.

### Tailwind v3 (preset)

```ts
// tailwind.config.ts
import karniPreset from "@karni/ui/tailwind-preset";

export default {
  presets: [karniPreset],
  content: [
    "./src/**/*.{ts,tsx}",
    // So Tailwind sees the classes used inside @karni/ui:
    "./node_modules/@karni/ui/dist/**/*.js",
  ],
};
```

```ts
// main.tsx
import "@karni/ui/styles.css";
import "./index.css"; // your @tailwind base/components/utilities file
```

### Tailwind v4 (what `karni new` sets up)

Keep the same `tailwind.config.ts` (the preset and the content paths) and load
it with `@config`. Add the `@tailwindcss/vite` plugin to `vite.config.ts`:

```css
/* src/index.css (main.tsx imports @karni/ui/styles.css first) */
@import "tailwindcss";
@import "@karni/ui/tailwind-v4.css";
@config "../tailwind.config.ts";
```

`@karni/ui/tailwind-v4.css` keeps a bare `border` on `--karni-color-border`,
as Tailwind 3 does (Tailwind 4 defaults borders to `currentColor`), and points
Tailwind 4's default transition timing at `--karni-duration` and
`--karni-ease`. A Tailwind 3 project must not import it. With it, every
Storybook story and the pages `karni new` generates render pixel-identical
under Tailwind 3 and 4, light and dark.

#### Alternative: no JavaScript config

Map the tokens in CSS instead of loading the preset. This covers colours,
spacing, type, radius, shadow and motion. The named stacking classes
(`z-popover`, …) and the token-backed opacity steps come only with the preset.

```css
/* app.css */
@import "tailwindcss";
@import "@karni/ui/styles.css";
@import "@karni/ui/tailwind-v4.css";

/* Scan the library's shipped output for class names. */
@source "../node_modules/@karni/ui/dist";

/* Dark mode is class-based: add `dark` to <html> (or any ancestor). */
@custom-variant dark (&:where(.dark, .dark *));

@theme inline {
  --color-background: var(--karni-color-background);
  --color-foreground: var(--karni-color-foreground);
  --color-card: var(--karni-color-card);
  --color-card-foreground: var(--karni-color-card-foreground);
  --color-popover: var(--karni-color-popover);
  --color-popover-foreground: var(--karni-color-popover-foreground);
  --color-primary: var(--karni-color-primary);
  --color-primary-foreground: var(--karni-color-primary-foreground);
  --color-primary-hover: var(--karni-color-primary-hover);
  --color-secondary: var(--karni-color-secondary);
  --color-secondary-foreground: var(--karni-color-secondary-foreground);
  --color-secondary-hover: var(--karni-color-secondary-hover);
  --color-muted: var(--karni-color-muted);
  --color-muted-foreground: var(--karni-color-muted-foreground);
  --color-muted-subtle: var(--karni-color-muted-subtle);
  --color-accent: var(--karni-color-accent);
  --color-accent-foreground: var(--karni-color-accent-foreground);
  --color-destructive: var(--karni-color-destructive);
  --color-destructive-foreground: var(--karni-color-destructive-foreground);
  --color-destructive-hover: var(--karni-color-destructive-hover);
  --color-destructive-subtle: var(--karni-color-destructive-subtle);
  --color-destructive-border: var(--karni-color-destructive-border);
  --color-border: var(--karni-color-border);
  --color-input: var(--karni-color-input);
  --color-ring: var(--karni-color-ring);
  --color-overlay: var(--karni-color-overlay);
  --color-chart-1: var(--karni-color-chart-1);
  --color-chart-2: var(--karni-color-chart-2);
  --color-chart-3: var(--karni-color-chart-3);
  --color-chart-4: var(--karni-color-chart-4);
  --color-chart-5: var(--karni-color-chart-5);
  --spacing: var(--karni-space-unit);
  --radius-sm: var(--karni-radius-sm);
  --radius-md: var(--karni-radius-md);
  --radius-lg: var(--karni-radius-lg);
  --radius-xl: var(--karni-radius-xl);
  --font-sans: var(--karni-font-sans);
  --font-mono: var(--karni-font-mono);
  --text-xs: var(--karni-font-size-xs);
  --text-xs--line-height: var(--karni-font-leading-xs);
  --text-sm: var(--karni-font-size-sm);
  --text-sm--line-height: var(--karni-font-leading-sm);
  --text-base: var(--karni-font-size-base);
  --text-base--line-height: var(--karni-font-leading-base);
  --text-lg: var(--karni-font-size-lg);
  --text-lg--line-height: var(--karni-font-leading-lg);
  --text-xl: var(--karni-font-size-xl);
  --text-xl--line-height: var(--karni-font-leading-xl);
  --text-2xl: var(--karni-font-size-2xl);
  --text-2xl--line-height: var(--karni-font-leading-2xl);
  --font-weight-normal: var(--karni-font-weight-normal);
  --font-weight-medium: var(--karni-font-weight-medium);
  --font-weight-semibold: var(--karni-font-weight-semibold);
  --font-weight-bold: var(--karni-font-weight-bold);
  --tracking-tight: var(--karni-font-tracking-tight);
  --tracking-wide: var(--karni-font-tracking-wide);
  --shadow-sm: var(--karni-shadow-sm);
  --shadow-md: var(--karni-shadow-md);
  --shadow-lg: var(--karni-shadow-lg);
}
```

### Theming and dark mode

Override any token after importing the stylesheet. Colours take any CSS colour
(`hsl()`, `oklch()`, hex, or `var()` of your own design system's variable):

```css
:root {
  --karni-color-primary: oklch(0.55 0.22 285);
  --karni-color-primary-foreground: white;
  --karni-radius: 0.75rem;
  --karni-space-unit: 0.225rem; /* a denser spacing scale everywhere */
  --karni-font-sans: "Inter", ui-sans-serif, system-ui, sans-serif;
}
.dark {
  --karni-color-primary: oklch(0.7 0.18 285);
}
```

The derived shades (`-hover`, `-subtle`, `-border`) follow the colour they
derive from unless you set them too.

Dark mode is the `dark` class on `<html>`. `ThemeProvider` manages it: it
follows the system until the user chooses, keeps the choice per browser, and
`ThemeToggle` is a button that cycles Light, Dark and System. The first paint
needs the theme before React starts: in a Vite app, `karniTheme()` loads
`KARNI_THEME_SCRIPT` first in `index.html`'s `<head>`, as a file of the app
(`assets/karni-theme-<hash>.js`), never an inline script, so a policy of
`script-src 'self'` allows it wherever the app is served (a project from
`karni new` has all three wired already):

```ts
// vite.config.ts
import { karniTheme } from "@karni/ui/vite";
export default defineConfig({ plugins: [react(), karniTheme()] });
```

```tsx
<ThemeProvider>
  <App /> {/* <ThemeToggle /> in the header */}
</ThemeProvider>
```

Without Vite, load `KARNI_THEME_SCRIPT` first in `<head>` yourself.

A light-only app ([the staff app of a site](https://cbsshekhawat18-lab.github.io/karni/public-site/#the-staff-app-of-a-site-experimental)): `<ThemeProvider only="light">` ignores any
stored or system choice and `ThemeToggle` renders nothing, so the layout
needs no change. `karniTheme({ only: "light" })` then adds no script. A
site's staff app from `karni new` is light only, like the admin.

The Django side of a Karni project reads the same tokens: the admin and the
welcome page load a copy of this stylesheet, so the same overrides, added to
the admin's `UNFOLD["STYLES"]`, retheme the admin too
([admin theming](https://cbsshekhawat18-lab.github.io/karni/admin/#theming)).

The 0.3 names (`--karni-primary: 262 83% 58%`, an HSL triplet) still work:
each `--karni-color-*` defaults to `hsl()` of its 0.3 name. They are
deprecated in 0.4 and removed in 1.0 ([migration note](https://cbsshekhawat18-lab.github.io/karni/migrations/0.4/)).

### Adopting your design system: `karni ui detect`

A project that already has a design system does not retype it. Run
`karni ui detect` in the frontend (or the Karni project root):

```sh
karni ui detect --dry-run   # the report and the file, nothing written
karni ui detect             # write src/karni-theme.css (and wire it in)
```

It maps the first theme it finds onto the tokens above and writes one file
the project owns, `karni-theme.css`, imported after `@karni/ui/styles.css`:

1. **shadcn/ui** (`components.json`): every token references the project's
   own variable, `--karni-color-primary: var(--primary)` (or
   `hsl(var(--primary))` for shadcn's Tailwind 3 HSL channels), declared on
   `:root, .dark` so the project's theme and dark mode flow through live. It
   also writes `karni-primitives.tsx`, registering the project's shadcn
   components as Karni's primitives (below).
2. **A Tailwind theme**: `@theme` blocks (Tailwind 4), or the
   `tailwind.config` Node evaluates in the project (Tailwind 3).
3. **A Material UI, Chakra UI or Mantine theme**: the literal values of its
   `createTheme` / `extendTheme` / `createSystem` call.
4. **Nothing**: Karni's defaults, listed commented, for you to edit.

The report lists every token mapped (from, to, value) and every value not
mapped with the reason (a palette is never turned into `primary`
silently: the line to add is printed). Re-running never overwrites a file
you edited unless you pass `--force`. `--json` prints the report for agents.
See [Theming](https://cbsshekhawat18-lab.github.io/karni/theming/) for each
source in detail.

## Unhappy states

Every component words failures the same way, through `describeError(error,
{ action, resource })`: a 403 reads "You can't delete events", a dropped
connection "You're offline", a 5xx "Something went wrong on our side". A status
code is never shown, but the server's own explanation is, when it gave one. The
building blocks are exported for your own screens:

- `ErrorState`: what failed and what to do, with "Try again" when retrying can
  help (`onRetry`, `retrying`), announced to screen readers.
- `PermissionDenied`: which action the role does not allow, in plain words.
- `PendingButton`: disabled while `pending`, shows progress after 500ms
  (`SLOW_AFTER_MS`) and keeps its width.
- `useDelayedFlag(active)` (true once work has run for 500ms) and
  `useOnlineStatus()`.

A visible field with no value (`null`, `""`, an empty list) renders the same
everywhere, as `EmptyValue`: a muted en dash that screen readers read as
"empty" (`label` changes the word). ResourceTable's cells, ResourceDetail's
rows and ChangeHistory's before/after values all use it. A field the role may
not read (`Karni.field_roles`) is different: it is absent from the per-role
schema and from the payload, so it gets no row and no cell at all. It never
gets a dash that would hint it exists.

### Replacing a state: `slots`

The resource and auth components take `slots`, an object of components that
replace one part each. `defaultXSlots` (`defaultResourceDetailSlots`, ...)
holds Karni's own, so a project can wrap one instead of rewriting it. Every
`Error` slot receives `ErrorSlotProps` (`error`, `context`, `onRetry`,
`retrying`), so one project error panel fits all of them.

```tsx
<ResourceDetail
  resource="events"
  id={id}
  slots={{ Error: MyErrorPanel, EmptyValue: ({ field }) => <i>not set</i> }}
/>
```

| Component        | Slots                                                                                    |
| ---------------- | ---------------------------------------------------------------------------------------- |
| `ResourceDetail` | `Loading`, `Error` (+ `back`), `NotFound`, `EmptyValue`, `DeleteDialog`, `Deleted`       |
| `ResourceImport` | `Loading`, `Error`, `Progress`, `Summary`, `Problems`, `ConfirmCommit`                   |
| `ChangeHistory`  | `Loading`, `Error`, `Empty`, `Entry`                                                     |
| `LoginForm`      | `Error` (+ `id` for `aria-describedby`, and `described`: the failure worded for sign-in) |
| `AuthGuard`      | `Anonymous` (not signed in: a sign-in prompt), `Denied` (signed in, role lacks access)   |
| `SocialButton`   | `Error` (+ `id` and `described`), `Approval` (a new account awaits approval)             |
| `OtpLoginForm`   | `Error` (+ `id` and `described`), `Approval` (a new account awaits approval)             |
| `TermsGate`      | `Panel` (the terms and the accept button, with `accepting` and the `error` worded)       |

Loading placeholders take the real layout from the start (ResourceDetail
draws one row per field the schema declares, plus the title and action
buttons) but are drawn only once loading is slow (500ms), so a fast load
never flashes them and nothing moves when the data arrives.

## Resource components

Every resource component takes the backend's resource name (the router prefix)
and renders from the schema. These are defaults. Each one exposes override
props, and you can always drop down to the hooks + primitives.

```tsx
// Table: server-driven pagination, sorting, search and filters
<ResourceTable
  resource="events"
  columns={[{ field: "title" }, { field: "starts_at" }]} // optional override
  onRowClick={(row) => navigate(`/events/${row.id}`)}
/>

// Form: fields, labels, and Zod validation derived from the schema.
// No `id` → create; with `id` it loads the item and PATCHes dirty fields.
<ResourceForm
  resource="events"
  onSuccess={(created) => navigate(`/events/${created.id}`)}
  fields={{ internal_notes: { hidden: true }, venue: { label: "Location" } }}
/>

// Detail + relation picker
<ResourceDetail resource="events" id={eventId} />
<ResourceSelect resource="venues" value={venueId} onChange={setVenueId} />
```

`ResourceDetail` also renders its own header and actions:

```tsx
<ResourceDetail
  resource="events"
  id={eventId}
  title={(event) => event.title} // a function waits for the record (a placeholder stands in)
  back={
    <Button variant="outline" onClick={() => navigate("/events")}>
      Back to events
    </Button>
  }
  onEdit={(event) => navigate(`/events/${event.id}/edit`)}
  canEdit={hasRole("organizer")} // or (event) => boolean
  enableDelete // asks for confirmation; a refusal is shown in the dialog
  canDelete={(event) => event.status === "draft"}
  onDeleted={() => navigate("/events")}
/>
```

A `StateField` on the server publishes its lifecycle (`x-karni-transitions`),
and `ResourceDetail` renders it: one button per state the record may move to
from its current state ("Mark as Confirmed", "Mark as Cancelled"), shown when
the API lets this user write the field. A click PATCHes the field, a move into
a terminal state (one nothing leaves) asks first, and a refusal shows the
server's own sentence. `transitions={false}` hides them, and an object tunes
them:

```tsx
<ResourceDetail
  resource="orders"
  id={orderId}
  transitions={{
    labels: { cancelled: "Cancel order" }, // default "Mark as <state>"
    confirm: ["cancelled", "refunded"], // default: the terminal states. true or false: all or none
    can: (order, field, target) => target !== "refunded" || hasRole("finance"),
  }}
  onTransition={(order, field, target) => toast(`Now ${target}`)}
/>
```

The `Transitions` slot replaces the buttons and receives the targets.
`ResourceTable` puts a lifecycle field first in its derived filter bar, so the
list filters by state before anything else.

A 404 reads "Couldn't find this event" with the `back` action and no retry.
Karni answers 404 for a record outside the user's scope too, so the words never
say the record exists. A 403 reads "You can't view this event". Other failures
offer "Try again" (it refetches the schema too when that is what failed).
Offline, it says so and reloads when the connection returns. `resourceLabel`
("event") names the resource in these messages when the router prefix does not
singularize well.

`ResourceImport` shows no upload form when the role may not import ("You
can't import events"). A failed upload keeps the chosen file, moves focus to
the error and offers "Try again" when it can help. A preview's rows with errors
are a captioned table. Commit asks for confirmation with the counts
(created, updated, unchanged, failed). Background progress is a
`progressbar` announced by the quarter, not every poll. `ChangeHistory` words
its failures the same way ("You can't view the history of this event").

Audit fields never lead the screen. These are the `AUDIT_FIELDS` (`id`,
`created_at`, `updated_at`, `created_by`, `updated_by`), which every Karni
resource carries.
`ResourceTable` hides their columns by default (domain fields come first, in
schema order, and rows are still keyed by `id`). Show one by naming it in `columns`
(`{ field: "created_at" }`), or show all of them after the domain columns with
`showAuditFields`. `ResourceDetail` lists them last, in a muted "Record" group,
and still honours `fields` overrides for them. `ResourceForm` never renders them
(they are read-only).

A create form starts from the schema's defaults (a model's `default=`), and a
cleared optional field is left out of the request rather than sent as `null`
(`null` is sent only for nullable fields).

Validation schemas are generated at runtime with `zodFor(schema, "create" | "update")`.
`displayLabel(obj)` picks a human label for relation objects.

### Dashboard: the home page from the schema

`<Dashboard>` is the staff app's home page. A model that declares `class
Karni: dashboard = {...}` on the server is published as `x-karni-dashboard` on
its list operation, and the component renders one section per such model: a
`Stat` tile per count (every row, the new ones, one per state, the named
counts) and a `ResourceTable` of the newest rows. Every number is a list
request with `page_size=1` and the count's filters, so the API's row scope and
access rules apply, and a resource the user may not list is left out.

```tsx
<Dashboard
  onOpen={(resource, row) => navigate(`/${resource}/${row.id}`)}
  onOpenList={(resource, filters) => navigate(`/${resource}`, { search: filters })}
/>
```

`resources` picks the sections (in that order), `sections` rewrites them
before they render, `now` fixes "today" for relative dates, and `slots`
replaces any part: `Section`, `Counts`, `Count`, `Recent`, `Empty`, `Loading`,
`Error`. The declaration's keys are in the backend docs
([api.md: the staff dashboard](https://github.com/cbsshekhawat18-lab/karni/blob/main/docs/api.md#the-staff-dashboard)).

### Page blocks: dashboards, comparisons and reports

Pages beyond CRUD compose these, so a dashboard stays under the 50-line page
cap: `DashboardGrid` and `DashboardCard` (a responsive grid of titled cards
with loading, empty and error states), `ChartCard` (a card around a
`DataChart`), `DataTable` (rows the page computed: sorting, a sticky header and
first column, CSV and XLSX export, and only the rows in view rendered past 100
rows), `ComparisonTable` (entities side by side, metrics as rows, the best value
marked), `Accordion` (the WAI-ARIA accordion pattern) and `MarkdownView`
(sanitized markdown, with the parser and the sanitizer loaded on first use).
`useResourceCounts` counts the rows of each resource for a chart.

```tsx
<DashboardGrid>
  <ChartCard title="Orders per region" kind="bar" data={points} span={2} />
  <DashboardCard title="Regions">
    <DataTable caption="Regions" columns={columns} rows={regions} />
  </DashboardCard>
</DashboardGrid>
```

`ResourceDetail`'s `related={["deals", "people"]}` adds a tab per reverse
relation, each a `ResourceTable` of the related rows filtered to the record,
from the `x-karni-related` extension the backend publishes. Every component,
when to use it and an example page are in
[docs/ui.md](https://github.com/cbsshekhawat18-lab/karni/blob/main/docs/ui.md#page-blocks).

An owner field that some roles may set to another user (`x-karni-owner`,
from `Access(assign=...)` on the server) is a picker in `ResourceForm`. It lists
the users of the resource's `owners/` endpoint, which answers with the people
the signed-in user may assign, or only themselves. Left blank, the row is
theirs ([choosing an owner](https://github.com/cbsshekhawat18-lab/karni/blob/main/docs/api.md#choosing-an-owner-experimental)).

### Wide models: markdown, field groups and column sets

A model with a hundred fields and long markdown sections stays usable
without any page code. A `MarkdownField` (`format: "markdown"` in the schema)
is edited in `ResourceForm` with Write and Preview tabs and shown formatted
and sanitized by `ResourceDetail`. A model's `Karni.field_groups`
(`x-karni-field-groups`) splits `ResourceForm` and `ResourceDetail` into
sections, or tabs with `field_group_layout = "tabs"`, the fields in no group
last under "Other". A tab with a failing field is marked and opens when focus
moves to it. A model's `Karni.column_sets` (`x-karni-column-sets`) gives
`ResourceTable` a column set menu (a button named after the set shown), the choice remembered per user
and table. Each screen can override them:

```tsx
<ResourceForm resource="products" groupLayout="tabs" />
<ResourceDetail resource="products" id={id} fieldGroups={false} />
<ResourceTable resource="products" columnSet="financial" onColumnSetChange={save} />
```

See [docs/ui.md](https://github.com/cbsshekhawat18-lab/karni/blob/main/docs/ui.md#field-groups-and-column-sets).

### ResourceTable in every state

Each state is its own screen, and each is a slot you can replace:

| State                         | What the user sees                                                                                                                      | Slot           |
| ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------- | -------------- |
| first load                    | the real layout in outline: header with the real column count, a full page of rows, the pagination row. Nothing moves when data arrives | `Loading`      |
| no records yet                | "No events yet", and the create action when `onCreate` is set and the role may create                                                   | `NoRecords`    |
| nothing matches               | "No events match", what is narrowing the list (search, each filter) and "Clear filters" (pinned `params` stay)                          | `NoResults`    |
| the list failed               | `ErrorState`: plain words, "Try again" when it can help                                                                                 | `Error`        |
| a refresh failed              | the rows stay, and one line above them says so, with "Try again"                                                                        | `RefetchError` |
| 403 on the list               | "You can't view events", no retry (4xx are not retried, except 408 and 429)                                                             | `Forbidden`    |
| offline                       | a line over the rows it has, or the offline panel. The list reloads by itself when the connection is back                               | `Offline`      |
| slow (500ms, `SLOW_AFTER_MS`) | a progress bar, dimmed rows, "Loading events…" announced. The clicked control shows progress and ignores repeat clicks                  | none           |

The other slots are `Pagination`, `BulkActions` and `RowCard`. Every slot
receives the props type exported next to it (`ResourceTableLoadingProps`,
`ResourceTableNoResultsProps`, …, while `Error` and `RefetchError` take
`ErrorSlotProps`), and the defaults are exported as
`defaultResourceTableSlots`, so a replacement can wrap one:

```tsx
<ResourceTable
  resource="events"
  onCreate={() => navigate("/events/new")} // "New event" in the toolbar and the empty screen
  slots={{
    NoRecords: (props) => <OurEmptyState {...props} />,
    Error: (props) => <defaultResourceTableSlots.Error {...props} />,
  }}
/>
```

The `empty` prop still replaces both empty screens, but the `NoRecords` and
`NoResults` slots are preferred, because they tell "nothing yet" from
"nothing matches". `resourceLabel` ("events") and `itemLabel` ("event") word
every message. By default they come from the resource name.

**Permissions.** Columns follow the role's schema (a field the role cannot
read is not in its schema, so its column and filter are absent). Row actions
follow the schema's `x-karni-access` rules for the signed-in user (from
`AuthProvider`): Edit shows on the rows the update rule allows (for example
`Owned("organizer") | HasRole("staff")` shows it on the user's own rows),
Delete on the rows the delete rule allows, and the create action only when
the create rule allows it. Rules only the server can answer (grants, custom
`Where` functions) keep the action, and a refusal is reported in plain words.
`canCreate`, `canEdit` and `canDelete` (a boolean, or a function of the row)
replace the schema's answer.

**Deletes and bulk actions.** `enableDelete` asks in a dialog ("Delete
“Spring Gala”?"). A failure is reported in the dialog, with "Try again" when
it can help. A destructive bulk action (or one with `confirm: true`) asks
first with the count ("Delete 3 events?"). An action may return a promise:
the button shows progress after 500ms, the rows that succeeded are
deselected, and a resolved `{ failed: [{ id, reason }] }` marks each failed
row with its reason. `onClick(ids)` returning nothing keeps working as
before. "Select all" selects the rows on this page, and the bar says so when
more rows match.

**At real size.** Only the current page is fetched: a page size choice
(`pageSizeOptions`, default 10/25/50/100), first, previous, next, last and a
page number to jump to. Wide tables scroll inside their own box (the page
never scrolls sideways): the header sticks, the first column stays put and
shows an edge once the table scrolls. The box is at most
`--karni-table-max-height` (70vh) tall. Set it to `none` to let the page
scroll. The "View" menu toggles compact rows and hides columns, and both are
remembered per user (in `localStorage`, under the signed-in user's id).
`density` / `onDensityChange` control density from outside. Below
`cardBreakpoint` (640px of the table's own width, not the viewport's, and `0`
turns cards off) each row is a card: its title, then label and value pairs,
with its checkbox and actions, and a sort choice above the cards. The sort
choice keeps keyboard focus while the sorted page loads (the list says it is
busy instead), and when the control that opened a dialog is gone afterwards
(a deleted row, the bulk toolbar once its action ran) focus lands on the list,
as it lands on the scroll region in the table layout.

**View state in the URL.** Page, page size, ordering, search and filters are
query parameters under the table's namespace (`?events.page=2&events.ordering=-starts_at`),
so a view can be shared and Back returns to the previous one. A value equal
to the default is left out, and pinned `params` never appear. `urlNamespace`
keeps two tables on one page apart, `syncUrl={false}` keeps the view in
component state, and `stateStore` plugs in a router. A store reads the
current query values, writes changes (`null` removes a key, `push` adds a
history entry) and reports outside changes:

```tsx
// TanStack Router: the table's keys live in the route's search params.
function useRouterTableStore(): ResourceTableStateStore {
  const search = useSearch({ strict: false }) as Record<string, unknown>;
  const navigate = useNavigate();
  return React.useMemo(
    () => ({
      read: () =>
        Object.fromEntries(Object.entries(search).map(([key, value]) => [key, String(value)])),
      write: (changes, { push }) =>
        void navigate({
          to: ".",
          replace: !push,
          search: (previous: Record<string, unknown>) => {
            const next = { ...previous };
            for (const [key, value] of Object.entries(changes)) {
              if (value === null) delete next[key];
              else next[key] = value;
            }
            return next;
          },
        }),
      // The store object changes with `search`, so the table re-reads it.
      subscribe: () => () => undefined,
    }),
    [search, navigate],
  );
}
```

**Keyboard and screen readers.** The table is a WAI-ARIA grid, named by a
caption (`caption`, default the capitalised `resourceLabel`). The whole table
is one Tab stop, so a 50-row page costs one Tab press instead of one per
control. Tab enters at the first row (or at the cell you left) and the next
Tab leaves the table. Inside, the arrow keys move between rows and cells,
Home and End go to the ends of a row, and Ctrl+Home and Ctrl+End go to the
first and last cell of the grid. Each control in a cell is a stop of its own:
the checkbox, the row's button, links, Edit, Delete and your `rowActions`. A
control keeps its own keys: a button activates, a menu trigger opens its menu
with ArrowDown, and Ctrl or Cmd+Enter opens a link in a new tab. On a cell,
Enter opens the row (`onRowClick`) and Space selects it (`bulkActions`).
Enter on a row's checkbox opens the row too. Sortable headers are buttons
with `aria-sort` in the grid's first row. Each checkbox is named after its row
("Select Spring Gala"), and a selected row has `aria-selected`. The mouse
works as before. `keyboardNavigation="native"` turns the grid off: a plain
table where every control is its own Tab stop and the scroll box is
focusable. Below `cardBreakpoint` the cards are a list, and their controls
are Tab stops as before. Page changes, sorting, the selection count and slow
loading are announced in a polite live region. Errors are announced as
alerts.

### ResourceForm: states, errors and the keyboard

- **Loading** draws the form's own layout: once the schema is known (edit
  mode while the row loads) it has the real rows, labels and submit row, so
  nothing moves when the values arrive.
- **A failed load** (schema or row) is an `ErrorState` with "Try again". A 403
  on the row reads "You can't edit this event" (`PermissionDenied`). Fields a
  role may not see or write are absent from its schema, so the form has no
  row for them: no blank row, no dash.
- **Validation runs when a field loses focus**, not on every keystroke. A
  field that shows an error re-checks on every change, so the error clears as
  soon as it is fixed. `validationMode` and `reValidateMode` (react-hook-form's
  `mode` / `reValidateMode`) change it.
- **Server errors** land on their field for every DRF shape (field lists,
  strings, nested serializers, list serializers, `non_field_errors`, `detail`,
  keys the form does not show). When more than one thing fails, a summary at
  the top lists them, each a link to its field, and takes focus. With one
  failing field, focus moves to it. Errors are announced, and every control
  carries `aria-invalid`, `aria-describedby` (help text and error) and, where
  its role allows, `aria-required`.
- **Any other failure** (offline, 401, 403 "You can't save this event", 409
  "This changed while you were working" with "Load the latest version", 429,
  5xx) is a banner in plain words, with "Try again" when it can help. **The
  typed values are never lost**, whatever the failure.
- **Submitting** disables the fields and the button (`PendingButton`: progress
  after 500ms, same width). Enter submits from a one-line input, and Ctrl/Cmd+Enter
  from anywhere (a textarea included). Enter inside an open relation picker
  chooses an option. The first field takes focus on create, and `autoFocus`
  changes that. Edit mode does not focus a field unless asked.

Replace any state through `slots` (`Loading`, `Error`, `Forbidden`,
`ErrorSummary`, `SubmitError`). The defaults are exported as
`defaultResourceFormSlots` to wrap. `submitLabel` renames the button and
`resourceLabel={{ singular: "person", plural: "people" }}` fixes the
resource's name in messages.

**Unsaved changes.** A dirty form warns before the page unloads
(`guardUnsavedChanges={false}` opts out). In-app navigation belongs to your
router: `useUnsavedChangesGuard()` holds the state and gives the router's
blocker its answer. With TanStack Router (what `karni new` sets up):

```tsx
import { useBlocker, useNavigate } from "@tanstack/react-router";
import { ResourceForm, useUnsavedChangesGuard } from "@karni/ui";

function EditEvent({ id }: { id: string }) {
  const navigate = useNavigate();
  const guard = useUnsavedChangesGuard();
  // Asks "You have unsaved changes. Leave without saving them?" while dirty.
  useBlocker({ shouldBlockFn: guard.shouldBlock, enableBeforeUnload: false });
  return (
    <ResourceForm
      resource="events"
      id={id}
      onDirtyChange={guard.setDirty}
      onSuccess={() => navigate({ to: "/events/$id", params: { id } })}
    />
  );
}
```

ResourceForm reports itself clean just before `onSuccess`, so navigating there
is never blocked. `useUnsavedChangesGuard({ confirm })` swaps
`window.confirm` for your own dialog, and `useUnsavedChangesGuard({ dirty })`
guards a form of your own.

### ResourceSelect: thousands of options

- Options load a page at a time from the related list (its own `next` link,
  page-number or cursor), more as the list scrolls, through "Load more", or
  when the keyboard reaches the end. Nothing fetches every row, and long lists
  render only the rows in view. The list says how many there are: "Showing 50
  of 10,000. Type to narrow."
- Typing searches (`?search=`, debounced by `searchDebounceMs`), keeping the
  previous results on screen and saying "Searching…". A related viewset with
  no `search_fields` documents no `search` parameter. Then typing narrows the
  loaded rows, and the list says search is not available. `searchable`
  overrides what the schema says.
- Empty reads "No venues yet" or "No venues match “ber”". A failure reads "You
  can't view venues", "Couldn't reach the server" or "Something went wrong on
  our side", with "Try again" when it can help.
- Preselected ids are labelled in one request when the list documents
  `id__in` (Karni's derived filters do not include it, so add it on the viewset
  with `filterset_fields = {"id": ["exact", "in"]}`), otherwise one detail
  request per id, in parallel. `idsFilter` names another filter or (`false`)
  forces per-id requests. An id that cannot be loaded says "Couldn't load venue
  12" instead of showing the bare id.
- It is an ARIA 1.2 combobox (`aria-expanded`, `aria-controls`,
  `aria-activedescendant`). Arrows, Home/End and PageUp/PageDown move through
  every loaded page. Chips remove with their button, Backspace/Delete, or
  Backspace in the empty input. The ref is the input, and `onBlur`,
  `aria-describedby`, `aria-invalid` and `aria-required` make it a form field.
  `slots` replaces `Option`, `Chip`, `Loading`, `Empty` and `Error`
  (`defaultResourceSelectSlots`).

### Tree models

A resource whose model is a Karni `TreeModel` carries `x-karni-tree` in the
schema, and so does every FK or M2M that points at one. The components read
it, so a tree needs no code of its own:

- `ResourceForm` edits a relation to a tree with `TreeSelect`: a button that
  opens the tree at the chosen node. One choice closes it, `multiple` keeps it
  open and shows chips. On an ordered tree `position` is read-only, so the
  form leaves it to the move action.
- `ResourceDetail` shows the path from the root above a tree resource's
  record (`TreeBreadcrumb`, from `ancestors/`). `breadcrumb={false}` hides it,
  and `breadcrumb={{ href, onNavigate }}` links the ancestors.
- `TreeView` shows the tree itself:

```tsx
<TreeView
  resource="regions"
  value={regionId}
  onChange={(id) => setRegionId(id)}
  onActivate={(node) => navigate(`/regions/${node.id}`)}
/>
```

- It loads two levels (`depth`) from `tree/` and each deeper branch when it is
  opened, so a tree of 10,000 nodes costs one request per opened branch. When
  the server's node limit cuts a level, the tree says so.
- The search field asks the list's `?search=` and shows the matches flat.
  Without `search_fields` it narrows the loaded nodes instead.
- It follows the WAI-ARIA tree pattern: one tab stop, Up and Down, Right opens
  or enters a branch, Left closes it or goes to the parent, Home and End,
  Enter activates, Space selects, `*` opens every sibling, and typing jumps to
  the next node whose label starts with the typed text.
- `reveal` opens the path to a node, `root` starts below one, `slots` replaces
  `Node`, `Loading`, `Empty` and `Error` (`defaultTreeViewSlots`).
- `access` shows the requester's access forest instead
  (`GET /<resource>/access/`, the `tree:<path>` scope): granted nodes and the
  nodes below them can be chosen, their ancestors and the other roots are
  greyed (`aria-disabled`). `access={{ permission: "shop.order:view" }}`
  keeps one permission's grants.
- `useResourceTree`, `useResourceChildren`, `useResourceAncestors`,
  `useResourceAccessForest` and `useTreeMutations` (`move`, `removeBranch`)
  are the hooks underneath.
  `--karni-tree-indent` and `--karni-tree-max-height` theme it.

### Trees: counts and search with ancestors

`TreeView` takes two more props for a tree that people browse, such as
regions, topics or categories:

```tsx
<TreeView
  resource="topics"
  countField="dataset_count"
  countNoun="datasets"
  searchKeepsAncestors
  onActivate={(topic) => navigate(`/topics/${topic.id}`)}
/>
```

- `countField` names a number on each node. It shows at the end of the row. A
  node without a number shows none. `countNoun` is said to screen readers
  after the number. The number must be a field of the tree's own
  serializer (a model property or an annotation): the component does not
  count.
- `searchKeepsAncestors` shows a search result under its path from the root
  instead of flat. The matches are bold, every branch on a path is open and
  can be closed, and two matches share their ancestors. The list's
  `?search=` finds the matches and `ancestors/` gives each path, for the
  first 20 matches (the tree says so when there are more). Without
  `search_fields` the loaded nodes are cut down the same way.
- `TreeSelect` takes both, for a parent or a foreign key picker that shows
  the tree indented. `treeSlots.Node` receives `count`, `countNoun` and
  `matched` to draw the row its own way.

### ResourceBoard: a board by state (experimental)

A pipeline is a board, not a table. `ResourceBoard` makes a column for each
choice of a state field, in the order the state machine flows (from the
initial state along the transitions, each state as far along as its longest
way in, closed states last, the declared order of the choices only breaking
ties), with a card per row and the count and the sum of a money field in each
header:

```tsx
<ResourceBoard<Deal>
  resource="deals"
  field="stage"
  totalField="value"
  renderCard={(deal) => <DealCard deal={deal} />}
  onOpen={(deal) => navigate(`/deals/${deal.id}`)}
/>
```

- It reads the field's choices and labels, `x-karni-transitions`, the money
  field's currency (`x-karni-money`), `x-karni-actions` and the update
  operation's access rule from the schema. `field` defaults to the first
  field with transitions. `columns` shows some states in an order you give.
- Each column is its own request (`?<field>=<state>`), `pageSize` cards at a
  time with a "Show more" button. A column with more rows than loaded marks
  its total with a plus, since the sum covers the loaded cards.
- A card moves only where the schema lets it: to a state listed under its
  current state, through the declared row action that makes the move when
  there is one (its `by` rule and `from` states are checked), else by
  PATCHing the field when it is writable and the update rule does not refuse.
  `canMove(row, from, to)` narrows that further.
- A move shows at once and rolls back when the server refuses it, with the
  server's sentence in an alert. `onMove` hears each move that was accepted.
- Drag a card to a column (columns it may not enter dim). The keyboard works
  too: Tab reaches the first card of each column, the arrows move between
  cards and columns, Shift with Left or Right moves the card to the nearest
  column it may enter and keeps the focus on it, and Enter opens it. Every
  card also has a "Move to" menu, which is the way on a phone.
- On a narrow screen the columns scroll sideways inside the board, never the
  page.
- `renderCard` is the card body. `slots` replaces `Loading`, `Empty` (a column
  with no cards), `Error` and `ColumnHeader` (`defaultResourceBoardSlots`).
  `--karni-board-max-height` sets how tall a column grows before it scrolls.

### ResourceCalendar: day, week, month and list (experimental)

Anything with a start and an end is a calendar. `ResourceCalendar` draws a
resource's rows in a day, week or month view, and as a list at phone width:

```tsx
<ResourceCalendar<Slot>
  resource="slots"
  startField="starts_at"
  endField="ends_at"
  stateField="status"
  capacity={{ capacity: "capacity", remaining: "remaining" }}
  timeZone="Europe/Berlin"
  onSelectEvent={(slot) => navigate(`/slots/${slot.id}`)}
  onCreate={({ start, end }) => openNewBooking(start, end)}
/>
```

- It loads one range for the visible dates through the list's
  `<startField>__lte` and `<endField>__gte` filters (the start field alone,
  widened by a day, when there is no end field). A row has an end, or a
  `durationField` in minutes, or lasts `defaultDurationMinutes`. `limit` caps
  the rows of a range (200) and the calendar says when more exist.
- The day and week views open scrolled to the hour of the period's earliest
  event (by time of day, so no event of the period sits above it), else to
  `workdayStart` (the start of the working day, 8 by default). They scroll
  once per period, so a move or a refetch never jumps. An event that crosses
  midnight shows on each day it covers, and one that ends at midnight ends at
  the bottom of its day.
- `stateField` gives each event its label from the schema's choices and a
  colour on its left edge (`stateTones` picks them). The state is also said
  in words, never by colour alone.
- Free and full: `capacity` names a row's capacity and its taken or
  remaining field, so each event says "3 free" or "Full". `availability`
  names a second resource of slots, drawn behind the events. A click on an
  open one calls `onCreate` with `slot` set. A full one is not clickable.
- Time zone: `timeZone` is the business zone the times are shown in. When
  the viewer's zone is another one, a switch offers "Business time" and "My
  time" and each event's tooltip gives both. The arithmetic uses `Intl`, so
  a day that is 23 or 25 hours long where the clocks change is handled and
  there is no date library.
- Click an empty time (`onCreate`, with `start`, `end` and `allDay` for a
  click on a month cell) or an event (`onSelectEvent`). Drag an event to move
  it and its bottom edge to resize it, in steps of `slotMinutes`. The change
  is PATCHed (or sent to `onReschedule`, or POSTed to the declared row action
  `rescheduleAction`), shows at once and rolls back with the server's own
  sentence when refused. It is offered only when the caller may: `canEdit`,
  else the schema (the start and end fields are writable and the update rule
  does not refuse, or the row action is open for the row and its `by` rule
  allows the role).
- Keyboard: Tab reaches an event, Shift with the arrows moves it, Alt with
  Up or Down resizes it, Enter opens it. In the time grid the arrows walk the
  empty times and Enter creates. In the month grid the arrows walk the days.
  Page Up and Page Down change the period.
- `renderEvent` is the event body, `view` and `date` are controlled when
  given, `views` limits the switch, and `slots` replaces `Loading`, `Empty`
  and `Error`. `--karni-calendar-hour-height`, `--karni-calendar-max-height`
  and `--karni-calendar-month-min-width` theme it.

### Catalogues, money and page titles (experimental)

A public catalogue is cards, not a table. `ResourceGrid` reads one page of a
resource and renders each row with `renderCard`, with a search box, a sort
menu, filters the page passes, paging, and the loading, empty and error
states. Search, sort and page are controlled when you pass them (keep them in
the address), and a change goes back to page 1:

```tsx
<ResourceGrid<Product>
  resource="products"
  sortOptions={[
    { value: "name", label: "Name" },
    { value: "-created_at", label: "Newest" },
  ]}
  filters={{ categories: categoryId }}
  renderCard={(product) => <ProductCard product={product} />}
/>
```

`formatMoney("1234.5000", "USD")` is `$1,234.50`: an amount in its
currency's digits, in the browser's language. Tables and details use it for
every money field: a `MoneyField` publishes its currency in the schema
(`x-karni-money`, fixed or another field of the row), so `ResourceTable` and
`ResourceDetail` show `$60.00`, not `60.0000`. A field named `id`, `year`,
`number` or ending in `_year` or `_number` reads without a thousands
separator (`2024`, order `1027`).

`usePageMeta({ title, description, siteName })` sets the browser tab's title
(`Title | Site`) and the description search engines show, while the page is
mounted. A public page sets both.

### The family pages: account and sign-in (experimental)

`AccountPage` is a signed-in person's `/account`: the sections the installed
parts register, then their name and email, and sign-out. A part registers
its section once at startup:

```tsx
registerAccountSection({ key: "orders", title: "Your orders", order: 10, component: MyOrders });
```

`roles` limits a section to some roles, `order` places it, and
`unregisterAccountSection(key)` takes one out.

`SignInPage` is `/signin`: a code sent by email (which opens an account for a
new address when the project allows it, `KARNI_EMAIL_OTP_SIGNUP = "open"`),
a password, or a new account with a password (`SignUpForm`, `POST
<authBasePath>/register/`; `signUp={false}` hides it), then `next` (a path of
this app only: `safeNext` refuses another site). Pass the router's push as
`navigate`, and `notice` for a line above the forms (the demo logins).

### The family screens: one layout for every part (experimental)

A project of several parts (a shop, a CRM, a booking app) has one layout,
one home, one person page, one inbox and one search. `karni build` writes
the family pages and the layout when a project holds parts, each a few lines
of router glue around these components:

```tsx
<FamilyLayout
  pathname={pathname}
  navigate={navigate}
  area={route.area}
  isPublic={route.public}
  inbox
  storeActions={<MiniCart />}
>
  <Outlet />
</FamilyLayout>
```

- `FamilyLayout` picks a frame per page. `Storefront` is the site's header
  (the `public` named menu, `GET /navigation/?menu=public`, and the `account`
  menu once signed in) and footer, for a route with `staticData: { area:
"store" }`. `BackOffice` is `Layout` with the `app` menu, the search box,
  the inbox bell and the account menu. The home and an `area: "family"`
  route (`/orders`) show in the back office to staff and in the storefront to
  everyone else. Staff is anyone with a role beyond the family's `customer`
  (`useAudience()`).
- `FamilyHome` is `/`: the home tiles of staff's roles (`DashboardTiles`),
  the public home a part registers for visitors and customers
  (`registerPublicHome({ key: "shop", component: StoreHome, path: "/shop" })`),
  and an empty state that says what to install when the project holds no
  part.
- `PeoplePage` (`/people`) lists the people with a column per person fact the
  parts contribute, and `PersonPage` (`/people/<id>`) shows one person: the
  facts, a tab per part (`registerPersonTab({ key: "orders", title: "Orders",
component })`), the details (addresses, organisations), the `Timeline` with
  the change history beside it, and Merge and Erase for who holds
  `people.person:merge` and `people.person:erase`.
- `Timeline` reads `GET /timeline/` a page at a time, with a filter by kind
  (`registerTimelineKind(kind, { label, render })`).
- `InboxBell` (the unread count), `InboxPage` (`/inbox`: the unread filter,
  mark read and unread, mark all read) and `EmailChoices` (a person's own
  switches) are built on karni.notify's `/inbox/`.
- `SearchPage` (`/search`) shows every part's results part by part, keyboard
  first, and `GlobalSearch` groups its hits by part too (the server names
  each group's `part`). `searchHitHref(hit, routes)` finds a hit's page, and
  `routeHref(resource, id, routes)` a record's: its record link, else the app's route
  ending in `/<resource>/$id`.
- `registerFamily({ people, notify })` adds "Your addresses" (`MyAddresses`)
  and "Emails and notifications" (`EmailChoices`) to `AccountPage`.
- `useBusiness()` and `useSiteName()` read the business's public details.

`--karni-storefront-width` (72rem) sets how wide the storefront grows.

## Hooks

```tsx
const { data, isLoading } = useResourceList<Event>("events", {
  page: 1,
  pageSize: 25,
  ordering: "-starts_at",
  search: "conf",
  filters: { status: "published" },
});

const event = useResourceItem<Event>("events", id);
const { create, update, remove } = useResourceMutations<Event>("events");
```

List responses are DRF pages: `{ count, next, previous, results }`
(the `Paginated<T>` type). Mutations invalidate `karniKeys.resource(resource)`
on success. Pass `invalidateKeys` to invalidate more. Use `karniKeys` for any
manual cache work so your keys and the library's keys never drift.

## Auth

```tsx
const { user, status, login, logout } = useAuth();
const { hasRole, isAuthenticated } = usePermission();

<AuthGuard roles={["admin"]} explain>
  <AdminPanel />
</AuthGuard>;
```

With `explain`, `AuthGuard` says why it refuses. A visitor who is not signed in
sees a sign-in prompt with a `LoginForm` (signing in reveals the content in
place). A signed-in user whose role lacks access sees `PermissionDenied` naming
who is signed in. Replace one case with `anonymous={...}` or `denied={...}` (or
the `Anonymous` / `Denied` slots). `fallback` still covers both, and
`fallback={null}` renders nothing. Without any of these a guard renders
nothing, as in 0.3, and warns once in development: 1.0 makes `explain` the
default. To hide a piece of UI from a role, prefer `usePermission().hasRole(...)`.

`LoginForm` tells wrong credentials ("That email and password do not match")
from throttling ("Too many sign-in attempts. Wait 42 seconds"), a server error
and a dropped connection. The message is announced. Both fields point at it
(`aria-describedby`) and are marked invalid when they are the problem. The
email stays after a failure, and wrong credentials clear and focus the password.
The email field takes focus on mount (`autoFocus={false}` turns that off).

### Sign-in with an ID token

`SocialButton` signs in with a Google, Microsoft or Apple ID token, against
the backend's `POST <authBasePath>/social/<provider>/` ([accounts: sign-in with
an ID token](https://cbsshekhawat18-lab.github.io/karni/accounts/#sign-in-with-an-id-token-google-microsoft-apple)).
Karni bundles no provider SDK: `getIdToken` is your own call into Google
Identity Services, MSAL or Sign in with Apple JS, and resolves with the ID
token (and the nonce you generated), or `null` when the user closed the
provider's window.

```tsx
<SocialButton
  provider="google"
  getIdToken={async () => ({ idToken: await askGoogleForAnIdToken(nonce), nonce })}
  onSuccess={(user) => navigate("/")}
  on2FA={(ephemeralToken) => navigate(`/2fa?token=${ephemeralToken}`)}
/>
```

The button shows progress, says in plain words why a sign-in was refused
(from the Karni code: an unverified email, sign-up closed, an inactive
account, ...), and shows a new account that waits for an administrator as its
own state (`onAwaitingApproval`). For a button of your own, use the hook:
`const { signIn, status, error } = useSocialLogin("google")`. `signIn(idToken,
{ nonce, name })` adopts the token pair in JWT mode, re-syncs the session
user in session mode, and resolves `{ ok, user }`, `{ requires2fa,
ephemeralToken }` (LoginForm's 2FA step) or `{ awaitingApproval, detail }`.

### Sign-in with a code sent by email

`OtpLoginForm` signs in without a password, against the backend's `POST
<authBasePath>/otp/send/` and `otp/verify/` ([accounts: sign in with a code
sent by email](https://cbsshekhawat18-lab.github.io/karni/accounts/#sign-in-with-a-code-sent-by-email)),
which exist while `KARNI_EMAIL_OTP` is on.

```tsx
<OtpLoginForm
  onSuccess={(user) => navigate("/")}
  on2FA={(ephemeralToken) => navigate(`/2fa?token=${ephemeralToken}`)}
/>
```

The email step sends the code. The code step has one input for the whole
code, sized to the length the server answered (`inputMode="numeric"`,
`autocomplete="one-time-code"`, so a phone offers the code from the email), a
"Send a new code" button that waits `resendCooldown` seconds (30 by default),
and "Use another email" to go back. A wrong code is cleared and focused, an
inactive account and throttling are worded plainly, and a new account that
waits for an administrator is its own state (`onAwaitingApproval`). To offer
it next to the password, pass `codeSignIn` to `LoginForm`: a "Sign in with a
code" switch shows `OtpLoginForm` in place of the password fields.

A code that proves an address the account never verified also removes the
account's password (whoever opened it may not own the address). The form says
so in a toast, worded from the accounts docs, that outlives the form when
`onSuccess` navigates away, so the app needs its `<Toaster />`.
`passwordRemovedNotice` replaces the text (`null` shows none), and
`onSuccess(user, { passwordRemoved })` tells a page of your own. The result of
`verify(code)` carries `passwordRemoved: true` in that case.

For a form of your own, use the hook: `const { step, send, verify, resend,
back, status, error, cooldown, length } = useOtpLogin({ resendCooldown: 30 })`.
`verify(code)` adopts the token pair in JWT mode, re-syncs the session user
in session mode, and resolves `{ ok, user }`, `{ requires2fa, ephemeralToken }`
or `{ awaitingApproval, detail }`, like `useSocialLogin`.

### Terms acceptance

`TermsGate` renders its children only once the signed-in user has accepted
the current terms, against the backend's `KARNI_TERMS` ([accounts: terms
acceptance](https://cbsshekhawat18-lab.github.io/karni/accounts/#terms-acceptance)).
Wrap the part of the app that calls the API, inside `AuthProvider`:

```tsx
<AuthProvider>
  <TermsGate client={{ platform: "web", app_version: "4.1.0" }}>
    <RouterProvider router={router} />
  </TermsGate>
</AuthProvider>
```

Until the user accepts, it renders the terms in place of its children: a link
to their url, or the page in a frame with `embed` (the page must allow being
framed), and an "Accept and continue" button. Accepting posts
`<authBasePath>/terms/accept/` with the version and the optional `client`
object (or a function that returns it), then the children render. `useAuth()` carries `terms`, `termsRequired` and
`acceptTerms(client)`: `termsRequired` comes from `/me/` and from the API
gate's 403 (`E245`) on any request made through the client, so terms bumped
mid-session bring the gate back. If the version changed again before the user
accepts (`E246`), the gate shows the new one. The `Panel` slot replaces the
whole panel.

### Demo accounts

A server in [demo mode](https://cbsshekhawat18-lab.github.io/karni/demo-mode/)
answers `GET /api/demo/` with its demo accounts, what each can do and the reset
period. `DemoNotice` shows them and renders nothing when the server is not a
demo, and `DemoSignInPrompt` is `AuthGuard`'s `Anonymous` slot with the notice
above Karni's sign-in prompt:

```tsx
<AuthGuard explain slots={{ Anonymous: DemoSignInPrompt }}>
  <Outlet />
</AuthGuard>
```

`DemoNotice`'s `onPick` adds a "Use" button per account, and its `Notice` prop
replaces the body. `createDemoSignInPrompt(props)` builds the slot with your
props, and `useDemo()` gives the data to a notice of your own.

In JWT mode the refresh token is stored through a pluggable `TokenStorage`.
The default is `localStorage`, which is simple but readable by any XSS on your
page. For stricter setups use `createMemoryTokenStorage()` or your own adapter,
at the cost of logout-on-reload. Session mode uses cookies + CSRF headers and needs no
token storage.

## Primitives and escape hatches

Primitives are exported directly (`Button`, `Input`, `Select`, …) and follow
three rules:

1. **`className` always merges** via `cn()` (clsx + tailwind-merge), so your
   classes win over the component's own.
2. **Refs are forwarded** to the underlying element.
3. **Composition over configuration**: for example, `buttonVariants()` is exported to
   style any element as a button, and the styled Radix parts
   (`SelectRoot`/`SelectTrigger`/`SelectContent`/`SelectItem`, the
   `DropdownMenu*` family, `Tabs*`) are exported for fully custom composition.

`Select` note: Radix reserves the empty string, so the composed `Select` maps
"no selection" through an internal `"__karni_empty__"` sentinel. Consumers only
ever see `null`. Pass `clearable` to render a clear item that emits `null`.
Option values `""` and `"__karni_empty__"` are reserved.

The `variants()` helper (a dependency-free cva-style utility) and `cn()` are
exported for building your own components in the same style.

Leaf primitives have no `slots`: there is nothing inside them to replace, and
each one is replaced whole through the registry below (or restyled with
`className`). `Input`, `Textarea`, `SelectTrigger` (and the composed `Select`)
and `Checkbox` show a destructive border while `aria-invalid` is true, so a
form marks a field invalid with the same attribute screen readers announce.
The composed `Select` passes `aria-invalid`, `aria-describedby` and
`aria-labelledby` to its trigger.

### Your design system's primitives

A project with its own design system registers its primitives once, and every
Karni component renders them in place of Karni's, keeping its schema-driven
behaviour:

```tsx
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import * as select from "@/components/ui/select";

<KarniProvider
  client={client}
  primitives={{
    button: Button,
    input: Input,
    select: {
      Root: select.Select,
      Trigger: select.SelectTrigger,
      Value: select.SelectValue,
      Content: select.SelectContent,
      Item: select.SelectItem,
      Group: select.SelectGroup,
      Label: select.SelectLabel,
      Separator: select.SelectSeparator,
    },
  }}
>
```

The roles are `button`, `input`, `textarea`, `checkbox`, `switch`, `label`,
`skeleton` and the `select` family. A registered component receives the props
of Karni's primitive (`ButtonProps`, `InputProps`, …) and its ref. Components
from shadcn/ui take them as they are, and another design system registers a small
adapter (its own button with Karni's `variant` and `size` names mapped onto
its own). `select` is replaced as a whole family because Radix parts share a
context. A registered component may wrap Karni's own primitive: inside it, the
role resolves to Karni's again. `KarniPrimitivesProvider` changes the registry
for a subtree.

In a shadcn/ui project, `karni ui detect` writes this registry for you as
`karni-primitives.tsx` (a file the project owns), with only the roles whose
shadcn component exists, and the `select` family only when `select.tsx`
exports all eight parts on Radix. It adds `primitives={primitives}` to the
scaffold's `<KarniProvider client={client}>`, or prints the line to add.

## App shell and support components: slots

`Layout`, `Page`, `Modal`, `Toaster`, `EmptyState`, `Stat`, `DataChart` and
`FileUpload` take `className` (merged onto their root with `cn()`) and
`slots`: replace one internal piece and keep the rest of the component's
behaviour. Each component exports its slot contract (`LayoutSlots`,
`PageSlots`, ...), the props each slot receives, and its defaults
(`defaultLayoutSlots`, ...) so a replacement can wrap the original:

```tsx
import { Layout, type LayoutNavLinkProps } from "@karni/ui";
import { Link } from "@tanstack/react-router";

function NavLink({ item, href, onClick, ...props }: LayoutNavLinkProps) {
  // onClick closes the mobile drawer; className carries the active style and focus ring.
  return <Link to={href} onClick={onClick} {...props} />;
}

<Layout navItems={nav} slots={{ NavLink }}>
  …
</Layout>;
```

| Component      | Slots                                                                  |
| -------------- | ---------------------------------------------------------------------- |
| `Layout`       | `Header`, `Sidebar`, `NavLink`, `NavGroup`, `MobileDrawer`, `SkipLink` |
| `Page`         | `Header`, `Title`, `Description`, `Actions`                            |
| `Modal`        | `Header`, `Footer`, `CloseButton`                                      |
| `Toaster`      | `Title`, `Description`, `CloseButton`                                  |
| `EmptyState`   | `Icon`, `Title`, `Description`, `Actions`                              |
| `Stat`         | `Label`, `Value`, `Delta`, `Icon`                                      |
| `Dashboard`    | `Section`, `Counts`, `Count`, `Recent`, `Empty`, `Loading`, `Error`    |
| `DataChart`    | `Tooltip`, `Legend`, `Empty`, `Loading`                                |
| `FileUpload`   | `Dropzone`, `FileRow`                                                  |
| `GlobalSearch` | `Trigger`, `ResultLink`                                                |

Where a slot does what an older prop did, the prop keeps working and the slot
is preferred: `Layout`'s `renderNavItem` (use `NavLink`), `Page`'s `header`
(use `Header`, which still receives the title, description and actions),
`DataChart`'s `renderTooltip` (use `Tooltip`), `Toaster`'s `viewportClassName`
(use `className`). A custom `Modal` `Header` renders `ModalTitle` (and
`ModalDescription`) so the dialog stays labelled. A custom `CloseButton` wraps
its button in `ModalClose`.

`routeNavItems(paths, { pathname, signedIn })` builds `Layout`'s `navItems`
from a router's route paths (TanStack Router:
`Object.keys(router.routesByPath)`): one entry per static route in
registration order, the active one marked, routes with a `$param` and paths
ending in `/new` left out (they are reached from their list page), and a
sign-in page (`isSignInRoute`: `/login`, `/sign-in`) listed only while nobody
is signed in. `label`, `hidden` and `signIn` replace each rule. The scaffold's
`layout.tsx` uses it, with `<AuthGuard explain>` around every page but the
sign-in page.

Navigation from data: `navItems` also takes groups,
`{ label, icon, children: [...] }`, which collapse behind a button (Enter or
Space) and open while they hold the current page. `<Layout navSource="server"
pathname={pathname} />` renders the menu the server gives the signed-in user
instead (`useNavigation()`, `GET /navigation/`, Django's `KARNI_NAVIGATION`),
filtered by the same grants as the API: icons come by name from
`defaultNavIcons`, or from the `icons` prop over them, and `navItems` shows if
the request fails. `navigationEntries(items, { pathname, icons })` is the
conversion on its own. See
[navigation](https://cbsshekhawat18-lab.github.io/karni/navigation/).

### GlobalSearch: one search box over every model

`<GlobalSearch />` is a command palette over cross-model search
(`GET /api/search/`, every model with `class Karni: search`). Cmd+K on macOS,
Ctrl+K elsewhere, or its button opens it. Typing searches after a 200 ms pause
(`debounceMs`) once the query has `minLength` (2) characters, and the hits come
grouped per resource, best first. Each hit links to its ResourceDetail page,
`/<resource>/<id>` (`hrefFor` changes it). The server applies each model's own
list access, so a user never sees a model or a row they cannot list.

It follows the WAI-ARIA combobox pattern: the input is a combobox that owns a
listbox of grouped options, Arrow Down and Arrow Up move the active option
while focus stays in the input, Enter opens it, Escape closes the palette and
a polite live region says how many hits there are. `<Layout search>` mounts it
in the top bar (`search={{ onSelect, models }}` passes its props).

```tsx
import { GlobalSearch, type GlobalSearchResultLinkProps } from "@karni/ui";
import { Link } from "@tanstack/react-router";

function ResultLink({ hit, href, ...props }: GlobalSearchResultLinkProps) {
  return <Link to={href} {...props} />;
}

<GlobalSearch models={["products", "suppliers"]} slots={{ ResultLink }} />;
```

`useGlobalSearch({ q, models, limit })` is the data underneath, for a search
page of your own. `karni types` generates a `useGlobalSearch` typed with the
project's `SearchResource` names. The palette's width and the height its list
grows to are the `--karni-search-width` (40rem) and `--karni-search-max-height`
(60vh) tokens.

Other additions: `Layout` takes `mobileNavOpen`, `defaultMobileNavOpen` and
`onMobileNavOpenChange` to control the drawer. `Stat` and `DataChart` take
`loading`, and `DataChart` also takes `summary`. `FileUpload` takes `error`,
`uploading`, `rejectionMessage`, `aria-invalid`, `aria-describedby` and
`aria-labelledby`.

## Settings page

> **Experimental.** Part of [the family](https://cbsshekhawat18-lab.github.io/karni/family/), which may change in a minor release.

`SettingsPage` is the one Settings page of a project. It reads
`GET /preferences/` and shows a Details tab, one tab for each settings section
a part declares (its form is built from the section's schema), and an Emails tab
with a switch for each email and an editor for its subject and text. Only the
changed fields are saved. `EmailTemplateEditor` is exported alone for a page of
your own.

```tsx
import { SettingsPage, EmailTemplateEditor } from "@karni/ui";

<SettingsPage title="Settings" siteName="Corner Shop" />;
<EmailTemplateEditor kind="commerce.order_paid" onClose={() => navigate("/settings")} />;
```

## Accessibility

The app shell, the support components and the primitives target WCAG 2.2 AA.
What each one does for keyboard and screen-reader users:

- **Layout**: a "Skip to content" link is the first Tab stop and moves focus
  to `<main>`. Below `md` the sidebar is a modal drawer (Radix Dialog): named
  "Navigation", focus moves into it and stays there, Escape, the backdrop, the
  close button or a link close it, and focus returns to the menu button. The
  menu button's `aria-controls` names the drawer only while it is open. The
  drawer closes itself if the window grows past `md`. Nav links show a focus
  ring and mark the current page with `aria-current="page"`. After a
  client-side navigation (from the drawer too), focus moves to the new
  page's `<h1>` (else `<main>`) and a polite live region says the page
  title. Nothing moves on the first load (a redirect before the user acts
  included), when only search params change (filters, pagination, sorting),
  or when the page placed focus itself (an autofocused field, a control
  inside `<main>`, a dialog). No router is needed: the route is the
  URL's path, and a hash route like `#/events` counts. Render `Layout` once,
  around your router's outlet, as `karni new` does. `routeFocus={false}`
  turns this off, and `routeFocus={{ routeKey, getTarget, getAnnouncement }}`
  sets the route (for a memory router), the element to focus and the words.
- **ResourceTable**: the table is a grid with one Tab stop. The arrow keys
  move inside it, Enter opens a row and Space selects it, so a long page no
  longer costs a Tab press per control. `keyboardNavigation="native"` gives
  every control its own Tab stop again. The details are under "Keyboard and
  screen readers" in the ResourceTable section.
- **Modal**: named by its title and described by its description. Focus moves
  in, Tab stays inside, Escape closes, and focus returns to what opened it.
- **Toaster**: an error toast is announced at once (assertive), the others
  politely. F8 moves focus to the toasts, Tab walks them and their buttons,
  Escape dismisses the focused one. A toast's timer pauses while the pointer is
  over the toasts or focus is inside them.
- **FileUpload**: the dropzone is a button (Enter or Space opens the file
  picker), named by its text, `aria-label`, `aria-labelledby` or a
  `<label htmlFor={id}>`. A refused file ("notes.txt isn't an accepted file
  type.") and the `error` prop are announced and linked with
  `aria-describedby`, and `aria-invalid` gives the invalid style. While
  `uploading` it is busy and says so. Removing a file returns focus to the
  dropzone.
- **DataChart**: an image named by its title and described by its description
  plus a generated summary (each series' lowest and highest value). Every
  value is in a visually hidden table. Tab focuses the chart. The arrow keys,
  Home and End move the tooltip from point to point and announce each one, and
  Escape hides it. On a narrow screen the tick labels stay at 11px.
- **Stat**: a change is spoken ("Increased by", "Decreased by", "Unchanged")
  and drawn with an arrow or a dash, not by colour alone. `loading` sets
  `aria-busy`.
- **Primitives**: every control shows a focus ring on keyboard focus
  (`focus-visible`, the `--karni-color-ring` token). Tabs, DropdownMenu,
  Select, Checkbox and Switch follow the WAI-ARIA keyboard patterns through
  Radix.

Contrast: every text and background pair the components use reaches 4.5:1 in
both themes, and field boundaries, the switch track, focus rings, icon-only
buttons and chart series reach 3:1. `tests/contrast.test.ts` computes the
ratios from the tokens in `styles.css`, so a token change cannot lower one
unnoticed. If you override tokens, check the same pairs. Motion reads
`--karni-duration`, which is 0ms under `prefers-reduced-motion`, and nothing
animates from JavaScript.

`tests/a11y.test.tsx` runs axe-core (the WCAG A and AA rules) over every
story of these components.

## Manifest for coding agents

The published package contains `dist/manifest.json`, shaped
`{ "components": [...], "hooks": [...], "roles": {...}, "props": {...}, "signatures": {...} }`.
It is generated from the public barrel (and a static scan of the
`registerComponentRole` call sites) at build time. `props` gives each
component's own props (type, required, default) and how many it inherits from
React's HTML and ARIA types, and `signatures` each hook's signature and the
members of its result, both read with the TypeScript type checker
(`scripts/manifest-props.mjs`). Coding agents read it (export path
`@karni/ui/manifest.json`) to discover what exists instead of crawling source.
`karni explain ui <Component>` prints one component's props from it, one line each
([short references](https://cbsshekhawat18-lab.github.io/karni/agents/#short-help-and-short-references)).

## ESLint plugin

`@karni/ui/eslint-plugin` ships the Karni frontend enforcement rules
(`karni/no-raw-elements`, `karni/max-page-lines`, `karni/no-deep-imports`,
`karni/no-direct-http`) as a flat-config preset for ESLint >= 9. A fifth rule,
`karni/no-style-literals`, is not in the preset: it fails on any visual value
that does not resolve from a `--karni-*` token, and a project whose own code
should follow the theme turns it on with `"karni/no-style-literals": "error"`.

```js
// eslint.config.js
import karni from "@karni/ui/eslint-plugin";
export default [...karni.configs.recommended];
```

Every rule is an error. Opt-outs are disable comments with a REQUIRED reason
(`// eslint-disable-next-line karni/no-direct-http -- <reason>`). See
`docs/enforcement.md` at the repo root.

## Development

```sh
npm install
npm run build      # tsc --noEmit && vite build && generate manifest
npm test           # vitest (jsdom + testing-library + msw)
npm run lint       # eslint 9 flat config (strict TS, no `any`, D7, karni/* dogfood)
npm run storybook  # Storybook 8 (react-vite) with a light/dark toolbar
```

Before the first `npm run storybook`, generate the MSW worker once:
`npx msw init public/`.

Tests enforce the color discipline: component source uses tokens only, with no
Tailwind palette classes or raw color literals
(see `src/components/primitives/no-color-literals.test.ts`).

## Links

- @karni/ui in the docs: <https://cbsshekhawat18-lab.github.io/karni/ui/>
- Theming with karni ui detect: <https://cbsshekhawat18-lab.github.io/karni/theming/>
- The Python side: <https://pypi.org/project/karni/>
- Karni, the framework this package is part of: <https://github.com/cbsshekhawat18-lab/karni>
- Changelog: <https://github.com/cbsshekhawat18-lab/karni/blob/main/CHANGELOG.md>
- Issues: <https://github.com/cbsshekhawat18-lab/karni/issues>
- License: Apache-2.0. @karni/ui is released with every other Karni package, at one version.
