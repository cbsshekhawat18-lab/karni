# Changelog

Every package in this repository, the Python packages on PyPI and the React
packages on npm, is released at one version, in lockstep. The list is in
[docs/releasing.md](docs/releasing.md#lockstep-versions).

Breaking changes and deprecations are recorded in machine-readable form in
`packages/karni/karni/changelog/<version>.toml` and explained in
`docs/migrations/<version>.md`. The TOML file is what `karni upgrade` reads to
apply codemods and list the manual steps. This file is the human summary.

## 0.8.1 (unreleased)

### All changes

- **Short help for coding agents.** When standard output is not a terminal, `karni --help`
  and `karni <command> --help` print plain text: no boxes and no padding, one line per
  option and command, each cut to its first sentence. `karni --help` starts with the
  shortest path to an app (`karni recipes list --match`, `karni new --recipe --here`,
  `karni build`, `karni test`). A terminal keeps the full help, and `--help-all` or
  `KARNI_HELP=full` prints it anywhere. `karni --help` went from 10,585 to 2,391
  characters and `karni new --help` from 18,943 to 3,016.
  [Short help](docs/agents.md#short-help-and-short-references).
- **Recipes lead to the command.** `karni recipes show <recipe>` prints one line per
  entity and role and what people usually change, and ends with the command that builds
  the recipe (`karni new "<Name>" --recipe <recipe> --here` in an empty folder, `karni
  recipes add <recipe>` in a project). `--spec` adds the whole karni.yaml. `karni recipes
  list --match` ends with the same command for the best match. `karni recipes show
  booking` went from 4,061 to 1,093 characters, and `karni recipes list` from 1,033 to 986.
- **`karni modules list`** prints one line per module and feature (5,060 to 1,752
  characters). `--details` adds the questions. `karni modules show <name>` prints what
  it adds, how to add it and each setting a question decides, one line each, with
  `--details` for the full entry (commerce 2,231 to 623 characters, payments 1,584 to
  630, site 3,597 to 440).
- **`karni recipes match "<request>"`** is `karni recipes list --match "<request>"`, the
  name coding agents try first.
- **The new-app procedure** starts from a recipe and `karni new --recipe`, changes the
  recipe's karni.yaml instead of writing one, checks the work with `karni build` and
  `karni test` instead of servers and screenshots, and answers questions about Karni's
  API with `karni explain`, never with Karni's installed source. Rule K007 says the same.
  `karni rules` and `karni rules --procedure new-app` stay within their 0.8.0 sizes.
- **`karni explain ui <Component>`** prints a `@karni/ui` component's props, one line
  each with its type and default, and a hook's signature and result. `@karni/ui`'s
  `dist/manifest.json` now has `props` and `signatures` keys for it
  (`scripts/manifest-props.mjs`). New codes [C376](docs/errors.md#c376) and
  [C377](docs/errors.md#c377).
- **A new project runs with Python and Node only (experimental).** When no PostgreSQL
  answers on this machine, `karni new` writes a `.env` with SQLite and
  `KARNI_SINGLE_PROCESS` and says so in one line. `--database` and
  `KARNI_NEW_DATABASE` decide instead. Docker and production are unchanged.
- **`karni build` installs what it needs (experimental):** a module or extra karni.yaml
  adds, into the project's `.venv` (a recipe with a module stopped with C276 in a new
  project before), and the frontend's packages when `node_modules` is missing or older
  than the lock. C286 says why when it cannot. `KARNI_BUILD_INSTALL=0` turns it off.
- **Shorter `karni new` output.** `--verbose` prints the rest.
- **Fixed:** a build that added a module's UI package left `package-lock.json` behind, so
  `npm ci` refused it. A recipe with image fields (shop) now gets `karni[images]` in
  pyproject.toml.
- `karni new` completes the frontend's lock while it makes the `.venv`, not after.
- **Choosing an owner in a form** (experimental). An owner field whose
  entity declares `Access(assign=...)` (the salesperson of a CRM deal, the
  member of a booking, the instructor of a course, the user of a marketplace
  seller) is a list of people in the generated form, with no code in the
  project. `GET /<resource>/owners/?field=<name>` lists the active users who
  could create the row, for a caller the `assign` gate admits, and only the
  caller for anyone else. The field carries `x-karni-owner` in the schema,
  and `ResourceForm` in `@karni/ui` picks from that list. Override
  `BaseViewSet.get_owner_choices` to list other users.
- **Row action buttons on a record's page** (experimental). `ResourceDetail` in
  `@karni/ui` shows a button for each declared row action (`x-karni-actions`)
  that the record's state allows and whose `by` rule does not refuse the
  signed-in user. An answer with a `url` (a payment's checkout page) opens it.
  The `rowActions` prop and the `RowActions` slot change them.

- **Booking recipe: a member books and pays on the recipe's own pages.**
  Bookings get a form page, so a member books a slot from Bookings, New, and
  the booking's page offers Pay and Cancel. Pay opens the checkout page and
  the payment brings the member back to the booking. A slot has a `title`
  (its resource and start unless staff write one), so the form's slot list
  names each slot. A coding agent no longer writes a book button, a return
  page or a menu entry for it.
- **CRM recipe: its tests cover the three roles and the import of each list.**
  `crm/tests/test_import.py` imports companies, contacts and deals from CSV
  files, as a manager and as a salesperson.

- **Fixed: import keeps the owner a row names.** A CSV or XLSX import stamped the
  importing user over every owner field, so a manager's import of deals made
  the manager the salesperson of each one. An import now follows the API's
  rule. A blank owner cell makes the importing user the owner. A cell that
  names someone else is kept when the importing user passes the entity's
  `assign` gate, and is otherwise reported as `E135` and skipped, on create
  and on update (before, an update could give a row away without `assign`).
  A blank cell in a required owner column, such as the salesperson of a
  deal, was refused as required and now makes the importing user the owner.
  `Importer.may_assign` is the override.
- **Changed: CI answers a pull request sooner.** The Python suites run as shards side by
  side instead of one job of up to two hours, a pull request runs Python 3.12 unless it
  touches packaging or the workflows, and main, a nightly run and release tags run every
  version. The accessibility run checks four stories at a time. [What CI runs
  when](docs/releasing.md#what-ci-runs-when).
- **Fixed: GitHub's dependency graph job no longer fails on the scaffold's
  `pyproject.toml`.** The file as it sits in the repository is now valid requirements. A new
  project's file is byte for byte the same.

## 0.8.0 (2026-12-23)

### Highlights

- **A public site from a design.** `karni import design` reads a designer's single HTML
  file, moves inline event handlers into the site's script file, and `karni design models
  --apply` writes the models from the content map in one step. A client reviews the copy
  in a `.docx` file from `karni content export`, and `karni content import` reads it back.
  [Import a design](docs/public-site.md#import-a-design),
  [models from the map](docs/design-content.md#models-from-the-map).
- **A simple admin and one sign-in.** `karni add admin-simple` gives the people who run a
  site a plain admin, `KARNI_ADMIN_MENU` groups the side menu, and a new site signs in
  once for the admin and the staff app (`KARNI_AUTH_MODE=session`).
  [The simple admin](docs/admin.md#the-simple-admin),
  [one sign-in](docs/public-site.md#one-sign-in-experimental).
- **Owners, editors and viewers, and safer sign-in.** A block can be kept for the owner,
  five wrong passwords lock a sign-in name for 15 minutes, roles can be made to use 2FA,
  and any audited row can go back to an older version.
  [Owner, editor and viewer](docs/public-site.md#owner-editor-and-viewer),
  [sign-in safety](docs/accounts.md#sign-in-safety).
- **Forms that deliver, and donations.** `karni check --deploy` fails when forms email
  staff and no mail server is set, `karni mail test` sends a test message, forms take a
  captcha and a privacy line. The `donation` recipe and `{% karni_gift %}` take one-time
  and monthly gifts through karni-payments.
  [Forms that deliver](docs/public-site.md#forms-that-deliver-experimental),
  [the donation recipe](docs/recipes/donation.md).
- **Deploy, backups and launch on a plain server.** `karni deploy vps` puts a site on a
  server over ssh, several sites share one server with Let's Encrypt certificates got
  for them, and `karni deploy move` takes a site with its data to another server.
  `karni publish nginx` writes the same security headers for nginx, `karni backup` and
  `karni restore --check` run nightly backups without Docker and prove they restore,
  and `karni launch --domain` runs the launch checklist as checks.
  [Deploy without Docker](docs/deploy.md#without-docker-systemd-and-nginx),
  [several sites on one server](docs/deploy.md#several-sites-on-one-server-experimental),
  [launching a public site](docs/site-launch.md).
- **Memory and setup.** What one site costs in memory, measured, with
  `KARNI_VALIDATE = "checks"` to keep Pydantic out of web workers. `karni new` makes the
  project's `.venv`, and a project holds karni and its modules on one version line
  (`karni.W521`). [Memory per site](docs/memory.md),
  [the project's .venv](docs/quickstart.md#the-projects-venv-experimental).
- **White label and instant navigation.** `KARNI_WHITE_LABEL` makes a site name only
  itself, and `KARNI_SITE_INSTANT_NAV` swaps pages in place without a full load.
  [White label](docs/public-site.md#white-label-experimental),
  [instant navigation](docs/public-site.md#instant-navigation-experimental).
- **Browser AI.** `useAIPrompt()` in `@karni/ai-ui` runs small tasks on the browser's
  on-device model, with the project's server as the fallback. [Browser AI](docs/browser-ai.md).
- **Shorter output for agents.** `karni --quiet` and `karni --json` work for every
  command. [Short output](docs/agents.md#short-output-quiet-and-json).
- **Sites in several languages.** Menus, sitemap.xml and the SEO checks follow each
  language, and `karni.E971` names a language code that would break the admin.
  [Languages](docs/admin.md#languages).
- **Games and translated content come next.** 0.8.0 adds no game features. The next game
  milestones and translated content are planned for 0.9.0:
  [the plan](docs/roadmap/games-and-languages.md).
- **Upgrading from 0.7.0:** [migrating to 0.8](docs/migrations/0.8.md) lists what an
  existing project sees and what to do. `karni upgrade --dry-run` shows it for your project.

### All changes

- **Fixed (experimental): changing a `SearchField`'s sources no longer breaks `migrate`.**
  `makemigrations` (and so `karni make migration`) wrote an `AlterField` for a generated
  field whose definition changed, and Django refuses to run one ("Modifying GeneratedFields
  is not supported"). Karni's `makemigrations` and `migrate` commands now use
  `karni.migration_autodetector.KarniAutodetector`, which writes `RemoveField` then
  `AddField` when the expression, output field or `db_persist` of a generated field
  changes. The index or constraint that names the column (the GIN index of a `SearchField`)
  is removed first and added back after. A `unique_together` entry that names the field is
  set aside and restored the same way (without it SQLite refused to drop the column and
  PostgreSQL dropped the unique constraint for good). A change to `verbose_name` or
  `help_text` stays an `AlterField` and keeps the column. `karni_makemigrations --renames`
  now also drops and re-adds that index with the column. Escape hatch: `autodetector` on
  the command class, see [fields](docs/fields.md#changing-a-generated-field).

- **Fixed: a `KarniModelAdmin` subclass registered by hand keeps the model's `AdminMeta`.**
  Rule K103 says to use `AdminMeta` or subclass `KarniModelAdmin`, but only the derived
  admin read `AdminMeta`, and only it got the inlines other models declare with
  `inline_on`. Now every Karni admin takes them when it is built: each `AdminMeta` option
  (`list_display`, `per_page`, `read_only`, `extra`, ...) and the `inline_on` inlines the
  class does not set itself, where a parent class or a mixin of it counts as the class.
  The classmethods `admin_meta_options(model)` and `derive_inlines(model)` are the hooks
  (return `{}` or `[]` to keep an admin class off them). Every derived admin is configured
  as before. Admins that change: karni-charts' saved charts list the columns and search
  the fields `Chart.AdminMeta` names. `inlines` in `AdminMeta.extra` now replaces the
  `inline_on` ones, as `karni.admin.inlines` always said, and `build_model_admin()` without
  `inlines` adds the declared ones. The class `build_model_admin()` returns no longer
  holds the `AdminMeta` values as class attributes: its admins do.

- **Added: `AdminMeta.mixins`**, classes or dotted paths put in front of the derived admin,
  so a model adds methods or templates to its admin (a block under the form, its own
  `save_model`) without registering one by hand. A path that cannot be imported, an entry
  that is not a class, or mixins that cannot be combined stop startup with `E306`. See
  [the admin](docs/admin.md#adding-behaviour-adminmetamixins).

- **Fixed: `karni.admin` listed before `django.contrib.admin` no longer fails startup**
  with `AlreadyRegistered`. Karni runs Django's admin autodiscovery first in that order,
  so every app's `admin.py` registers before Karni derives the rest.

- **Fixed: the admin guide's first step names a model of the project.** *Add your first
  record* linked the first model in the home page's order the user could add to, which on
  a site project is auth's Groups. It now links the first such model of the project's own
  apps, the apps whose code lives in the project folder, so never Django's, Karni's or a
  module's, or a third-party app's. A user who may add to none of the project's models
  gets the step without a link, and a project with no model of its own keeps the old
  choice.

- **Changed: a new project holds karni and its modules at one version line,
  and a check says when they drift.** `karni new` wrote `karni`, `karni-site` and every
  module bare, so installing an extra for `karni-ai` in a 0.5 project moved karni to 0.6,
  and a server installing from the same `pyproject.toml` got whatever was newest that day.
  The template now writes `karni>=0.8,<0.9` (the line of the karni-cli that made the
  project, as the packages' own ranges do, taken from the CLI's version when the project is
  made and never written in the template). `karni add <module>` writes the module at the
  range the project holds karni at, says so, and when the newest release is on a later line
  says to run `karni upgrade` (it never upgrades karni itself). A project that lists them
  bare keeps working: `karni add` uses the line of its `[tool.karni] baseline`, `karni
  doctor` has a `versions` line that says how to pin, and `karni upgrade` writes the range
  of the release it moves to for karni and every module (also when it has no code change to
  make). New check `karni.W521`: karni, karni-cli (when installed) and every first-party
  module must be on one line, each one off it is named. A checkout installed in editable
  mode, or a `.dev` or `+local` version, is not compared. Silence it with
  `SILENCED_SYSTEM_CHECKS`. See [stability](docs/stability.md#holding-a-project-on-a-version-line).

- **Fixed: the admin list asked PostgreSQL for the table's size twice per request, and the
  query warning blamed a middleware for it.** On PostgreSQL every admin list screen ran
  `SELECT reltuples::bigint FROM pg_class WHERE oid = to_regclass(%s)` twice, once for the
  filtered count and once for the unfiltered total (`karni.admin.listing`, both inside
  `ChangeList.get_results`). The size is now read once per list screen
  (`karni.admin.listing.remembered_sizes`) and kept only that long, so nothing is stale
  between requests or tests. The dev query log (`karni.queries`) named the innermost project
  frame, which on an admin request was a project middleware that only calls `get_response`.
  It now names the frame that ran the query: the closest project or Karni frame to the
  database call, such as `karni.admin.listing:94 in table_rows`. A project frame that called
  Karni code is still named when it is not a pass-through, and a serializer field still wins.

- **Added: blocks no template shows any more are marked, listed and removed
  (karni-site).** A block whose `{% editable %}` or `{% editable_image %}` left the
  templates stayed in the admin's *Page content* like a live block, so a client could edit
  text no page shows. The list now has an *in a template* column and filter, and an
  orphan's form says that a change there changes nothing visitors see. `python manage.py
  karni_site_orphans` lists them (a dry run by default), `--delete` removes those nobody
  edited and `--include-edited` the edited ones too. `karni check` prints `SITE025`, a
  warning that never fails the run. Orphans are found by reading the templates
  (`karni_site.orphans`), never by rendering a page: a key a template builds while its page
  renders is *not seen* and never called an orphan, and `KARNI_SITE_CODE_BLOCKS` names the
  keys your own code stores.

- **Added: `karni.E971` and `karni.W971` find a `LANGUAGES` code Django cannot
  describe at startup.** A code with a `locale/<code>/` folder but no entry in
  `django.conf.locale.LANG_INFO` (`fil`, for one) makes django-unfold's user menu raise
  `KeyError: 'Unknown language code fil.'`, and the menu is on every admin page, whether or
  not `UNFOLD["SHOW_LANGUAGES"]` is on: each admin page answered 500. The check asks Django
  itself (`get_language_info`, with its fallback of `de-at` to `de`) for each code and names
  each one it cannot describe, with the `LANG_INFO` entry to add. It is an error
  (`karni.E971`) when `django.contrib.admin` is installed, because the admin breaks, and a
  warning (`karni.W971`) otherwise. See [admin](docs/admin.md#languages).

- **Fixed: every admin page has a favicon.** No admin page declared an icon, so browsers
  asked for `/favicon.ico` and got a 404 on every page. `karni_settings()` now sets
  `UNFOLD["SITE_FAVICONS"]`: the icon of `KARNI_ADMIN_LOGO` when it is set, else a neutral
  admin icon Karni ships (`karni/admin-icon.svg`, which follows the browser's light or dark
  scheme), on the login page too. A project's own `UNFOLD["SITE_FAVICONS"]` wins, and `[]`
  declares none.

- **Fixed: menus, sitemap.xml and `karni check --seo` on a site in several languages
  (karni-site).** Under `i18n_patterns`, `{% get_menu %}` cached one menu with the links of
  whichever language asked first and marked the current page against them. A seeded menu
  followed its seed again each time a visitor of another language came (a write and a
  cache flush per request, its titles flipping between languages), and a language's home
  page (`/fr/`) counted as a section, so it was marked active on every page of that
  language. A menu is now cached per language, its links, row titles and current page are
  that language's, the language's home is home, and the seed is read and followed in the
  default language only. sitemap.xml listed the default language's addresses only, so
  `karni check --seo` failed every translated page with `SITE018` and advised
  `get_absolute_url()`: every section now lists each language's address (Django's
  `Sitemap.i18n`), and the advice names the cause it finds. `SITE011` and `SITE013` compared
  titles and descriptions across languages: they compare within one language. A
  one-language site, or one without `i18n_patterns`, is unchanged. Blocks, menu item titles
  and page titles still hold one text each, the same in every language, and neither the
  pages nor the sitemap carry hreflang alternates.

- **Added: `KARNI_ADMIN_MENU`, the admin's side menu in groups.** Each group has a title,
  an optional icon and items: app labels, model labels or `"@project"` (the project's own
  apps), in the order written. Each user sees the entries they may open, role grants
  included, and no empty group. What the menu does not name is hidden, except from
  superusers, who find it in a last group, *Other*. A label that names nothing is the
  warning `karni.W301`, and a project's own `UNFOLD["SIDEBAR"]` still wins (`karni.W302`
  says so while the setting is set). `None`, the default, keeps the list of every app. See
  [the side menu](docs/admin.md#the-side-menu).

- **Added: karni-site's `KARNI_SITE_ADMIN_MENU`, and a new site project uses it.** The
  project's apps (*Content*), the site's pages (*Site*), then users and roles (*People*), so
  a client no longer sees task results, schedules or tokens beside the content: those show
  to superusers only. `karni new --kind site` writes `KARNI_ADMIN_MENU =
  KARNI_SITE_ADMIN_MENU` in the settings, and an existing site project adds that line.

- **Added: `AdminMeta.can_add = False` and `can_delete = False`**, for a model whose rows
  code makes. Nobody adds or deletes its rows in the admin, superusers and every role
  included: no Add button, the add page is a 403 and there is no import, no Delete button,
  the delete page is a 403 and there is no bulk delete (soft or hard). Its inlines follow:
  no blank row to add from and no delete box. Changing rows and export stay, and the API
  is unchanged. Unlike a role grant, which says who may, these say that nobody does. An
  admin class may set `karni_can_add` or `karni_can_delete` back to `True`. See
  [rows the system makes](docs/admin.md#rows-the-system-makes-can_add-and-can_delete).

- **Added: `KARNI_SITE_EDITOR_GRANTS` extends the editor role (karni-site).** Letting
  karni-site's `editor` change the project's own content meant replacing the whole role in
  `KARNI_ROLES` and copying its grants, because `karni_site.roles.editor_grants()` reads a
  model and cannot be called while settings load. The new setting is plain data,
  `{"website.article:*": "all"}`, merged over the role's own grants when the role is built.
  A grant the role cannot give (a model or an action the project does not have, a scope the
  model cannot carry) is left out, so the roles still sync after `migrate`, and `karni
  check` names it with `SITE026`, as it does a setting that adds nothing because
  `KARNI_ROLES` replaces the role (which still wins) or `KARNI_SITE_EDITOR_ROLE` is `None`.

- **Added (experimental): karni-ai's providers and usage log for jobs other than
  extraction.** karni-ai ships one job, extraction, but a project's own job (a plain
  translation service) had no place for its parameters, could not log its calls under its
  own name, and could only report tokens. `StructuredRequest.metadata` carries a job's
  parameters to its provider, passed as given and never read by Karni (the shipped
  providers ignore it). `AICall.kind` names the job (`extraction` for karni-ai's own,
  `log_call(kind=...)` for yours) beside the three kinds of source, and `Usage.unit` (with
  `AICall.unit`) says what the counts are: `tokens` by default, `characters` or any unit the
  provider names. A price in `KARNI_AI_PRICES` prices one unit (`"unit"`, tokens by
  default), and the token budgets count tokens only (`spent(unit=...)` counts another). The
  migration `karni_ai.0002_call_kind_and_unit` adds both columns: earlier calls are
  extractions counted in tokens. The extraction endpoint's answer is unchanged.

- **Changed: `assert_crud`'s "sent X but stored Y" failure says what to do.** A field the model
  computes (in `save()`, a property or a signal) should be `editable=False`, so the API does
  not take it as input and the check does not send it. The message also names the other causes:
  a serializer or `perform_create` / `perform_update` that sets the field, and a signal handler
  that writes it after the save. The OpenAPI snapshot failure (`E608`) already says how to
  accept the change (`KARNI_UPDATE_SNAPSHOTS=1 karni test` or `pytest --karni-update-snapshots`)
  and has since the testing utilities were added, so only a test now pins that. See
  [testing](docs/testing.md#a-value-that-comes-back-different).

- **Fixed: the block form no longer turns the rest of the admin page bold and italic
  (karni-site).** The help under a block's text field named the tags a client may type as
  markup (`<b>`, `<em>`, `<a href>`), and the admin prints help as HTML, so the three tags
  stayed open: the labels, the values and the buttons below rendered bold, italic and as
  a link. The help now shows the tag names as text. `BlockForm.text_help()` returns it,
  for a form of your own to say something else.

- **Changed: with `KARNI_ADMIN_MENU`, the admin's home page and the guide show the side
  menu's groups.** The side menu hid the technical tables from a client, but the home page
  below it and the guide's *What each section is for* still listed every app the user
  may open. Both now show the same groups, in the same order, with the same entries as
  the side menu shows that user, and a superuser keeps everything, the rest under
  *Other*. One function builds the groups for all three
  (`karni.admin.menu.grouped_app_list`). Hiding an entry changes no permission: its pages
  open from their addresses as before. Without `KARNI_ADMIN_MENU`, or with an
  `UNFOLD["SIDEBAR"]` of the project's own, the home page is unchanged. See
  [the side menu](docs/admin.md#the-side-menu).

- **Changed: a name is stable once it is used for real, and the experimental mark
  is shown once per feature** ([stability](docs/stability.md#experimental-names)).
  Real use counts: a real project built on Karni (recorded without its name) or an
  example, a recipe, the scaffold or a module in this repository. The mark is in three
  places only: the feature's line in `docs/stability.md`, one note at the top of each
  docs section that describes it, and the docstring of its public entry points. It is
  no longer on helpers, settings, CLI help, error texts or table rows, and the OpenAPI
  descriptions, the reference and the generated pages no longer print it.
  `scripts/check_experimental.py` (with `scripts/experimental.toml`) checks the rule,
  in CI and in karni-cli's tests. No name changes, no behaviour changes.
- **Stable now: the features used for real.** The promise covers them from this
  release on: sign-in with an ID token, sign-in with a code sent by email, terms
  acceptance, demo mode, integer primary keys (with the `API:` and `KEYS:` lines of
  `karni context`), per-user grants, search across models, the app spec and `karni
  build`, aggregations, saved charts (karni-charts), page blocks, field groups and
  column sets, names, links and rights on resource pages, AI extraction (karni-ai;
  `@karni/ai-ui` stays experimental), `karni.mail`, `karni.placeholder`, the module
  catalog (`karni remove` stays experimental), tree models and the tree scope,
  navigation from data (named menus stay experimental), taxonomies, suggestions from
  code, context slices and the check cache, karni-reports and karni-storage (their
  React packages stay experimental), karni-payments' test checkout page, API
  versions, health checks (`/healthz`, `/readyz`) and `manage.py karni_publish_web`.
  The manifests of karni-ai, karni-charts, karni-reports and karni-storage and the
  built-in feature manifests say `stable`. The full list with each name is in
  [stability](docs/stability.md#experimental-names), under "Stable since 0.8.0".
- **Stays experimental, each with its reason in the list** (and every feature new in 0.8.0
  whose entry says experimental): the game side, the
  built-in recipes, the family and its screens, the /new-app flow, clarifying
  questions, external tables and a second database, pages behind a capture without a
  model, the 0.6.0 family foundation (family events, timeline, notifications,
  preferences, people), karni-commerce and `@karni/commerce-ui`, home tiles per role,
  row rules and row actions, catalogues, money and page titles, karni-payments'
  signals, volume seeding, the scaling settings, query plans, `@karni/ai-ui`,
  `@karni/reports-ui`, `@karni/storage-ui`, `ResourceBoard`, `ResourceCalendar` and
  `karni remove`.
- **Changed: the reference's statuses.** `experimental` means one thing, the
  experimental tier. A capability that keeps the promise but that no project or
  example uses yet is `tested`. A capability used by a private project shows "a real
  project (private)" as its evidence.
- **Fixed: docs/stability.md listed several experimental features under "Stable
  since 0.4.1".** Suggestions from code, the tooling for large projects, karni-reports,
  karni-storage, karni-commerce, karni-game, `@karni/game`, API versions and health
  checks had been added below that heading by mistake. Each is now where it belongs.
- **Fixed: karni declares `packaging`, which `karni.versions` imports.** It was
  installed only because another dependency brings it, so a change there could have
  broken `karni check` at start-up.
- **Fixed: the browser tests of `@karni/game` keep their screenshots in the package's
  own cache folder** (`node_modules/.cache/shots`, or `KARNI_SHOTS`), not in a folder
  under the home directory.
- **Fixed: `karni design analyze` proposed a model for inner pages that only share a
  layout.** A page hero and section heads made a charity site's support, volunteer and
  contact pages "detail pages" of one model, with a yes/no field for each section a page
  has. Detail pages now also need element trees at least 70% alike, and pages that share
  only a layout are named on one line ("Shared layout, no model"). Page sections that
  share a head and hold different things (a `<section>` or a `div.section`) are no list
  either. A yes/no field is proposed only for a short badge in a `<span>` ("New",
  "Vegan"): a paragraph, heading or block some items have is an optional field.
- **Changed: `karni design analyze` names models from their content and proposes them
  for three items or a known pattern.** A layout class (`clear`, `row3`, `sec`) never
  names a model, so `Clear`, `Clear2` and a bare `Item` are gone: the list's class, a
  strip of pictures (`Photo`), the short heading before the list or the page names it.
  A list of one or two items is page copy, unless it is questions and answers
  (`<details><summary>`: a `Faq` model with `question` and `answer`), news or story
  cards (an `<article>` with a heading, a picture and text), or a page per row. A
  form's `<select>` options are proposed as a list staff manage (`name`, `slug`,
  `position`, read from the design's options). Table rows of a label and a value are
  named `...Fact`. `news` stays `news` (`News`, not `New`).
- **Added (experimental): a confidence for every model `karni design analyze`
  proposes, and `--min-confidence`.** Each model gets a score from 0 to 1 with its
  reasons on one line (how alike its rows are, how many rows, how many fields vary).
  Models below `--min-confidence` (default 0.5) stay out of the commands and the map,
  with their child models and the fields that point at them, and are named on one
  line. The map records `"confidence"` per model, and `--json` adds `min_confidence`,
  `low_confidence` and `shared_layout`. `analyze(score=...)` replaces the score. A
  test fixture holds an invented charity site with the structure of the real ones.

- **Fixed: `karni load` matches rows on a model's one unique field.** A model keyed by a
  unique integer (`year = models.IntegerField(unique=True)`) and no `class Karni:
  natural_key` failed with `E805`, because the natural key was looked for only among
  slug, char and email fields and the load fell back to the primary key. A model's one
  unique field of another type (`unique=True`, or a `UniqueConstraint` on that one field
  without a condition other than the live-row one) is now its natural key, for loads,
  imports and exports. A declared `natural_key` still wins. With two such fields and no
  declaration nothing is guessed, and the load error names both and asks for the
  declaration. `karni make model --natural-key <field>` writes `class Karni:
  natural_key = "<field>"`, and child rows keyed by their position (`--key position
  --order position` with one required foreign key, as `karni design analyze` prints for
  child rows) get `LiveUniqueConstraint(fields=["<parent>", "position"])` in their `Meta`.
  `karni design extract` writes a key read from the key field itself (`"key": {"from":
  "field", "field": "year"}`) as that field's value (`2026`, not `"2026"`), and no longer
  reports it as two values that disagree. See
  [content loading](docs/content-loading.md#how-rows-are-matched).

- **Added (experimental): `karni design models` makes the models from the content map.**
  The agent retyped every `karni make model` command `karni design analyze` printed, added
  the fields of the decisions it kept with `--force`, and the models drifted from
  `content/design-map.json`. `karni design models` prints one line per model and field
  change, and `--apply` writes them through the `karni make model` generator (a top-level
  model's key as `class Karni: natural_key`, a child's with a unique parent and position),
  then makes and runs the migration (`--no-migrate` to skip). A second run changes nothing.
  A field the map no longer has is removed only with `--allow-remove`, and a statement
  changed by hand since it was generated is reported and kept:
  `.karni/design-models.json` keeps a sha256 of each generated statement. Fields whose
  decision is still open wait until it is answered. The `site-from-design` procedure and
  analyze's next step use it: for the school design in the tests the steps between
  analyze and extract go from 6 commands to 1. See
  [models from the map](docs/design-content.md#models-from-the-map).
- **Fixed: a design given from a temporary folder left a path that broke the next
  import.** `karni new --here --design /tmp/x` recorded `../../../../tmp/x` in
  `.karni/design.json` and in the content map. `karni import design` and `karni new
  --design` now copy the design into the project's `design/` folder and record
  `design` (the map records `../design`), so a re-import runs from the copy. The copy
  leaves out `.git`, `node_modules` and the like and any file over 20 MB, and the
  report says what it copied and what it left out. Nothing is copied when the folder
  is `design/` already. `--no-copy-design` keeps the folder where it is and records
  its absolute path, and `karni design analyze --map` writes an absolute path for a
  folder outside the project.
- **Fixed: the tests `karni make form` writes read the initial state from the model.**
  They compared the new row's status with the first state named at generation time, so
  changing the model's states afterwards (subscribed, unsubscribed) broke them. They
  now compare with `Model().status`.
- **Fixed: the form tag keeps the design's layout.** `karni import design` and `karni make
  form` print a `{% karni_form %}` that now carries what a 2-column grid depends on:
  `row_classes="message: field full"` (the whole class of a field's element where it
  differs from the others), `actions_class` (the element around the button, so a button
  in a grid is not stretched) and `before=`, `before_button=` and `after=` (the design's
  notes inside the form that are not fields, such as a consent note, with their
  markup). The notes are written by the import with their position, so no hand edit is
  needed. A value written in the template is HTML, a variable is escaped.
- **Added: `choice:value=Label|...` in the field DSL.** `karni make model` and `karni make
  form` give the choice that label (`TextChoices` member `VALUE = "value", "Label"`), and
  the import prints the choice tokens with the labels of the design's `<option>` text
  for a select whose labels Django would not make from the values.
- **Added: the printed tag sets `choose=` from the design's empty first option** ("Choose
  an area"). **`karni check` warns (SITE031, `karni explain SITE031`) when `placeholders=`
  names a select, a radio group or a checkbox**, which have no placeholder and showed
  nothing before.
- **Added: `area:list:VolunteerArea` in `karni make form`.** A choice staff manage in the
  admin in one command: the list model (`name`, `slug`, `position`, ordered by position),
  its public-read viewset, a ForeignKey to it, and the imported design's own `<option>`
  texts as `content/lists.json` for `karni load`. A list that exists is reused.
- **Fixed: a logo and small images get smaller copies near their displayed size.** `karni
  import design` made no copies of an image narrower than 320 pixels, so a 192 pixel logo
  shown at 40 failed `karni check --seo` (SITE016). A picture shown much smaller than its
  file now also gets a copy at twice its shown width. Uploaded images get copies at 64 and
  128 pixels too (`KARNI_SITE_IMAGE_WIDTHS`), and SITE016 skips an SVG, which has no
  pixels to save.
- **Added: an inline `<svg>` logo is kept.** `karni import design --editable` writes it as
  `img/logo.svg`, shows it as an `<img>` inside `{% site_image "logo" %}`, and the footer's
  copy of any logo is an `{% editable_image %}` of its own.
- **New (experimental): `karni --quiet` and `karni --json`, for every command.** They go
  before the command. `--quiet` prints one line per step and every warning and error with
  its code: a generator says `wrote 22 file(s): 19 created, 3 modified` instead of a line
  per file, `karni design analyze` prints a line per model and per decision and then the
  `karni make model` commands, and `karni import design` leaves out the wiring it did and
  the files it copied. `--json` prints one JSON object, `{command, ok, exit_code, codes,
  data or lines}`. A command's own `--quiet` (`check`, `doctor`) or `--json` (`rules`,
  `design analyze`, `explain` and others) is the same switch, and its JSON is the
  envelope's `data`. A command without its own JSON gives its text as `lines` and says so
  in `note`. `--json` refuses the commands that run until stopped or ask questions (new
  code C014). Without the flags the output is as before, but for the next change. The generated
  AGENTS.md tells agents to use `--quiet` (run `karni rules sync`). docs/agents.md, "Short
  output".
- **Changed: `karni new --design` prints the next step of the site-from-design procedure
  once.** It printed every remaining step, which `karni rules --procedure
  site-from-design` prints again when the agent gets there. It now prints step 4 and
  points to that command for steps 5 to 12, with the project's design folder and site app.
  No other command printed procedure text.
- **Measured: what `--quiet` saves.** `scripts/benchmarks/tokens/output.py` runs eight
  commands on four design fixtures with and without `--quiet`. docs/benchmarks/tokens.md,
  "Command output with and without `--quiet`", has the numbers. All eight commands on
  the four fixtures print about 16,989 tokens (4 characters a token) without it and
  12,335 with it, 27% less. Before this change they printed 21,529, so 43% less with
  `--quiet`. `karni new --design` alone went from 10,959 to 6,419, and to 2,844 with
  `--quiet`.
- **Fixed: `karni upgrade` in a folder with no environment of its own starts from the
  project's baseline.** It asked the interpreter karni-cli runs on for the installed karni,
  which is the CLI's own, so a project with `[tool.karni] baseline = "0.7.0"` was reported as
  "0.8.0 -> 0.8.0" and every 0.8.0 entry was skipped. When the project has no `.venv`, no
  activated virtualenv and no compose service, `karni upgrade` now starts from the baseline
  and says so in one line.
- **Fixed: `karni import design --editable` makes the links of a `<nav>` a menu when
  a button, a dropdown or a heading sits beside them.** Before, those links became
  one block with the links' markup inside it. The longest run of links that share one
  markup is now a menu, and a link that differs keeps its text as a block of its own.
  A menu is named from its navigation's `aria-label` or `id` (`main`, `giving`), not
  `header-2`. A menu the last import named keeps its name, so the client's changes
  to it stay.
- **Fixed: two wrong guesses of `karni import design --editable`.** A text with a
  number and words beside the email link ("Effective December 6, 2026") became the
  site's address. An address now needs a street and its number, a flat or box number,
  or a postcode, and a date is never one. Pages the content map put in one model
  from the top of the design shared block keys under that model's name
  (`way.main.…`). A key now starts with its page's name, and only a model's detail
  pages in one folder share keys under the model's name.
- **Fixed: `karni import design --editable` leaves no visible text out of the admin.**
  The texts of a `<select>`'s options are blocks. A `data-` attribute that repeats
  a block's text (`data-amount="25"` on the button that shows `$25`) is reported
  as C153, because after an edit in the admin the script would use the old value.
  Where it can, the import writes the attribute from the block in the template,
  so an edit changes both.
- **New (experimental): `karni make model --admin simple`.** It writes a list a
  non-technical team edits: the model inherits the new `karni.models.OrderedModel` (a
  `position` that a new row fills with the next number, so rows are added last), orders by
  `position`, names fields in plain words (`link_url` is "link address", `image` is
  "picture") with a help line for `*_alt` and `published`, and sets `AdminMeta.simple =
  True`, which turns off the date drill-down and import/export and lets the team drag rows
  into order. Three real sites wrote the same settings and the same place-last code by
  hand. `karni design models` does not take the option yet: run `karni make model
  --admin simple` for such a list, or set `AdminMeta.simple = True` on a model it wrote.
  See [admin](docs/admin.md#a-simple-admin-for-a-team).
- **New: `karni seo seed`, and a warning for a menu link added twice.** `karni seo seed`
  (`manage.py karni_site_seo_seed`) writes a "Page titles and descriptions" row for every
  page that has none, from the title and description its template gives, so a client finds
  each page in the admin. A page with a row of its address or its URL name, a page that is
  not indexed and a page whose address takes arguments are left alone, a second run writes
  nothing, and it writes like `karni seed` unless `--dry-run` is given. A menu follows its
  seed template, so a data migration that adds a link the seed already has shows it twice:
  `karni check` now prints `SITE027` (a warning, never a failure) for a migration or
  `seeds.py` that creates a `MenuItem` with the title of a seed link, and `karni rules` and
  [the public site page](docs/public-site.md#adding-a-link-to-a-live-site) say to add the
  link to the seed or in the admin.
- **Added: the simple admin, `karni add admin-simple` (experimental).** One settings
  dict, `KARNI_ADMIN_SIMPLE`, makes the admin plain for the people who run a site: a side
  menu in plain words with a badge of new rows, a dashboard of jobs and new rows (from
  `Karni.dashboard`, so a form's messages count) in place of the Getting started panel, a
  sign-in page with the site's name, words and picture, list headings in the menu's words,
  no date drill-down, and "Add new" buttons. Its colours are the design tokens, which a
  site's `karni-theme.css` sets from the design. On a site project, `karni add
  admin-simple` starts the dict from karni-site's `KARNI_SITE_ADMIN_SIMPLE`, where *Words &
  pictures on pages* lists blocks by page name. A new site project still starts with
  `KARNI_ADMIN_MENU = KARNI_SITE_ADMIN_MENU` and adds the simple admin with this command.
  The side menu takes `"@inbox"` and mapping items (`{"model", "title", "icon", "query",
  "badge"}`). A job or inbox entry that names no installed model is `karni.W303`,
  and an inbox filter its model cannot apply `karni.W304`.
  `karni remove admin-simple` takes the dict out. See docs/admin.md, "The simple admin".
- **`karni check` says that `karni check --seo` exists.** A clean run of a project that
  uses karni-site prints one line on stderr: `--seo` renders every page and checks titles,
  descriptions, images and links (`SITE010` to `SITE018`), so SEO problems are found before
  a deploy and not after. Karni did not run the quick part inside `karni check`: every SEO
  check needs the rendered pages, so it would add a crawl to each run. `-q` and `--seo`
  leave the line out.
- **New (experimental): the copy reviewed in a document.** `karni content export --docx`
  (or `--md`) writes every block a page shows, page by page, to a document a client edits:
  each block is a locked box whose hidden tag is its key, with the key in grey above it, and
  a picture is its file name and alt text. `karni content import FILE --dry-run` reads the
  reviewed file back and prints a change per block (`[-old-]{+new+}`), keys the site does not
  have (`SITE041`), blocks changed on the site since the export (`SITE042`, left alone unless
  `--force`) and notes for a person (`SITE043`). Without `--dry-run` the changes are applied
  in one transaction, one history entry per block, and the cache is cleared. The `.docx` is
  written and read with the standard library. Codes `SITE040` to `SITE046`.
- **New: the admin marks a block when the design has newer text than a staff edit.** The
  edit stays, the template's new text waits in `Block.newer_html` (migration
  `karni_site.0003`), *Compare with the design* shows both texts and the words that differ
  and takes the design's text or keeps the page's, and `karni check` counts such blocks
  (`SITE045`).
- **Added: a site's roles are owner, editor and viewer, and a block can be kept for
  one** (site report 5, item 3). karni-site declares `owner` (everything) and `viewer`
  (reads the inbox and exports it) beside `editor` (`KARNI_SITE_OWNER_ROLE`,
  `KARNI_SITE_VIEWER_ROLE`). `{% editable "give.bank" role="owner" %}` (and
  `{% editable_image %}`) keeps a block for that role (`Block.role`, migration
  `karni_site.0004`): everyone else sees it read-only and a save by them is refused
  (`SITE060`). An owner's change waits for a
  confirmation through karni-approvals: the admin opens a page where the owner types
  their password again, or another owner approves it, and every owner is emailed
  (`KARNI_SITE_OWNER_CONFIRM`). `karni check` adds `SITE061` to `SITE064`, and
  `karni make form` on a site lets the owner and viewer read the inbox's status and
  notes. karni-approvals gains `approval_when`, `approver_roles` as a method of the
  row, `approval_confirm = "maker"`, `services.confirm` and `withdraw` (`APR008`),
  `PendingChange.roles` (migration 0003) and `KARNI_APPROVALS_NOTIFY_APPLIED`.
  `KarniWriteDeferred` takes `admin_view`, the admin page that opens next.
- **Added: sign-in safety** (site report 5, item 3). Five wrong passwords for one
  sign-in name in 15 minutes lock it for 15 minutes, even for the right password
  (`KARNI_SIGNIN_LOCKOUT_ATTEMPTS`, `KARNI_SIGNIN_LOCKOUT_MINUTES`): the admin's sign-in
  page says so and `login/` answers 403 `E237`. A password reset by email opens the
  lock. `karni_settings()` now sets `AUTHENTICATION_BACKENDS` to
  `karni.accounts.signin.LockoutModelBackend` (Django's `ModelBackend` with the check),
  unless the project sets it, and `karni.W238` says when no backend enforces the lock.
  `KARNI_2FA_REQUIRED_ROLES` names roles that must use TOTP: the admin sends them to a
  setup page with a QR code, the API refuses them with `E238` until they have, and
  `karni.W237` warns in production while `KARNI_2FA` is off. A site project names the
  owner role, and karni-site depends on `karni[2fa]`, which adds `segno`. The admin now
  asks for the TOTP code after the password (before, only the API did), and has
  "Forgotten your password?" pages that email a link
  (`KARNI_ADMIN_PASSWORD_RESET`). `request_password_reset` takes `link=`.
- **Added: restore this version, and a preview of a block's unsaved change** (site
  report 5, item 3). The History tab of every audited model offers *Restore this
  version* on each older version: it shows what would change, then restores with one
  ordinary save, so the history records it and approvals and role rules apply as to any
  edit (`karni.audit.versions`, `restorable_fields`). In karni-site a text block's form
  has *Preview on the page*, which renders the page that shows the block with the
  unsaved text, as a visitor sees it, and saves nothing (`karni_site.preview`).
- **New (experimental): the `donation` recipe.** `karni new "<Name>" --recipe donation`
  builds a charity's site: a gift page where a donor gives once or every month, to a
  program or where the need is greatest, with preset amounts or their own and the
  choice to stay anonymous. Stripe takes the payment, its signed webhook marks the gift
  paid, and the donor gets a receipt (text and HTML) with the organization's EIN, a
  typed setting (Settings, Giving). Each later monthly charge is a gift of its own with
  its own receipt. Staff read the gifts in the admin inbox and the staff app. Until the
  payment keys are set, the page says online giving is coming soon and links to the
  other ways to give. See [the donation recipe](docs/recipes/donation.md).
- **New (experimental): `{% karni_gift %}`, a gift planner in a design's own markup.**
  Frequency buttons, preset amounts beside the visitor's own, the fields of a public
  form and a live summary, each part with its class argument as `{% karni_form %}` has.
  The form saves the row through the viewset, then sends the visitor to the payment.
  Without a ready payment provider it renders the coming-soon state and a link to the
  other ways to give, never a button. Errors: `SITE070`. See
  [gift forms](docs/public-site.md#gift-forms).
- **New (experimental): repeating payments in karni-payments.** `create_checkout(...,
  interval="month", description=...)` opens a Stripe subscription. Each later charge is
  a new succeeded Payment that names the first (`metadata["renewal_of"]`), announced
  with `payment_status_changed`. Razorpay refuses an interval with `PAY010`. A
  provider's `ready()` says whether a payment can be taken now (the keys and the SDK).
  A checkout may return to `KARNI_SITE_URL` and the request's own origin.
  `/api/payments/` gains a read-only `interval` ("" for a one-time payment) and an
  `interval` filter, both additions to a project's schema snapshot.
- **New (experimental): a site recipe.** `recipe.toml` takes `urls`, the Django
  includes of the recipe's own pages, which the first build places at config/urls.py's
  `# karni:urls` marker. A recipe of kind `site` goes with `--kind site` and
  `--no-staff-app`.
- **Fixed: `karni build` writes the extra a module option needs.** `payments: {provider:
  stripe}` in karni.yaml now gives the dependency `karni-payments[stripe]`, so the
  Stripe SDK is installed. Before, a project with the keys set failed at checkout with
  `PAY003`.
- **Fixed: a site project keeps karni.yaml's own roles.** A new project of kind `site`
  replaced `KARNI_ROLES` with `staff` alone, so a role the spec declared was dropped
  and `karni plan` never matched. It now leaves out only the sign-up roles Karni ships
  (`user`, `customer`). Existing projects keep their line: change it by hand to keep a
  role of your own.
- **Fixed: a new optional query parameter is no longer a breaking change in the schema
  snapshot.** `assert_schema_snapshot` compares an operation's parameters by location
  and name. Before, a new filter inserted in the list was reported as a changed list
  and counted as breaking (`E608`). A new required parameter is still breaking.
- **New: `karni publish nginx`, and a server's own changes are kept (experimental).**
  On a server with nginx and systemd, the files nginx serves itself (static files,
  the staff app, the games) had only `nosniff`, not the Content-Security-Policy, HSTS
  and the other headers Caddy gets in the compose stack. `manage.py karni_publish_web
  --server nginx` (`karni publish nginx`) writes them, from the same function, as
  `karni-headers.conf`, and the vhost of `karni make deploy systemd-nginx` includes it
  in each such location. The vhost now serves the staff app at `/app/` (each release
  builds and publishes it) and, for a domain of two labels, sends `www.<domain>` to the
  domain (`--www`, `--no-www`). `deploy.sh` keeps a copy of each unit and vhost it
  installs: a file changed on the server by hand since stops the deploy before any
  change, with the diff and `C900`, where it used to be written over. `deploy.sh
  --check` shows every file's state, `--force` replaces the change and keeps the
  server's copy. A header value with a `$` is `E512`. An existing `deploy/` folder gets
  this with `karni make deploy systemd-nginx --force`.
- **New: `karni backup`, `karni restore --check`, and nightly backups without Docker
  (experimental).** A server without Docker had no backups: the compose stack's backup
  service was the only scheduler. `karni make deploy systemd-nginx` now writes a
  `backup.timer` that runs the same backup every night (`manage.py karni_backup run`,
  installed and enabled by `deploy.sh`, `--no-backups` leaves it out). A systemd timer,
  not Celery beat: a one-process server runs no beat, and a timer still runs while the
  site is down and catches up a night the server was off. `KARNI_BACKUP_RSYNC_TARGET`
  copies each backup off the server with rsync, with the same retention, beside the
  S3 bucket. `karni restore --check` restores the newest backup into a scratch
  database and renders the pages the sitemap lists against it with the page test's
  checks (`/readyz` without a public site), then drops it. A failure is `E525`.
  `karni backup` and `karni restore` run `manage.py karni_backup`, and on the server
  `deploy.sh --backup` and `--restore-check` do the same. A restore with a `pg_restore`
  of a newer major version than the server (17 into 16) failed at its first line, `SET
  transaction_timeout`: it now leaves out the session settings the server does not
  have, and says which. A `KARNI_RESTORE_CHECK_DATABASE_URL` that names the live
  database is refused before anything runs, so neither of the check's drops can reach
  it, and the PostgreSQL tools get no input: one that wants a password it was not
  given fails at once instead of waiting for one.
- **New: several sites on one server, `karni deploy vps` and `karni deploy move`
  (experimental).** A second site on a server shared nothing safely: each deploy
  needed its own port-80 setup, a certificate got by hand, a database created by hand,
  and a Redis database picked by hand. `karni deploy vps root@<address>` streams the
  project to the server over ssh (no `.git`, no `.env`) and runs its `deploy/deploy.sh`
  there. `deploy.sh` now writes the first `.env` with a new secret key, admin path and
  database password, creates the PostgreSQL role and database, keeps each site's port
  and Redis database in `/etc/karni/sites` (`C911`, `C914`), and with `--certs certbot`
  (the default) gets the certificates from Let's Encrypt through one port-80 server all
  sites share (`karni-acme.conf`, `C910`). Until the domain points to the server, the
  site answers at `https://<address>:<port>/` with a certificate for the address
  (`C913`); the deploy after it points there serves the domain, sends `www.` to it and
  sends the address to it. `karni deploy move FROM TO` backs the site up on FROM, copies
  the backup and the `.env` (so the admin path stays) to TO, deploys there and restores
  it (`deploy.sh --restore`). The locations of the vhost moved to `nginx-locations.conf`.
  An existing `deploy/` folder gets this with `karni make deploy systemd-nginx --force`,
  and `--certs manual` keeps a certificate you provide.
- **Added: [memory per site](docs/memory.md).** What a gunicorn worker of a new site,
  site with a staff app and app holds after start and after its first requests, what
  it imports, the settings that lower it, why preload does not help, and how to count
  the sites a 1 GB server holds, with the measured numbers.
- **Added (experimental): `KARNI_VALIDATE = "checks"`.** The settings are validated by
  the system checks (`manage.py check`, `migrate`, `runserver` and the deploy gate)
  instead of in every process at start, so a web worker never loads Pydantic: about
  7 MB less per worker. The default still validates at start.
- **Fixed: Karni's throttles loaded Pydantic into every web worker.** They read the
  rate format from the settings validation module, which imports Pydantic. The format
  now lives in `karni.conf.rates`, and `karni.conf.validation.THROTTLE_RATE_RE` still
  names it. A test now fails when a worker starts with Pillow, openpyxl, boto3,
  WeasyPrint, factory_boy or Faker loaded.
- **Added (experimental): `karni new` makes the project's own `.venv`.** It installs
  the project, its dev group and karni-cli in it, with uv when uv is on PATH and with
  `python -m venv` and pip otherwise. Run from a Karni checkout, it installs Karni's
  packages from that checkout. So `.venv/bin/karni` works in a new project without
  another step. `--no-venv` or `KARNI_NEW_VENV=0` skips it. When the install fails,
  for example with no network, the project is still complete and `karni new` prints
  `karni.C852` with the commands to run later. See
  [quickstart](docs/quickstart.md#the-projects-venv-experimental).
- **Added: `karni new --python 3.14`.** It picks the Python of the `.venv` (with uv, a
  version uv can fetch, otherwise a `python3.14` on PATH, else `karni.C106`). The
  version also goes into the project's Dockerfile.
- **Changed: the project's Dockerfile takes `ARG PYTHON_VERSION`.** `karni new` sets
  it to the version of the `.venv` (`--python`, else the Python that runs karni).
  Both stages use `python:${PYTHON_VERSION}-slim`.
- **Changed: the AGENTS.md rule "if karni is unavailable, stop" looks in
  `.venv/bin/karni` first.** Run `karni rules sync` to update a project's AGENTS.md.
- **Changed: the stack line of each kind says "Python 3.12+",** and CI runs the
  quickstart on Python 3.14 too. The karni CLI image sets `KARNI_NEW_VENV=0`, since
  the image is its own environment. CI sets it too, except in the quickstart job,
  which runs the page as a user does. The benchmark scripts pass `--no-venv`.
- **New: `karni import design` and `karni new --design` take a single-file design.** A
  designer's one HTML file whose pages are `<section class="page" id="...">` switched by
  `location.hash`, with its photos as `data:` URIs (in `<img src>`, in the CSS, or in a
  script's map such as `var IMGS = {team: "data:..."}` with `<img data-img="team">`), is
  split into the project's `design/` folder first: a file per page with `#page` links as
  links to files, each page's title and description from the script's maps, the images as
  files (one per distinct image), the styles as `css/site.css` and the scripts as
  `js/site.js` without the page switching, and with each top-level statement that reaches
  for one page's element guarded. Then the import reads that folder as before.
  `karni design analyze <file>` splits the same way. `design/.karni-split.json` lists what
  the split wrote, so the next version replaces only that. New code C150 when a file cannot
  be split. See [A single-file design](docs/public-site.md#a-single-file-design).
- **Changed: `karni import design` moves inline event handlers into the site's script
  file.** An `onclick`, `onchange`, `oninput`, `onsubmit` or any other `on*` attribute
  of the design was kept under `{% csp_hash attribute %}`, which needs `'unsafe-hashes'`
  in the policy. Now its code goes into `static/<app>/handlers.js` (loaded by
  `base.html`) and the element gets `data-on-<event>="<the code>"`: a listener on the
  document runs it with `this` the element and `event` the event, and `return false`
  cancels it, as before. The report lists each handler with its file and line (C151). A
  handler that reads a name only an inline handler sees (`value`, `form`) or handles an
  element's `load` or `error` stops the import (C152) instead of being left where the
  policy refuses it. `--keep-handlers` keeps such a handler as it was. See
  [inline event handlers](docs/public-site.md#inline-event-handlers).

- **New (experimental): forms that deliver.** `karni check --deploy` fails with
  `karni.SITE050` when the project's forms email staff (`notify_recipients`, every
  `karni make form --notify`) and production has no mail server: `EMAIL_URL` unset, so
  every notification went to SMTP at localhost and was lost without a word.
  `karni mail test <address>` (`manage.py karni_mail_test`) sends one message through
  `EMAIL_URL` and prints where it went or the server's reason (`E522`), and `--probe`
  only connects. `KARNI_SITE_CAPTCHA` (`turnstile` or `hcaptcha`, keys from the
  environment) puts a captcha on every `{% karni_form %}`: only a page with a form gets
  the provider's sources in its Content-Security-Policy, and the form view checks each
  answer before anything is saved (`SITE051` to `SITE053`, the providers' test keys fail
  the deploy check). Every form ends with a privacy line linked to the site's privacy
  page, which `privacy="off"` on a tag or `KARNI_SITE_FORM_PRIVACY = False` removes
  (`SITE054`). `karni make form` takes the design's sent message (`data-success`, or the
  text of its status element) into the printed tag's `success=`.
- **Changed: a form shows a privacy line when the site has a privacy page.** A site that
  wrote its own note under a `{% karni_form %}` shows two until it removes its note or
  writes `privacy="off"` on the tag: `karni check` names each such template (`SITE054`).
- **New (experimental): `karni launch --domain example.org`.** It runs the site launch
  checklist ([docs/site-launch.md](docs/site-launch.md)) as checks: the environment file,
  `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS`, DNS and the certificate of the domain and
  its www name, the live robots.txt and sitemap, settings or web server lines that would
  override the launch, `karni check --deploy`, and `manage.py karni_site_launch` (form
  email, robots.txt and the sitemap as launched, placeholder text the pages still show,
  empty site details and the settings `KARNI_SITE_LAUNCH_SETTINGS` names). With nothing
  missing it writes `KARNI_SITE_ALLOW_INDEXING=True`, `SECURE_HSTS_SECONDS=31536000` and
  `KARNI_SITE_URL` in the environment file, and `--undo` puts the previous values back.
  `--dry-run` lists what is missing and changes nothing (`C890` to `C897`, `SITE055` to
  `SITE058`). It never restarts or deploys anything.
- **Added: `karni add staff-app` (experimental).** A site made with `--no-staff-app`
  gets its staff app in place: `frontend/` from the project template, the compose
  service, the design's theme moved to `frontend/src/karni-theme.css` (where the
  staff app and the admin both read it), and the production stack at `/app/` when
  its files are as `karni new` wrote them. It runs again safely. A `frontend/` folder
  that is not a staff app stops it (C920). Until now this meant making a throwaway
  project and copying its `frontend/`.
- **Fixed: `npm ci` refused a new project's `frontend/package-lock.json`.** The lock
  leaves out `@karni/ui`, whose version is the project's. `karni new` (and `karni
  add staff-app`) now run `npm install --package-lock-only`, which writes it in and
  installs nothing, and say in one line when npm or the network is missing.
- **Changed: a site's staff app wears the design's brand and is light only
  (experimental).** The logo, the name and the favicon of `{% site_defaults %}` replace
  the placeholder square, the project's name and `favicon.svg`, and `karni import
  design` writes them again after each import. `<ThemeProvider only="light">` and
  `karniTheme({ only: "light" })` make a light-only app with no theme switch.
- **Changed: `karniTheme()` loads the theme script as a file** (`assets/karni-theme-<hash>.js`),
  not an inline script, so a staff app served outside Caddy under `script-src 'self'`
  paints in the user's theme. Django's policy keeps the old script's hash for apps
  built before.
- **Added: menu entries named after the models (experimental).** The schema's list
  operations carry `x-karni-label` (the model's `verbose_name_plural`), and the
  scaffold's layout names each resource's page with `useRouteLabel()`: `/faqs` reads
  "Questions (FAQ)", not "Faqs". The label is a display hint: `assert_schema_snapshot`
  leaves it out on both sides (as it does `x-karni-money`), so an existing snapshot
  still matches.
- **Changed: one sign-in for a site (experimental).** A new site defaults to
  `KARNI_AUTH_MODE=session` (in `.env.example`, `.env.prod.example` and as the
  settings' default), so signing in to the admin signs in to the staff app at `/app/`
  and back, and signing out of one signs out of both. `<AuthProvider>` asks `/me/`
  again when the window regains focus (`recheckOnFocus={false}` turns it off). An app
  keeps `jwt`, and an existing site keeps its mode: set `KARNI_AUTH_MODE=session` to
  opt in. `karni add staff-app` says which mode the project uses.
- **Added: instant navigation between a site's pages (experimental).**
  `KARNI_SITE_INSTANT_NAV = True` (off by default) has `{% karni_seo %}` add
  `karni_site/nav.js`, a static file the Content-Security-Policy allows as it is. A link
  to another page of the site is fetched while the pointer rests on it, and a click swaps
  the title, the description, the canonical link, the share tags, the JSON-LD and the
  body in place. Back and Forward work, and any error loads the page as usual. The API,
  the staff app, files, other origins, `download` and `target` links, `data-no-swap`
  and `KARNI_SITE_INSTANT_NAV_SKIP` (SITE080) load as usual. `page:leave` and
  `page:load` fire on `document`, and `forms.js` binds the forms of each new page.
- **Added: `KARNI_WHITE_LABEL` (experimental).** Off by default, and the generator tag
  stays on by default. On, a site names only itself: no generator tag, neutral form
  classes, ids and hidden field (`site-form`, `<form>-form`, `form-next`), data
  attributes under `KARNI_SITE_DATA_PREFIX` (`data-form-*`, the ones a design import
  wrote included), the scripts under the site's own static folder
  (`/static/site/forms.js`, `KARNI_SITE_STATIC_DIR`, served by
  `karni.whitelabel.AliasFinder`), and an admin sign-in screen without the tool's name
  or mark. With instant navigation on too, no page's HTML, headers or file names hold it.
  The gift planner follows it: `gift.js` loads from the site's folder and reads the
  prefix from its script tag's `data-prefix`, as `forms.js` does, and its parts' default
  classes are `gift-frequency`, `gift-amounts` and so on.
- **Added (experimental): karni-ai prompt tasks, run by the browser's on-device model
  (Chrome's Prompt API) with the server as fallback.** `useAIPrompt(task)` in
  `@karni/ai-ui` runs a small task (`summarise`, `rewrite`, `classify`, or a project's own)
  on the on-device model when `LanguageModel.availability()` answers `available`, and
  posts it to the new `POST /api/ai/prompt/` (`task`, `input`, an optional `schema`)
  otherwise. The answer is `{text, data, provider}` on both paths. `responseConstraint`
  gives a structured answer and a Zod `schema` validates it on both paths. It takes an
  `AbortSignal`, streams with `onText`, and destroys its sessions on unmount.
  `useBrowserAI()` answers `{availability, download, progress}`, with `unsupported` where
  the browser has no `LanguageModel` (feature detection only), and `download()` runs only
  from a user's click. `KarniAIProvider` sets `preferBrowser` and `allowServerFallback`
  (both on by default), `languages` and local `tasks`. On the server the browser names a
  task and never sends a system prompt: the tasks are `karni_ai.prompts` and
  `KARNI_AI_PROMPT_TASKS`, listed at `GET /api/ai/prompt/tasks/`, and `KARNI_AI_PROMPTER`
  swaps the class that runs them. A server call uses the configured provider, is logged
  as an `AICall` of kind `prompt` with its tokens and cost, counts towards the monthly
  budgets and has its own throttle scope, `ai.prompt` (60 an hour). New codes: `AI017`
  (no such task), `AI018` (the input or the schema is refused), `AI019` (a bad
  `KARNI_AI_PROMPT_TASKS` entry, in `karni check`) and `AI020` (no model may answer in
  the browser with the fallback off). `@karni/ai-ui` now has `zod` as a peer dependency,
  as `@karni/ui` does. The fallback sends the user's text to the project's provider: see
  [Browser AI](docs/browser-ai.md).
- **Security: the npm lockfiles carry the fixed releases of `vite`, `dompurify`,
  `cross-spawn`, `minimatch` and `glob`.** Every lockfile in the repository (`@karni/ui`,
  the module UIs, the examples and the scaffold's frontend) was updated within its
  declared ranges; no `package.json` range changed. A new project made with `karni new`
  starts from the updated scaffold lockfile; an existing project updates its own with
  `npm update vite dompurify cross-spawn minimatch glob`.
- **Changed: CI stops a Python job after 150 minutes** (45 for the core-only job)
  instead of GitHub's 6-hour default, and a test still running after 10 minutes prints
  every thread's stack, so a hang names its test. The production-stack job publishes
  Caddy on 127.0.0.1 only, because some runners hold port 443 on another loopback
  address, and logs what holds port 80 or 443 when the stack fails to start.

## 0.7.0 (2026-11-26)

- **Changed (experimental): `karni new --kind game` makes a game first.** Karni makes web
  apps and web games as peers on one base, and a project is an app, a game or both. The
  game kind's project has the game as its front door: the game in `game/<slug>/`, its own
  npm package on `@karni/game` with its rules in `src/rules/` and their tests in `tests/`
  (`npm test`), served at `/play/<slug>/` (and `/` goes there) by its Vite dev server in
  development (the `game` service of `docker-compose.yml`, port 5174) and by the production
  web front from its build. The API, the admin and karni-game's server side (the `games`
  app, `content/game.yaml`) are as before, and there is no React staff app unless
  `--staff-app` asks for one. `npm run package` builds the same game for each portal. The
  game's `package.json` names no author, and `.gitignore` keeps each game's installs,
  builds, portal packages and test output out of git.

- **Added (experimental): `karni new --kind app+game`**, an app with a game in it, what
  `--kind game` made in 0.6.0 (the game on a page of the React app, `frontend/portal/` for
  the portals). `karni add game` turns an app into an `app+game`. A project that records
  `kind = "game"` with 0.6.0's layout (the game in `frontend/`, no `game/<slug>/` folder)
  is read as `app+game`: nothing in it moves, its build, tests and `karni check` are as
  before, `karni context` says to record the new name, and `karni rules sync` writes its
  agent files for an app with a game. `docs/migrations/0.7.md` says how to record it, or
  how to move the game out of the app.

- **Added: the production web front serves the games.** A project with `game/<slug>/`
  folders gets a `games` stage in its Dockerfile (each game built with `npm ci`, or `npm
  install` until it has a lock), `/play/*` in the Caddyfile `karni make deploy compose`
  writes (the build only, with the security headers Django sends and hashed assets cached
  for a year), and, from `karni make deploy systemd-nginx`, a `location /play/` in the
  nginx vhost with each release building the games (Node.js 20.19 or later on the server,
  unless a game's `dist/` comes with the project) and a rollback publishing its own builds.

- **Added: `manage.py karni_publish_web --front PATH=DIR`** (repeatable), and `fronts` in
  `karni.deploy.web.publish`: another built front end published at a path of the web root,
  kept like the staff app's build (an earlier build's files stay a week). The release step
  publishes each game with it.

- **Added: `karniGame({ devBase })` in `@karni/game/vite`**: where `vite dev` serves the
  game, the path the project serves its build at (`/play/<slug>/`). A build keeps the
  relative base.

- **Fixed: the generated game draws inside its world only**, so a fall into a gap no longer
  shows in the letterbox on a tall phone screen.

- **Docs: [Apps and games](docs/apps-and-games.md)**, what each kind installs, what an app and
  a game share, the layout of a game-first project and how a game is served. The kinds
  table, the README, the docs home, the game pages and the deploy guide follow it, and
  `examples/hybrid-demo` records the kind `app+game`.

- **Added: `@karni/game/sim`, the simulation contract of a game's rules (experimental).** A
  game's rules are plain state, a `step` over fixed ticks, inputs as data and the seeded
  generator of `@karni/game`, with no clock and no `Math.random`. `defineSim` declares them,
  `createSim` runs them and `createRecorder` keeps the seed and the ticks where the input
  changed. `replay` and `verify` run a recording again and check it reaches its state hash
  and score, and `hashState` is a 64-bit hash of canonical text that is the same on every
  machine. `toRunRecord` and `fromRunRecord` fit a recording into the `run` of the score API
  with no server change. `createSimLoop` runs a sim on the loop's fixed step. The test kit is
  `runHeadless`, `checkDeterminism` and `fuzz` (random inputs for N ticks, with the invariants
  the rules declare). The purity check, `findImpurities` and `karni-game check-rules` (also
  `checkRules` in `@karni/game/build`), fails on `Date`, `performance`, `Math.random`, the
  page, the network and timers in `src/rules/`, and a `karni-allow` marker with a reason
  allows one use. The entry has a gzip size budget of 7200 bytes, tested. The example game's
  rules moved to `example/block-hopper/src/rules/` on the contract, and its rewarded
  continue is now an input. Docs: [Simulation and replay](docs/game-sim.md).

- **Added: `@karni/game/scenes` and `@karni/game/ui`, scenes and the UI kit (experimental).** The scene
  stack has `push`, `pop` and `replace`, overlays that pause the scene below, fade transitions that
  are instant under reduced motion, hooks for enter, exit, pause, resume, update and draw, and
  services handed in so no scene imports a global. `createEntityList` is an ordered list with tags
  and removal that is safe during a loop, and `createStore` keeps settings and progress on the
  save layer with a debounced write. The UI kit is a DOM layer above the canvas: `createUi` with
  dialogs, confirm, screens and toasts, `openSettings` (volumes, mute, reduced motion, a
  colour-safe palette and key remapping over `input.bind`), `openPause` wired to the loop's pause
  reasons, `createTouchButtons` that feed the input layer, `showBootFailure` and `guardBoot` for a
  start that throws, `createDevOverlay` (development builds only) and a strings table for every
  word. Dialogs trap and restore focus, label themselves for screen readers and stay inside a
  phone width, and the tests run axe in jsdom and, with colour contrast, in headless Chromium at
  desktop and phone width in light and dark. The gzip size budgets are 2600 bytes for `scenes` and
  9800 for `ui`, tested. The example game has a title scene, a play scene, a pause overlay and a
  settings dialog on them. Docs: [Scenes](docs/game-scenes.md) and [Game UI](docs/game-ui.md).

- **Added: `@karni/game/draw`, a light 2D layer on Canvas 2D (experimental).** `createRenderer`
  draws named layers in order over `createView`: world layers through a camera with parallax,
  screen layers in game units, a clip to the game area and culling of what is off screen.
  `createCamera` follows a point or a box with a dead zone, an offset and smoothing, stays in
  bounds, shakes and zooms. The painter draws shapes, text in a `textStyle` that lays out each
  string once (with wrapping), and sprites cut from an image or a sheet (`createSprite`,
  `sheetFrames`), turned, scaled or flipped. `defineClips` and `createAnimator` play frame
  animation. `createTweens` moves number properties with sixteen easing functions (separate
  exports), delays, repeats and there-and-back, and `damp` follows a value the same way at any
  frame rate. `createParticles` keeps its particles in a pool and `createPool` is that pool for
  anything else. Shake and particles scale down when the browser asks for less motion. No
  WebGL, no scene graph beyond layers, no entity system. See docs/game-draw.md.

- **Added: `@karni/game/collide`, kinematic collision (experimental).** Overlap and contact
  tests for axis-aligned boxes and circles, segment and sweep tests, `castRay`, `moveBox` (slides
  against solid boxes, never passes through a thin one, one-way ledges with drop-through, a
  broad phase of the game's own as an option) and `createTriggers` (enter, stay and exit per
  zone). No rigid-body physics. See docs/game-collide.md.

- **Added: `loop.timeScale` and `loop.hitStop(ms)` on `createLoop`.** Slow motion keeps the fixed
  step's size and runs fewer steps, so a seeded simulation stays deterministic. A hit-stop
  freezes updates for real milliseconds while `render` goes on, and keeps a press made during it
  for the first update after.

- **Changed: Block Hopper, the example game, draws with `/draw` and moves with `/collide`**, and
  a second example scene, Crate Climb, shows the camera, parallax, animated sprites, particles,
  tweens, the box mover, trigger zones, hit-stop and slow motion. Both are played in headless
  Chromium by the smoke run.

- **Budgets:** each new entry point has a gzip size budget checked by a test on a minified build
  (7.1 KB for `/draw`, 2.2 KB for `/collide`), a test checks that the per-frame paths of the
  built bundles make no garbage, and a browser benchmark (2000 sprites, 1500 particles, 200
  tweens and 50 bodies on the mover at 60 Hz, desktop and phone size) fails when the 95th
  percentile of a frame's work passes 12 ms.

- **Added: `@karni/game/assets` and `@karni/game/sfx`, assets and sound (experimental).** The
  asset loader takes a manifest of images, fonts, sounds and data files in named groups and loads a
  group with progress that never goes back, retries with a wait, a timeout and a readable
  `AssetLoadError` for a boot failure screen. `unload` closes bitmaps, removes fonts and reports the
  memory freed. Fonts are ready before the first text, and a file from a host that is not allowed is
  refused. The Vite preset reads the `assets/` folder as the manifest (`virtual:karni-game/assets`),
  writes an optional types file for exact names, makes a WebP copy of each PNG and JPEG through the
  project's own `sharp` (or an encoder you pass) and keeps the original as the fallback, and writes
  `karni-assets.json`: `checkPackage` fails a group over its size budget (2 MiB by default). The sound
  module renders tones, sweeps, noise and arpeggios from plain specs, plays one-shots with pitch and
  volume variation and a voice limit, loops music with a crossfade, and ducks it. Ramps run on the
  audio clock, so a pause holds them, and nothing sounds before the first gesture. The audio layer
  gained `Sound.gain`, `onUnlock` and `decode`. The smoke harness has a frame-time budget (p95 40 ms,
  max 500 ms, scaled by `frameMultiplier` or `KARNI_SMOKE_FRAME_MULTIPLIER`) and `cpuThrottle`. The
  gzip budgets are 3400 bytes for `assets` and 3100 for `sfx`, tested. The example game has a loading
  scene, two stages whose art loads and unloads, and every sound from `sfx`. Fixed: a dialog taller
  than the screen scrolls its body while the title and buttons stay in view. Docs:
  [Assets](docs/game-assets.md) and [Sound](docs/game-sound.md).

- **Added: sprites from an asset group.** `createSprite` and `sheetFrames` of `@karni/game/draw`
  take an image of `@karni/game/assets` as it comes (`assets.image(group, name)`, with its source
  and size). A sprite sheet and its frame data load as one group, and a sprite cut from a group
  that was unloaded draws nothing, so a game draws a shape instead. Block Hopper's block, coins
  and stage backdrops are drawn this way, and its HUD text has an outline. Docs:
  [Drawing](docs/game-draw.md#sprites-from-an-asset-group) and [Assets](docs/game-assets.md).

- **Added: `portal.canShowRewarded()`.** It is true when a rewarded ad can be asked for: the
  portal is ready, its SDK has rewarded ads and none is playing. A build with no SDK (web,
  itch.io) has none, so a game shows its "watch an ad" button only then. Block Hopper's game
  over is now a panel of the UI kit at the foot of the screen (the score, the board, Hop again
  and the continue when an ad can play), where the text was drawn over the block on a phone in
  portrait, and its touch buttons step aside while the pause menu or that panel is up.

- **Added: game starters, and the runner (experimental, M6).** `karni new "<Name>" --kind game
  --genre runner` writes a complete one-tap runner, made as "Sky Dash", on every layer of
  `@karni/game` and on karni-game: a seeded endless track on `@karni/game/sim` moved with
  `collide` (every gap one a jump clears at the speed there, a second jump in the air, one
  continue a run as an input), loading, title, play, pause, game-over and shop scenes with the
  UI kit's panels, settings, pause and touch buttons, drawing on `draw` (seven layers with
  parallax, sprites painted in code, particles, two trails and two hats), every sound from
  `sfx`, save slots for progress and today's run, the daily run on the server's seed with its
  own board, a shop paid in the server's coins, coins for an ad, and an ad continue through a
  reward of no coins that the server caps at three a day. Its server side is in the project:
  `content/game.yaml`, a run check in `games/game.py` on both boards (a score its own run claims
  and a run of that length can reach) and six server tests, one of them proving that one player
  never reads or changes another's saves, scores or wallet. The game's own tests (the rules,
  determinism, a fuzz run, a replayed run), its purity check and a smoke run in headless
  Chromium by touch and by keys within its frame budget pass on the first run. A colour-safe
  palette on the Okabe-Ito set, with outlines in the colour-safe setting. `--genre blank`, the
  default, is the game `--kind game` writes on its own, and `--genre` alone implies `--kind
  game`. `karni starters list` (`--match "<one line>"`, `--json`) ranks the starters as `karni
  recipes list` ranks recipes, and `karni starters show <genre>` lists the files one writes. A
  starter is data and templates in the package that owns it (karni-game ships the runner in
  `karni_game/starters/`), found through the `karni.starters` entry points, so a package of
  your own adds one. New codes: C480 (no starter of that genre, naming the genres and what to
  install), C481 (`--genre` with another kind, `--recipe` or `--design`), C482 (a starter that
  cannot be read). CI's starters job builds each starter from scratch and runs every check of
  it. Docs: [Game starters](docs/game-starters.md), and the walk-through in
  [docs/game.md](docs/game.md#one-command-to-a-playable-game).

- **Docs: Karni is a framework for web apps and web games.** The description on every surface
  (docs/seo/description.txt, copied by `scripts/check_description.py --write`), the tagline ("The
  Django + React framework where your coding agent writes only your app or your game"), the
  README's What is Karni, the docs home, the FAQ and llms.txt say that apps and games are two peers
  on one base, and @karni/game's package description names the 0.7.0 layer.

- **Fixed: `SENTRY_DSN` works with sentry-sdk 3.** sentry-sdk 3 removed `send_default_pii`,
  which Karni passed, so a project that installed the new major failed at start-up with a DSN
  set. `karni.conf.sentry` now passes what the installed SDK takes: the one switch on
  sentry-sdk 2, and on sentry-sdk 3 a `data_collection` that keeps out what version 2 kept out
  (the signed-in user, cookies, prompts and answers of AI calls, the bodies of outgoing
  requests), although version 3 collects them by default. `karni.conf.sentry.privacy_options`
  returns those options; to choose your own, call `sentry_sdk.init` yourself with `SENTRY_DSN`
  unset.

## 0.6.0 (2026-11-20)

- **Changed: `karni seed` in a project built from a recipe writes realistic demo data.** The
  shop, booking, CRM, LMS, marketplace and data-portal recipes now ship their own
  `<app>/seeds.py` (new for booking, CRM and marketplace) with invented, real-sounding names:
  products in categories that fit them, courses with lessons that belong to them, companies
  with contacts on their own domain, bookable spaces with slots that match, sellers with
  their own listings, and measures with values in their range. Related fields agree (an
  order costs its listing's price, a deal's contact works at the deal's company). The same
  `--seed` gives the same rows, the counts in each `karni.yaml` `seed:` line are exact, and a
  larger count repeats names with a number instead of clashing. Each recipe has a
  `tests/test_seeds.py` that checks this. The shop's quantities and stock no longer drift
  between two runs with one seed.
- **Added: `karni.seeding.cycled(names, index, suffix=...)`**, the name at a position of a list
  that repeats, tagged `Name 2`, `Name 3` on later passes.

- **A new project's frontend installs with plain `npm install` on npm 10 and
  11.** The crash that made the docs ask for `npx --yes npm@11 install` is an
  npm bug that Vite 8's optional peers reach. `{"devDependencies": {"vite":
  "^8.3.4"}}` alone crashes, and the minimatch override, `engines`, `.npmrc`
  and `@karni/ui` play no part. npm before 11.6 builds a tree without a lock
  by resolving every optional peer, and Vite 8's optional peers lead through
  `@vitejs/devtools` and `@vitejs/devtools-vitest` to vitest, whose own
  optional peers each pin one vitest version. When those packages are out of
  step on the registry, npm replaces a node while it still walks it and
  crashes with `Cannot read properties of null (reading 'edgesOut')`
  (npm/cli#8261, fixed in npm 11.6.0 and not in npm 10). On Node 20 that was
  the case from 15 to 30 October 2026, while `@vitest/browser-webdriverio`
  4.1.12 lagged vitest 4.1.12. After that window npm 10.8.2, 10.9.9 and
  10.9.10 installed the scaffold again, and its own `engines` (`"npm":
  ">=11"` with `engine-strict`) was what stopped them. The scaffold now ships
  `frontend/package-lock.json`, which pins every package but `@karni/ui`, and
  npm installs what a lock pins without resolving those peers.
  `scripts/template_lock.py` writes the lock on Node 20, and a test fails
  when it disagrees with the scaffold's package.json. `@karni/ui` stays out
  of the lock, so a new project still gets the newest `@karni/ui` in its
  range, and the production image runs `npm ci` once the project's lock
  lists it (`npm install` before that).
- **npm 10.8 is the floor.** `engines` in the scaffold and in
  `examples/medintel` asks for npm 10.8 (the npm Node 20.19 bundles) instead
  of npm 11, `karni doctor` flags an npm below 10.8, and `karni new`,
  `karni check`, the README, the quickstart, the FAQ and the migration notes
  say plain `npm install`. CI runs the quickstart page on Node 22 (npm 10.9)
  as well as Node 20 (npm 10.8) and Node 24. `karni upgrade` changes an
  earlier project's `"npm": ">=11"` to `"npm": ">=10.8"`
  ([migration note](docs/migrations/0.6.md#the-frontend-installs-with-plain-npm-install)).

- **A one-click shop demo.** `examples/shop-demo` is the shop recipe as `karni new
  "Shop Demo" --recipe shop` builds it, deployed by `render.yaml` at the repository root
  as one free Render web service: the API, the admin and the React app from one
  container, SQLite and a file cache on the instance, Celery tasks inside the request.
  The image installs the released `karni`, `karni-payments` and `@karni/ui`. With
  `DEMO_MODE` on, the sign-in pages show the demo login (`demo@example.com` /
  `karni-password`), only that account writes and it cannot change its password, email
  or roles, sign-up is closed, and the data goes back to `karni seed --seed 42` at boot
  and every 24 hours, in one transaction under a lock that one worker takes. The
  README has a Deploy to Render button, [docs/demo.md](docs/demo.md) says how it runs
  and what the free plan limits, and a CI job runs the demo's tests and starts it with
  production settings behind the deploy gate. No framework change: the demo uses the
  project's `MIDDLEWARE`, the `AuthGuard` slot and the admin's `login_template`.

- **The shop demo is live.** [karni-shop-demo.onrender.com](https://karni-shop-demo.onrender.com/) runs the Blueprint on
  Render's free plan. The README links it as "Live demo", and docs/demo.md says what the
  first deploy showed.

- **Tests skip when their dependency is missing.** Tests that run git skip with "needs git on
  PATH" when git is missing, and the PostgreSQL backup round trip skips when `DATABASE_URL`
  points at a server that is not listening. Before, they failed.

- **Added: rules a karni.yaml can say (experimental).** An entity takes `bounds` (the
  lowest and highest value of a number or a date, with `$now` and `$today`), `unique`
  (fields unique among the live rows, with a `where` filter: a partial unique index
  SQLite and PostgreSQL enforce), `targets` (the rows a relation may point at, with `$me`
  and `$<field>` so two relations agree), `frozen` (fields that never change, or not in a
  state), `delete` (`when` and `blocked_by`), `moves` (what a move into a state
  `requires`, `needs` and `stamps`) and `actions` (row actions). `access` takes `delete`,
  `assign` (who may set the owner to another user) and the read word `where:<field>`,
  and `owned:` paths may follow a reverse relation. Each key is the `class Karni` option
  of the same name (`karni.rules`), checked in `save()`, `clean()` and `delete()`, and
  the API answers 400 naming the field (`E990`, `E991`, `E993` to `E996`, a delete 409).
  `karni spec validate` checks the keys (`C760` to `C767`) and `karni check` the options
  (`E998`). A move's `notify` emails the user it names once the move commits, from
  templates the project edits (`<app>/email/<entity>_<state>_subject.txt`), and the
  booking and marketplace recipes use it for a booking confirmed or cancelled and an order
  paid, shipped or delivered. See [docs/rules.md](docs/rules.md).
- **Added: row actions (experimental).** `row_actions = {"ship": RowAction(from_="paid",
  to="shipped", by=Owned("listing__seller__user"))}` on a viewset declares a named
  `POST <resource>/<id>/<name>/` with the states and roles where it is legal. It is
  refused elsewhere with a 409 (`E997`), safe to call twice, routed by Karni when it only
  moves the state, and published as `x-karni-actions` and `x-karni-action` so a UI shows
  the right buttons. `karni check` warns about one whose method is not written yet
  (`W136`).
- **Added: `Access(delete=..., assign=...)` and `Where(Matching(...))` (experimental).**
  `delete` governs `destroy` (default: `write`). `assign` names who may set an owner
  field to another user: anyone else who sends one gets a 403 (`E135`). `Matching`
  reads rows on a flag without a new predicate.
- **Changed: a written row must stay inside the caller's write scope.** This is a
  security fix. A create or an update is checked against its own predicate's rows in the
  save's transaction, so a listing posted into someone else's shop under
  `write=Owned("seller__user")` is now a 403 (`E134`) and nothing is saved. See the
  [migration note](docs/migrations/0.6.md#a-written-row-must-stay-inside-the-callers-write-scope).
- **Fixed: the booking, CRM, LMS, marketplace and data-portal recipes keep their business
  rules.** Each declares them in its `karni.yaml`, with a `tests/test_rules.py` that sends
  the request an audit of the recipe sent and gets the refusal: one booking per member
  and slot, no booking of a started slot, a booking's slot fixed (a changed slot used to
  end in a 500), pay once and only while pending, a refund on a cancelled paid booking; a
  deal's contact of its company, no negative value, a lost reason, managers delete and
  reassign; drafts hidden, enrolments once and only in a published course, lessons only in
  your own course and read by its students; one shop per person, listings only in your
  own shop, no order of a paused or your own listing, quantity at least 1 and fixed, ship,
  deliver and refund as actions, the refund voiding the payout; one indicator per
  dataset, place, topic and year. Their seeds keep the rules (a payout for every paid
  order, demo students enrolled once). A project built from one before 0.6.0 takes the
  rules by hand: see the [migration note](docs/migrations/0.6.md#rules-a-karniyaml-can-say-and-the-recipes-that-use-them).
- **Changed: test factories and `assert_crud` follow the rules.** Generated values stay
  inside `bounds`, a required relation with a `targets` rule gets a row that fits it, a
  flag whose move needs a related row gets one, `assert_crud` leaves owner fields to the
  server and keeps frozen fields, and `karni seed` reads `$now` as its anchor, draws again
  on a duplicate, and takes `Seeder.Meta.after` for an order no foreign key gives.
- **Added (experimental): the people contract, `karni.people`.** One `Person` per human and
  one `Organisation` per company for every part of a project, with `Membership` and
  `Address`. `KARNI_PEOPLE = True` installs it, and `karni build` writes that when
  karni.yaml points at `people.Person` (`fk:people.Person`, `o2o:people.Person`,
  `people.Organisation`, `people.Membership`, `people.Address`). `people.resolve()` finds
  or creates a person by account or email (one email is one person), and an account is
  linked to its person only once its email is verified. Parts contribute person facts
  (SQL expressions from `count_of`, `sum_of`, `latest_of`, `exists_of`), merge hooks and
  erase hooks in their own `people.py`. `people.duplicates()`, `people.merge_plan()` and
  `people.merge()` (every foreign key, one-to-one and generic reference moved in one
  transaction and one audit batch, refused with `E250` to `E252`), and `people.erase()`
  for a person's request to delete their data. Family events `people.person.created`,
  `linked`, `merged`, `erased` and `people.organisation.created`, `merged`, declared on
  the bus by `karni.people.events` and also sent as signals with the same payload and
  event id. `/api/people/` (with `me/`, `?facts=`, `merge-plan/`, `merge/`,
  `duplicates/`, `erase/`), `/api/organisations/`, `/api/people-memberships/` and
  `/api/people-addresses/` answer the roles granted on them, and `merge` and `erase` are
  explicit actions. Admin pages with merge and erase actions, cross-model search, and a
  shared seed pool (`people.pool()`). The contract is versioned (`karni.people.CONTRACT =
  1`). Error codes `E250` to `E259`. See [people](docs/people.md).
- **Added: family events with an outbox (experimental).** One app reacts to another
  without importing it. `karni.events` gains `declare` (an event named
  `<prefix>.<record>.<moment>`, versioned, with its payload fields), `publish` (inside the
  writer's transaction: the event and one delivery per subscriber are written to the new
  core app `karni.outbox`) and `subscribe` (by name, so a subscriber whose publisher is not
  installed is never called). After the commit, `KARNI_EVENTS_DISPATCHER` (a Celery task)
  runs each subscriber in its own transaction. A failure is retried with backoff up to
  `KARNI_EVENTS_MAX_ATTEMPTS`, then marked failed. A beat entry every minute sends what a
  down broker refused, and delivered events are pruned after
  `KARNI_EVENTS_RETENTION_DAYS`. Delivery is at least once, and `once()` keeps a subscriber
  idempotent. The admin lists events and deliveries with a Retry action,
  `karni.outbox.health.check_outbox` counts failed and stuck deliveries, `karni check`
  lists the events and their subscribers, `karni trace` shows each delivery, and
  `karni.testing` gains `capture_events`, `deliver_now` and `assert_events_declared`.
  karni-payments publishes `payments.payment.succeeded`, `payments.payment.failed` and
  `payments.refund.succeeded`. Add `"karni.outbox"` to `INSTALLED_APPS` to use it: a
  project without it gains no tables. Every earlier name of `karni.events` is unchanged.
  New codes: E450 to E456 and W450. See [docs/family-events.md](docs/family-events.md).
- **Added (experimental): the timeline contract, `karni.timeline`.** One stream of moments
  per person and per record for every part of a project. `TimelineEntry` (kind, title
  written at the time, body, actor, person, source, the family event's id, data) and
  `TimelineLink` (any record, by content type and id). An event whose declaration names a
  title (`declare(..., timeline="Ticket closed: {topic}")`, or a mapping with `title`,
  `body`, `subjects` and `kind`) writes an entry after the commit through a core
  subscriber, once per event and person. `timeline.record()` writes one by hand and does
  nothing when the app is not installed. `GET /api/timeline/?person=`, `?organisation=`
  or `?subject=<app_label.model>:<id>` lists entries newest first with a cursor, and an
  entry shows only to a caller who may read its person and every linked record, through
  each model's list endpoint (one query per model on the page). A person merge moves
  entries and links, an erase deletes them, `KARNI_TIMELINE_RETENTION_DAYS` prunes them.
  Admin page, `KARNI_TIMELINE_*` settings. Add `"karni.timeline"` to `INSTALLED_APPS` with
  `karni.people` and `karni.outbox`. The people events `people.person.linked`, `merged`
  and `people.organisation.merged` name timeline titles. karni-payments' events carry the payer's person when the payment's user is
  linked to one, and `payments.payment.succeeded` names a timeline title. New codes: E460
  to E463 and W460. karni.yaml's `features: {timeline: true}`, or a recipe whose
  `requires` names `timeline`, installs it with the people and events contracts it needs.
  See [timeline](docs/timeline.md).
- **Added (experimental): several recipes in one project.** karni.yaml lists the parts in
  `app.recipes`. `karni recipes add <name>` merges a recipe's karni.yaml into the project's
  and runs `karni build`, which writes the recipe's own files by the stub rule, migrates and
  seeds only its new tables; `karni recipes remove <name>` takes a part out (and deletes
  its files the project never changed), and `karni new
  --recipe a --recipe b` starts with several. The merge keeps one currency
  (`app.currency`, which a bare `money` field reads), mounts each part's pages under
  `apps.<label>.route` (`/<label>`), adds up the family roles `admin` and `customer`, and
  refuses before writing anything: an app label or recipe taken (`C442`), a role without
  its `<prefix>-` or taken (`C443`), a route two apps share or a family page's (`C444`), a
  module option two parts set differently (`C445`), a requirement the project cannot meet
  (`C446`), a recipe's `conflicts` (`C447`). recipe.toml takes `version`, `requires`
  (`people>=1`, `events>=1`, a module: each is installed with the part, and `admin` gets
  the explicit people grants) and `conflicts`. Each part's fragment and the sha256 of each
  file it wrote are kept in `.karni/recipes/<name>/`, and `karni recipes upgrade` replaces
  the part's files the project did not change and reports the others. The build writes
  `frontend/src/karni/parts.ts`, which calls each part's `register()`. The booking and CRM
  recipes follow the family rules (`bookings-staff`, `crm-manager`, `crm-rep`, routes
  `/bookings` and `/crm`). See [several recipes in one project](docs/family.md).
- **Deprecated: `app.recipe` in karni.yaml.** Write `app.recipes: [<name>]`. The old key is
  read as a list of one, with a `KarniDeprecationWarning`, until 1.0, and `karni upgrade`
  rewrites it. See the [migration note](docs/migrations/0.6.md#a-project-lists-its-recipes-in-apprecipes).
- **Added (experimental): the preferences contract, `karni.preferences`.** What a business
  changes without code, behind one Settings API. `Details` holds the business's name, legal
  name, address, phone, contact email, the sender of its emails, logo, time zone, language,
  currency and how money shows it. Each part declares a settings section as a Pydantic model
  in its own `preferences.py` (`@preferences.section("bookings")`), its connections in
  `connections.py` (`preferences.connection(name, needs=[...], default=..., describe=...)`,
  active when what it needs is installed and its switch is on) and its email kinds. A move's
  email from `moves.<state>.notify` is listed without one, follows its switch and comes from
  the details' sender. A part reads with one call and a typed default
  (`preferences.value("bookings.refund_notice_hours", 0)`), installed or not.
  `KARNI_PREFERENCES_LOCKED` fixes a value for the deployment (read only on the page, a
  change is a 409) and `KARNI_PREFERENCES_DEFAULTS` gives where one starts. Every change is
  audited. `/api/preferences/` answers the Settings page (details, a section per part, the
  Connections and Emails tabs, each with `can_change`), takes changes per part, lists the
  history, and `/api/preferences/public/` gives the public details. Admin pages,
  `preferences.override()` for tests, `karni.preferences.CONTRACT = 1`. karni.yaml's
  `features: {preferences: true}`, or a recipe whose `requires` names `preferences`, installs
  it, and the build writes the project's name and currency as the details' defaults. The
  booking recipe has a refund notice and the `bookings.family_events` connection, the CRM a
  stale deal list and the `crm.deal_timeline` connection. New codes: E320 to E325. See
  [preferences](docs/preferences.md).
- Test suite: a conftest fixture puts Celery's current app back after every test. A test that built an app with `create_celery_app` left it current and `/readyz` failed in later tests, which made four `test_health_probes.py` tests fail in every full run. `test_retries_are_queued_through_the_dispatcher_outside_eager_mode` also took its "previous" app after the new one was already current.
- **The shop recipe, milestone 1 (experimental).** A storefront open to visitors under
  `/shop` (home, catalogue with search, category and price filters, sort and pages,
  product page), a cart for visitors and customers that joins at sign-in, guest or
  signed-in checkout, the order page and the person's orders, and a staff home with
  orders, parcels and stock. The cart, checkout and orders are karni-commerce's: the shop
  sells its products through an adapter (`shop/sellables.py`) and keeps its own parcels
  (Shipment: processing, shipped with a tracking number, delivered). Stock is held at
  checkout through `karni.capacity`, taken on payment and given back on a failed,
  cancelled or late order. Roles `admin`, `shop-manager`, `shop-staff` and `customer`.
  Emails by kind, and signals under their family names. docs/recipes/shop.md is a guide.

- **Recipe pages and routes (experimental).** A recipe lists its React pages as
  `[[routes]]` in recipe.toml, and the first `karni build` registers them in
  `frontend/src/routes.tsx`. A file `karni new` wrote counts as a stub while it is
  unchanged (`scaffold` in `.karni/build.json`).

- **Public pages (experimental).** The scaffold's layout shows a route with
  `staticData: { public: true }` to visitors, and puts `TermsGate` behind the sign-in guard.

- **@karni/ui (experimental):** `ResourceGrid` (a resource's rows as cards, with search,
  sort, filters and pages), `formatMoney` and `usePageMeta`.

- **karni (experimental):** `karni.mail.send_templated` (karni-site's notify now uses it)
  and `karni.placeholder.placeholder_image`, also in `karni.seeding`.

- **karni-payments (experimental):** the test provider's checkout page
  (`KARNI_PAYMENTS_TEST_CHECKOUT_PAGE`, on while `DEBUG`), and the signals
  `payment_status_changed`, `refund_created` and `refund_status_changed`. The test
  provider never reuses a checkout session a stored payment has.

- **karni-commerce, a new module (experimental).** One cart, checkout and order path for
  anything a project sells (`karni add commerce`, needs karni-payments). An app registers
  a `Sellable` adapter per kind in its `sellables.py`, and commerce calls it without
  importing the app. Orders hold money states only, with readable numbers
  (`KARNI_COMMERCE_NUMBER`), the buyer's user, email and name, several payments
  (`OrderPayment`), refunds by line or amount (`OrderRefund`), a free order settled at
  once and a late payment given back. The checkout validator checks an order's payment
  against the order. Signals in `karni_commerce.events`, emails by kind, what the selling
  app reports about the goods (`karni_commerce.fulfilment`), and `@karni/commerce-ui`:
  `CartPage`, `MiniCart`, `AddToCart`, `CheckoutPage`, `OrderPage`, `MyOrders`. See
  docs/commerce.md.

- **@karni/ui (experimental):** `AccountPage` with sections the installed parts
  register (`registerAccountSection`) and `SignInPage` (a code or a password, then a safe
  `next`). Tables and details show money in its currency: a `MoneyField` publishes
  `x-karni-money` in the schema (left out of schema snapshots). An id, a year or a number
  people quote reads without a thousands separator. `FileUpload` shows a picture of an
  image file, stored or chosen, so a form shows the record's photo.

- **karni (experimental):** `send_templated(kind=...)` with `KARNI_MAIL_DISABLED_KINDS`,
  and `karni.mail.silenced()` for demo data and imports. `Seeder.Meta.after` names the
  models a seeder reads with no foreign key to them, and `karni spec export` reads a
  seeder's count through `Meta` inheritance.

- **karni-cli (experimental):** a recipe's own pages at `/<name>` count as managed on the
  build that writes them, so `karni new --recipe` ends with `karni plan` empty.

- **Shop recipe, back office:** a staff home of tiles per role (orders to fulfil, revenue
  today, in 7 and 30 days with a chart, stock running low, latest orders, best sellers),
  Orders first in the menu, the staff's order page (refund all or part, by items back into
  stock or by an amount, cancel, notes to staff or to the customer, the parcel shipped with
  its tracking number, the history), orders placed by hand, customers, products changed in
  bulk and imported from a CSV, a low-stock level per product and backorders. The shipments
  table names each order by its number and links to it. A product page says its short
  description once.

- **karni-commerce (experimental):** the staff's view of an order
  (`GET /api/orders/{id}/staff/`), notes (`OrderNote`, migration `0002`), orders placed by
  hand (`POST /api/orders/manual/`, `KARNI_COMMERCE_MANUAL_HOLD_MINUTES`, the
  `commerce.payment_request` email), items to put on them (`Sellable.search_fields`),
  customers by email behind a seam (`KARNI_COMMERCE_CUSTOMERS`), the order's money history,
  and the home tiles `commerce.revenue`, `commerce.revenue_chart` and
  `commerce.latest_orders`. `@karni/commerce-ui` adds `StaffOrders`, `StaffOrderPage`
  (with `registerOrderPanel`), `NewOrderPage`, `CustomersPage` and `CustomerPage`.

- **karni (experimental):** home tiles per role (`karni.tiles`, `GET /api/dashboard/`, code
  tiles in `<app>/dashboard.py`, karni.yaml's `dashboard:` written to
  `KARNI_DASHBOARD_TILES`, `C643`). `class Karni: label` names a related row, and a relation
  to the user model is marked `x-karni-user`. `/me/` lists the permission keys the user
  holds. `SeedContext.account()` makes a demo login per role. A module's
  `FROM_ENVIRONMENT` settings take their environment variable over a value written before
  `karni_settings()`, so `KARNI_PAYMENTS_PROVIDER=test` in `.env` switches karni.yaml's
  provider. karni-payments' test provider confirms a refund on a local try.

- **@karni/ui (experimental):** `DashboardTiles` (with `registerTile` and
  `registerTileKind`), names instead of ids for related rows and people (`relationLabel`,
  `personName`) with links a project registers (`registerRecordLink`), New, Edit, Delete and
  Import shown only to roles that may (the `can` rule read from `/me/`), an Import button on
  every list, `bulkEdit` on ResourceTable, and `rowActions` read from `x-karni-actions`
  (`rowActionOpen`). ResourceDetail asks for its record once the schema is in. A new
  project's Tailwind scans every `@karni/*` package. A list's toolbar wraps on a phone.

- **karni-commerce (experimental):** options on a cart line (`Sellable.clean_options`,
  `option_key`, `details`, `choices`), so two sizes of one item are two lines and an order
  line keeps its options in words. Coupons (percent, amount, free shipping, minimum spend,
  dates, uses in all and per person, limits by kind, item and the adapters' coupon keys),
  shipping zones and methods (flat rate, free above an amount, local pickup) and tax rates
  by country and region, priced once by `karni_commerce.pricing.quote` for the cart, the
  checkout page (`POST carts/current/quote/`) and the order. Prices with or without tax
  (`KARNI_COMMERCE_PRICES_INCLUDE_TAX`), `KARNI_COMMERCE_SHIPPING` and `KARNI_COMMERCE_TAX`
  as escape hatches. The order stores its discount, shipping, tax and tax lines, and a
  refund by lines gives back what the lines cost. `@karni/commerce-ui` adds the coupon box,
  shipping methods and tax at checkout (`defaultCountry`), order totals, and
  `CouponsPage`, `ShippingPage` and `TaxRatesPage` (`registerCouponLimit`). Each Add to
  cart button names its item for screen readers.

- **Shop recipe:** attributes and variations with their own SKU, price, stock and picture,
  picked on the product page; reviews by customers whose parcel arrived, approved by staff,
  with the average on cards and pages; a wishlist; related and recently viewed products;
  coupons, shipping and tax pages for the manager; demo data for each.

- **@karni/ui:** `ChangeHistory` says each change in words (field labels, money in its
  currency, state labels, "Status changed from Paid to Part refunded"), with `record`,
  `historyHeadline` and `historyValueText`. `DataChart` thins its x-axis labels to the
  width it is drawn (`xLabelStep`). A card on a phone gives long values room and wraps an
  email at its dots, never inside a word (`softBreaks`). `useResourceSchemaIfKnown`.
- **Added: `ResourceBoard`, `ResourceCalendar` and tree counts in `@karni/ui`** (experimental).
  `ResourceBoard` shows a resource as columns by a state field with a count and a money sum per
  column, and moves a card by drag, keyboard or a menu only where `x-karni-transitions` and
  `x-karni-actions` allow it, rolling back with the server's message on a refusal.
  `ResourceCalendar` shows a resource with a start and an end as a day, week, month or list view
  (a list at phone width) with free and full slots, a business time zone, a click to create, and
  drag or keyboard moves and resizes when the caller may. `TreeView` and `TreeSelect` take
  `countField` for a number per node and `searchKeepsAncestors` for search results shown under
  their ancestors. No new dependency.

- **karni.mail:** a part declares each email with `register_kind` (title, audience, merge
  fields, whether it can be switched off) in its `messages.py`, and `kinds()` lists them.
  `KARNI_MAIL_SOURCE` names where a business's changes are kept (`template`, `enabled`,
  `sender`): an edited email wins over the files and renders with a restricted engine, the
  declared merge fields only, as plain values, and no tag that loads code or another
  template. The account emails (sign-in code, password reset, email checks) go through it
  as `accounts.*` kinds that are never switched off.

- **karni-commerce:** invoices numbered when an order is paid (`KARNI_COMMERCE_FIRST_INVOICE`),
  with a printable invoice and packing slip (`GET /api/orders/document/`), as PDF through
  karni-reports when it is installed; abandoned carts (`GET /api/carts/abandoned/`, a cart's
  `touched_at` and `email`); sales reports by date, item and coupon with CSV
  (`GET /api/orders/reports/`, a registry a selling app adds to, `karni_commerce.order:report`);
  a quote for an order placed by hand (`POST /api/orders/manual/quote/`); the Checkout
  settings (guest checkout, the terms, invoices, staff emails, when a cart is abandoned);
  settings and emails a business edits behind `karni_commerce.preferences_seam`
  (`/api/preferences/`, the family preferences contract's names and shape) and
  `/api/email-templates/`. A fulfilment entry may carry a link. Every order email is
  declared with its merge fields and comes from the sender in the details.

- **karni-storage:** `serve(name)` hands out a protected file to code that checked access
  itself.

- **@karni/ui:** `SettingsPage` (the details, a tab per settings section, every email with
  its switch) and `EmailTemplateEditor` (subject, text, merge fields, preview, back to the
  default).

- **@karni/commerce-ui:** `ReportsPage`, `AbandonedCartsPage`, `OrderDocumentPage`, invoice
  and download links on the order pages, a coupon and a shipping method with the totals on
  `NewOrderPage`, checkout's guest and terms options, `useBusiness`, and `Money` in the
  business's currency display. `CommercePaths` gains `invoice` and `packingSlip`.

- **Shop recipe:** settings without code (details, checkout, stock and catalogue, every
  email's text), digital products delivered by a signed link with a download limit, reports
  by date, item, category, coupon and stock with CSV, invoices and packing slips, abandoned
  carts, and the shop's name and address from Settings. A product with variations reads its
  stock from them everywhere, and a different figure for it is refused. The demo seeds 26
  orders, its reviews meet karni.yaml's count, two printable files and three carts left
  behind.
- **Demo mode.** `karni.demo` (experimental, in core because it has no service and no
  memory cost) is the rules of a public demo as settings. `KARNI_DEMO_ACCOUNTS` lists one
  demo account per role, each with a label and a sentence about what it can do. Only those
  accounts write, and none can change its own password, email or roles or delete itself,
  while sign-in, refresh, sign-out and accepting the terms stay open. The data goes back to
  `karni seed` with a fixed seed at boot when old and every `KARNI_DEMO_RESET_HOURS` hours,
  by one worker under a lock, safe on SQLite. `manage.py karni_demo_boot` migrates, then
  seeds or resets, and `GET /api/demo/` lists the accounts for `DemoNotice`,
  `DemoSignInPrompt` and `useDemo` in `@karni/ui`. Escape hatches: `KARNI_DEMO_OPEN_PATHS`,
  `KARNI_DEMO_LOCKED_PATHS`, `KARNI_DEMO_WRITE_RULE`, `KARNI_DEMO_SEEDER`,
  `KARNI_DEMO_KEEP_APPS`. New codes `karni.E950` to `E954`. `examples/shop-demo` lost its
  own `demo/` app and uses this (two demo accounts now, a staff and a customer), with the
  same `render.yaml` variables. It needs `karni>=0.6.0` and `@karni/ui` 0.6.0, so the live
  demo stays as it is until the release and a redeploy.
  [docs/demo-mode.md](docs/demo-mode.md) lists every setting and how to move from a copied
  `demo/` app. No public name was renamed.
- **Added (experimental): the family rules, `part-imports-part`, `part-role-prefix` and `part-route` (K315).**
  `karni check` fails a part that imports another part or names its app label (a model string, a
  permission, a URL name, a template tag, a migration dependency, a frontend import), a part after the
  first with a role that is not `<prefix>-<role>`, and a part whose base route is a family page's or
  another app's or whose generated page is routed outside it. They read `.karni/recipes/` and
  karni.yaml, so a project without parts is unaffected, and they check the built project, not only
  the merge. The contracts are not parts and stay allowed. The allow marker also takes `//`.
  See [the family](docs/family.md).
- **Changed (experimental): the shop is a part of the family.** Its karni.yaml has
  `app.currency` and money fields without a code (payments' currency follows), no family page in
  `pages`, its storefront at `/shop` and `/shop/catalogue` and its back office's own screens under
  `/shop` (`/shop/products`, `/shop/customers`, `/shop/reports` and the others). The cart, checkout
  and orders stay at `/cart`, `/checkout` and `/orders` (karni-commerce's), the account, sign-in and
  Settings at `/account`, `/signin` and `/settings` (Karni's). recipe.toml has `version` and
  `requires` (payments, commerce, storage, people, events, timeline, preferences), and the shop
  declares the connection `shop.parcel_timeline`. `frontend/src/shop/index.ts` is registered from
  `parts.ts`. The shop joins the family pairs. See [the shop recipe](docs/recipes/shop.md).
- **Changed (experimental): karni-commerce's settings are the preferences contract's.** The seam
  `karni_commerce.preferences_seam`, the `Setting` model (migration `0005_drop_setting`) and
  commerce's `/api/preferences/` are gone: commerce and the shop read `karni.preferences`, whose
  API serves the Settings page. `KARNI_MAIL_SOURCE` defaults to `karni_commerce.mail.MailSource`.
  `karni.preferences` lists every `karni.mail.register_kind` message on Settings, Emails (with who
  gets it, and refusing to switch off one that is not switchable, `E323`), and its details have a
  tax number (migration `0002_details_tax_number`). `karni.mail.DefaultSource` reads the switches
  and the sender from `karni.preferences` while it is installed. The build locks the details'
  currency to `app.currency` (`KARNI_PREFERENCES_LOCKED`). @karni/ui's `SettingsPage` reads the
  contract: one Emails tab with the switches and the editor, a Connections tab and the logo.
- **Added (experimental): a code page under an app's route, and family pages in a menu.**
  `pages` takes `shop.reports: code` for the page at `/shop/reports`, and `navigation` may name a
  family page the project's modules and contracts provide (`orders` with commerce, `settings` with
  preferences) without listing it in `pages`. The merge carries `dashboard` tiles, a required module
  brings the modules its manifest requires, and `app.currency` answers the payments currency.
- **Fixed: the email editor's preview shows real values.** It renders with the business's details
  and the latest record the email would be about (the last paid order, the last parcel sent), or
  the values the email declares while there is none, never `[business.name]`
  (`karni.mail.sample_context`, `register_kind(sample=..., samples=...)`).
- **Fixed: the shop's sales by category count a sale once.** A product in a category and in one
  inside it counted twice in the parent's row, and a product in two trees twice in the totals. Each
  row now counts a sale once, the totals count each sale once, and the report says that a
  category's row includes the categories in it (the Includes column names them).
- **Fixed: seeding gives the same rows whatever other parts a project holds.** Each model now
  draws from its own random stream (the seed and its label), a nullable relation to a model the run
  does not seed stays empty (a demo booking no longer points at a payment the shop's checkout
  made), and `SeedContext.pool(model)` gives the rows a run seeded, so a seeder reads the users it
  seeded and not the demo logins another part adds during the run. A seed gives other rows than
  before this change, and the same rows on every run.
- **Fixed (experimental): `karni plan` reads a project of parts as it was built.** `manage.py
  karni_facts` names the core contracts installed (`contracts`), so the export has
  `features.people` and the others and keeps a role's grants on their models
  (`people.*:merge`, `preferences.*:change`). In a project of parts, a family page (`/cart`,
  `/settings`) is not a page of karni.yaml, and a page of the project's own under an app's route
  is its code page. karni-commerce no longer offers itself for every karni.yaml that says
  "orders".
- **Added (experimental): commerce sells for every part of the family.** Every order names its
  person (`Order.person`, `karni.people.resolve` at checkout and for an order placed by hand or by
  an app, migration `0006_order_person` gives earlier orders theirs from their email, `karni.COM001`
  while people is not installed, and listing `commerce` in karni.yaml turns people on). Commerce
  gives the person facts `orders`, `total_spent`, `last_order` and `first_order`, and erases a
  person's name, email, addresses and note from their orders on request. An order may be paid by
  a deposit first (`Sellable.allows_deposit` and `deposit`, `Order.deposit`, migration
  `0007_order_deposit`, `pay: "deposit"` at checkout and on an order placed by hand): the deposit
  makes it `part_paid` and takes its lines, the buyer gets the balance link
  (`commerce.balance_due`, `POST /api/orders/{id}/balance-link/`) and pays the rest from the
  order's page, and a part-paid order may be cancelled. A sellable may hold for less than the
  project's hold (`Sellable.hold_minutes`, the shortest hold of an order's lines wins, `COM003` below
  one minute). An order whose total is zero is paid when it is placed, whatever it sells.
  `karni_commerce.testing.assert_sellable` checks a part's adapter on the order path (`COM002`),
  and the shop's products run it. The order moves are family events (`commerce.order.placed`,
  `paid`, `part_paid`, `cancelled`, `refunded` and `commerce.invoice.issued`) and entries on the
  buyer's timeline, the shop's parcel entries too. `GET /api/orders/kinds/` lists the kinds sold
  (`Sellable.label`). A refund the policy allows nothing of says so.
- **Changed (experimental): the staff's customers are the project's people.**
  `GET /api/orders/customers/` lists the people who bought, with commerce's facts, and
  `GET /api/orders/customer/` takes `?person=<id>` beside `?email=`. `KARNI_COMMERCE_CUSTOMERS`
  and `karni_commerce.customers`, added earlier in this release, are gone: a project that keeps its
  customers elsewhere overrides the two viewset actions.
- **Added (experimental): @karni/commerce-ui's order panels serve any part.** A panel names the
  kinds of line it is about (`kinds`) and gets those lines, `registerBuyerOrderPanel` adds one to
  the buyer's order page, and `panelRegistry()` makes one for a page of your own. `PayChoice`
  offers the deposit at checkout and on `NewOrderPage`, which takes every kind the project sells
  with a kind filter (the shop's page no longer limits it to products). The buyer's order page
  asks for the deposit or the balance, and the staff's shows them and sends the balance link.
- **Added (experimental): notifications, the `karni.notify` contract.** Each part declares its
  message kinds in its `messages.py` with `karni.mail.register_kind`, now with `channels=`
  (`"email"`, `"inbox"` or both, `E445` for another) and `replace=False` for a default a part's
  own declaration wins over. `notify.send(kind, to=..., context=...)` sends a declared kind
  (`E440` for one nobody declared) to users, people, addresses or the holders of a role
  (`notify.holders`, `E443` for anything else):
  one email to each address that wants it, and a `Notification` in the inbox of each recipient
  with an account (an address reaches an account once that account verified the email). The
  inbox API: `GET /api/inbox/` (filters, pages, `E444`), `inbox/unread/`,
  `inbox/<id>/read/` and `unread/`, `inbox/read-all/`, with notifications kept
  `KARNI_NOTIFY_RETENTION_DAYS` (180) and pruned daily. A person turns a switchable kind off for
  themselves per channel (`GET` and `PATCH /api/inbox/choices/`, `E441`). A marketing kind
  (`transactional=False`) carries a signed unsubscribe link and the `List-Unsubscribe` one-click
  headers, and an address that left it gets no more of it from any part
  (`/api/notify/unsubscribe/`, a GET never unsubscribes, `E442` for a token this project did not
  sign). The sender and the reply-to come from the business's details. `notify.on_event` sends a
  kind when a family event is published, once per event. `karni.notify.source.NotifySource` is
  the default `KARNI_MAIL_SOURCE`: `send_templated(..., kind=...)` keeps its call and gains the
  switches, the unsubscribes, the edited text and the inbox, and a kind nobody declared still goes
  by email only. Each move's email (`moves.<state>.notify`) is a kind with merge fields, so a
  business edits it and it goes to the inbox too (`KARNI_NOTIFY_MOVE_CHANNELS`). `features.notify`
  in karni.yaml and `requires = ["notify>=1"]` in recipe.toml install it, and a role may grant
  `notify.emailtemplate`. `karni.W440` warns about a kind on channels the project does not send
  on. See docs/notify.md.
- **Changed (experimental): the emails a business edits live in `karni.notify`.** karni-commerce's
  `EmailTemplate`, its `/api/email-templates/` viewset and `karni_commerce.email_templates` moved
  to `karni.notify` (`notify.EmailTemplate`, `karni.notify.editor`), with the same API shape, so
  the `EmailTemplateEditor` works as before. Commerce's migration 0008 copies every edit with its
  dates and authors (`karni.notify.adopt`), and stops with `E446` when edits exist and the contract
  is not installed. Editing needs `notify.emailtemplate:change`. `karni_commerce.mail.MailSource`
  is now an alias of `NotifySource`, and commerce's settings fragment no longer sets
  `KARNI_MAIL_SOURCE`. The shop requires `notify>=1` and its `shop-manager` edits the emails. See
  docs/migrations/0.5.md.
- **Changed (experimental): commerce's emails land in the inbox too.** With `karni.notify`
  installed, each kind karni-commerce declares (`commerce.order_paid`, `new_order`,
  `order_cancelled`, `order_refunded`, `order_note`, `payment_request` and `balance_due`) goes to
  the email and to the inbox of the account that verified the address
  (`karni_commerce.messages.CHANNELS`): the buyer's confirmation and balance to pay, and the
  staff's new order. A person turns either off for themselves, and `KARNI_NOTIFY_CHANNELS =
  ["email"]` keeps the inbox out.
- **Added (experimental): karni-game, the server side of a game.** A new module (`pip install
  karni-game && karni add game`, `path("api/game/", include("karni_game.urls"))`) for any game a
  project hosts: a player on the people contract (a guest with a token the server issues, upgraded
  to an account with `POST upgrade/`, which merges the guest's person and keeps their saves,
  scores, balances, items, progress and streak), versioned cloud saves with a server version
  counter (409 with the server's copy on a stale write), a size limit and save migrations per
  game, leaderboards per game with all-time, daily and weekly periods on the game's clock,
  plausible ranges, runs kept for review, run checks and flagged runs staff accept or reject, a
  `played_at` trusted inside `KARNI_GAME_PLAYED_AT_WINDOW` for a score played offline, a
  soft-currency wallet with a ledger (a row lock and a conditional update, never below 0, capped),
  rewards declared on the server (daily, mission, achievement, match, staff, and ad, verified by
  the portal's signed callback by default or client-claimed with a low cap), cosmetics and a shop,
  real-money items as the karni-commerce kind `game_item` when it is installed, daily content (a
  daily seed per game, streaks with a grace rule, a daily board), achievements and missions from
  the counters a game reports, remote config and feature flags in one boot call, analytics checked
  against the game's schema and published as `game.analytics.tracked`, rate limits and retry keys
  (`intent`) on every write (a guest's issue and an analytics batch included), portal builds on
  other origins with tokens only (`KARNI_GAME_CORS_ORIGINS`, never cookies), the admin and the
  roles `game-manager` and `game-moderator`, and a contract for a realtime server of the project's
  own (an HS256 player token, a signed results report). The HTTP contract is docs/game-api.md, the
  guide docs/game.md. Codes `GAME001` to `GAME038`.
- **Added (experimental): `karni new --kind game`.** A project with karni-game wired, a `games`
  app for the game's server hooks, the game declared in `content/game.yaml` (`karni load`), a
  public `/game` page that hosts the game on `@karni/game` (the app's API client as its transport,
  the build's portal adapter), and `karniGame()` in the Vite config. The kind is recorded in
  pyproject.toml and stated by `karni context` and the agent files. A project made without it
  names neither karni-game nor `@karni/game`.
- **Added (experimental): `@karni/game`, the browser side of the game add-on**
  (`modules/karni-game/ui`). An ESM package with no runtime dependency, tree-shaken export by
  export. `createPortal` wraps a portal adapter (Poki, CrazyGames, GameDistribution, Y8, a no-op
  `noPortal` and a `fakePortal` for development) with an init time limit, paired gameplay
  events, an interstitial cooldown, a reward only on the SDK's completed event and mute and
  pause events around each ad (`linkPortal`). `createLoop` (a dt clamp, a fixed step with a step
  cap, named pauses), `pauseOnHidden`, `createView` (a pixel-ratio cap lower on touch, a
  letterboxed virtual resolution), `createInput` (held, pressed and released per action, a
  first-gesture hook) with `createVirtualStick`, `createAudio` (master, music and effects, the
  player's, ad's and portal's mutes apart), `createStorage` and `createSave` (a probe with a
  memory fallback, versioned saves with migrations, a corrupt save kept aside), `createRng` and
  the date seeds. `createGameClient` speaks the karni-game API: a guest that works offline and
  upgrades to an account, save slots with a conflict rule, scores, boards, wallet, shop,
  rewards, daily content, achievements, config and analytics, through a queue with intents,
  and the same calls on the device with no server. `@karni/game/vite` (`karniGame()`: a
  relative base, the build's one adapter behind `virtual:karni-game/portal`, a dev flag, a
  single-file build), `@karni/game/build` and the `karni-game` command (per-portal packages from
  one portal table, checked for hosts, other portals' SDKs, debug hooks, secret-shaped tokens,
  size and ids in source, and zipped), Phaser, PixiJS and React Three Fiber adapters, and
  `@karni/game/smoke`, a browser smoke harness with a corrupt-storage boot. Block Hopper, an
  example game, is played in headless Chromium by CI. See docs/game-client.md.
- **Changed (experimental): `@karni/game` speaks karni-game's final contract.** A score carries
  `played_at` (sent again without it on `GAME036`), a guest is asked for with an intent kept
  until its answer (a lost answer never makes a second guest), an analytics batch carries its
  intent, `404 GAME037` is an empty slot (a 404 without a code keeps the device's copy), and
  `adReward(key, show)` plays an ad reward by its `trust` (claimed after the ad, or its intent
  handed to the portal's callback). A portal build names the game API with
  `KARNI_GAME_API_URL` (or `karniGame({ apiUrl })`, `karni-game package --api-url`), reads it
  as `gameApiUrl` of `virtual:karni-game/portal` and calls it with tokens, and the package
  checks allow its host (`--allow-host` for another).
- **Changed (experimental): `karni new --kind game` writes a game you can play.** A small
  platformer as the project's own code in `frontend/src/game/` (its rules as plain functions
  replayed from a seed and an input log, the canvas on @karni/game's loop and input, the session
  that reports a finished run as a score, progress, a save and analytics, and the page's panels:
  the wallet and the shop, the daily check-in, the board and the achievements), a guest who keeps
  their progress by signing in with a code sent by email (`KARNI_EMAIL_OTP = True`, then
  `POST upgrade/`), and `frontend/portal/`, the same game alone for the game portals (`npm run
  game:package`, the game API from `KARNI_GAME_API_URL`, the portals' origins in
  `KARNI_GAME_CORS_ORIGINS`). The app keeps its own base (`karniGame({ relativeBase: false })`),
  where the relative base had broken its routes under `/app/`, and the page fits
  `karni/max-page-lines`, which `karni check` had failed on a new game project. Found by playing a
  new project end to end in a browser.
- **Docs: build games is a main feature.** README.md and the docs home list it next to the
  others (`karni new --kind game`, karni-game, @karni/game and the game API), the features
  page has a section for it, the kinds table in docs/public-site.md and `karni new --kind`'s
  help name the `game` kind, and `examples/hybrid-demo` is an app with a game inside it, with
  a CI job.
- **Fixed (experimental): @karni/game, found by playing a new game project end to end.** A
  press made in a frame that ran no fixed step reaches the next step (on a 120 Hz screen with a
  step of 1/60 every other tap was lost): the loop's `afterFrame`, Pixi's `afterTick` and
  `useEndInputFrame(input, fixed)` clear input edges only after a frame that ran a step
  (`FixedStep.lastSteps`). A device with no copy of a slot asks the save list first, so a new
  player's empty slot is never a 404 in the console. `signInGuest()` signed in, with no guest on
  the device, is the account's own player, where it made a stray guest for every member of an
  app. `karni-game package` reports a missing portal id in one line with exit code 1, and a fresh
  checkout type-checks before a build.
- **Added: `karni make deploy systemd-nginx`, a deploy without Docker.** It writes
  `deploy/`: `deploy.sh`, systemd units for gunicorn (and the Celery worker and beat,
  `--no-celery` leaves them out), an nginx vhost, the server's `env.example` and a README.
  Run on the server, `deploy.sh` copies the project into a new release under
  `<root>/releases/`, installs its dependencies into the release's own virtual
  environment, runs `karni_check --deploy`, `migrate` and `collectstatic`, switches
  `<root>/current` atomically, restarts the units and waits for `/readyz` on gunicorn's
  socket, then installs the vhost and reloads nginx only after `nginx -t` passes. When the
  test fails it puts the previous vhost back, or unhooks its own when there was none, and
  the other sites on the server keep working. It touches only its own paths, writes
  `<root>/shared/.env` once from `env.example` and never writes over it, keeps the newest
  `--keep` releases, and `--rollback` switches back to the newest earlier release that
  answered its health check (`--list` shows them). A run that fails stops with a message,
  and two runs at once are refused. New target, nothing changes for `compose`
  ([docs](docs/deploy.md#without-docker-systemd-and-nginx)).

- **Fixed: a karni-site menu follows its seed template, as the docs said.** A menu that
  `{% get_menu "header" seed="..." %}` made followed nothing after its first render, so a
  new link in the seed never appeared and a renamed view left an item that pointed nowhere
  (`SITE007`). Now, as an editable block follows its template's text, each item the seed
  made and nobody changed takes the seed's new text, target and place, an item whose link
  left the seed goes, and a new link becomes an item. An item someone changed in the admin,
  added or deleted stays as it is, and so does a menu made in the admin. Unchanged, a seed
  costs no query. A seed that stops rendering keeps the menu as stored.
  `KARNI_SITE_MENU_FOLLOW_SEED = False` seeds once as before, and
  `karni_site.menus.sync_menu()` follows a seed from code. karni-site's migration 0002 adds
  `Menu.seeded` and `MenuItem.seed_key`
  ([migration note](docs/migrations/0.6.md#seeded-menus-follow-their-seed)).

- **Added: `manage.py karni_site_seed`, a site's defaults stored in a deploy, not on a
  visit.** A page's first render was a visitor's request, which stored each new
  `{% editable %}` block, the menu its seed gives and the site's details, with a
  change-history entry for each (33 blocks on a page were 66 inserts). The command renders
  every page once, as `karni check --seo` finds them, stores what the templates give and
  follows what changed, and fails with `SITE024` when a page answers a server error
  (`--keep-going` reports them). It seeds whatever `KARNI_SITE_SEED_ON_RENDER` says, so a
  site that turns that off writes nothing on a visit. The release step of `karni make deploy
  compose` and `deploy.sh` of `karni make deploy systemd-nginx` run it in a project with
  karni-site. Storing a template's default now leaves no change-history entry, on a visit
  as in a deploy, through the new `karni.audit.capture.unrecorded(reason)`: an edit by a
  person is recorded as before. A new block's place no longer costs a count query
  ([migration note](docs/migrations/0.6.md#a-sites-defaults-are-stored-in-the-deploy-and-leave-no-history)).

- **Fixed: a site closed to search engines says so on every page, not in robots.txt alone.**
  With `KARNI_SITE_ALLOW_INDEXING` off (or outside `DJANGO_ENV=prod` by default), only
  robots.txt changed, and a proxy such as a CDN can put its own `Allow: /` in front of that
  file. Every response Django sends now carries `X-Robots-Tag: noindex, nofollow`, added by
  karni-site's redirect middleware (already in every site's `MIDDLEWARE`, and a view's own
  header is kept), and `{% karni_seo %}` writes `<meta name="robots" content="noindex,
  nofollow">`. The new `KARNI_SITE_ROBOTS_TAG` holds the directives, `""` sends neither.
  `karni check --seo` checks the pages as an open site serves them, so a development copy
  is judged as production will be
  ([migration note](docs/migrations/0.6.md#a-closed-site-says-noindex-on-every-page)).

- **Fixed: karni-site's deployment settings are read from the environment.**
  `KARNI_SITE_URL`, `KARNI_SITE_ALLOW_INDEXING`, `KARNI_SITE_QUEUE_RENDITIONS`,
  `KARNI_SITE_SEED_ON_RENDER`, `KARNI_SITE_ROBOTS_TAG` and `KARNI_SITE_NOTIFY_FROM` were
  plain defaults, so a value in `.env` or `.env.prod` changed nothing. They are now read
  with django-environ, as Karni's own settings and the other modules' are, with the same
  defaults, and settings.py still wins. docs/settings.md names each variable. The
  production examples both `karni make deploy` targets write list them for a project with
  karni-site, with `KARNI_SITE_URL` set to the domain.

- **Added: `KARNI_SINGLE_PROCESS`, one switch for a small server without Redis or Celery.**
  Running without them took `KARNI_CACHE=locmem`, `KARNI_SITE_QUEUE_RENDITIONS=False` and a
  single worker, and `karni check --deploy` still failed on `karni.W501`, while `/readyz`
  failed on the broker and a queued task tried to reach one. With
  `KARNI_SINGLE_PROCESS=True` (in the environment, or in settings.py above
  `karni_settings()`: it is read during the call), the cache defaults to `locmem`, Celery
  tasks run in the process (`CELERY_TASK_ALWAYS_EAGER`, broker `memory://`), `/readyz` and
  `/health/ready/` leave the broker and the worker out, and `karni.W501` is quiet while
  `WEB_CONCURRENCY` is 1 (it names the variable when it is more). Each default applies only
  where the project has no value of its own. Image copies keep working, made in the
  process. `karni make deploy systemd-nginx --single-process` writes the switch, one
  gunicorn worker with threads and no worker or beat unit
  ([docs](docs/deploy.md#a-small-server-one-process)).

- **Added: `KARNI_STATIC_STORAGE`, fingerprinted static files.** Production used Django's
  plain `StaticFilesStorage`, so a file's name never changed and long caching was unsafe.
  `KARNI_STATIC_STORAGE=manifest` selects `karni.storage.static.ManifestStaticStorage`:
  `collectstatic` writes each file under a name that carries its content's hash and
  rewrites stylesheets' `url(...)` to them, and `{% static %}` names them in tags,
  attributes and `data-*` attributes alike. Unlike Django's manifest storage, a name the
  manifest does not hold gets its plain name and a warning instead of a failed page, and a
  `url(...)` to a missing file is kept as written instead of stopping `collectstatic`. The
  default stays `plain`. A new site project's production env examples (compose and
  systemd-nginx) set `manifest`, and the generated Caddyfile and nginx vhost let browsers
  keep fingerprinted names for a year and plain ones for an hour at most. An unknown value
  fails with `E510`
  ([docs](docs/deploy.md#14-static-and-media-files),
  [migration note](docs/migrations/0.6.md#static-files-under-fingerprinted-names)).

- **Added (experimental): `@pages`, the known pages of a view behind a capture.** A view
  such as `/topics/<slug:slug>/` with a small, fixed set of addresses and no model had no
  rows for sitemap.xml, so `karni check --seo` reported each linked page as left out
  (`SITE018`), and the page test needed each URL by hand. `@pages({"slug": "tides"}, ...)`
  from `karni_site.sitemaps`, or `@pages(lambda: [...])` built from the data the view reads,
  declares them: they join sitemap.xml's `pages` section (exclusions and the admin's hidden
  pages still apply), `karni check --seo` requests them, and `declared_pages()` gives them to
  the page test. A new site's `tests/test_pages.py` passes
  `[*PAGES, *declared_pages()]` to `assert_pages`, and `karni make view --path` with a
  capture says so. A declaration that is not an address of the view fails with `SITE019`
  ([docs](docs/public-site.md#pages-behind-a-capture-without-a-model-experimental)).

- **Added: `karni new --here`, and `karni doctor` without a staff app.** `karni new`
  always made a `<slug>/` folder. `--here` writes the project into the current folder,
  which must be empty but for version control and editor files (`.git`, `.DS_Store`,
  `.idea`, `.vscode`): a folder made for the project, or one cloned from an empty
  repository. A folder that holds anything else is refused with `C850`, and `--here` with
  `--output-dir` with `C106`. The next steps leave out the `cd`. `karni doctor` checked
  Node, npm and the `@karni/ui` manifest for `frontend/` in every project, so a site made
  with `--no-staff-app` was told to run `npm install`. Without `frontend/package.json` it
  now says those checks do not apply.
- **Added (experimental): the family screens.** @karni/ui gains the screens a project of parts
  shares: `FamilyLayout` (the storefront's frame for `area: "store"` routes, the back office with
  the app menu, the search box, the inbox bell and the account menu for the rest, the home and
  `area: "family"` routes per audience), `FamilyHome` (each staff role's tiles from every part,
  the public home a part registers with `registerPublicHome`, and an empty state that says what
  to install), `PeoplePage` and `PersonPage` (`/people`, `/people/<id>`: a column and a figure
  per person fact, a tab per part with `registerPersonTab`, addresses and organisations, Merge
  and Erase for who holds the explicit grants), `Timeline` (paging, a filter by kind,
  `registerTimelineKind`, the change history beside it), `InboxBell`, `InboxPage` and
  `EmailChoices`, `SearchPage` (results part by part, keyboard first), `MyAddresses`,
  `SignUpForm` (a "New account" tab on `SignInPage`), `registerFamily`, `useAudience`,
  `useBusiness` and `useSiteName`. `GlobalSearch` groups its hits by part and links to every
  result (`allResultsHref`). @karni/commerce-ui gains `registerLineRenderer` (a kind's lines on
  the cart, checkout and both order pages), `FamilyOrdersPage`, `FamilyOrderPage`,
  `PersonOrders` (the person page's Orders tab), `register()` and `registerCommercePaths`, and
  the staff's order page links the buyer to their person page.
- **Added (experimental): `karni build` writes the family pages, the layout and the home.** In a
  project of parts, `frontend/src/karni/` holds the sign-in, account, search, inbox, settings,
  people, cart, checkout and order pages whose provider the project holds, registered in
  `routes.tsx`'s Karni block, and one layout and one home. The scaffold's `layout.tsx` and
  `pages/home.tsx` become re-exports of them while they are what `karni new` wrote. `parts.ts`
  registers the family's sections and karni-commerce's before each part. The people list is
  "Customers" in a project whose only part sells. A part ships none of these: the shop recipe's
  thin page files, layout and home are gone, its storefront is the public home and its
  customers are `/people`. `customer` gets `people.address: own` with the people contract.
- **Added (experimental): named menus.** `KARNI_NAVIGATION` may be a mapping of named menus
  (`{"app": [...], "public": [...], "account": [...]}`), `GET /api/navigation/?menu=` answers one
  (a name the project does not declare answers no entries), `useNavigation({ menu })` reads one,
  and `karni check` compares every menu. `navigation:` in karni.yaml takes the same mapping, and
  `karni recipes add` merges menus menu by menu. The shop's storefront header is its `public`
  menu, and the CRM and booking recipes list their pages in the app menu.
- **Added (experimental): what the family screens need from the API.** `GET /api/search/` names
  each group's `part` and `part_label`, `GET /api/people/<id>/` answers `can` (`merge`, `erase`),
  and `GET /api/orders/?person=<id>` lists one person's orders.
- **Fixed (experimental): what the first look in a browser found in the shared screens.**
  `ResourceBoard` and `ResourceCalendar` keep their cards' hidden labels inside their scroll
  boxes, so the page never scrolls sideways, at any width. A
  calendar event without a name of its own is named by an expanded relation (a slot's resource),
  else by the resource in words, never by its key, its time gutter keeps "12:00 AM" on one line,
  and its period takes its own line on a narrow toolbar. The commerce pages: the checkout keeps
  the quantity beside a line a kind draws its own way, "Pay the balance (US$49.20)" has no
  stray spaces, and "Your orders" lines up in columns. The person detail with `can` is its own
  schema component (`PeoplePersonDetail`), karni-commerce's app reads "Commerce", and a merged
  menu never labels a part's group with a page's name (the booking part groups as "Bookings").
- **Fixed (experimental): a timeline entry shows money the project's way.** A `timeline=`
  option names its money fields (`"money": {"amount": "currency"}`), the entry's title and body
  read "$127.54", not "127.5400 usd", and `<Timeline>` draws it with the business's currency
  display. karni-payments, karni-commerce and the recipes declare their amounts.
  `timeline.skip_when(name, check)` leaves an event off the timeline: with karni-commerce, a
  payment for an order writes no entry of its own (the order's entry says it), and a payment
  with no order keeps its entry.
- **Added: family events without a worker in development.** With `DEBUG` on, or
  `KARNI_EVENTS_INLINE=true`, a published event is delivered right after the commit, in the
  process, so a timeline entry or an inbox message shows up with no Celery worker. Production
  keeps the outbox and the worker.
- **Fixed (experimental): a person's inbox switches list only what they can receive.**
  `karni.mail.register_kind(..., requires=)` says who can receive a kind (read like a menu
  entry's `requires`), `karni.notify.receives(user, kind)` answers it, and
  `GET /api/inbox/choices/` lists a customer no staff kinds. Commerce's new order and the shop's
  low stock are the staff's.
- **Fixed (experimental): `ResourceBoard` orders its columns the way the state machine flows.**
  From the initial state along the transitions, each state as far along as its longest way in,
  closed states last, the declared order of the choices only breaking ties.
- **Fixed (experimental): `ResourceCalendar` opens where the events are.** The day and week
  views open scrolled to the hour of the period's earliest event, else to `workdayStart` (new,
  default 8:00), once per period. An event that ends at midnight ends at the bottom of its day
  instead of drawing upside down, and one that crosses midnight shows on both days.
- **Fixed (experimental): what a staff check of the person page found.** The merge preview names
  the other record by its email too (a duplicate often has the same name), and a timeline entry
  gives no link to the page already shown (the person's own page after a merge).
- **Changed: one release, 0.6.0.** What was to be 0.5.2 ships with the family, commerce,
  notifications, the shared screens and the game add-on as 0.6.0: every Python and npm package
  is 0.6.0, the modules ask for `karni>=0.6,<0.7` and `@karni/ui` `^0.6.0`, a new project's
  `@karni/ui` range is `^0.6.0`, the changelog data is `karni/changelog/0.6.0.toml` with its
  two codemods under `upgrades/v0_6`, and the upgrade notes are docs/migrations/0.6.md.

## 0.5.1 (2026-11-12)

- **Fixed: `karni new` in a terminal stopped with an AssertionError at the project-kind
  question when Typer 0.29 was installed** (released 9 and 11 November 2026). Typer 0.29
  bundles its own click and refuses the separate click package's `Choice` in
  `typer.prompt`. karni checks the answer itself now, on every Typer version: an answer
  that is not a kind is asked again. Agents, scripts and `karni new --kind` never ask,
  and were not affected. karni-cli no longer imports click.
- **Fixed: the `docs/cli.md` generator failed on Typer 0.29** (`'TyperOption' object has
  no attribute 'type'`). It reads a parameter's type from click where there is one and
  from Typer's annotation otherwise, so the page is the same on Typer 0.27 and 0.29.
- **Licence.** `LICENSE` and its package copies name the copyright owner, Chandrabhan
  Shekhawat, Gigai Kripa Services; a `NOTICE` file carries the same line, and the npm
  packages name their author.
- **Dependencies.** @karni/ui's dependency group (marked 18.1.3 among them) and the
  development tools of the UI packages are updated.

## 0.5.0 (2026-11-07)

- **Documentation refresh.** A new README and docs home (the /new-app flow, the recipes and modules, a quickstart checked on a clean machine, one diagram), a [features page](docs/features.md) that `scripts/gen_reference.py` keeps complete, every package page on PyPI and npm in one shape, and the docs site in the look of the Karni page on gigaikripaservices.com.
- **Token benchmark: side-by-side report.** `report.py --data LABEL=PATH` (repeatable) shows plain Django and one Karni column per labelled data set, with medians and ranges per task, a total row, and the Karni commit, model, agent version and dates of each set.
- **Token benchmark: diff and lines written.** The diff size is measured against the run's start commit, so an agent that commits its own work is no longer measured as zero, and lines written count shell heredocs that write files, not only Write and Edit.
- **Token benchmark: interrupted runs.** A run cut short by a usage or rate limit, an API error or a kill is recorded as interrupted, left out of the statistics, run again by `--resume`, and a usage limit stops the batch; the report refuses to compare while a cell is short.
- **Speed budgets in CI (experimental).** `scripts/benchmark/speed.py` times what a
  person waits for: each recipe from scratch with `karni new --recipe` (and the
  build steps inside it), a second `karni build` with no spec change, `karni
  check` cold and cached, `karni spec validate`, `karni plan`, `karni plan
  --questions` and the `/new-app` fake-agent flow. A new `speed` CI job runs it
  and keeps the times as an artifact. A time above `baseline x calibration x 1.5
  + slack` fails the job (the baseline is `scripts/benchmark/speed-baseline.json`,
  recorded on one Mac), and a no-change rebuild has an absolute ceiling of 5
  seconds. See [docs/recipes](docs/recipes/index.md#how-fast-is-it).
- **Faster: `karni check` starts Django once instead of twice.** In a project with a
  `karni.yaml` it started `manage.py karni_check` and then `manage.py karni_facts`
  for the drift suggestion (SUG007). `karni_check` now hands the facts over in the
  suggestions file it already writes. The output is the same.
- **Fixed: every frontend locked minimatch 10.2.6** (GHSA-g3hv-75wg-m249, moderate: a
  denial of service through glob parts), through typescript-eslint and glob, which ESLint
  and the test tools load. @karni/ui, the module UIs, the examples and a new project's
  `frontend/package.json` override that range alone with minimatch ^11.0.5, so ESLint
  keeps its minimatch 3. `karni upgrade` reports `frontend-minimatch-override` for an
  earlier project, and a test checks every committed lockfile and every frontend.
  @karni/ui's Storybook also overrides glob 9.0.0 to 14.0.1 (GHSA-3g3m-2fjr-6pw4,
  moderate) with glob ^14.0.4: its stories and their generated prop tables are unchanged.
- **Fixed: the Dashboard's count tiles had a screen-reader name of their own** ("Draft:
  6. Open the list") that did not contain the visible text, which WCAG 2.5.3 refuses
  (axe: label-content-name-mismatch). Their name is now the visible label and number,
  then "Open the list".
- **Fixed: the eventhub and social-leads examples locked Zod 3.25.76 and an affected
  seroval** (GHSA-mrhx-c7xc-m3w5, high; GHSA-9wx9-5pv9-3349 and GHSA-f86p-h4j2-7qgj,
  moderate). They now pin what the scaffold pins: Zod `^4.6.6` with
  `@hookform/resolvers` `^5.2.0`, which @karni/ui's forms need with Zod 4, and
  seroval 1.7.10. Their locks also still held the 0.4.0 copy of @karni/ui. A test
  checks every committed lockfile for those versions. New projects already get Zod
  4.6.6, and `karni upgrade` reports `frontend-zod-4` for older ones.
- **Fixed: C851 named `karni make page <name> --kind blank`, which refused `blank`
  (C106).** `--kind blank` is the bare page `karni make page <name>` already writes
  without `--resource`, and it takes no `--resource`.
- **Fixed: a new project started with `__pycache__` folders.** `pip install`
  byte-compiles the template inside karni-cli and `karni new` copied those folders
  into the project, even with `PYTHONDONTWRITEBYTECODE=1`. `karni new` now removes
  every `__pycache__` folder and `*.pyc` file it copied.
- **Fixed: admin lists had no pagination, selection across pages or empty state of
  their own.** Every list shows 25 rows a page with a bottom bar (`Showing 1 to 25
  of 312 notes`, page links with gaps, a 25, 50 or 100 choice kept in the URL, an
  estimated count above `KARNI_ADMIN_COUNT_ESTIMATE_ABOVE` rows on PostgreSQL).
  `KARNI_ADMIN_PER_PAGE` and `AdminMeta.per_page` set the size. "Select all 312
  notes" works for delete, restore, edit and export, with the bulk edit limit
  message. A list with no order is newest updated first. Active filters show as
  chips with remove buttons and Clear all, a search shows its term and result
  count, and a search or filter with no rows says "No notes match these
  filters". The header row stays visible, the Actions heading sits over its
  buttons and a sortable column shows an arrow. See [admin](docs/admin.md#the-list-of-a-model).
- **Fixed: the admin showed "Categorys", "Entrys" and "Log entrys".** A model
  without its own `verbose_name_plural` gets a correct English plural in the
  admin (no migration), and `karni make model` and `karni build` write
  `verbose_name_plural` when Django's would be wrong.
- **Fixed: a deleted row showed Edit and Restore.** The admin's list shows only
  Restore on a deleted row (View for a user who may only look), as
  [admin](docs/admin.md#the-list-of-a-model) says.
- **Fixed: axe reported the admin's many-to-many widget, help icons and blank
  table headings.** Karni's admin script names the select2 search box, gives the
  help icons a role and gives blank headings a hidden text.
- **Fixed: the admin help line showed developer notes.** It now comes only from
  `class Karni: help` (the spec's `help:`), never the model docstring.

- **Suggestions from code (experimental).** `karni check`, `karni doctor` and
  the new `karni suggest` end with a compact block of what Karni could do that
  the project does by hand, each with its file, line and the exact command or
  change, and never fail a run. Seven codes in a new `SUG` series
  (`karni explain SUG001`): a self-referencing foreign key named like a parent
  (use `TreeModel`), a text field that holds markdown (use `MarkdownField`),
  raw SQL opt-outs with `GROUP BY` (use the aggregate declaration), three
  models tagged to one tree (declare a taxonomy), an added module nothing uses
  (`karni remove <name>`), a module the spec or README describes that is not
  added (`karni add <name>`) and a project that drifted from `karni.yaml`
  (`karni build` or `karni spec export`). Silence one per line with
  `# karni: allow(<rule>): <reason>`, the form of the architecture rules, or
  all of them with `KARNI_SUGGESTIONS = False`. `karni suggest --json` has a
  versioned schema, [karni-suggestions.schema.json](docs/assets/karni-suggestions.schema.json),
  and the agent rule K004 tells agents to read them. `manage.py karni_check`
  gains `--no-suggestions` and `--suggestions-file`, and `manage.py
  karni_suggest` is new. See [suggestions](docs/enforcement.md#suggestions).

- **Medintel, the large-app reference.** `examples/medintel` is a
  medical-intelligence portal on synthetic data, built from `karni.yaml` with
  `karni build`: two trees, taxonomies, per-user grants on tree nodes,
  aggregates and saved charts, cross-model search, markdown fields, a menu
  from data, both sign-in methods with the terms gate, and import and export,
  in 486 lines of project code. Its tests and a CI job (`medintel`) run it,
  and the [friction log](docs/friction/medintel.md) lists what it had to work
  around. Two fixes came out of it: `karni seed --reset` now wipes a tree
  leaves first, and `assert_crud`'s list check follows the pages, so a seeded
  table no longer hides the new row.
- **Production email is set up, or the deploy check says so.** `karni_settings()`
  reads the mail server from `EMAIL_URL` (`smtp+tls://user:password@host:587`)
  and `DEFAULT_FROM_EMAIL` and `SERVER_EMAIL` from the environment, and
  `karni check --deploy` reports `karni.W520` while production mail goes to the
  console, locmem, dummy or file backend or comes from a localhost sender. A new
  project's `.env.prod.example` lists the email settings, and both env examples
  show `KARNI_PHONE_COUNTRY_CODE` with its format. See the
  [migration note](docs/migrations/0.5.md#production-email-email_url-and-karniw520).
- **`karni explain` explains settings.** `karni explain KARNI_SITE_HIGHLIGHT`
  prints a setting's description, default, environment variable and docs link,
  Karni's own and every module's, from the source
  [docs/settings.md](docs/settings.md) is generated from, which now lists each
  module's settings too, with an anchor per row.
- **Fixes from the second end-to-end test.** `karni import design --editable`
  makes the design's repeated address `site.address` and gives each page's
  first large picture `fetchpriority="high"`, and `{% image ... eager=True %}`
  (`eager=forloop.first` in a loop) loads a picture first. `karni design
  analyze` leaves an empty list's placeholder text to the page. `karni make
  form` keeps a control's `rows`, `min`, `max`, `step` and `pattern`
  (`{% karni_form attrs=... %}`), prints its tag again with `--tag`, puts the
  recipients in `.env.prod.example`, and writes an email that leaves out empty
  optional fields and links the admin with a full address (`admin_url`, from
  `KARNI_SITE_URL` or the request's origin, which queued tasks carry as
  `karni.tracing.get_origin()`). A `karni make` command that changes the API
  says how to accept the new snapshot. The scaffold's settings define
  `BASE_DIR`, the site's page test loads `content/site.json` with
  `karni.testing.load_content` (read from the project root), and `karni new`
  and the site-from-design procedure name `karni createsuperuser`. `karni
  check --seo` holds back the crawl's request logs, and `/sitemap.xml` reads
  each section once.
- **Fixes from the third end-to-end test.** `karni worker` on a Mac runs
  Celery's threads pool (`--pool` picks another), and the dev profile gives
  broker reads a 5 second timeout, so a stopping worker no longer hangs in
  "Warm shutdown" when Redis does not answer its last poll. `karni explain`
  explains karni-site's template tags (`karni explain image`) and the content
  map's keys (`karni explain map.items`), from the sources the tables in
  docs/public-site.md and docs/design-content.md are rendered from. `karni
  design analyze` makes a detail page's `<dl>` with the same terms on every
  page one typed field per term (`"term"` in the map). `karni import design
  --editable --map` seeds a menu of every detail page of a model as that
  model's rows, so a new row appears in it. The site-from-design procedure
  says how `{% karni_seo %}` finds a detail page's row. See the
  [migration notes](docs/migrations/0.5.md#the-development-worker-threads-on-a-mac-and-a-broker-timeout).
- **Karni sites say they run on Karni.** `{% karni_seo %}` writes
  `<meta name="generator" content="Karni">` on every public page, and the
  scaffold's `frontend/index.html` carries the same line, so tools that list
  a site's technologies can detect Karni. It names no version. A design's own
  generator tag is replaced. `KARNI_GENERATOR` changes the text, and `""`
  turns it off. See [docs/public-site.md](docs/public-site.md#seo-by-default).
- **A public site is ready for search engines by default.** karni-site's
  `{% karni_seo %}` in base.html writes each page's title, description,
  canonical link, `noindex`, Open Graph and Twitter tags and the site's
  JSON-LD (`Organization`, or `LocalBusiness` with address, phone, opening
  hours, logo and social profiles, `KARNI_SITE_SCHEMA_TYPE`), from the
  admin's entry for the page, then `seo` in the view's context, then the row
  the page is about (`class Karni: seo`), then the template's own tags, then
  the site's settings. `/sitemap.xml` lists the site's pages and the public
  rows of every model with a page (`class Karni: sitemap`, published flags,
  scopes and soft deletes honoured), and `/robots.txt` closes the site
  outside production (`DJANGO_ENV`, `KARNI_SITE_ALLOW_INDEXING`). `{% image
  obj.photo width=400 alt=... %}` writes `srcset`, `sizes`, `width`,
  `height` and lazy loading from WebP copies a Celery task makes next to
  each upload through the project's storage (`KARNI_SITE_IMAGE_WIDTHS`,
  `KARNI_SITE_IMAGE_QUALITY`, the upload cap `KARNI_SITE_IMAGE_MAX_SIZE`),
  and shows the original until they exist. Pillow is the `karni-site[images]`
  extra. `karni check --seo` (the new `karni.checks.seo` entry-point group)
  renders every page through the test client and reports SITE010 to SITE018:
  missing or shared titles and descriptions, images without alt, size or
  smaller copies, broken internal links and pages missing from the sitemap.
  `karni make site` and `karni add site` include `karni_site.urls`, `karni
  make site` writes `{% karni_seo %}` and the images extra, and `karni import
  design` puts the tag where the design's head tags were and gives the
  design's images their width and height and smaller WebP copies in a
  `srcset`. [docs/public-site.md](docs/public-site.md#seo-by-default).

- **A token benchmark harness (experimental), app-builder item A9.**
  `scripts/benchmarks/tokens/` measures the
  same three apps (booking with payments, a CRM with three roles and CSV import, a shop with
  orders and refunds) built by a coding agent with and without Karni: a contract and black-box
  acceptance tests per task, a reference solution built with Karni for each, two starting
  projects made by script, `run.py` for the runs (interleaved, a fresh folder and PostgreSQL
  database each, a time limit, the harness's own checks after the agent stops) and
  `report.py` for the median and spread per task and condition. The method, the commands, the
  limits and the raw data are in `docs/benchmarks/tokens.md`. No runs are published yet.
- **Five recipes, and `karni new --recipe` (experimental).** `shop`,
  `booking`, `crm`, `lms` and `marketplace` ship in karni-cli. Each is a
  `karni.yaml` that leaves no question open, with the modules and features
  that suit it and demo volumes, plus the little domain code a spec cannot
  express, with tests of its own: an order's total and checkout, a slot
  that never takes more bookings than its capacity, a deal pipeline, a
  course's completion for a student, a payout after a fee from a setting.
  `karni new "<Name>" --recipe <name>` renders the project, writes the
  recipe's spec with the project's name and runs `karni build`, which
  writes the recipe's files over its own stubs before it migrates, seeds
  with the recipe's seeders, runs the tests and `karni check`. Without an
  interpreter or a database for the project it stops after the spec and
  says to run `karni build`. A recipe's file replaces a stub only while it
  is exactly what build wrote, else the build stops with `C441` and writes
  nothing. `C420` now names the closest recipes, a recipe with a file where
  karni build writes its own code is `C421`, and `C440` refuses `--recipe`
  with `--design`, `--kind site` or `--no-staff-app`. `karni build` now
  writes the settings block before the apps, so the test of a `Granted()`
  entity acts as a role the spec declares. A new `recipes` CI job builds
  each recipe from scratch. [docs/recipes/index.md](docs/recipes/index.md).
- **A sixth recipe, `data-portal` (experimental).** Datasets and the
  indicators they publish by region and sector, in one recipe: Region and
  Sector as trees, Dataset tagged to both (taxonomies) with markdown fields,
  field groups and column sets, Indicator rows with an aggregate by year,
  region, continent, sector and dataset, search across datasets and
  indicators, related tabs, a dashboard page, the menu from the spec, import
  and export by natural key, response caching on the trees, and the
  karni-charts module with one saved chart in the seed. An analyst reads the
  datasets and indicators of the regions granted to them by per-user grants
  and the `tree:region` scope, staff read everything and an editor imports
  and edits. About 3,000 synthetic indicators come from the recipe's seeders.
  [docs/recipes/data-portal.md](docs/recipes/data-portal.md).
- **Fixes found building it.** With `KARNI_USER_GRANTS` on, a user grant
  written after a cached list was not seen until the entry expired, because
  the cache key holds the caller and not the caller's grants: every cached
  response now reads the grant table's version token while the feature is
  on. And `karni spec validate` refuses `region__parent` in an aggregate
  with `C500` on a tree entity, though the aggregation docs name it: a tree
  entity's `parent` (and `position` on an ordered tree) is known now.
- **The /new-app flow (experimental): from a one-line request to a running
  app.** A new procedure, `new-app`, takes an agent through the flow: a
  recipe or the blank start (`karni recipes list --match`), the questions
  of `karni plan --questions` and only those, `karni spec answer`, `karni
  plan`, `karni build`, then only the domain logic that is left, in the
  project's own files. `karni rules sync` renders it into AGENTS.md, where
  `/new-app <the request>` asks the agent for the procedure. A new rule, `K311`, says never to hand-write what
  karni.yaml can express (`karni rules` grows by 19 tokens, to 603). The
  welcome page's first prompt and the last lines of `karni new` are now
  this flow: describe the app in one line, then `/new-app`. Run `karni
  rules sync` in an existing project for the new command and rule.
  [docs/agents.md](docs/agents.md#agents-the-new-app-flow).
- **Recipes (experimental): `karni recipes list [--match "<request>"]` and
  `karni recipes show <name>`.** A recipe is a folder with a `karni.yaml`, a
  `recipe.toml` (name, title, purpose, `use_when`, `usually_changed`) and
  optional files of its own. Karni's live in karni-cli, and others join
  through the `karni.recipes` entry point group. `--match` ranks them by
  plain word overlap with the request (2 for a `use_when` word, 1 for a
  purpose word), with no language model, and when none scores 2 it names
  the blank start: a karni.yaml with the version and the app's name. Five
  recipes ship with it (above). `--json` follows the published
  `docs/assets/karni-recipes.schema.json`, `recipe.toml` follows
  `docs/assets/karni-recipe.schema.json`, and `C420` and `C421` are new.
  [docs/app-spec.md](docs/app-spec.md#recipes).
- **MCP tools for the flow (experimental).** `karni mcp` adds `recipes`,
  `spec_validate`, `questions`, `answer`, `plan`, `build` and `modules`,
  each returning the JSON its command prints, as published in
  `docs/assets/karni-mcp.schema.json`. `build` never forces or adopts a
  Karni-owned file edited by hand: it returns `C273` with the three ways
  on, for the user to choose. [docs/app-spec.md](docs/app-spec.md#mcp-tools).

- **Search across models (experimental): `class Karni: search` and
  `GET /api/search/`.** A model opts in with `search = {"fields": [...],
  "title": ..., "subtitle": ..., "weight": ...}`. `GET
  /api/search/?q=&models=&limit=` searches every declared model through the
  queryset its routed viewset's list uses for the request, so a model or a
  row the caller cannot list never appears, in one query per model. The
  answer is grouped per resource, each hit with its `resource`, `id`,
  `title`, `subtitle` and `score`, so a client links it to its
  `ResourceDetail` page. PostgreSQL ranks by trigram similarity (`ILIKE` or
  pg_trgm's `%`, then `KARNI_GLOBAL_SEARCH_THRESHOLD`), SQLite matches by
  `icontains`, and the weight orders models against each other. A query
  under `KARNI_GLOBAL_SEARCH_MIN_LENGTH` answers no groups, and an unknown
  `?models=` name is 400 `E431`. Each searched field gets a
  `karni.fields.TrigramIndex` in `Meta.indexes`, so `makemigrations` and
  `karni build` write it, and `karni check` names a searched field without
  its index on PostgreSQL with the command that adds it (`W590`).
  `BaseViewSet.global_search_queryset` is the escape hatch. `E430` refuses a
  malformed declaration and `W591` warns about a declared model no viewset
  serves. The OpenAPI document carries the operation and `x-karni-search`,
  `karni types` exports `SearchResource` and a typed `useGlobalSearch`, and
  `@karni/ui` adds `GlobalSearch` (a Cmd or Ctrl+K command palette, the
  WAI-ARIA combobox pattern, role `global-search`, tokens
  `--karni-search-width` and `--karni-search-max-height`), `useGlobalSearch`
  and `<Layout search>`. In `karni.yaml` an entity takes `global_search:
  true` or `{fields, title, subtitle, weight}`, whose fields default to its
  `search` list (`C540` to `C542`), and `karni plan`, `karni build` and
  `karni spec export` follow it. Large-apps roadmap item 10.
  [docs/global-search.md](docs/global-search.md).

- **Wide models (experimental), large-apps item 12: `MarkdownField`, field
  groups and column sets.** `karni.fields.MarkdownField` is a `TextField`
  whose OpenAPI property says `format: markdown` (`karni.api.formats`: any
  model field with an `openapi_format` publishes one). `ResourceForm` edits
  it with Write and Preview tabs, `ResourceDetail` shows it formatted and
  sanitized through `MarkdownView`, `ResourceTable` leaves it out of its
  default columns, and it is searched like any text field. `class Karni:
  field_groups = {"Overview": [...], "Financials": [...]}` lays out
  `ResourceForm` and `ResourceDetail` as sections, or tabs with
  `field_group_layout = "tabs"` (a tab with a failing field is marked and
  opens when focus moves to it), and the admin's change form as fieldsets.
  The fields in no group come last, under Other. `column_sets = {"default":
  [...], "financial": [...]}` gives `ResourceTable` a column set menu whose
  choice is kept per user and table. The schema publishes both as
  `x-karni-field-groups` and `x-karni-column-sets` on the list operation,
  limited to the fields the requester may read. `karni check` refuses a
  malformed declaration, a group or set naming a field the model does not
  have and a field in two groups (`karni.E550` to `karni.E553`). A 120-field
  test model keeps a list page of 25 rows under 200,000 bytes and a detail
  under 8,000, and renders ResourceForm under 1,000 ms and ResourceDetail
  under 600 ms in the UI suite. New props: `fieldGroups` and `groupLayout`
  (ResourceForm, ResourceDetail), `columnSets`, `columnSet` and
  `onColumnSetChange` (ResourceTable). [docs/fields.md](docs/fields.md#markdownfield),
  [docs/ui.md](docs/ui.md#field-groups-and-column-sets-experimental).
- **The spec takes `markdown`, `groups` and `column_sets` (experimental).**
  `karni make model` and the spec take the field type `markdown` (no longer
  reserved, `C224`). `karni build` writes an entity's `groups` as
  `Karni.field_groups` in the Karni-owned model base instead of the admin's
  fieldsets, and the new entity key `column_sets` as `Karni.column_sets`
  (`C680` and `C681` refuse an unknown or repeated column and a set without
  columns or a snake_case name). `karni plan` shows both and treats a change
  between `text` and `markdown` as the same column. `karni spec export`
  reads them back. The published JSON Schema is regenerated.
- **`@karni/ui` reads a formatted string that may be blank.** drf-spectacular
  publishes a blank email, URL or markdown field as `oneOf [{format},
  {maxLength: 0}]`. The schema parser read it as kind `unknown` and the
  form had no input for it. It is now that string.

- **Page blocks beyond CRUD in `@karni/ui` (experimental), large-apps item
  11.** `DashboardGrid` and `DashboardCard` (a responsive grid of titled
  cards with spans, and loading, empty and error states), `ChartCard` (a
  card around `DataChart`), `DataTable` (rows a page computed: sorting, a
  sticky header and first column, CSV and XLSX export, and only the rows in
  view rendered past 100 rows, so 10,000 rows scroll smoothly),
  `ComparisonTable` (entities as columns, metrics as rows, the best value
  marked), `Accordion` (the WAI-ARIA accordion pattern) and `MarkdownView`
  (sanitized markdown). Each has a component role, stories in the axe suite
  and tests. MarkdownView loads its parser and sanitizer (`marked` and
  `DOMPurify`, new dependencies of `@karni/ui`) on first use, and DataTable
  loads its XLSX writer (written in Karni, no dependency) on the first
  export, so pages that do not use them pay nothing. `useResourceCounts`
  counts the rows of each resource for a chart. New tokens:
  `--karni-dashboard-gap`, `--karni-data-table-max-height` and
  `--karni-data-table-row-height`, which `karni ui detect` lists.
  [docs/ui.md](docs/ui.md#page-blocks-experimental).
- **Related tabs on ResourceDetail (experimental).** `related={["deals",
  "people"]}` shows a tab per reverse relation, each a ResourceTable
  filtered to the record. The OpenAPI schema publishes each model's reverse
  relations as `x-karni-related` on its list operation, with the list
  parameter that filters each one (`null` when its list has none), so the
  UI guesses nothing. [docs/api.md](docs/api.md).
- **The spec takes related tabs and dashboard pages (experimental).** A
  detail page written `{detail: {related: [Booking]}}` gets the tabs (`C560`
  to `C563` refuse a tab that names no entity, an entity with no fk to the
  page's, an ambiguous fk, or a tab listed twice), and a page of kind
  `dashboard` named anything but `home` is a DashboardGrid with a ChartCard
  of each entity's rows. `karni plan` shows both, `karni build` writes them,
  `karni spec export` reads them back, and `karni make page` takes `--kind
  dashboard` (with `--count`) and `--related`. The published JSON Schema is
  regenerated. [docs/app-spec.md](docs/app-spec.md#pages).
- **`karni/no-raw-elements` flags a raw `<details>` too**, and its messages
  name the page blocks: a `<table>` is a ResourceTable, a DataTable or a
  ComparisonTable, and a `<details>` an Accordion. `karni rules --check` and
  rule `K201` say the same. A page that writes a raw `<details>` fails the
  lint until it uses `Accordion` or carries a disable comment with a reason.

- **Tooling for large projects (experimental), large-apps item 14.**
  `karni context --summary` prints one line per app (its models, viewsets
  and pages, with their counts), `--app LABEL` one app in full (every model,
  the relations in and out, each viewset with its route and access, the
  roles, the pages) and `--model NAME` one model in depth (every field in
  the spec's words, the relations that point at it). `--max-tokens N` cuts
  the output at whole sections and names what was left out and the command
  that prints it. Without them the output is unchanged. `karni check` keeps
  the results of the file checks (the source rules and the duplication
  fingerprints, Karni's own included) in `.karni/local/check-cache.json`
  under each file's hash, and ESLint keeps its cache in
  `.karni/local/eslintcache`, so an unchanged file is not checked again. A
  cache from another Karni, Django or Python version or from other settings
  is ignored. `karni check --changed [REF]` checks only the files git
  reports as changed, while the whole-project checks still run, and
  `--no-cache` (or `KARNI_CHECK_CACHE = False`) turns the cache off. On the
  100-model benchmark project a cached `karni check` takes about half the
  time of a cold one. `karni seed --volume N` writes N rows per model with
  `bulk_create` in batches (`--batch-size`): relation targets first, foreign
  keys drawn from existing rows, one-to-one targets used once, a self
  relation pointing at earlier batches, many-to-many links in bulk, and the
  rows, time and rate per model in the report. It refuses a table holding
  rows no seed run left there (a ledger in `.karni/local/seeded.json`,
  `E473`) unless `--reset` or `--force`. A seed count at
  `KARNI_SEED_BULK_THRESHOLD` (default 1000) takes the bulk path in a plain
  run too, so `karni plan` shows a large `seed` count of karni.yaml with its
  expected time class and `karni build` seeds it in bulk. The scaling check
  takes its row counts from `KARNI_SCALING_ROWS` and, per viewset, from
  `query_scaling = Scaling(rows=(5, 500), seconds=0.3)`, whose `seconds` is a
  time budget at the large count: a failed budget (`E476`) names the
  endpoint, the rows, the time and the queries. On PostgreSQL `karni queries
  --explain` now runs `EXPLAIN ANALYZE` of every query inside the request's
  rolled-back transaction and flags each sequential scan on a table of
  `KARNI_EXPLAIN_SEQ_SCAN_ROWS` rows or more (`W611`) with the index that
  would serve it. On another database it keeps its plain `EXPLAIN` of the
  slowest statements and says so (`W610`). A new CI job times `karni check`,
  `karni context` and the tests on a 100-model project
  (`scripts/benchmark/large_project.py`) and fails above 1.5 times the
  baseline. New codes: E470, E471, E473, E475 to E477, W610, W611, C580 to
  C582. [docs/enforcement.md](docs/enforcement.md#the-check-cache),
  [docs/seeding.md](docs/seeding.md#volume-seeding),
  [docs/debugging/queries.md](docs/debugging/queries.md#query-plans-explain).

- **karni-reports (experimental): PDF reports of a row.** A new module,
  `karni add reports`, with `@karni/reports-ui`. A report is declared in
  `<app>/reports.py`: `@register` on a `Report` naming the model, the
  template (which extends the shipped base print template,
  `karni_reports/base.html`, with the page size, margins and header and
  footer blocks) and `get_context(obj)`. A Celery task renders the template
  to HTML, then to PDF with WeasyPrint, and stores the file through Django's
  storage. The file is cached by the report, the row, a template version
  (the template's sources, what it extends or includes, the page size and
  the renderer) and a data version (a hash of the context), so a changed row
  or template gives a new file and an unchanged one is served again without
  rendering. `POST /api/reports/<report>/<id>/` answers 200 with the
  download path when cached and 202 otherwise, `status/` follows it and
  `download/` streams the PDF. Each one retrieves the row through its
  model's own viewset first, so another user's row is a 404, and each is
  throttled per caller. While rendering, only `data:` URLs and static and
  media files are read, never the network. `manage.py karni_pregenerate`
  renders every row, given ids or only stale ones, in batches with counts
  and times. The admin lists the generated files with their status, size,
  data version and errors, with a Regenerate action. `karni check` fails for
  a report without a viewset (`REPORT004`) or a template (`REPORT010`).
  `KARNI_REPORTS_RENDERER = "fake"` renders in tests without system
  libraries. Codes `REPORT001` to `REPORT011`. In karni.yaml,
  `modules: {reports: {page_size: letter}}`: `karni plan --questions` asks
  the page size and `karni build` wires the module. WeasyPrint needs Pango,
  a system library (`libpango-1.0-0 libpangoft2-1.0-0`), which CI installs.
  [docs/modules.md](docs/modules.md#modules-in-this-repository).
- **Error codes may have a six-letter prefix.** The registry, `karni
  explain`, the failure briefs and the debug middleware accept `REPORT001`
  like `PAY001`.

- **karni-ai (experimental): structured extraction with a language model,
  always through the import preview.** A new optional module, `pip install
  "karni-ai[<provider>]"` and `karni add ai`, with
  `@karni/ai-ui`. `POST /api/ai/extract/` takes a resource (its router
  prefix) and one source: text, a URL or a PDF. A language model reads it
  into rows that follow the JSON Schema of the resource's own writable fields
  (its OpenAPI request component, for the caller's role), the answer is
  validated against that schema, and the rows go through Karni's import
  preview. The endpoint answers the proposed rows, a problem per field, the
  preview's counts and the import job's id. Nothing is written until the user
  confirms through the import's own commit. Only a user the resource's access
  lets create may call it, 30 times an hour each (throttle scope
  `ai.extract`). A URL is fetched only over http or https, to a public
  address (redirects checked the same way), within a size limit and a
  timeout. PDF text comes from pypdf. Providers: two hosted ones (SDK
  extras, see [AI extraction](docs/ai-extraction.md)) and a deterministic
  `test` provider. The provider, the model name
  and the key come from settings and the environment only, with no default
  model: `karni check` fails (`AI001` to `AI005`) until they are set. Every
  call is logged (`AICall`, read-only in the admin) with its tokens and a
  cost from `KARNI_AI_PRICES`, and optional monthly token budgets per user
  and per project refuse a call when spent (`AI013`, `AI014`). In karni.yaml,
  `modules: ai: {provider: ...}` is planned, asked by `karni plan
  --questions` and wired by `karni build`. `ExtractButton` and `useExtract`
  in `@karni/ai-ui` read a source into the preview and commit it.
  Karni core never imports the module. Codes `AI001` to `AI016`.
  [docs/ai-extraction.md](docs/ai-extraction.md).

- **karni-storage (experimental): protected files in S3 or an
  S3-compatible service.** A new module, `karni add storage`, with
  `@karni/storage-ui`. `ProtectedFileField` and `ProtectedImageField`
  (`file:protected` and `image:protected` in karni.yaml and `karni make
  model`) keep their files in a private bucket or, in development, in a
  directory no URL serves. The API gives each one as the row's download
  path, `<resource>/<id>/files/<field>/`, which retrieves the row through
  the model's own viewset first (another user's row, a soft-deleted row and
  a hidden field are a 404), then redirects to a signed URL that lives
  `KARNI_STORAGE_URL_EXPIRY` seconds, or streams the file on local storage.
  With `Accept: application/json` it answers a link that opens without
  credentials, for token auth. One setting, `KARNI_STORAGE_PROVIDER`
  (`aws`, `r2`, `minio`, `spaces`, `b2`, `gcs-interop`), gives core's S3
  backend the endpoint, region and addressing style, with the credentials
  in the environment. Direct uploads: `POST <resource>/files/<field>/upload/`
  answers a presigned POST with the field's size limit and content type (a
  presigned PUT where the service takes no POST policy), the browser sends
  the file to the bucket, and `POST .../confirm/` checks the object's
  existence, size and type before a row may point at it, through a token
  only that user may use for that field. The three endpoints are limited
  per caller under their own throttle scopes (`storage.download`,
  `storage.upload`, `storage.confirm`, rates in
  `KARNI_STORAGE_THROTTLE_RATES`) and answer 429 past the limit.
  Thumbnails of protected images are made by a Celery task with core's
  thumbnailer and served through the same path (`?size=small`). `karni check` fails for an unknown preset
  (`STORE001`), missing credentials (`STORE002`), a missing region, account
  id, endpoint or bucket (`STORE003`) and a missing URL include
  (`STORE004`). Codes `STORE001` to `STORE020`, and `C720` for a protected
  field without the module. `@karni/storage-ui` has `ProtectedFileInput` for
  `ResourceForm` (the upload with progress and the confirm),
  `ProtectedFileLink`, `ProtectedImage` and their hooks. In karni.yaml,
  `modules: {storage: {provider: r2}}`: `karni plan --questions` asks the
  provider, and `karni build` wires the module and places its URL include.
  [docs/storage.md](docs/storage.md).
- **`karni build` places a module's URL include.** When a build adds a
  module whose manifest names one (`wiring.urls`), the line goes at the
  `# karni:urls` marker of `config/urls.py`, so the code the build generates
  works at once. `karni add` still prints it, and `karni remove` takes it
  out.

- **Production proof (experimental): `/healthz` and `/readyz`, API versions
  and a deploy guide.** `/healthz` is liveness and `/readyz` is readiness over
  `KARNI_READYZ_CHECKS` (the database, the cache and the Celery broker,
  `check_broker`), each check bounded by `KARNI_HEALTH_TIMEOUT` seconds. A
  failure is 503 and `failing` names the check. The health views (these and
  `/health/`, `/health/ready/`) are never cached, open before the terms are
  accepted and left out of the request log while they answer below 400
  (`KARNI_LOG_QUIET_PATHS`). The scaffold mounts them with `*probe_urls`, its
  dev and production compose files ask `/readyz`, and Caddy forwards both. A
  project without them keeps asking `/health/` until you add the two lines
  (`karni make deploy compose` picks the URL from `config/urls.py`).
  `KARNI_API_VERSION=v1` mounts the API at `/api/v1/` through
  `karni.api.versions.api_urls()` (the scaffold uses it), `KARNI_API_UNVERSIONED`
  keeps, redirects (308) or removes `/api/`, and `KARNI_API_VERSIONS` marks a
  version deprecated, with a sunset date and migration notes: its responses
  carry `Deprecation`, `Sunset` and `Link` headers. Each version has its own
  OpenAPI document and Swagger UI, and `karni types` writes `types.ts` and
  `hooks.ts` for each into `frontend/src/api/<version>/`. `app.api_version` in
  `karni.yaml` is shown by `karni plan` and written by `karni build` as
  `KARNI_API_VERSION`. New codes: `E590`, `E591`, `W660`, `W661` and `C740`.
  The "Production stack (compose, smoke)" CI job now migrates, seeds, runs a
  smoke script that signs in, reads a list at `/api/` and `/api/v1/` and
  checks a deprecated version's headers, and a Playwright test that signs in
  to the built staff app and sees a ResourceTable page. The deploy guide gains
  the variables that matter, migrations on deploy, health checks, Celery and
  beat, static and media files, API versions and scaling. See
  [docs/deploy.md](docs/deploy.md) and [docs/api.md](docs/api.md#api-versions).
- **Clarifying questions (experimental): `karni plan --questions` and
  `karni spec answer`.** Before `karni build`, `karni plan --questions
  [--json] [--max N]` lists the few questions to ask the user, at most 5
  by default, decided by fixed rules over `karni.yaml` and the module
  manifests, never by a language model: an entity related to the user
  without `owner`, an entity without `access` (the `--access` presets that
  fit it), roles without a `default` for sign-ups, no `app.kind`, and each
  unanswered ask of a listed module or of a feature the spec turns on.
  The data model and access come first, then the kind and the modules,
  then the features, and the same spec always gives the same questions.
  Each has a stable id, one sentence, its options, a default and the key it
  sets. `karni spec answer <id> <value>` writes the answer into karni.yaml
  and keeps every other line, comments included. An unknown id (`C400`), a
  value the question does not take (`C401`) and an answer that cannot be
  written cleanly (`C402`) are refused. It reads only the spec, so it works
  before the project exists. `--json` follows the published
  `docs/assets/karni-questions.schema.json`. A new agent rule, `K310`,
  tells agents to ask only these questions before `karni build`.
  [docs/app-spec.md](docs/app-spec.md#questions).

- **Navigation from data (experimental): each user's menu, opened by the
  same grants as the API.** `KARNI_NAVIGATION` is a list of items and groups
  (`{"label", "route", "icon", "order", "requires"}`, a group with
  `children` and no route), or `"db"` for the `NavItem` tree (an
  `OrderedTreeModel`) of the new `karni.navigation` app, which a project adds
  to `INSTALLED_APPS` only for that source. An entry requires `public`,
  `authenticated` (the default) or a permission pattern as in `KARNI_ROLES`,
  read through `grants_for`: role grants and live per-user grants. `GET
  /api/navigation/` answers the requesting user's menu in order, a group
  whose entries are all hidden left out, in at most three queries (role
  grants, user grants, the rows), with the `Navigation` and `NavigationItem`
  schema components. The admin lists `NavItem` as a tree and has a *Menu
  preview* per user. `karni check` reports an item whose route no frontend
  page serves (`E533`, naming the closest route, from the `path:` entries of
  `KARNI_NAVIGATION_PAGES`) and a requirement that names no permission
  (`E534`), reading the database menu where the database answers (`W630`,
  `W631`). New codes `E530` to `E536`, `W630` and `W631`.
  [docs/navigation.md](docs/navigation.md).
- **@karni/ui: the menu from the server (experimental).** `<Layout
  navSource="server" pathname={pathname}>` renders `useNavigation()` (`GET
  /navigation/`, cached per signed-in user): groups collapse behind a button
  (Enter or Space) and open while they hold the current page, the current
  page is the exact route or the longest route the path is under, and icons
  come by name from `defaultNavIcons` or the `icons` prop. `navItems` takes
  groups (`LayoutNavGroup`) too, with a `NavGroup` slot, and
  `navigationEntries` converts the server's items on its own.
- **`karni.yaml`: `navigation` (experimental).** `navigation: true` is every
  page with a route of its own, in `pages` order, and a list gives the order
  and the groups (`- Catalog: [Product, Category]`), each page with optional
  `label`, `icon` and `requires`. Each page's requirement comes from its
  access. `karni build` writes `KARNI_NAVIGATION` in the settings block,
  `karni plan` shows it (`+ KARNI_NAVIGATION: Home /, Catalog (...)`), and
  `karni spec export` writes it back from the setting. New codes `C640` to
  `C642`. `manage.py karni_facts` reports `KARNI_NAVIGATION`.
  [docs/app-spec.md](docs/app-spec.md#navigation).
- **Tree models (experimental): a hierarchy is one declaration.**
  `class Region(TreeModel, BaseModel)` adds `parent` (a nullable foreign
  key to the model itself, `PROTECT`, `related_name="children"`), and
  `OrderedTreeModel` adds `position` for the order of siblings. Both work
  with `BaseModel` and `BigIntBaseModel`. `objects` is a `TreeManager`:
  `roots()`, `children(node)`, `ancestors(node)`, `descendants(nodes,
  include_self, max_depth)`, `subtree_ids(ids)` and `walk(...)`, each one
  recursive query that never loops on cyclic data (the `CYCLE` clause on
  PostgreSQL, a path of keys on SQLite). `save()`, `clean()` and
  `move_to(parent, position=None)` refuse a parent at or below the node
  (`E340`), and `move_to()` renumbers the old and new siblings of an
  ordered tree in the same transaction. A soft-deleted node hides its
  branch: `delete()` refuses a node with live children (`E341`, HTTP 409),
  and `delete_branch()` soft-deletes a whole branch in one statement.
  New codes `E340` to `E345`, system checks `E344` (the base listed before
  `TreeModel`) and `E345` (a redeclared `parent`).
  [docs/models.md](docs/models.md#tree-models).
- **Tree endpoints (experimental).** A `BaseViewSet` whose model is a tree
  model serves `tree/?root=&depth=` (nested and lazy: each node has
  `has_children`, and `children` is `null` where not loaded, bounded by
  `tree_max_depth` and `tree_max_nodes`), `<id>/children/` (paginated),
  `<id>/ancestors/` and `<id>/move/`, and its list takes `?parent=<id>`,
  `?parent=null` and `?descendants_of=<id>`. `DELETE ?branch=true` deletes a
  branch with write access to every node in it. Every walk follows the
  rows the requester may read, and the query counts do not grow with the
  tree. `Granted()` maps `move` to `change`. On an ordered tree `position`
  is read-only in the API. The OpenAPI document marks a tree model's schema
  and every relation to one with `x-karni-tree`.
- **The admin lists a tree model in tree order (experimental)**, each name
  indented by depth, with no declaration (`tree_changelist_max_rows`).
- **`karni check`'s new `hand-written-tree` rule (experimental) and agent
  rule `K312`.** A project model with a `parent` (or `parent_*`) foreign key
  to itself that is not a `TreeModel` fails the check. Inherit `TreeModel`
  first and drop the field, or opt out with `# karni: allow(hand-written-tree):
  <reason>`. `karni rules` lists 45 rules in 575 tokens.
- **`karni.yaml`: an entity takes `tree: true` (TreeModel) or `tree:
  ordered` (OrderedTreeModel) (experimental).** `karni spec validate`
  refuses a tree on an external entity, or a tree entity that declares
  `parent` or `position` (`C460`). `karni spec export` writes the key,
  `karni plan` shows it, and making an entity a tree or flat again, or
  dropping `ordered`, is a risky change. `karni build` lists `TreeModel` or
  `OrderedTreeModel` first in the model base. `manage.py karni_facts` gives
  each model's `tree` (`null`, `"tree"` or `"ordered"`) and leaves the tree's
  own fields out of `fields`. [docs/app-spec.md](docs/app-spec.md#trees).
- **`karni types` writes a `use<Name>Tree` hook** for each resource whose
  schema carries `x-karni-tree` (experimental).
- **@karni/ui: trees (experimental).** `TreeView` shows a tree resource
  with lazy branches, search and the WAI-ARIA tree keyboard pattern.
  `TreeSelect` picks one node or several, and `ResourceForm` uses it for
  every foreign key or many-to-many whose schema carries `x-karni-tree`.
  `TreeBreadcrumb` shows the path from the root, and `ResourceDetail` shows
  it above a tree resource's record (new `breadcrumb` prop and `Breadcrumb`
  slot). `useResourceTree`, `useResourceChildren`, `useResourceAncestors`
  and `useTreeMutations` wrap the endpoints, and the schema parser reads
  `x-karni-tree` into `ResourceSchema.tree` and `FieldDef.tree`. New
  component roles `tree-view`, `tree-select` and `tree-breadcrumb`, and the
  theme tokens `--karni-tree-indent` and `--karni-tree-max-height`.
- **Per-user grants (experimental): access given to one user, next to the
  role grants.** `UserGrant` in `karni.accounts` (migration `0009`) holds a
  permission pattern and a scope written as in `KARNI_ROLES`, `targets` (row
  ids for a `related:<key>` scope, in place of `user.<key>`), `expires_at`,
  `granted_by` and `reason`, with every change in the history. While
  `KARNI_USER_GRANTS` is on (default off), `grants_for` adds a user's live
  grants to their role grants, so `Granted()`, `Can`, `user.can`,
  `@requires`, the admin's row scope and imports answer with the union, for
  one more query per request however many checks it makes. Off, no grant row
  is read. `karni.accounts.grants` writes them (`grant`, `bulk_grant`,
  `change`, `expire`, `revoke`), refusing a bad pattern, scope or targets
  (`E360`, `E361`, `E362`), a grant the operator does not hold (`E363`) and
  a field `change()` does not set (`E365`),
  and `scope_targets(user, scope, permission=...)` gives the target ids a
  user's roles and user grants hold, with the grant behind each, for the
  tree scope and the menus to come. The admin edits a user's grants on their
  page and lists them all under *User grants* (with *Expire selected*), the
  effective permissions mark each source as a role or a user grant, and
  `api/auth/permissions/grants/` lists, adds, changes, revokes and
  bulk-grants them (`E364` once switched off). `karni why` and `karni
  why-empty` name the user grant that decided, with its id, reason and
  expiry. `features: user_grants: true` in `karni.yaml` turns it on through
  `karni plan` and `karni build`. `Grant` gains `targets` and `grant_id`,
  and `GrantSource` the user grant's fields, all defaulting to empty.
  [docs/accounts.md](docs/accounts.md#per-user-grants).
- **The tree scope (experimental): a grant on a node reaches every row under
  it.** `tree:<path>` is a new scope for `KARNI_ROLES`, user grants,
  `Granted()`, `Can`, `user.can` and the admin's row scope. `<path>` is the
  row's foreign key or many-to-many to a tree model, through relations when
  needed (`tree:region`, `tree:product__categories`). A user grant's targets
  are its nodes, and a role grant (or a user grant without targets) reaches
  the node in the user attribute named after the path's last step
  (`user.region`). No node gives no row, never every row. The rows compile
  to one subquery, the cycle-safe walk of the tree models started from every
  granted node at once, and the nodes are read once per request, so list,
  detail, custom actions, export, import relation lookups and the admin keep
  flat query counts. `karni.accounts.tree_scope` holds `resolve_path`,
  `subtree_rows`, `tree_rows`, `granted_targets`, `SubtreeKeys`, `tree_scope()`
  for a `Where`, `access_forest` and `explain_row`. `RolePermission.scope`
  takes `tree` (migration `0010`, choices and help texts only), `tree` joins
  `TARGETED_SCOPES`, a user who holds a node may grant a node below it, and
  the permission matrix offers `tree:<field>` for each relation to a tree
  model. A path that does not end at a tree model is `E490` at startup, and
  a role grant whose members have no such attribute is the warning `W620`.
  A tree resource serves `GET access/?permission=`: the requester's granted
  nodes, their ancestors and every other root, each flagged `granted`
  (`E491` for a bad pattern). `karni why` and `karni why-empty` name the
  grant and the node: "user grant 12 targets Europe, and this row's region
  Lyon is under it". In `karni.yaml` a role grant takes `tree:<path>`,
  checked against the spec's tree entities (`C620`), and `karni plan` and
  `karni build` carry it into `KARNI_ROLES`. `@karni/ui` adds
  `useResourceAccessForest`, and `TreeView` takes `access` to show the
  forest, granted nodes selectable and their ancestors greyed.
  [docs/accounts.md](docs/accounts.md#the-tree-scope).
- **Taxonomy tagging (experimental): one declaration tags a model to tree
  models.** `class Karni: taxonomies = {"region": "geo.Region"}` gives the
  model a many-to-many named after each key, added when the class is
  prepared so `makemigrations` writes it (a plain `ManyToManyField`, blank,
  `related_name="+"`, whose auto-created through table already holds the
  unique row and node pair and the node index the queries use), or adopts
  the many-to-many the model declares under that name. The list takes
  `?region=<id>,<id>` and `?region_descendants=true`, one subquery over the
  cycle-safe walk through the nodes the requester may read. `GET
  <resource>/facets/?taxonomy=region&rollup=true` counts the rows per node
  under the list's filters, search and access, rolled up to the ancestors
  with each row once, in two queries whatever the number of nodes
  (`facet_queryset()` is the escape hatch). A tree resource that a taxonomy
  points at serves `GET <id>/tagged/?descendants=true`: the rows tagged with
  the node per tagging model, each under its own access. The key is a
  `tree:<key>` scope path, imports and exports name tags by natural key with
  `|` between several, and the relation carries `x-karni-taxonomy` in the
  OpenAPI document. `karni.taxonomy` holds `taxonomies`, `tagging`,
  `tagged_rows`, `facet_counts` and `facets`, and `karni.tree.walk_sql`
  takes `origin=True`. New codes `E570` (a malformed declaration), `E571`
  and `E572` (`karni check`: a target that is not a tree, an adopted field
  that does not point at it) and `E573` (a bad parameter, 400).
  `manage.py karni_facts` gives each model's `taxonomies` and leaves a
  generated field out of `fields`. [docs/models.md](docs/models.md#taxonomies).
- **`karni.yaml`: an entity takes `taxonomies: {region: Region}`
  (experimental),** checked against the spec's tree entities (`C700` to
  `C703`). `karni plan` shows it and writes a migration when it changes (a
  taxonomy removed or pointed at another tree is risky), `karni build` writes
  `class Karni: taxonomies` into the model base, `karni spec export` reads it
  back, and a role grant's `tree:<path>` may follow a taxonomy key. The key is
  no longer reserved (`C224`). [docs/app-spec.md](docs/app-spec.md#taxonomies).
- **@karni/ui: `FacetPanel` and `ResourceTable`'s `facets` (experimental).**
  `FacetPanel` shows each node of a taxonomy with its count from `facets/`,
  nested by parent, with a checkbox per node. `<ResourceTable facets />`
  shows one per taxonomy, counted under the table's other filters and
  search, and choosing nodes filters the table to the rows tagged with them
  or below them, kept in the URL. `useResourceFacets` is the hook, and the
  parsed schema marks a taxonomy's field (`taxonomy`) and the `facets`
  operation. `ResourceForm` keeps editing the tags with `TreeSelect`.

- **Aggregations (experimental): grouped counts and sums under the list's
  filters and access.** A model declares what may be aggregated in `class
  Karni: aggregate` (`group_by`, `values`, `metrics`, `expressions`), or a
  viewset in `aggregation`, and `GET <resource>/aggregate/` takes
  `group_by` (a field, a relation path, an expression, or a date bucket
  `:year`, `:quarter`, `:month`), `metric` (count, sum, avg, min, max,
  distinct_count), `value`, `top` (the rest in "Other"), `stack` or
  `series`, and every list filter and `search`. Access applies first,
  through the list's queryset. It is one query, two with "Other". A field,
  metric or path that is not declared, or hidden from the requester, is a
  400 with its code (`E382` to `E387`), a resource without a declaration a
  404 (`E381`), and `karni check` checks the declarations (`E380`,
  `W570`). `karni.aggregation.TextNumber` reads numbers stored as text
  (`"$1.2B"`, `"450K"`) in SQL on PostgreSQL and SQLite. The OpenAPI
  document has the `AggregateResult` response, the parameters with the
  declared values as enums, and `x-karni-aggregate`. The query-scaling
  check measures the action, `KARNI_AGGREGATE_MAX_GROUPS` (default 1000)
  caps the groups, and `get_aggregation()` and `aggregate_queryset()` are
  the escape hatches. In `@karni/ui`, `useAggregate` fetches it and
  `DataChart` reads it through `aggregate`, with stacked bars (`stacked`),
  and `karni types` writes `use<Resource>Aggregate` with the declared
  groups as a union type. [docs/aggregations.md](docs/aggregations.md).
- **Saved charts: the karni-charts module (experimental).** `karni add
  charts` adds a `Chart` model edited in the admin: a source resource (any
  routed resource whose model declares an aggregation), the x axis (a group
  with a date bucket), the y axis (a metric and a value), an optional z axis
  (stacked or as series), `top`, `default_filters` and `allowed_filters`.
  Saving checks the axes against the source's declaration (`CHART001`,
  `CHART003`, `CHART004`), and the change form previews the data as the
  signed-in user. `GET /api/charts/<slug>/data/` returns the definition and
  the data, read through the source's own aggregate action as the viewer,
  so the access is the source's, and a viewer's filter the chart does not
  allow is a 400 (`CHART002`). `KARNI_CHARTS_READ` chooses who reads the
  definitions. `@karni/charts-ui` draws one with `<SavedChart chart="..."
  />` on `@karni/ui`'s `DataChart`. [docs/charts.md](docs/charts.md).
- **`aggregate:` in karni.yaml (experimental).** An entity's `aggregate:
  {group_by, values, metrics}` is validated against its fields and
  relations (`C500` a field or path it does not have, `C501` a metric,
  `C502` a date bucket), shown by `karni plan` (an option, no migration),
  written by `karni build` into `class Karni: aggregate` of the Karni-owned
  model base, and read back by `karni spec export` (an aggregate with
  expressions stays in code). `charts` is a module of the catalog, so
  `modules: {charts: {read: public}}` adds it. The published JSON Schema
  is regenerated, and `aggregate:` is no longer a reserved key (`C224`).
- **Rule K314 (agents): grouped counts and sums are `class Karni:
  aggregate` and the aggregate action, never a hand-written GROUP BY view.**
  `karni rules` lists 45 conventions in 576 tokens.

- **Response caching is stable** (large-apps item 9). Keys are
  `karni:api:r:<app_label.model>:<sha256>` over the viewset, the path, the
  query string normalised (sorted parameters, empty values dropped, the comma
  lists of `?expand=` and `__in` filters sorted), the API version, the
  language, the caller's access scope and the version tokens of every model
  read. Callers with the same roles share an entry when the read access
  depends on roles alone (`Public`, `Authenticated`, `HasRole`, grants scoped
  `all`), otherwise the entry is the user's own. `BaseViewSet.get_cache_scope`
  and `karni.api.caching.access_scope` decide it. Every write invalidates:
  signals for every model in every process, Karni's `update()`, `delete()`,
  `bulk_create()` and `bulk_update()` once per call, imports and content
  loads once per run (never for a dry run), the admin's bulk actions once per
  action (`invalidation_batch()`), and again when a transaction commits.
  `invalidate(Model)` now covers the model's details too. `X-Cache: HIT`,
  `MISS` or `BYPASS` on every cacheable response, and `X-Bypass-Cache: 1`
  for staff. `karni.E410` refuses a cached viewset that reads an external,
  unmanaged or other-database model without `Cache(ttl=...)` or
  `Uncached(...)`, and `karni.W580` warns about a per-process cache in
  production. `KARNI_API_CACHE_FLUSH = "03:30 Europe/Paris"` schedules a
  daily full flush through Celery beat (`karni-flush-api-cache`, `E411` for a
  bad value). `clear()` uses the backend's `delete_pattern` when it has one
  and replaces the version tokens otherwise, and the admin's *API cache*
  screen shows the setup and clears everything or one resource. The pytest
  plugin starts every test with an empty response cache. EventHub caches its
  venues. `X-Karni-Cache` is deprecated (removed in 1.0, with a warning once
  per process until `KARNI_API_CACHE_LEGACY_HEADER = False`).
  [docs/api.md](docs/api.md#response-caching),
  [migration note](docs/migrations/0.5.md#response-caching-is-stable).
- **karni.yaml takes `features: api_cache` and an entity's `cache:`.**
  `api_cache` takes `true`, `false` or `{ttl: <seconds>}` and sets
  `KARNI_API_CACHE` and `KARNI_API_CACHE_TTL` in the settings block (left
  out, the block sets nothing and the environment decides). An entity's
  `cache:` (seconds, or `false`) becomes `cache = Cache(ttl=...)` or
  `cache = Uncached(reason="spec")` in its Karni-owned viewset. `karni spec
  export` and `karni plan` read both back, and `manage.py karni_facts`
  reports each viewset's `cache` and the two settings. New codes: `C520` (an
  entity's `cache` is not valid) and `C521` (with `api_cache` on, an entity
  reads an external table or one on another database and has no `cache`).
  The `api_cache` feature manifest is `in_spec = true`.
- **`karni build` (experimental): the spec applied in one command,
  idempotently, without touching hand-written code.** `karni build
  [--spec karni.yaml] [--dry-run] [--allow-destructive] [--json] [--force]
  [--adopt <file>...]` computes `karni plan`, refuses risky changes without
  `--allow-destructive` (`C270`), a key type switch (`C272`) and a module
  removal (`C271`), checks that no Karni-owned file was edited by hand
  (`C273`), then runs `karni add` for new modules, writes the files,
  `manage.py karni_makemigrations`, migrate, seed (only the tables it
  created, only while empty), `karni types`, `karni test` and `karni check`.
  It stops at the first failure with its code (`C270` to `C285`), and the
  next run continues from there. A second run with no change writes
  nothing. Karni's code lives in files of its own (`<app>/karni/models.py`
  as abstract classes, `api.py` as viewset bases, `seeds.py`,
  `<app>/tests/karni/`, `frontend/src/pages/karni/`, and the `karni:spec`
  blocks of `config/settings.py` and `routes.tsx`), fingerprinted in
  `.karni/build.json`. The project's `models.py`, `viewsets.py` and
  `seeds.py` hold a subclass per entity, created once. `--force` keeps a
  `.orig` copy, and `--adopt` hands a file to the project. `--json` follows
  the published `docs/assets/karni-build.schema.json`.
  [docs/app-spec.md](docs/app-spec.md#karni-build).
- **`manage.py karni_makemigrations` (experimental).** Django's
  `makemigrations` without questions, with the renames written first as
  `RenameModel` and `RenameField` (so the data stays when the type changes
  too), and a required field added to an empty table without a one-off
  value.
- **`karni plan` marks what karni build manages.** Each change gains
  `managed` (and the summary `not_managed`): a change on a model, viewset
  or page the project wrote by hand is printed `(not managed)`. `access:
  code` now matches any access the project declares, the planned API tests
  are `<app>/tests/karni/test_<entity>.py` (none for an external entity or
  one on another database), and a module option at its default no longer
  shows as a change. A page of kind `code` (`- reports: code`) is a page of
  the project's own, and `karni spec export` writes one so.
- **`karni make test` checks isolation only where reads are owned.** An
  `Owned(...)` in `write=` alone no longer gives `assert_isolated`, and a
  role the read rule admits outright (`HasRole("staff")` next to
  `Owned(...)`) no longer runs it: the check acts as a signed-in user. Both
  generated tests failed with `E605` before.
- **The query-scaling rule measures a model on another database there**
  (`Karni.database`), instead of failing on the test database's guard.
- **The module catalog and `karni remove` (experimental).** Every module
  describes itself in `karni.module.toml` inside its package, found through
  the new `karni.modules` entry point group, and every built-in feature
  (`two_factor`, `email_code_login`, `social_login`, `terms`, `api_cache`)
  has a manifest in `karni/catalog/features/`: purpose, what it provides
  (models, endpoints, pages, settings with their types), the questions to
  ask (each mapped to a setting, with options and a default), requires,
  conflicts, services, status and, for a module, the wiring `karni add`
  performs. `karni.catalog` parses and checks them. `karni modules list
  [--json]` and `karni modules show <name> [--json]` print the catalog,
  installed or not (karni-cli bundles a copy of each of Karni's manifests),
  and `karni context` prints a `CATALOG:` line per module and feature with
  whether the project has it (the backend adds a `FEATURES:` line). `karni
  add` reads the manifest for what it wires, with the same result for
  Karni's four modules: the URL include it prints comes from the manifest
  (none for approvals), and it adds the extras and the services the module
  needs, and refuses a module that conflicts with one the project has
  (`C315`). The new `karni remove <name> [--dry-run] [--keep-tables]` takes
  out what `karni add` wired, byte for byte, refuses while another module
  requires it (`C316`), and never drops data: it counts each table's rows
  through `manage.py karni_rows` and, while a table exists, stops with the
  `karni migrate <app> zero` command to run deliberately first (`C319`).
  The app spec reads its modules, their options, its features and the
  social sign-in providers from the catalog, replacing A1's hand-made
  table, and `karni spec validate` checks requires and conflicts (`C324`).
  `karni.testing.assert_module_manifest` checks a module's manifest against
  its entry point, settings fragment and models, and `karni make module`
  writes a manifest with that test. Rule K307 and the add-module procedure
  point agents at the catalog. New codes `C313` to `C319`, `C324` and `E310`.
  [docs/modules.md](docs/modules.md#the-module-catalog).

- **`karni plan` (experimental): what `karni build` would change, writing
  nothing.** `karni plan [--spec karni.yaml] [--json] [--offline]` validates
  the spec, reads the project the way `karni spec export` does, compares
  both in the spec's normal form and prints one line per change, grouped by
  area (app, modules, features, roles, apps, entities, fields, access, pages,
  migrations, seed, tests), with `+`, `~`, `-` and `!` for a risky change and
  a summary line. Risky changes (a field or entity removed, a type changed,
  a shorter length, a field that becomes required, a relation pointed
  elsewhere, a module removed, a key type switched, an entity moved to
  another database, access or a grant widened) name the rows they affect,
  counted by the new `manage.py karni_rows` (`karni.facts.count_rows`, only
  `SELECT COUNT`), and `karni build` will refuse them without
  `--allow-destructive`. `--json` follows the published
  `docs/assets/karni-plan.schema.json`. `C250` when the project cannot be
  read. [docs/app-spec.md](docs/app-spec.md#karni-plan).
- **The app spec's `pk`, `external`, `table`, `writable`, `database` and
  `was` (experimental).** The entity keys reserved by `C224` are keys now:
  `pk: uuid|bigint` (default: the project's `KARNI_PK`), `external: true`
  with `table` and `writable`, and `database: <alias>`. `was: <old name>` on
  an entity, or on a field written as `{type, was}`, makes a rename explicit
  and keeps the data. New codes `C251` to `C254` check them, `karni spec
  export` writes them back (a model on `BigIntBaseModel`, an external model,
  a model Karni manages on another database), and `manage.py karni_facts`
  adds each model's key type, table and `managed`, the database aliases and
  `KARNI_PK`. Its `base_model` is now true for `BigIntBaseModel` too, and
  the fields of Karni's model mixins are left out of every model's
  `fields`, not only of `BaseModel`'s.
- **The app spec, `karni.yaml` (experimental).** One small file describes an
  app in the terms `karni make`, `karni add` and the settings already use:
  `app` (name, kind), `modules` (each with its settings as options),
  `features` (`two_factor`, `email_code_login`, `social_login`, `terms`),
  `roles` (`KARNI_ROLES` with Karni's scopes, and `default` for
  `KARNI_ACCOUNTS_DEFAULT_ROLES`), `apps` with their entities (fields in
  `karni make model`'s syntax, `key`, `search`, `owner`, `audit`, `groups`,
  `order`, `scope_paths`, and `access` in Karni's `Access` vocabulary, or
  `access: code`), `pages` and `seed`. Unknown keys are errors, keys that
  start with `x-` are kept and ignored, and the keys of later features are
  reserved. `karni spec validate [--spec karni.yaml] [--json]` reports every
  problem with its code (`C210` to `C246`), line, path and fix, checking each
  field with the generator's own parser and every reference between the
  parts. `karni spec export [-o karni.yaml]` writes the spec of an existing
  project from its models, viewsets, settings, modules, seeders and frontend
  routes, lists what the spec cannot express, and starts the file with the
  `yaml-language-server` line naming the JSON Schema, published as
  `docs/assets/karni-spec.schema.json`. The backend side is the new
  `manage.py karni_facts` (`karni.facts`). karni-cli now depends on Pydantic
  2, which Karni already requires. `karni make model`'s field rendering is one
  function per field (`render_field`), with no change to what it writes.
  [docs/app-spec.md](docs/app-spec.md).
- **Experimental names: a tier of the stability promise.** A new public name
  may ship as experimental first: marked `Experimental.` in its docstring, by
  an *Experimental* note in its docs and by *Experimental tier* in the
  reference. It may change or be removed in a minor release without the
  deprecation cycle, each change noted here and in the migration notes, and
  it becomes stable once a reference application uses it. Error codes stay
  permanent. [docs/stability.md](docs/stability.md#experimental-names).
- **Sign in with a Google, Microsoft or Apple ID token (experimental).** A
  mobile app or a single-page app posts the ID token its provider's SDK
  returned to `POST api/auth/social/<provider>/` and gets what `login/`
  gives: a token pair in JWT mode, a session in session mode, or the 2FA
  gate. Karni verifies the token offline against the provider's key set
  (cached, fetched again on a rotated key at most once a minute), with the
  audience among the configured client ids, the issuer (Microsoft's per
  tenant, with a `tenants` allowlist), the expiry and the nonce (raw or
  SHA-256). Providers are small classes a project can add to or replace
  (`IdTokenProvider`). `KARNI_SOCIAL_TOKEN_SIGNUP` (`open`, `approval` for
  accounts an administrator activates, or `existing`) and
  `KARNI_SOCIAL_TOKEN_LINK_VERIFIED` decide who gets in. Linked identities
  live in the new `SocialIdentity` model (run `karni migrate`), shown
  read-only in the admin, and a link survives an email change. A Microsoft
  address counts as verified only with the `xms_edov` claim or a tenant in
  `trusted_tenants`. Each refusal has a code, `E215` to `E227`, and the
  endpoint its own throttle scope, `auth.social`. Needs `pip install
  'karni[social-token]'` (`E509` without it). It works in both modes and does
  not need `KARNI_SOCIAL_AUTH`, which stays session-only. `@karni/ui` adds
  `useSocialLogin(provider)` and `SocialButton` (the app's own provider SDK
  supplies the token: Karni bundles none).
  [docs/accounts.md](docs/accounts.md#sign-in-with-an-id-token-google-microsoft-apple).
- **Sign in with a code sent by email (experimental).** With
  `KARNI_EMAIL_OTP = True`, `POST api/auth/otp/send/ {"email"}` emails a
  numeric code and `POST api/auth/otp/verify/ {"email", "code"}` answers what
  `login/` gives: a token pair in JWT mode, a session in session mode, or the
  2FA gate. No password is involved. The send answer is the same 200 for
  every address, and every failure of a code is the same `E235`, so neither
  reveals whether an address has an account. Codes come from `secrets`, are
  stored only as an HMAC-SHA256 keyed by `SECRET_KEY` in the new `LoginCode`
  model (run `karni migrate`), and die after one use, `KARNI_EMAIL_OTP_TTL`
  (600 seconds) or `KARNI_EMAIL_OTP_MAX_ATTEMPTS` wrong guesses (5). A new
  code replaces the old one. `KARNI_EMAIL_OTP_SIGNUP` takes the same three
  policies as sign-in with an ID token (`open`, `approval` with `E224`,
  `existing`), an inactive account answers `E226`, and the routes answer
  `E236` once the setting is off. New throttle scopes: `auth.otp_send` (per
  IP), `auth.otp_send_email` (per address) and `auth.otp_verify`. The email
  is the `login_code` template through `KARNI_ACCOUNTS_EMAIL_BACKEND`, and an
  hourly schedule, `karni-flush-login-codes`, deletes expired codes. A code,
  like an ID token, now also verifies an account's address, and an account
  never verified loses its password (`karni.accounts.services.prove_address`).
  `@karni/ui` adds `useOtpLogin()`, `OtpLoginForm` and `LoginForm`'s
  `codeSignIn` switch.
  [docs/accounts.md](docs/accounts.md#sign-in-with-a-code-sent-by-email).
- **A versioned terms acceptance gate (experimental).** With `KARNI_TERMS =
  {"version": "2026-11", "url": "/terms/", "required": True}`, every
  signed-in user must accept that version before using the API: until they
  do, every request under `KARNI_TERMS["paths"]` (default `["/api/"]`)
  answers 403 `E245` with the version and the url. Staff and superusers are
  gated too. The auth mount (`login/`, `refresh/`, `me/` and the rest), the
  OpenAPI schema and `KARNI_TERMS["exempt"]` stay open, anonymous requests
  pass to the view, and the admin and a public site are not under `/api/`.
  `GET api/auth/terms/` answers the terms and whether the user accepted them,
  `POST api/auth/terms/accept/ {"version", "client"?}` records the acceptance
  with the IP (read like the throttles, honouring `NUM_PROXIES`), the user
  agent and the app's own `client` object, and another version is refused
  with `E246`. `me/` (and so `login/`) carries `terms` while the setting is
  set, and is unchanged otherwise. The record is the new append-only
  `TermsAcceptance` model (run `karni migrate`): rewriting a row raises
  `E247`, and the admin lists it read-only with a filter by version and an
  export. The gate is `karni.accounts.terms.TermsGateMiddleware`, which
  `karni_settings()` lists after authentication and which leaves the chain at
  startup unless the setting requires acceptance. Its answer is cached per
  (user, version), so a gated request costs no query after the first, and a
  new version makes everyone accept again. `karni.E248` reports a gate
  missing from `MIDDLEWARE`, `E249` the routes once the setting is unset.
  `@karni/ui` adds `TermsGate` and `useAuth()`'s `terms`, `termsRequired`
  (from `/me/` and from the gate's 403 on any request, through the client's
  new `onError` hook) and `acceptTerms(client)`.
  [docs/accounts.md](docs/accounts.md#terms-acceptance).
- **Integer primary keys, next to UUIDs (experimental).** `BigIntBaseModel`
  is `BaseModel` on a 64-bit integer key (`BigAutoField`), with the same
  timestamps, soft delete, audit users, guards, managers and `pre_write`.
  Both bases share one private core, so they never drift. The key type is in
  each model's class line, so one project mixes both, and Karni's own models
  and the modules keep their UUIDs and their migrations. `IntegerKeyModel`
  is the mixin on its own. `karni make model --pk bigint|uuid` picks it per
  model, and `KARNI_PK = "bigint"` in `config/settings.py` makes it the
  default. A project's own user model can redeclare `id` as a `BigAutoField`
  on `AbstractKarniUser`: login, JWT and session mode, `me/`, roles, 2FA,
  sign-in with an ID token or a code and the terms gate work with it.
  Integer keys can be guessed: `karni.W530` warns for a resource on integer
  keys that anyone may read (fix: a UUID key or a slug lookup; silence one
  viewset with `# karni: allow(public-integer-key): <reason>`). Ids stay JSON
  numbers. `karni context` prints each model's key type on a `KEYS:` line.
  `karni seed --reset` restarts the sequences it wipes, so the same seed gives
  the same integer ids. [docs/models.md](docs/models.md#choosing-the-key-type).
- **The primary key is no longer a derived filter.** `?id=`, `?id__gte=` and
  `?id__lte=` are not derived any more, for either key type. Declare them in
  `filterset_fields` where clients need them. A relation to an integer-keyed
  model filters with the new `IntegerFilter`, which refuses `1.5`.
  [Migration note](docs/migrations/0.5.md#the-primary-key-is-no-longer-a-derived-filter).
- **Imports match ids only when asked.** An upload's `id` column matches
  existing rows only with the new `match_ids` option, so an export from one
  environment cannot update unrelated rows in another, and `keep_ids` creates
  rows with the file's ids (legacy data, for a role that may create rows
  anywhere), then moves the PostgreSQL sequence past them. `karni load` moves
  the sequence after writing integer ids too. A relation cell names a target
  with a natural key by that key alone, so a numeric natural key is never
  read as an id. A row outside the scope reads "not found or not in your
  scope", whether it exists or not. The admin's map step has both options.
  Migration `karni_transfer.0002_importjob_id_options`.
  [docs/import-export.md](docs/import-export.md#ids).
- **Smaller fixes for integer keys.** `assert_row_hidden`'s export checks
  match an id exactly, never as a substring. `check_schema` probes a detail
  URL a numeric `lookup_value_regex` accepts. `karni replay` refuses (`E924`)
  when the captured id now belongs to another email. Ids show without
  thousands separators in `ResourceDetail` and `ResourceTable`. A capacity,
  overlap or state error on an unsaved row no longer names `None` as its id.
- **External tables, SQL views and a second database (experimental).** A
  model over a table or view another system owns declares `class Karni:
  external = True` with `Meta.managed = False`, on plain `models.Model`: the
  `model-base` rule accepts it, Karni runs no DDL for it, its viewset answers
  every write and the import endpoints with 405 (and the OpenAPI document
  leaves them out), its admin is read-only, it keeps no change history, and
  seeding and the query-scaling check skip it. `writable = True` lets the API
  and the admin write it, with a primary key the database does not generate
  sent on create. Access, role grants, row scope and field roles work as on
  any model, and a PostgreSQL table in another schema is `db_table =
  'reporting"."sales'`. `class Karni: database = "<alias>"` routes a model's
  reads, writes and migrations to that alias through `karni.db.DatabaseRouter`,
  which `karni_settings()` appends to `DATABASE_ROUTERS` after the project's
  own routers. On such an alias only the models routed there migrate, and
  relations across aliases are refused. Startup checks: `E270`, `E271`,
  `E275`, `E276`, `W541`, `W542`. `karni check` compares each external model
  with its table or view where the database answers: `E272` to `E274`, and
  `W540` when it does not answer. Karni's pytest plugin creates the tables of
  external models (and their PostgreSQL schema) in each test database
  (`--karni-external-tables=off` turns it off), and `assert_crud` checks a
  read-only model's refusals by itself (`read_only=`). `karni make model
  <Name> --external --table <[schema.]table> [--database <alias>]
  [--writable]` writes the model from the table's columns with Django's
  `inspectdb` machinery (`manage.py karni_inspect`), and its viewset (`C140`
  to `C142`). Generated factories now give a primary key the model does not
  generate a distinct value per row, and the role sync after `migrate` skips
  a database the role tables are not routed to.
  [docs/models.md](docs/models.md#external-tables-views-and-a-second-database).
- **The admin is light only.** Unfold's `THEME` is `"light"`: no light / dark
  / system switch on any page, and a browser in dark mode still gets the
  light admin. There is no setting for it. See
  [docs/admin.md](docs/admin.md#theming) and the
  [migration note](docs/migrations/0.5.md#the-admin-is-light-only).
- **The admin is simple to use.** Every list has a labelled **Add** button and
  **Edit**, **Delete** (or **Restore**) buttons on each row, shown only when
  the user's permissions allow them. Bulk actions on every list: delete
  selected (soft where the model has it, with a count and a sample on the
  confirmation), restore selected, **edit selected** (set chosen fields to one
  value on every selected row, saved row by row in one transaction, field
  permissions respected, `KARNI_ADMIN_BULK_EDIT_MAX` rows at most, default
  500) and export selected. Every form has a fixed bar (Save first, Save and
  add another, Save and continue editing, Cancel, Delete). Technical fields
  move to a collapsed read-only **Details** section, lists show at most six
  columns (name first, updated time last), and an empty list says "No
  \<models\> yet." with an Add button. The home page has a **Getting started**
  panel a user can dismiss and bring back from the user menu
  (`KARNI_ADMIN_GUIDE`), and each list and form shows one line of help from
  `class Karni: help`, else the model's docstring. `karni.yaml` takes `help:`
  per entity. Run `migrate` (one new table, `karni_admin_guidedismissal`).
  See [docs/admin.md](docs/admin.md#the-screens) and the
  [migration note](docs/migrations/0.5.md#the-admin-is-simple-to-use).
- **Everything a client sees on a public site is edited in the admin.**
  The karni-site module now holds the site's own details (`SiteSettings`:
  name, tagline, logo, favicon, the default share image, address, phone,
  email, map link, opening hours and social links, as `site` in every
  template, swappable through `KARNI_SITE_SETTINGS_MODEL`), editable blocks
  (`{% editable "home.intro" %}...{% endeditable %}` and `{% editable_image
  %}`, where the template's content is the default, stored on the first
  render and followed until someone changes it, edited as plain text with
  history, cleaned to a safe inline subset by a standard-library sanitiser
  behind `KARNI_SITE_SANITIZER`, with a highlight convention set by
  `KARNI_SITE_HIGHLIGHT`, and one cache read per page), menus (`{% get_menu
  "header" as items %}` looped in the design's own markup, nested items that
  go to a page by URL name, a row's page or an address, children from a
  model's rows, the current page on each item, seeded from the design's
  navigation), redirects (301 or 302, answered by
  `karni_site.middleware.RedirectMiddleware` where the site has no page,
  query strings passed on, loops refused with SITE006), per-page titles and
  descriptions (`PageSeo`, looked up with `karni_site.seo.page_seo(request)`)
  and an `editor` role that changes the content and nothing else. `karni
  import design --editable` marks every text, image, menu and contact detail
  of a designer's pages with these tags, with readable keys that
  `.karni/design.json` keeps stable across imports. `karni make site` and
  `karni add site` wire the middleware and the `site` context processor,
  and `karni check` reports either missing (SITE004, SITE005).
  [docs/public-site.md](docs/public-site.md#everything-the-client-edits).
- **A module can declare roles: the `karni.roles` entry point.** Its roles
  join `KARNI_ROLES` (the project's own win for the same slug), so `karni
  sync-roles`, the permission matrix and `karni context` treat them like the
  project's. [docs/modules.md](docs/modules.md#7c-optional-karniroles-roles-a-module-declares).

- **A designer's static pages become the site: `karni import design <dir>
  --app <app>`.** The folder's HTML, CSS, JavaScript and images become a site
  app with the design kept as written. The files are copied unchanged under
  `static/<app>/`, the header, navigation and footer every page shares go
  into `base.html` (a block some pages share becomes a partial, a page whose
  header differs keeps its own in a block override), each page becomes a
  template extending it with a view and a route (`index.html` answers `/`,
  `about.html` `/about/`, a folder a nested route), links become `{% url %}`
  and asset paths `{% static %}` (anchors and query strings kept, `srcset`
  and `url(...)` in style attributes included), a meta-refresh stub becomes a
  permanent redirect, and the current menu item is marked with
  `{% ifactive %}` wherever the designer marked it, whatever class or
  attribute the design uses. Inline scripts are wrapped in `{% csp_hash %}`
  so they run under the Content-Security-Policy, and the origins a page
  loads from are declared with `{% csp_allow %}`. Every page joins the page
  test. The report names the files no page or stylesheet uses and anything
  that could not be mapped. `.karni/design.json` records the import: a
  second run with a new version of the design reports what changed
  (`--diff` reports only) and keeps every file the project edited since
  (`--force` replaces them). The parsing, comparison and rewriting live in
  `karni_cli.design` for the later `karni design` commands.
  [docs/public-site.md](docs/public-site.md#import-a-design).
- **The content that repeats in a design becomes models and rows: `karni
  design analyze` and `karni design extract`.** `analyze <dir>` reads a
  designer's pages and finds the structures repeated within and across them
  (cards, list items, a gallery inside each project, a page per doctor). It
  infers the fields from the markup (a heading with its highlighted words,
  text, an image and its alt, a link, a list of tags, a date, a price, a
  number), merges the places that show the same items (a card that links to
  a detail page, an anchor that is an item's `id`, a shared key or title),
  finds the relations (a list of links to another model's items, an
  attribute holding its keys, items nested in another model's items) and
  prints ready-to-run `karni make model` commands, models others point at
  first. Names come from the design's classes, headings, labels, pages and
  folders. What the markup cannot settle (a list on a detail page that may
  be hand-picked or derived, a few items shown on the home page, a card
  styled on its own that holds a list item's values) is a decision for the
  agent, with the evidence. The report also gives the `KARNI_SITE_HIGHLIGHT`
  that renders the design's highlighted words, or says that `karni import
  design --editable` already wrote it. `--json` prints it all as stable
  JSON, and `--map <file>` writes a draft content map. `extract <dir> --map
  <file>` reads the pages with the map and writes their content in the
  `karni load` format: values parsed by type, highlighted words between the
  site's marker (`==words==`, the map's `"marker"`), relations by key,
  children nested, image paths relative to the output file. It refuses
  while a decision is open (C122) or the map cannot be followed (C121).
  [docs/design-content.md](docs/design-content.md).
- **`karni load --dry-run` shows a diff per model.** Each row it would create,
  each row it would change with the fields that change (old and new value),
  each file it would upload and each child `--prune` would delete, the first
  20 rows of a model listed and the rest counted. `--json` carries the same
  rows under `"changes"`. [docs/content-loading.md](docs/content-loading.md#validation-and-errors).
- **`karni make model --order <field> --key <field>`** writes `Meta.ordering`
  and `Karni.import_key`, the field `karni load` matches rows on (a child
  row: its parent plus that field, such as `position`).
- **One convention for highlighted words: `{{ value|highlight }}` in
  karni-site.** A model field keeps highlighted words the way an editable
  block does, between `KARNI_SITE_HIGHLIGHT`'s marker (`==words==`), and the
  filter renders them in the setting's tag and class, everything else
  escaped. `|highlight:"span.dot"` names another markup for one value,
  `|highlight:""` drops the marks. A backslash before the marker (`\==`)
  keeps it as typed, in a field and in an editable block alike.
- **New agent procedure `site-from-design`**: import, analyze, models,
  extract, load, then templates that loop over the rows. Run `karni rules
  sync` for its slash command files.
- **Projects have a kind: `karni new --kind site|app|site+app`.** `karni new`
  asks what the project is (an app when nobody can answer) and sets it up
  for that kind. A site gets the site app at `/` on karni-site, the admin as
  the place the client edits it, registration off and the roles staff and
  editor, with the staff app optional (`--no-staff-app`). An app is what
  `karni new` always made, and a site+app has both. The kind is recorded as
  `kind` under `[tool.karni]` in pyproject.toml, `karni context` prints it
  first, and the agent files open with it and its stack, so an agent never
  asks which technology to use. `karni add site` turns an app into a
  site+app and says how to go back. The root `karni --help` says how to
  start.
- **`karni new --design <dir>` builds the site from a designer's pages.** It
  runs `karni design analyze` (the draft content map `content/design-map.json`)
  and `karni import design --editable --map` (the site app, everything the
  client sees editable, the staff app and the admin themed from the design),
  then prints the rest of the site-from-design procedure with the project's
  paths. A kind with a site is implied.
- **`karni import design --editable --map <file>`: no blocks over rows.** The
  content a content map reads into rows (a list's items, a model's detail
  page values, galleries) is imported without blocks, because the loops
  render it from the rows and the client edits the rows. The copy a model's
  detail pages share has one key on all of them. The record remembers the
  map. Without a staff app, the import themes the admin from the file
  `KARNI_THEME_CSS` names.
- **The site-from-design procedure is the whole flow**: analyze, import with
  `--editable --map`, decisions, models, extract, load, loops, the one view
  for a model's detail pages (`karni make view <model> --path
  "/<folder>/<slug:slug>/"`), `karni make form` for each `<form>`, the page
  test and `karni check`. Its models step no longer runs `karni types`, which
  a site whose models have no API refused. `karni context` prints a `DESIGN:`
  line: the designer's pages the project imported, and the content map.
- **`karni make model` takes the model's own name for a relation to itself**,
  app-qualified too (`related:m2m:website.Course?`, as `karni design analyze`
  proposes it), as `"self"`. A many-to-many to itself is
  `symmetrical=False`: a hand-picked list goes one way, so `karni load` sets
  each row's own list and a second load changes nothing.
- **A site built from a design needs fewer hand edits.** `karni make form`
  prints a tag that always compiles, matches the design's fields to the
  model's by label and type, and adds `editable="<key>"`, which makes the
  form's labels, placeholders, button and message editable blocks. `karni
  design analyze` keeps a row of figures as page copy and writes `"by":
  "key"` or `"by": "title"` for a text that names another row (an unknown
  value is `C124`). `karni design extract` reads thousands separators and
  the page's decimal mark, and copies the images it names to
  `content/files/` (`--keep-paths` for the old paths). A menu item stays
  active on the pages under its path (`KARNI_SITE_MENU_SECTIONS`), `karni
  make view` with a capture rewrites `{% ifactive %}` names of the pages it
  replaces, and `karni check --seo` names a menu item whose page is gone
  (`SITE007`) and makes the image copies no worker made. `{% site_defaults %}`
  takes `share_image`, `logo`, `favicon` and `hours`, and an editable import
  fills them from the design: its `og:image` and its opening hours, which
  become `site.hours`. A design's plain `<em>` in headings is its highlight,
  and a block's default renders the marker.
- **New module `karni-site`: the runtime of a public site.** `{% ifactive
  "<app>:<name>" %}` marks the current page in a menu around whatever markup
  the design uses, `{% csp_hash %}` and `{% csp_allow %}` let a design's
  inline scripts and other origins pass the Content-Security-Policy for that
  response only, and `karni_site.views.page_not_found` and `server_error`
  render the site's own 404 and 500 pages with the request and fall back to
  a plain page when one fails. `karni check` runs SITE001 (templates get the
  request) and SITE002 (every URL name an `{% ifactive %}` names exists).
  `karni make site` wires the module the way `karni add site` does, sets
  `handler404` and `handler500`, and writes `templates/500.html`. In
  core, `karni.security.extend_request_csp(request, {...})` adds sources for
  one response from code that runs while it is built, and a hash added next
  to `'unsafe-inline'` is left out, because a browser would otherwise ignore
  the `'unsafe-inline'`. [docs/modules.md](docs/modules.md).
- **Public forms in one command: `karni make form`.** `karni make form
  contact name:str email:email subject:str message:text --notify
  ENQUIRY_RECIPIENTS` writes a contact form, a booking request, a newsletter
  sign-up or a job application alike: the model (the visitor's fields from
  the field DSL, a `status` StateField for the inbox from `--states`,
  staff-only `notes`, both hidden from visitors through `field_roles`,
  `audit`, `dashboard`, an admin inbox and an indexed search), a
  `BaseViewSet` with `create=Public()` read by `--role` (Karni's rate limit
  and honeypot apply, no throttle is written), the project's tests
  (anonymous submit, without JavaScript, the email, the protected fields,
  the rate limit, staff-only reading, `assert_crud`), the staff app's pages,
  and with `--notify` a queued listener, its email templates and the
  recipients setting. Without `--notify` nothing is sent. When the site came
  from `karni import design`, the command names the template and line of
  the design's `<form>` it replaces and prints the tag with the arguments
  that keep that form's class names, rows, labels and button. The import
  now records each page's forms in `.karni/design.json` and lists them in
  its report. [docs/public-site.md](docs/public-site.md#public-forms).
- **karni-site: `{% karni_form "<name>" %}` and its view.** The tag renders
  the fields a visitor fills from the form viewset's create serializer, with
  labels, required marks, limits, choices, the CSRF token and the honeypot.
  It works without JavaScript: the browser posts to `karni_site:form`, which
  saves through the viewset's own `create` (access, rate limit, honeypot,
  validation and history are the API's), then redirects back with
  `?sent=<name>` or renders the page again, by its own view, with the
  errors next to each field (400, 429, 403). `karni_site/forms.js` submits
  in place with inline errors and the rate-limit message, and runs under
  the enforced Content-Security-Policy because it is a static file with no
  inline code. Class names and markup come from the tag's arguments
  (`classes="bootstrap"`, `field_class`, `rows`, `labels`, ...), the
  `KARNI_SITE_FORM_*` settings and overridable templates.
  `karni_site.notify.notify_recipients` emails a row to the addresses a
  setting names, from the project's templates, with `Reply-To`. New codes:
  SITE020 (a check: a tag names a form that does not exist), SITE021 to
  SITE023. Rule K309 and the `new-model` procedure name `karni make form`.
- **A new project's staff app is ready to hand over.** The scaffold's
  `layout.tsx` wraps every page but a sign-in page in `<AuthGuard explain>`,
  so a visitor who is not signed in gets the sign-in prompt in place of a
  page of errors, and offers "Sign out". Its menu comes from the new
  `routeNavItems` in `@karni/ui` (one entry per static route, detail and
  "new" routes left out, the sign-in page listed only while nobody is signed
  in), which the example apps use too. Its home page is the new
  `<Dashboard>`: a `Stat` tile per count and the newest rows of every model
  that declares `class Karni: dashboard = {...}` (counts of every row, the
  new ones, one per state, and named counts by list filters), published as
  `x-karni-dashboard` on the list operation and checked at boot (`E133`).
  Nothing in the page names a model. See
  [docs/api.md](docs/api.md#the-staff-dashboard).
- **`ResourceDetail` renders a `StateField`'s transitions as buttons.** One
  per state the record may move to from its current state
  (`x-karni-transitions`), shown when the API lets this user write the field.
  A click PATCHes the field, a move into a terminal state asks first, and a
  refusal shows the server's own sentence. `transitions` tunes labels,
  confirmations and who may, or hides them, and the `Transitions` slot
  replaces them. `ResourceTable` puts a lifecycle field first in its derived filters.
  The parser exposes `transitions` and `initial` on a `FieldDef`.
- **`karni ui detect --css <path>` maps any stylesheet.** Plain CSS, a
  Bootstrap-style sheet, a design with no variables at all (then the body,
  link, button, heading and input rules are read), one file or a directory
  of pages. Custom properties whose name means a role are "found", values
  taken from rules or derived (ring, input, a contrasting primary
  foreground) are "inferred", the rest are "defaulted", and the report says
  which. A dark-only design is written for both modes. It is also a function,
  `karni_cli.uitheme.detect_css(paths)`, which `karni import design` calls.
  See [docs/theming.md](docs/theming.md#any-stylesheet-css).
- **One theme for the staff app and the admin.** `KARNI_THEME_CSS` (default
  `frontend/src/karni-theme.css`, the file `karni ui detect` writes) is
  served to the admin as the static file `karni/project-theme.css` by the
  new `karni.admin.theme.ProjectThemeFinder` (live under `runserver`,
  copied by `collectstatic`, same origin so the Content-Security-Policy
  allows it) and loaded third in `UNFOLD["STYLES"]`. Without the file the
  URL serves an empty stylesheet. See
  [docs/theming.md](docs/theming.md#one-theme-for-the-staff-app-and-the-admin).
- **`karni-theme.css` keeps dark mode.** Light-only colours are now written
  under `:root:not(.dark)`, so they no longer override Karni's dark palette
  under `<html class="dark">`. A file written by an earlier release is
  regenerated with `karni ui detect --force`.
- **Public server-rendered pages have a home.** `karni make site <app>`
  creates a site app (function views, `urls.py` with `app_name`, templates,
  static files, a 404 page) and includes it at `""` in `config/urls.py`, so
  its home page replaces the welcome page. `karni make view <name> --app
  <app>` adds a page. New rule K309 says where a public site goes, and K302
  and K306 now say they are about app screens. `karni context` lists the
  site's routes on a `SITE:` line. [docs/public-site.md](docs/public-site.md)
  covers reading content, SEO basics and public forms.
- **`assert_pages` tests a public site's pages.** `assert_pages(client,
  urls)` in `karni.testing` (and `self.assert_pages(urls)` on
  `APITestCase`) requests each page and checks a 200, a non-empty `<title>`
  and `<meta name="description">`, an `alt` attribute on every `<img>`
  (`alt=""` passes), that every same-site link, stylesheet and image answers,
  and that a URL the site does not have answers 404. Every problem is
  reported in one `E618` error, one line per page and problem, and each URL
  is requested once per call. Other hosts are not requested. The test client
  serves no static files, so a `{% static %}` URL is looked up with the
  staticfiles finders. `karni make site` writes `<app>/tests/test_pages.py`,
  which calls it on a `PAGES` list, and `karni make view` adds each new URL
  at its `# karni:pages` marker. The generated `base.html` passes it.
  Escape hatches: `follow=`, `check_links=`, `require_title=`,
  `require_description=`, `require_alt=`, `not_found_url=`, `ignore=`,
  `hosts=`, and a `PageParser` subclass as `parser=`. See
  [docs/testing.md](docs/testing.md#public-pages-assert_pages).
- **`config/urls.py` has a `# karni:urls` marker** where `karni make site`
  inserts its include. `karni upgrade` adds it to existing projects
  ([docs/migrations/0.5.md](docs/migrations/0.5.md)).
- **Security: `--access public-read` no longer lets every signed-in user
  write.** In 0.4.0 the preset wrote `Access(read=Public(),
  write=Authenticated())`. A new project also has open self-registration, so
  anyone who signed up could create, change and delete every row of the
  resource, and the generated test, acting as any signed-in user, passed. It
  was found in a real project built on 0.4.0. The preset now writes
  `write=HasRole("staff")`, and `--access public-read:<role>` names another
  role. This changes a security-relevant default: review every viewset that
  declares `read=Public(), write=Authenticated()`. `karni upgrade` lists the
  step, and [the 0.5 migration note](docs/migrations/0.5.md) has the
  details.
- **Public forms are protected by default.** A viewset whose `create` anyone
  may call (`create=Public()`) is limited to `KARNI_PUBLIC_CREATE_RATE` (10
  an hour per caller, by client IP for anonymous callers) with no
  `throttle` declaration. `Throttle(create=...)` replaces the rate and
  `Throttle(create=None)` or `KARNI_PUBLIC_CREATE_RATE = None` turns it off.
  A request that fills the honeypot field `KARNI_PUBLIC_CREATE_HONEYPOT_FIELD`
  (default `homepage`) is answered 202 and saves nothing. The field is named
  in the schema as `x-karni-honeypot`, never as a body field, and
  `@karni/ui`'s `ResourceForm` renders it hidden. The import endpoints of such
  a viewset now need a signed-in user, and an anonymous caller can no longer
  read an import job. `karni make model ... --access public-create` writes a
  public form's declaration, and the `new-model` agent procedure names it.
  The pytest plugin starts each test with empty
  rate-limit counters. This changes a default: see
  [the 0.5 migration note](docs/migrations/0.5.md#public-creates-are-rate-limited).
- **Security headers on every response.** `karni.security.SecurityHeadersMiddleware`
  sends a Content-Security-Policy (report-only while `DEBUG` is on) and a
  Permissions-Policy. The default policy allows what Karni serves: the admin
  (with `'unsafe-eval'` for its Alpine.js, on admin pages only), the API docs
  pages from their CDN, the welcome page's two scripts by hash and the
  `@karni/ui` app's theme script by hash. `KARNI_CSP` adds sources (Google
  Fonts, analytics) or removes a directive, `None` turns the header off,
  `KARNI_CSP_REPORT_ONLY` overrides the `DEBUG` choice, and `@csp_extend` and
  `@csp_exempt` adjust one view. `KARNI_PERMISSIONS_POLICY` allows a browser
  feature back. A new project's Swagger page uses drf-spectacular's split
  view, which needs no inline script. See
  [security headers](docs/security.md#security-headers).
- **`karni check --deploy`.** It runs Django's `check --deploy` plus ten
  Karni deploy checks, `karni.W510` to `karni.W519`: `DEBUG`, a strong
  `SECRET_KEY`, `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` without wildcards,
  HSTS, secure cookies, the admin off `/admin/`, CORS not open to every
  origin, and an enforced Content-Security-Policy whose `script-src` allows
  no injected script. Each finding prints with its code and fix, a warning
  fails the run, and a Django warning that a Karni check covers is printed
  once. `manage.py check --deploy` runs the same checks. `karni_check` now
  prints the findings of a failing Django check, which it used to swallow.
  `CSRF_TRUSTED_ORIGINS` is read from the environment, and the scaffold's
  `.env.example` lists the production values to set. See
  [deploy checks](docs/security.md#deploy-checks).
- **A production stack in every new project, booted in CI.** `karni new`
  (and `karni make deploy compose` in an existing project) writes
  `docker-compose.prod.yml`, the `Caddyfile` and `.env.prod.example`. The
  stack has a one-shot `release` service (the deploy checks, `migrate`,
  `collectstatic`, then `manage.py karni_publish_web`), `django` (gunicorn with
  uvicorn workers), Celery `worker` and `beat`, `caddy` (automatic TLS for
  `DOMAIN`, static and media files from the shared volume, the staff app at
  `/app/`, everything else proxied to Django), `db`, `redis` and `backup`, with
  health checks, restart policies, memory limits, log rotation, named volumes
  and no bind mount of source. Flags cover what differs between projects:
  `--app-path`, `--app-domain`, `--no-app`, `--no-celery`, `--no-db`,
  `--no-redis`, `--no-backups`, `--domain`. The scaffold's `Dockerfile` gains
  a `staff-app` stage (the frontend built with Vite's base set to the app's
  path) and a `backup` target, and `frontend/src/routes.tsx` passes that base
  to the router. `karni_publish_web` copies the Caddyfile, the built staff app
  and a snippet with the security headers Django sends, computed from the
  project's settings, into the volume Caddy reads, so a release or a rollback
  changes them together. A new CI job, "Production stack (compose, smoke)",
  creates a project, builds both images, starts the stack with generated
  production values and checks health, a public page, the admin login,
  static files, the staff app, the http redirect, the security headers, the
  deploy gate and a restored backup. See [docs/deploy.md](docs/deploy.md).
- **`karni check --deploy` at container start.** The production image's
  entrypoint, `python -m karni.deploy.entrypoint`, runs the deploy checks
  before its command and exits with `E520` when they fail.
  `KARNI_SKIP_DEPLOY_CHECK=1` starts it anyway, logged on every start, and
  `KARNI_DEPLOY_CHECK_COMMAND` replaces the check. `python -m
  karni.deploy.healthcheck` is the container health probe: it asks `/health/`
  with an allowed host and `X-Forwarded-Proto: https`, which a plain request
  in production does not pass.
- **Backups with retention, and a tested restore.** `karni.deploy.backup`
  (`karni-backup` in the backup image) dumps the database with `pg_dump` and
  archives the media every `KARNI_BACKUP_INTERVAL_HOURS`, keeps the newest
  `KARNI_BACKUP_KEEP`, uploads to `KARNI_BACKUP_S3_BUCKET` when it is set, and
  restores in one transaction (`restore`, with `--create` for a second
  database or `--clean` over the live one). `counts --against` compares the
  row counts of two databases. A failure is `E521` and turns the service
  unhealthy. It uses the standard library only.
- **`KARNI_HEALTH_CHECKS` is read from the environment** (comma-separated),
  so a deployment without a Celery worker leaves the Celery check out of
  `/health/ready/`.
- **`karni make test` acts as the role that may write.** For a viewset whose
  writes need a role, the generated test uses the role the `write` predicate
  names (then `create`, then `read`), so it exercises real creates, updates
  and deletes instead of confirming the refusals.
- **New warning `karni.W102`.** While registration is open, `karni check`
  warns for every routed viewset whose `write` is `Authenticated()` or
  `Public()` without a narrowing `HasRole`, `Granted`, `Owned` or `Can`.
  `create=Authenticated()` with an owned `write` is not reported.
- **`KARNI_ACCOUNTS_REGISTRATION` turns self-registration off.** It defaults
  to `True`, so existing projects do not change. `False` leaves `register/`
  out of the URLs (404) and out of the OpenAPI schema.
- **`assert_crud` sends a real image for a required `ImageField`.** The
  create and update bodies carried `<field>.txt` for every file field, and
  DRF's `ImageField` answered 400 ("Upload a valid image"), so every model
  with a required image failed the create and update checks. A required
  image now gets a 1x1 PNG made with Pillow (`E501` names `pip install
  'karni[images]'` when it is missing), a plain `FileField` keeps the text
  upload, every request gets a fresh upload (one passed in `payload=` is
  rewound), and the stored file must not be empty after the create and the
  update. `assert_isolated` posts such a body as multipart too, where it
  raised `UnicodeDecodeError` on the PNG. Two related messages changed. When the declaration refuses every
  write to the role, the report lists `no write exercised` in `skipped` and
  `assert_crud` warns, since such a run proves refusals only (pin them with
  `expect=` when they are the point). When the rows the run created are
  missing from the list, the message names the read rule and `karni
  why-empty`, instead of blaming the paginator.
- **`karni load` loads a project's real content from a file.** A JSON or
  YAML file maps model labels to rows. Each row is matched by its natural
  key (`Karni.import_key`, `Karni.natural_key`, a unique slug, or a unique
  constraint) and created or updated, so a second run with the same file
  changes nothing and says so. Relations name their targets by natural key.
  File and image fields hold paths relative to the content file and upload
  once (`--refresh-files` uploads again). A nested list holds a row's
  children, matched by parent and key or position, and `--prune` deletes the
  ones it no longer lists. The whole file loads in one transaction through
  the API's serializer and `clean()`, and one bad row rolls everything back
  with an error naming the file, model, key and field (`E804`, `E805`).
  `--dry-run` prints created, updated and unchanged per model. `--as USER`
  attributes the writes, and the change history records the load as one
  batch. It reuses the importer's row logic (`karni.transfer.imports`), which
  gains the escape hatches the loader needs. See
  [Loading content](docs/content-loading.md).
- **`karni seed` refuses tables that already hold rows.** It prints the
  models it will write to, then refuses (`E617`) when one of their tables
  already holds rows, because seed cannot tell its own rows from real
  content. The user table is left out and `--model` narrows the check, so a
  fresh project still seeds without flags. `--reset` starts over and
  `--force` adds demo rows on top. See
  [the migration note](docs/migrations/0.5.md#karni-seed-refuses-tables-that-already-hold-rows).
- **The case study page is removed**, with the before/after line counts the
  README quoted from it. The `examples/social-leads` app stays as a practice
  project and keeps running in CI.
- **A new project's frontend requires npm 11, and Karni says so.** npm 10,
  which Node 20 and 22 bundle, crashed in `npm install` of a fresh scaffold
  with `Cannot read properties of null (reading 'edgesOut')` while it
  resolved Vite 8's optional peers. The newest npm 10 (10.9.9) has the same
  bug, and npm 11 fixed it. The scaffold's `frontend/package.json` now
  declares `"engines": {"node": ">=20.19", "npm": ">=11"}` and its
  `frontend/.npmrc` sets `engine-strict=true`. npm runs that check only after
  the step that crashes, so it stops npm 10 with `EBADENGINE` once a
  `package-lock.json` exists, not on the first install. For the first
  install, the quickstart now has a step that works on any supported Node:
  `npx --yes npm@11 install`. `karni doctor` flags an npm below 11 and a Node
  outside Vite 8's range, with the fix. When ESLint or jscpd is missing,
  `karni check` names the npm requirement and what to run on npm 10. CI runs
  the quickstart on Node 20 with its bundled npm as well as on Node 24.
- **A rate limit for one action.** `throttle = Throttle(create="10/hour")` on
  a `BaseViewSet` limits each caller of that action, on top of the
  project-wide `anon` and `user` throttles. A public contact form no longer
  needs a hand-written `get_throttles()`. It is DRF's throttle under the
  scope `"<route>.<action>"`, so `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`
  replaces the rate or switches it off with `None`. The OpenAPI schema
  publishes the rate as `x-karni-throttle`, and a bad declaration is `E132`.
  See [rate limits](docs/api.md#rate-limits).
- **`env` and `SILENCED_SYSTEM_CHECKS` after `karni_settings()`.** The call
  leaves `env`, the django-environ reader Karni uses, in the settings module,
  so a setting added below it reads `.env` without `import os`. It is also
  importable as `from karni.conf import env`. `SILENCED_SYSTEM_CHECKS` now
  starts as an empty list, so `SILENCED_SYSTEM_CHECKS += ["karni.W967"]` no
  longer raises NameError. The `karni.W967` hint shows that exact line.
- **`karni make model` asks the project about Pillow.** The ImageField note
  appears only when the project's interpreter cannot import Pillow, or when
  there is no host interpreter to ask (a Docker-only project). The scaffold
  keeps depending on plain `karni`: `karni[images]` only adds Pillow, a
  native dependency a project without image fields does not need, and the
  note says to list `karni[images]` when one is added.
- **One dev port: `KARNI_DEV_PORT`.** Set it in `.env` and `karni serve
  --local` runs Django on it, the scaffold's `frontend/vite.config.ts`
  proxies `/api` and `/health` to it (read from `../.env` with Vite's
  `loadEnv`), and `docker-compose.yml` publishes Django on it. The default
  stays 8000, and `KARNI_API_PROXY` still wins when set. `karni serve --local`
  prints how to point the frontend at the server whenever the two disagree
  (`--port`, `--host`, a `KARNI_API_PROXY` that names another address, or a
  `vite.config.ts` from before this setting), and a bad `KARNI_DEV_PORT` is
  `C007`. The example apps' configs and compose files follow the scaffold.
- **Settings read during the call fail loudly below it.** `karni_settings()`
  reads `KARNI_AUTH_MODE`, `KARNI_2FA`, `KARNI_SOCIAL_AUTH`,
  `KARNI_SOCIAL_PROVIDERS`, `KARNI_FRONTEND_URL`, `KARNI_AUTH_THROTTLE_RATES`,
  `KARNI_JSON_LOGS`, `KARNI_CACHE` and `KARNI_STORAGE` during the call to
  compute other settings. Assigned below the call, one of them changed
  nothing and said nothing. Now the system check `karni.E508` fails startup
  and names the setting, what was computed from it, and the fix (move it
  above the call or pass it as a keyword). `KARNI_CACHE` and `KARNI_STORAGE`
  defined above the call build `CACHES` and `STORAGES`, as the environment
  does. The list is generated into [docs/settings.md](docs/settings.md) from
  `karni.conf.CALL_TIME_SETTINGS`, and the scaffold's `settings.py` names it.
- **`KARNI_ADMIN_LOGO` works wherever it is assigned, and on the login
  screen.** It was read during the call, so a value assigned below it was
  silently ignored. The admin now reads it on every request through
  `karni.conf.admin_logo.site_logo` and `site_icon` in `UNFOLD`, a bad value
  fails startup validation (`E303`), and the login screen shows the logo
  above its title (`karni_admin/login.html`, set as the admin site's
  `login_template` unless the site has one). Replacing `UNFOLD` below the
  call while a logo is set is `karni.E508`.
- **`karni make model` adds the images extra to pyproject.toml.** With an
  image field, the `karni` requirement in `[project].dependencies` becomes
  `karni[images]`, keeping its version spec, markers and other extras. Only
  that one string changes, `--dry-run` shows the diff, the note names the
  change and the reinstall (`pip install -e .`), and a project that lists the
  extra already is left alone.
- **`karni doctor` finds a local PostgreSQL and Redis.** Two new lines,
  `database` and `redis`, show what `DATABASE_URL` and `REDIS_URL` name
  (from the environment, `.env` or Karni's default, password masked) and
  whether the server answers: a socket connect with a short timeout and one
  protocol exchange, nothing read or written. When `.env` still names the
  compose hosts `db` and `redis` and they do not resolve, doctor looks on
  `127.0.0.1` at the default port and the configured one, and prints the
  exact `.env` lines for the local services (`DATABASE_URL=postgres://<your
  user>@127.0.0.1:5432/<project>`, `createdb <project>`,
  `REDIS_URL=redis://127.0.0.1:6379/0`) or how to start them. The quickstart
  has a "Without Docker" section with the Homebrew and apt steps.
- **An edit form keeps a stored file without asking for it (@karni/ui).**
  `ResourceForm` no longer marks a file or image field "required" on edit
  when the row already has a file. The current file stays listed by name,
  and saving without a new one keeps it.
- **The sign-in page leaves the sidebar after sign-in.** The scaffold's
  `layout.tsx` (and the example apps') lists a `.../login` route only while
  nobody is signed in.
- **Fixes in the scaffold and docs.** The scaffold's README linked to
  `github.com/karni`, which is not Karni. It now links to the repository, and
  `python -m karni.links check` catches the ownerless form too.
  `docs/testing.md` opens with the four fixtures most tests use.
- **Fixed: signing in with an emailed code did nothing.** `OtpLoginForm` reused
  the email step's form and input for the code step, so the Code box held the
  email address, a typed code never fit and "Sign in" sent nothing. Each step
  is now its own form, and the form checks the address and the code itself, so
  a blocked or incomplete submit always shows a message.
- **Fixed: ChartCard ignored `aggregate`.** A `ChartCard` given only the
  `aggregate` prop (the `useAggregate` result) said "No data to chart yet."
  while a bare `DataChart` drew. The card's empty test now reads the aggregate
  the way the chart does.
- **Fixed: the export buttons' accessible name did not start with their text.**
  `Export CSV` and `Export XLSX` carried `aria-label="Export as CSV"`, which
  fails WCAG 2.5.3 (axe `label-content-name-mismatch`). The label is gone, the
  visible text names the button. The package's axe pass now checks this rule on
  every story (jsdom cannot run axe's own version of it), and the icon button
  story hides its `+` glyph from assistive technology. A project's own test
  that finds the button by `Export as CSV` needs `Export CSV`.
- **Fixed: the first click on a tree select was lost under a required field.**
  Leaving a required field empty shows its message, which pushed the
  `TreeSelect` button down between the mouse press and the release, so the
  click landed on nothing. The tree now opens on the mouse press, as `Select`
  does (touch and the keyboard are unchanged).
- **Fixed: heading order and the terms screen's landmark.** `ResourceDetail`'s
  groups, `FacetPanel` and `EmptyState` put an `<h3>` straight under the page's
  `<h1>` (axe `heading-order`), and the `TermsGate` screen had no `<main>` and
  no `<h1>`. The components now start at `<h2>` and take a `headingLevel`
  (`ResourceDetail` puts its groups under its title), and `TermsGate` renders
  a `<main>` with an `<h1>` (`page={false}` inside a page that has both). See
  [migration](docs/migrations/0.5.md#headings-follow-the-pages-outline).
- **Fixed: a protected file field was a dead link on the generated detail
  page.** `ResourceDetail` and `ResourceTable` showed a protected file as a
  plain link, which answers 401 in token auth. The schema's `x-karni-storage`
  now marks the field (`FieldDef.protected`), and `@karni/storage-ui` registers
  `ProtectedFileLink` (`registerProtectedFileLink` in `@karni/ui`), so both
  screens open it through a signed link. The link also asks a download path
  given as an absolute URL on another host (a dev proxy) at the client's own
  origin.
- **Fixed: ResourceTable filtered a tree foreign key with a flat list.** The
  filter bar used `ResourceSelect` (continents and countries mixed,
  alphabetical) for a relation to a tree model. It now uses `TreeSelect`, as
  `ResourceForm` does.
- **Fixed: ResourceTable paged 25 rows whatever `KARNI_PAGE_SIZE` said.** The
  table sent `page_size=25` on every request. It now sends none by default, so
  the API's page size applies and the table reads it from the first full page.
  `pageSize` still overrides, and so does the size menu. See
  [migration](docs/migrations/0.5.md#resourcetable-follows-the-apis-page-size).
- **Fixed: a code sign-in removed an unverified account's password without a
  word.** As documented, signing in with an emailed code removes the password
  of an account whose address was never verified. `otp/verify/` now adds
  `"password_removed": true` to that answer, and `OtpLoginForm` shows a toast
  saying so (`passwordRemovedNotice` replaces it, `onSuccess` gets
  `{ passwordRemoved }`).

### Fixed (packaging and release self-test)

- **The broker timeout test runs on redis-py 8 and kombu 5.7.** redis-py 8
  opens every connection with `HELLO 3`, which the test's fake Redis answered
  with `+OK`, and kombu 5.7 ships type hints, so mypy saw the test reach into
  private channel attributes. The fake server now speaks RESP2 and RESP3, and
  the test drives kombu as a worker does (a consumer, an event loop tick, then
  `close()`). It passes on redis-py 5.0 with kombu 5.3.0 and on redis-py 8.1
  with kombu 5.7. The development profile's broker socket timeout was right on
  both and is unchanged.
- **Every package's `__version__` is its release version.** `karni_ai` and
  `karni_charts` said 0.4.0, `karni_payments` 0.1.0, and four modules had no
  `__version__`. Each of the ten Python packages now reads it from its own
  distribution (`importlib.metadata`), so `[project] version` in
  `pyproject.toml` is the one place it is set. A source tree imported without
  being installed says `0+unknown`. The release check refuses a tag when a
  package's `__version__` is a literal that differs or is missing.
- **Every PyPI upload step skips existing files and honours the token.** In
  `release.yml` and `pypi-from-release.yml` the `karni-charts`,
  `karni-reports` and `karni-ai` steps lacked `skip-existing`, `password` and
  `attestations`, so a re-run after a partial publish failed at
  `karni-charts`, and a `PYPI_API_TOKEN` secret did not reach them. All ten
  steps are now alike, and the release check refuses a tag when an upload
  step differs or a package is missing from a build or upload list.
- **The npm install lines in the UI READMEs install what the peers allow.**
  `@karni/ui`'s README installed `@tanstack/react-table` without a version, so
  npm picked 9 against the `^8` peer range, and the next install failed with
  ERESOLVE. The install lines of `@karni/ui`, `@karni/ai-ui`,
  `@karni/payments-ui` and `@karni/storage-ui` now name a version inside each
  peer range, and the module UI READMEs no longer name an old `@karni/ui`
  range. A test holds every README's install line to its `package.json` peers.
- **The error page keeps its anchors visible to mkdocs.** SITE010's text
  holds a literal `<title>`, and the HTML parser mkdocs scans pages with read
  the rest of `docs/errors.md` as the title's text, so the build printed 345
  false "does not contain an anchor" lines. `python -m karni_cli.errordoc` now
  writes `<` as `&lt;` in every code's text, and a code span that holds `<` as
  a `<code>` element, which render the same. Bare placeholders such as
  `<app>/listeners.py` also show on the page now, where the browser hid them
  as unknown tags.
- **Broken links in the docs, and a test that finds them.** Five links named
  anchors their pages do not have: `deploy.md#health-checks` (the heading is
  "12. Health checks") and `admin.md#the-guide` in the settings reference,
  and `accounts.md#roles-and-object-permissions` in `docs/api.md`. They point
  at the right headings now. A new test follows every in-repository link in
  the READMEs and `docs/` and fails on a missing file or anchor, which
  `mkdocs build --strict` reports at INFO level only.
- **The release docs name every package.** `docs/releasing.md` counted five
  to twelve packages and manifests where the release has ten on PyPI and
  eight on npm, its lockstep table left out `karni-ai` and `@karni/ai-ui`,
  and its PyPI publisher table had three stacked rows from three merges. The
  `release.yml` header, the `check_release.py` docstring, `docs/stability.md`
  and the top of this file named older subsets. They now point at the one
  list in `.github/ci/check_release.py`, and a test holds the table and the
  publisher row to it and refuses a spelled-out count of packages.
- **The roadmap pages match what is merged.** Large-apps item 12 (wide models)
  said planned, item 15 said in progress with all three modules done and had
  no row for 15b (karni-ai), and app-builder item A9 said planned with its
  harness merged. Item 12 and item 15 are done, 15b has its row, and A9 is in
  progress until its runs are published. A test refuses a roadmap item the
  CHANGELOG ships while the roadmap says planned.
- **A release cannot go out with an undated changelog.** The release check
  now reads the top of this file: a tag needs `## X.Y.Z (YYYY-MM-DD)` for its
  version, and a dry run on a branch accepts `## X.Y.Z (unreleased)`.
  `docs/releasing.md` gains the step that dates the section in the release
  commit. The 0.5.0 section stays unreleased until that commit.

### Fixed (module self-test)

- **History on a resource with query hints.** `GET /<resource>/<id>/history/`
  no longer applies the viewset's `select_related` hints to the audit entries,
  so `/api/pending-changes/<id>/history/` answers 200 instead of a 500.
- **One code and one link in `api_error`.** Passing an already formatted
  `str(KarniError)` to `api_error` no longer repeats the code and the link
  (approvals APR005/APR006, impersonation IMP003/IMP004).
- **One open impersonation per actor.** A second `start/` while the actor's first
  session is open is refused with `IMP004` as the README says, and a unique
  constraint on open sessions (migration `0002`) makes it safe under two
  concurrent requests. An unswept expired session no longer blocks.
- **Chart data with a source field named like a chart field.** `data/?kind=line`
  (or `name`, `slug`, `source`, `position`) no longer answers 404 because the
  chart list's filters narrowed the lookup of the chart. The viewer's filters
  reach the source only, and a refused one is `CHART002`.
- **Extraction from a bare-host URL.** `https://example.com` and any URL ending
  in `/` no longer crash the extraction with `SuspiciousFileOperation`: the
  import job's file name no longer carries path separators.
- **Karni's own routes out of the sitemap and the menu choices.** The readiness
  probe, the health probes and the welcome page are no longer listed in
  `sitemap.xml` or offered by the menu item's "goes to" select. One list,
  `karni_site.routes.TECHNICAL_ROUTES`, feeds both, and a project extends it
  with the new `KARNI_SITE_TECHNICAL_ROUTES`.
- **A sent form without `karni-next`.** When the hidden field is missing and the
  `Referer` (or the field) names the form's own address, the 303 goes to `/`
  instead of a page that answers 405.
- **A test-provider webhook with an unknown status.** A signed event whose
  `status` is not in `ParsedEventStatus` parses with `status=None` and is
  recorded as processed with a note, as for any unmapped event, instead of a
  500 the sender would retry.
- **The `payments-admin` role ships with the module.** `karni-payments` declares
  it through the `karni.roles` entry point, so `karni migrate` creates it after
  `karni add payments` and refunds are reachable without a hand-written
  `KARNI_ROLES` entry.
- **`requires_approval` docs.** The README, the docstring, the reference and the
  agent fragment now say a field list holds updates of those fields and a create
  that sets one away from its default (never a delete), and `True` holds every
  change, create and delete.

- **Fixed: build, check, explain and the runners (self-test 0.5.0).**
  `karni build` ends in the same frontend check as `karni check`: without
  `frontend/node_modules` it skips with the install note instead of failing
  C282. `karni explain PAY004` and every module code work outside a project
  that installs the module (`karni_cli/module_codes.json`, written by
  `scripts/gen_reference.py`). `karni --help` and `karni mcp --help` show
  `karni-cli[mcp]`, and a test fails on any help string Rich would read as a
  tag. `karni schema --database bogus` is E260, `karni new` into an existing
  folder is C850 and `karni seed --volume` on a model it cannot fill is E613,
  each in place of a traceback. `karni spec validate` reports the semantic
  problems beside unknown keys in one run. `karni check --seo` says when there
  is no public site. `karni worker`, `karni beat` and `karni serve` pass
  SIGTERM, SIGHUP, SIGQUIT and an alarm on to their child and wait for it, so
  no celery process is left behind. `karni seed --reset` also wipes the rows of
  every model a seeder names (a module's table, `UserGrant`). `karni plan` and
  `karni build --dry-run` no longer report `~ navigation` for a hand-written
  page's place in `routes.tsx`. Project commands print the system check
  warnings as one line (`KARNI_SYSTEM_CHECK_OUTPUT=full` restores the full
  text, `karni check` keeps it). A spec whose navigation names `code` pages
  converges: the plan compares the settings' whole menu, and the build's
  check stops with C851 naming the routes the project must write.
  `karni suggest --json` has a `problems` list, so an empty `suggestions` after
  a failed project side is not read as clean. A `karni: allow(rule)` marker
  with no colon counts as one without a reason, and every marker on a line is
  read, in the suggestions, the architecture rules and the agent rules.
  SUG007 ignores the changes `karni plan` marks not managed.

### Fixed (project and scaffold self-test)

- **`karni add` refuses a name that is not a module.** `karni add bogus` wrote
  `karni-bogus` into pyproject.toml and INSTALLED_APPS, and then every Django
  command failed until `karni remove bogus`. A name that is neither in the
  catalog nor a module installed in the project's interpreter now stops with
  `C840` and the closest names, and writes nothing. `karni remove` still takes
  a name wired by hand or by an older karni out.
- **`karni remove` announces only what it does.** It printed a "Changes:"
  block and then stopped with `C319`. It now checks the tables first and
  prints the changes only when it will make them (`--dry-run` still shows
  both).
- **The impersonation middleware is wired by `karni add` and unwired by
  `karni remove`.** The manifest marked it manual, so `karni remove` left the
  README's `MIDDLEWARE.insert(...)` line and `karni check` crashed with a bare
  RuntimeError. Importing the middleware while the app is not in
  INSTALLED_APPS now raises a message that names `IMP007` and both fixes.
- **`karni add` and `karni remove` handle a module's UI package.** A module
  that ships one (`provides.ui` in its manifest, such as `@karni/charts-ui`)
  gets the dependency in `frontend/package.json` at the release's range, only
  when the project has a frontend, and `karni remove` takes it out again with
  the file byte for byte as before.
- **`karni new` writes no path that exists on one machine.** A checkout of
  `@karni/ui` found only because the CLI runs from a checkout is used just for
  a project inside it (a relative path). Elsewhere `frontend/package.json` gets
  the npm range. `KARNI_UI_SRC` is a choice and still writes its path, with a
  note that it is not portable.
- **`karni make deploy compose --dry-run` shows the diff** on a project that
  has the stack (every `karni new` project) instead of stopping with `C101`,
  and the regenerated file equals the scaffold's: the django health check kept
  `/readyz` only for `karni new`.
- **A new project's `.gitignore` lists `*.egg-info/`**, so the README's
  `pip install -e .` leaves no untracked folder for `karni upgrade` to count.
- **The first admin can write.** `karni createsuperuser` makes an account that
  holds the roles the routed viewsets name, as `karni seed` does for the demo
  account, so `public-read`, `staff` and `role:` viewsets no longer refuse it
  with 403. `KarniUserManager.superuser_roles` is the override.
- **An unset social client id stops nothing.** `karni build` writes
  `env.list("KARNI_SOCIAL_GOOGLE_CLIENT_IDS", default=[])`, an empty
  `client_ids` list passes startup validation, and signing in with that
  provider answers 503 `E216` naming the variable. Every other command and
  request works.
- **A feature's extra reaches the project.** `two_factor: true` needs
  `karni[2fa]` and `social_login` needs `karni[social-token]`, and nothing
  installed them, so the crm and marketplace recipes died at the migrations
  with a bare `ModuleNotFoundError`. `karni build` now names the extra on the
  `karni` dependency in pyproject.toml and, when the project's interpreter
  cannot import it, stops before the migrations with `C841` and the install
  line. The next `karni build` continues from there.
- **`karni recipes list --match` weighs what the app is.** A word that is the
  recipe's own noun (its name, or a one-word `use_when` phrase) scores 4, so
  "a booking app for a yoga studio, with online payments" ranks `booking`
  above `shop`.
- **A recipe passes its own check.** `karni.W620` (a tree-scoped role grant
  with no node on the user) is silent while `KARNI_USER_GRANTS` is on, since
  the nodes come from the grants. The data-portal recipe warned twice.
- **A karni.yaml that names a recipe says what it did not write.**
  In the /new-app flow (`app.recipe` set in an existing project) only `karni
  new --recipe` writes the recipe's own models, actions, seeds and tests. The
  first `karni build` now says so, and names the way to get them.
- **A new project starts without the legacy cache header warning.** The
  scaffold's settings set `KARNI_API_CACHE_LEGACY_HEADER` to `False` by
  default. Existing projects keep the old default and the warning.
- **The settings block `karni build` writes passes the project's own ruff.**
  `from karni.conf import env` moved from the middle of config/settings.py
  (E402) to the import block at the top.

### Fixed (generator self-test)

- **Range fields seed and pass their generated test.** A model with
  `during:datetimerange` or `nights:daterange` (optional or not) made
  `karni seed` stop at `E613` and its generated test at `E610`. Factories and
  seeds now fill a range ahead of now, one slot per row, so a `no_overlap`
  model seeds without a clash. `karni seed --volume` names a field it cannot
  fill with `E613` instead of a traceback. `assert_crud` sends an object in a
  multipart body as JSON text, as @karni/ui does, and the range serializer
  field reads that form.
- **A required relation the role cannot reference no longer fails
  `assert_crud`.** An `Event` that needs `tags` while only staff read tags
  made the generated test fail with "Invalid pk" and stopped `karni build` at
  `C281`. The run now skips the create and the PUT, and warns naming the
  field, the target's access and the ways on.
- **`karni make page --related` checks the tab's fk.** A related tab with no
  fk behind it was written, then `karni spec export` kept it, `spec validate`
  rejected it (`C561`) and `karni plan` and `karni build` refused the whole
  project (`C250`). `make page` now refuses it with `C561`, `C562` or `C563`,
  by the same rule `spec validate` applies.
- **`karni.W101` honours the marker `karni make serializer` writes.** The
  serializer `make serializer MODEL --reason "..."` wrote tripped `W101` on
  every Django command. `# karni: allow(redundant-serializer): <reason>` above
  the class now silences it, as it silences the architecture rule of that
  name. A marker without a reason still warns and says so.
- **`karni make test` picks a role whose grant reaches the model.** For a
  `Granted()` model with no owner field (an external table), it picked
  `user`, whose `'*': 'own'` grant Karni skips there, so both generated tests
  failed (`E602`, `E605`). A wildcard `own` grant now counts only for a model
  with an owner field, and `related:<key>` only for one with that scope path,
  as at boot. The test then acts as a role that reaches the rows.
- **`karni make test --role` refuses a role the project does not declare.**
  It is `C830` naming the declared roles (`KARNI_ROLES` and the added modules'
  roles), instead of a test that fails when it runs. A role picked from the
  viewset's access that nobody declares gets a note.
- **`karni check --seo` asks for each generated page's description.** The
  pages `karni make site` and `karni make view` write share a placeholder
  description, so the check failed with `SITE013` "2 pages share the
  description". It now reports the placeholder as `SITE012` on each page,
  saying where to write that page's sentence.
- **One name check for every generator.** `karni make model bad` silently
  wrote `class Bad`, while app, page and event names of the wrong form were
  refused, and `karni make app 9x` suggested `9_x`, itself refused. Every
  generator now refuses a name of the wrong form with `C103` (class names
  too: write `Bad`), and the example it gives is a name it accepts.
- **`karni.W967` advises on the project's own models only.** It warned about
  `PendingChange.action`, `GeneratedReport.status` and
  `ImpersonationSession.end_reason` with a hint to edit a model the project
  does not own. karni-approvals and karni-reports now index those fields
  (migration `0002_index_filtered_fields`), and the check skips models
  outside the project's apps.
- **An invalid page name in `karni.yaml` is `C215`.** `- About Us: blank`
  was reported as `C235` "names the entity About Us". A page key that is
  not a class name is now `C215`, naming the kebab-case form (`about-us`).
- **Models `karni build` writes pass Karni's own checks.** Every recipe's
  models tripped `karni.W965` and `karni.W967` with hints naming files the
  build owns. The build now writes a required fk of an audited or financial
  entity as `on_delete=models.PROTECT`, and a `SearchField` over the fields
  `search` names, which the default search provider reads through its index.
  `karni spec export` reads both back as the spec's own. A search through a
  `SearchField` now splits each word as PostgreSQL split the column, so a
  code such as `MT-0001` finds its row (it found nothing before), and
  medintel is rebuilt with both.

### Fixed (backend self-test)

- **`?expand=parent` nests the parent of a tree.** A tree resource accepted
  `?expand=parent` (E126 listed it) and `?expand=region.parent` through a
  relation, but answered the key: the serializer stopped at any model already
  on the path. Every level a client names now nests, the path and
  `KARNI_API_MAX_EXPAND_DEPTH` bound it, and a parent the requester cannot
  read (above a tree grant, or outside the tree resource's read scope)
  expands to `null`, with nothing of it in the answer.
- **The unversioned redirect answers a POST with 308.** With
  `KARNI_API_UNVERSIONED = "redirect"`, a POST, PUT, PATCH or DELETE to
  `/api/x/` got Django's "CSRF verification failed" page (403), with or
  without a bearer token. The redirect is exempt from CSRF now: it changes
  nothing, and the versioned view it leads to still checks CSRF for a session.
- **`karni why` names the tree grant to widen.** For a row outside every tree
  grant, the fix named a user attribute the user model lacks (the one
  `karni.W620` reports) and the role to widen to `all`. It now names the
  user grant to widen first, with the `grants.change(...)` call. Without a
  user grant of the scope it gives the `grants.grant(...)` call that adds one,
  and it names the attribute only when the user model has it.
- **Seeded slugs are the slug of the name.** `karni seed` gave a
  `SlugField(populate_from=...)` the factory's row number (`africa-0`,
  `europe-15`, `air-annual-survey-1`), and in the data-portal recipe that
  slug is the import key. A demo row now leaves it to the field: `europe`,
  with `-2` only when two names clash. A seeder or explicit factory that
  declares the slug wins, and a volume run keeps the numbered values.
- **An import suggests every column a remembered mapping does not name.**
  Once a user had confirmed a mapping for a model, the next upload took that
  mapping whole, so a new column was left unmapped even when its header was
  the field's name. A required to-many column (`tags`) then failed every
  create with "This field is required.". The remembered choices now come
  first and every other header gets the suggestion.
- **2FA says to wait after a wrong code.** django-otp refuses every code for 1
  second after a wrong one (then 2, 4, 8...), and the endpoints answered
  `invalid_code` though the code was right. `2fa/confirm/`, `2fa/disable/` and
  `2fa/login/` now answer 429 `throttled` with `retry_after` and a
  `Retry-After` header. A replayed ephemeral token gets `replayed_token`
  (401) before its code is checked, not `invalid_code`.
- **An aggregate on a relation is labelled with the row's name.** A group on
  a foreign key or a tree showed the related row's natural key, so the
  data-portal recipe's charts, legends and comparison headers read
  `europe-15` and `health-3`. The `label` is now the related row's
  `Karni.label_field` (new, experimental), else its `name`, `title` or `label`
  field, else its natural key. The `key` is still the row's id and the
  response has the same fields. A `label_field` the model lacks is `E280`.
- **No drf-spectacular error about the menu.** Every OpenAPI generation logged
  "using @extend_schema on viewset class NavigationView ... will most likely
  result in a broken schema", because the schema annotation with its
  `operation_id` sat on the view class. It is on the view's `get` now, and the
  operation is the same (`navigation`).

- **AGENTS.md is the one agent file; the tool-specific files are deprecated.**
  `karni new` writes AGENTS.md alone. It now lists the procedures for routine
  tasks, and an agent reads a request that starts with `/<name>` (such as
  `/new-app <the request>`) as that procedure, so no tool needs its own command
  files. `CLAUDE.md`, `.claude/commands/`, `.cursor/rules/karni.mdc`,
  `.cursor/commands/`, `.windsurf/rules/karni.md`, `.windsurf/workflows/`,
  `.github/copilot-instructions.md`, `.github/prompts/`, `.clinerules/karni.md`,
  `.junie/AGENTS.md` and `CONVENTIONS.md` are deprecated and removed in 1.0. A
  project that has them keeps them: `karni rules sync` keeps them up to date
  through 0.5, `--check` still reports them when stale, and sync prints one
  warning, `C860`, that names them. `karni doctor` mentions them once, and
  `karni upgrade` from 0.1 writes the old tool's files again. The welcome page
  points at AGENTS.md only. The reference apps and the scaffold keep AGENTS.md
  alone. Run `karni rules sync` once after upgrading. See
  [migrating](docs/migrations/0.5.md#tool-specific-agent-files-are-deprecated-keep-agentsmd).

### Fixed

- **A field argument its type does not take is refused, not dropped.**
  `name: "str:200:unique"` validated, showed in `karni plan` and built a
  plain `CharField(max_length=200)`: the `:unique` was silently lost, and so
  was any extra argument (`text:500`, `decimal:10:2:4`, `fk:Venue:cascade`).
  `karni spec validate` and `karni make model` now refuse it (`C216`, the
  generator's `C104`) with the type's form. `:unique` on a type that does not
  take it names `LiveUniqueConstraint(fields=[...])` in the Meta of the
  project's class, unique among live rows. `email:unique` is unchanged.
- **A recipe's own code is printed by a command, not found in the installed
  package.** After a karni.yaml started from a recipe, `karni build` said to
  copy the recipe's code "from karni_cli/recipes/<name>/files", so an agent
  went looking in site-packages, and it named "its capacity rule" for every
  recipe, the CRM's too. `karni recipes show <name> --files` prints each of
  the recipe's own files with the path it takes (`--json`: `{recipe,
  files}`), and the build and `karni recipes show` point at it.
- **`karni rules --check a.py b.py` checks both files.** The second file was
  read as a subcommand ("No such command"), so an agent checking its files
  in one call got an error and checked them again one by one. Every word
  after `--check FILE` that is not an option or a subcommand is one more
  file. `--check` repeated works as before.
- **`karni context` says how a list pages.** Nothing an agent reads said that
  lists answer 50 rows a page in the model's ordering, so an agent that
  ordered a list by name and created rows in its own test runs missed its new
  row on page 1. A new `API:` line (experimental) states the envelope, the
  page size, the `?page_size=` cap and the default order, read from the
  project's paginator.
- **A generated test that fails on a rule only code enforces says how to
  declare it.** When `perform_create` refused staff, `assert_crud` reported
  "answered 403, expected 201" and the agent changed `access` by trial, with a
  build after each try. A 403 where the declaration admits the request now
  says something else refused it and names the karni.yaml way (`create:
  role:<slug>`, or a role's grants without `:delete`). When a create body
  chooses the owner, `assert_isolated` says whether the declaration stamps
  that field (then the project's `perform_create` or serializer took it from
  the body) or names `owned:<field>` for `write` or `create`.
- **`karni spec validate` names the access rule a near miss stands for.** An
  access value such as `staff`, `signed_in`, `own` or `owner:member` was
  refused with the list of words and no word of which one was meant, and
  `delete:` in `access` was an unknown key with no hint. C217 and C232 now
  end with "Did you mean role:staff?" (`authenticated`, `owned:<the owner
  field>`, a declared role in its own case), the fix starts with the rule to
  write, and C212 on an access key names the slot that covers it (`delete`,
  `update`: `write`, with the grants that keep a role from deleting). A
  grant scope of `none` (C218) says that a role is kept from an action by
  leaving the action out of its grants.
- **The new-app procedure says how to write access, and `karni explain access`
  says the rest.** In the token benchmark a coding agent that followed
  `/new-app` spent about half its tool calls reading Karni's installed source
  (`karni/api/access.py`, the accounts models, the test generator) to find how
  karni.yaml says "anyone signed in reads and staff write" or "a member owns
  their rows", and rewrote `access` four or five times with a build after
  each. The procedure is five steps now (the build prints the plan itself),
  followed by a short reference: the access words and the common rules, the
  shape of a list (`{count, next, previous, results}`, 50 a page, newest
  first), what `seed` puts in the database, and how code makes an account
  with a role. `karni explain access` prints every access word, the common
  rules, grants per action, an action's own `access=` and why a rule only
  code enforces fails the generated tests. Rule K109 points at it. `karni
  explain fields` prints every field type with what it generates (in a
  validation run an agent looked for a never-negative integer in the
  installed source: it is `quantity`), and the procedure's first step names
  it.
- **`karni build` and `karni check` print a short summary.** A build printed
  the whole plan again before its steps (30 lines and more for a new app,
  after `karni plan` had printed it), and a passing `karni check` printed
  jscpd's report table. A coding agent reads that output back on every later
  turn. The build now prints the plan as one line, `plan  24 changes, 0
  risky: entities 4, access 4, ...`, with each risky change under it, and
  `karni build --verbose` prints every change as before. A frontend pass
  adds nothing to `karni check: ok`. A failure still prints the tools'
  output, and `karni check --verbose` always does.
- **`karni build` wrote demo rows that neither the spec nor `karni plan` named.**
  Every table a build created got 10 demo rows and the demo login, unless
  `seed` gave it `0`, while `karni plan` listed seed changes only for the
  entities `seed` names. In the database the app runs on those rows mixed
  with the ones its users and its tests create: a coding agent's own
  acceptance run read the first page of a list sorted by name and missed the
  row it had just created. The build now seeds only the entities `seed`
  names, and the seed step says when the new tables start empty. `karni
  seed` still fills every table on request. The recipes name every entity,
  so `karni new --recipe` builds the same demo.
- **A viewset's own action named `move` was not routed on a flat model.**
  `BaseViewSet` hides its tree actions (`tree`, `children`, `ancestors`,
  `move`, `access_forest`) on a model that is not a tree, and `facets` and
  `tagged` where no taxonomy needs them. It hid them by name, so a project's
  own `@action def move` (a deal moved through a pipeline, a card between
  columns) answered 404. Only Karni's own actions are hidden now.
- **No AI tool or company names in the packages and docs.** The PyPI and npm
  descriptions, the package keywords, the READMEs, the docs site, the
  scaffold and the examples say "coding agent" and name no tool. Only the
  karni-ai module names its providers. `scripts/check_tool_names.py` (CI)
  fails on a name outside the exceptions in `scripts/tool-names.toml`.
- **The token benchmark names no agent.** It takes the agent CLI from
  `--agent` or `KARNI_BENCH_AGENT` and the model from `--model` or
  `KARNI_BENCH_MODEL`, and the Karni condition's prompt asks for the new-app
  procedure in words, so it needs no tool's own command files.
- **examples/medintel mounted @karni/ui from one machine's path.** Its
  `docker-compose.yml` now mounts the repository's checkout by its relative
  path, as EventHub does.
- **docs/robots.txt** lets every crawler read every page with one rule.
- **Security: a wildcard role no longer impersonates or approves.** The
  scaffold's `user` and `customer` (`"*": "own"`) and `staff` (`"*": "all"`)
  roles reached every action a model declares, so once karni-impersonation
  was added any signed-in user could act as another user of the same grants
  (201 with that user's tokens), and once karni-approvals was added the owner
  of a row could approve someone else's change to it. A model now lists in
  `class Karni: explicit_actions` the actions only a grant that names them
  reaches, and a wildcard in a role or a user grant skips them. The modules
  mark `impersonate`, `approve` and `reject`. `karni check` refuses a name
  that is not one of the model's actions (`karni.E290`). The next
  `karni migrate` takes the grants back from wildcard roles: grant them by
  name to the roles that need them. See
  [migrating](docs/migrations/0.5.md#wildcard-grants-skip-impersonate-approve-and-reject-security).
- **The admin soft-deletes a row a `PROTECT` foreign key points at.** The
  row's Delete page and *Delete selected* ran Django's hard-delete collector
  on soft-delete models, so a row with `PROTECT` children was refused ("Other
  rows depend on them") while the API soft-deleted it (204). Since `karni build`
  writes `PROTECT` on the required foreign keys of audited models, no dataset
  of the data-portal recipe could be deleted from the admin. A soft delete now
  names only the selected rows, both pages say the rows that refer to them are
  kept, and *Hard delete selected* keeps the cascade list and the refusal.
- **The inputs of the admin's tabular inlines have a name.** The user page's
  grants inline (`#id_user_grants-0-permission` and the rest of its row) and
  every generated inline rendered their inputs with no label, which axe
  reports as `label` (critical). Each input now carries an `aria-label` with
  its column's name, and the parts of a date and time field say which part
  they are.
- **`natural_key = ["name"]` fails `karni check`.** A list passed the check,
  then every request that read the model answered 500 ("natural_key names
  \"['name']\", which the model does not have"). `karni check` now refuses a
  `natural_key` or `import_key` that is not one field name of the model with
  `karni.E291`, which names the string form, and the readers raise the same
  message. A natural key stays one field: a cell of a file carries one value.

## 0.4.0 (2026-10-22)

- **PostgreSQL is the default, everywhere.** `pip install karni` now brings
  the PostgreSQL driver (`psycopg[binary]`), and the quickstart runs on
  PostgreSQL: `docker compose up -d --wait db` starts the project's own
  PostgreSQL 16, which a new project's `docker-compose.yml` now publishes on
  localhost only (`KARNI_DB_PORT` changes the port). SQLite is the no-Docker
  alternative, one `DATABASE_URL` away, without the guarantees only
  PostgreSQL gives.
- **Focus follows navigation, and a table is one Tab stop (@karni/ui).**
  `Layout` moves focus to the new page's heading after a client-side route
  change and announces the page title. It stays put on the first load, when
  only search params change, and when the page took focus itself.
  `routeFocus={false}` turns it off. `ResourceTable` is a WAI-ARIA grid with
  a roving tabindex: Tab enters and leaves the table, arrow keys move between
  rows and cells, Enter opens a row and Space toggles its selection. A 50-row
  page went from 205 Tab stops to 1. The table's role is now `grid`, and
  `keyboardNavigation="native"` restores the plain table.
- **OpenAPI enums are named after their model and field.** Two choice fields
  with the same name but different choices no longer get hash names such as
  `Status469Enum`. `karni.api.schema.postprocess_schema_enums` names them
  `<Model><Field>Enum` (`RefundStatusEnum`), with the app label in front when
  two apps have a model of the same name. `ENUM_NAME_OVERRIDES` still wins,
  and drf-spectacular's own hook restores its names.
- **The modules are tested on PostgreSQL.** CI runs karni-payments,
  karni-approvals and karni-impersonation on PostgreSQL 16 on every Python
  version, through the same overlay as the core. A pending change in
  karni-approvals now lists its fields in the model's order on PostgreSQL
  too (`jsonb` stores keys shortest first).
- **Scaffold comments in plain sentences.** The comments and the description
  in a new project's files no longer use em dashes.
- **Messages in plain sentences.** What the framework, the `karni` command,
  the modules and @karni/ui print or show (errors, system checks, `karni why`,
  `karni queries`, the query log, test helper failures, admin pages, emails,
  UI status text) no longer uses semicolons or em dashes. A few formats
  changed: the query log reads `GET /path 200: 3 queries, 2 duplicated`, a
  budget overrun reads `ran 28 queries against a budget of 8`, and
  `karni explain -` still recognises both the old and the new forms. A CLI
  error that ends in a command prints its docs link on the next line.
  Empty values show Django's `-` in the admin and `EmptyValue` in @karni/ui
  (`Select`'s default clear label and `DataChart`'s missing values). Tests in
  a project that match the old wording, or the old dash option label, need
  the new text.
- **Saving your prompts, suggested once.** The one-time tip in
  `karni doctor` and `karni check` now says what Gigai Chronicle is for (it
  keeps every prompt you give an agent, and `karni context --with-history`
  reads it back) and how to install it. It still says it is by Karni's
  author, still appears once per project, never in CI, and
  `karni config set suggest_tools false` silences it. The README, the AI
  guide and a new project's README mention it as optional.

- **Plainer wording across the docs, error codes, CLI help and agent files.**
  The documentation, the error code explanations and fixes, `karni --help`,
  the settings reference, the agent rules and procedures, and the header of
  the generated AGENTS.md and its siblings no longer use semicolons or em
  dashes, and read as plain sentences. No code, setting or command changed.
  Error code entries are headed `E104: title`. Run `karni rules sync` to
  pick up the new adapter wording. EventHub measures 619 lines of project
  code (the restore listener added 4).
- **Fixed: exporting a nested relation crashed.** A serializer that nests
  related rows (`many=True`, or `?expand=`) made CSV and XLSX exports fail
  with `TypeError: unhashable type: 'dict'`. Nested rows now export by the
  related model's natural key, the same as a plain relation.
- **Fixed: restoring a deleted row skipped its listeners.** New
  `karni.events.on_restored`, the counterpart of `on_deleted`. It runs inside
  the restore's transaction, so a listener that raises undoes the restore.
  `SoftDeleteModel.delete()` and `restore()` now run in a transaction with
  their listeners. The admin's delete and restore actions now go row by row,
  so `on_deleted` and `on_restored` run there too (they used one bulk
  `UPDATE` and fired nothing). A row a listener refuses is reported and the
  rest are restored. EventHub uses this to take a restored booking's seats
  again. A sold-out tier refuses the restore with E985.
- **Fixed: duplicate OpenAPI operation IDs.** `GET <resource>/import/` and
  `GET <resource>/import/{job}/` shared one ID, and so did the two
  effective-permissions routes, so generated clients got `_retrieve_2`
  names. A route that ends in a path parameter now gets `_by_<param>`, for
  example `events_import_by_job_retrieve`. Clients generated from the schema
  rename those two functions. The standard detail IDs do not change.
- **Fixed: booking one slot at the same moment could fail with a 500.**
  PostgreSQL sometimes settled several concurrent writes against a
  `no_overlap` constraint with a deadlock instead of the overlap error.
  Writes to one resource (one room, say) now take turns through a
  transaction-scoped advisory lock, so the second writer sees the first
  one's row and gets the 409 (E984).
- Query budgets no longer count `SAVEPOINT` statements or those advisory
  locks. They come from `transaction.atomic()` nesting and locking, not from
  reading data.
- **Typed fields: the database enforces what a value is (`karni.fields`).**
  `MoneyField` (NUMERIC(19,4), a declared currency, floats refused with
  `E962`, a declared rounding rule, and `quantize`/`split`/`allocate` that never
  lose a cent), `PercentField` and `QuantityField` (CHECK bounds),
  `EmailField` (unique on `LOWER(email)`), `SlugField` (generated,
  collision-free), `PhoneField` (E.164 CHECK), `CountryField`/`CurrencyField`
  (CHECK against shipped ISO 3166-1 / ISO 4217 lists), `JSONField(queried=True)`
  and `ArrayField` (GIN), and `SearchField` (a generated tsvector with a GIN
  index the default search provider matches through). Unique Karni fields and
  the new `LiveUniqueConstraint` are partial on soft-deletable models, so a
  deleted row frees its value. Every guarantee is proven with raw SQL on
  PostgreSQL and, where portable, SQLite. New checks: `E960` (a FloatField
  named like money fails boot), `W965` (CASCADE on a financial or audited
  model), `E964`/`W964` (a field or guarantee the configured database lacks),
  `W967` (a searched, filtered or ordered column without an index), plus
  `E961`, `E963`, `E968`, `E970`. `class Karni:` gains `append_only` (BRIN),
  `cascade`, `financial` and `not_money`. `karni schema` (`manage.py
  karni_schema`, `--json`) lists every column, constraint and index, why it
  exists and whether the database has it. `karni.accounts` 0005 creates
  `btree_gist`, and `CreateExtension` names the exact SQL (`E966`) when the role
  may not. `karni make model` gains `money[:EUR]`, `percent`, `quantity`,
  `email[:unique]`, `slug[:source]`, `phone`, `country`, `currency`,
  `json[:queried]` and `array:<type>` (`email`, `slug` and `json` now write
  the Karni fields). Rule K114. See [docs/fields.md](docs/fields.md).
- **Lifecycle columns and limited resources, enforced by the database**
  ([docs/lifecycle-and-capacity.md](docs/lifecycle-and-capacity.md)).
  `karni.fields.StateField(states=..., transitions=...)` declares a status
  column's states (a `CHECK` on the column) and its legal moves:
  `row.transition("status", "confirmed")` or assignment + `save()` is checked
  against the state the row was loaded with (`E980`, `E982`, a 400 in the
  API), written with a conditional `UPDATE ... WHERE status = <loaded>` so two
  concurrent transitions never both succeed (`E981`, a 409), recorded in the
  change log (action `transition`) and announced by
  `karni.lifecycle.state_changed` / `@on_transition`. The OpenAPI schema
  carries `x-karni-transitions` and `x-karni-initial`.
  `karni.fields.CapacityField(total=...)` is a counter the database keeps
  between zero and its total, consumed only with `karni.capacity.reserve()` /
  `release()` (a locked, conditional `UPDATE`, with `E985`, a 409, naming what
  is left). `class Karni: no_overlap = NoOverlap("room", "during", ignore=...)`
  adds a PostgreSQL `EXCLUDE USING gist` constraint (creating `btree_gist`
  when first applied) that ignores soft-deleted and released rows (`E984`, a
  409 naming the existing row). Off PostgreSQL it is not enforced and
  `karni.W980` says so. New: `karni.fields.DateRangeField` /
  `DateTimeRangeField`, `karni.models.GuardedModel` (part of `BaseModel`),
  `karni make model` types `state`, `daterange`, `datetimerange` and
  `capacity`, agent rules `K115` and `K116`, codes `E980`–`E988`, `W980` and
  `C370`–`C372`. EventHub's ticket tiers and bookings use them (619 lines of
  project code, measured).
- **`karni why`: an access decision explained by the code that makes it.**
  `karni why events/<id> --as alice@example.com [--action update]`,
  `karni why events.<field> --as ...`, `karni why-empty events --as ...` and
  `karni why 403 <request-id>` (a request the dev server recorded) print the
  user and roles, the grants that applied and where each comes from, the gate
  and every part of `read`/`write` against the row, the row's values
  (redacted like the change history), the result, `file:line` and one
  concrete fix. It adds `--json` for agents, `why`/`why_empty` on `karni mcp`,
  and rule `K015`. The verdict comes from running DRF's own gate and lookup in a
  rolled-back transaction while the access layer records its decisions
  (`karni.api.access.trace`). `Predicate.explain()` takes a predicate apart
  with the same folds `|` and `&` use. A test matrix checks the verdict
  against the API for every user, viewset, action and row of the test app.
  New: `karni.why`, `manage.py karni_why`, `BaseViewSet.base_queryset()`,
  `karni.vetoes.first_veto`, `karni.accounts.roles.grant_rows` /
  `grant_sources`, and codes `E901`–`E908`, `C310`–`C312`. See
  [debugging](docs/debugging/why.md).
- **Debugging: one request id everywhere, a development capture, and
  `karni trace` / `karni replay` / `karni explain --failure`.** Every
  request gets an id (`X-Request-ID` on the response, where a client's value is
  accepted only in development or from a trusted proxy,
  `KARNI_REQUEST_ID_TRUST_HEADER`) that follows its Celery tasks and their
  retries (a message header), its email (`X-Karni-Request-ID`), outgoing
  calls (`karni.tracing.outgoing_headers()`) and the change log
  (`ChangeLog.request_id`, `ChangeBatch.request_id`, migration
  `karni_audit.0003`). With `DEBUG` on, Karni writes `.karni/requests/`,
  `.karni/failures/` and `.karni/trace/` under the project, bounded
  (`KARNI_DEBUG_CAPTURE_KEEP`, `KARNI_DEBUG_TRACE_DAYS`) and redacted by
  the change log's rules plus known secret values. With `DEBUG` off nothing
  runs. `karni trace` follows a request through its async work in order,
  `karni replay [--as USER]` re-runs it against the current code (rolled
  back unless `--commit`), and `karni explain --failure` turns a crash into a
  brief. The same three are MCP tools and agent rules K030–K032. New codes
  E920–E924, W920, C320–C323. karni-payments links a webhook delivery to
  the checkout it settles. See [debugging](docs/debugging/capture.md).
- **Debugging: `karni explain -` and `karni queries`.** `karni explain -`
  reads a pasted traceback, test failure or log line (stdin) and names the
  Karni failure in it: a registered code, an agent rule, a query-count
  failure, a CSRF/CORS refusal, an access outcome or a documented
  framework-adjacent failure (driver, database, migrations, settings, Redis,
  OpenAPI), with the cause, the first project frame, the fix and the docs
  link, or says plainly that it does not recognise it. `karni queries
  <endpoint> --as <user>` runs one endpoint in-process (writes rolled back),
  records every SQL statement with its stack and groups the repeated ones by
  the serializer field and relation behind them, with the optimiser's reason
  and the exact hint (`--json`, `--explain`, `--all`). The optimiser now
  records its blind spots (`karni.api.optimizer.blind_spots`). MCP tools
  `explain_text` and `queries`, agent rules K013 and K014, and codes E940–E943,
  C340, C341. See [debugging](docs/debugging/explain.md).
- One brand across the welcome page, the admin and `@karni/ui`: the same
  colours in light and dark, radius, font stack and dark-mode switch (the
  `dark` class on `<html>`, following the system preference by default). The
  `karni` package ships `@karni/ui`'s token stylesheet as the static file
  `karni/tokens.css`, a byte-for-byte copy that a test keeps identical. The
  admin loads it through `UNFOLD["STYLES"]` with `karni/unfold-theme.css`.
  In the admin, unfold's primary scale and text colours now read the tokens (`@karni/ui`'s
  near-black primary in light mode, near-white in dark, replacing the indigo
  scale), its neutral scale holds the tokens' gray values, `BORDER_RADIUS` is
  `var(--karni-radius-md)` and the font is `@karni/ui`'s system stack instead
  of Inter. Retheme the admin like the frontend, with `--karni-*` overrides in
  a stylesheet appended to `UNFOLD["STYLES"]` ([admin](docs/admin.md#theming)).
  The welcome page inlines the tokens instead of its own palette. Karni's
  admin pages (import, permission matrix, effective permissions) share
  `karni/admin-pages.css`, with no colour literals and no dark-mode duplicates.
  On a tablet the matrix shows several roles beside a narrower model column,
  the template downloads and the effective-permissions link are 44px buttons,
  and on touch screens unfold's sidebar rows, inputs, selects and save buttons
  are 44px. The hard-delete confirmation uses unfold's layout and buttons (its
  buttons rendered as plain text). Account emails use the brand's colour values.
- `@karni/ui` forms: `ResourceForm` validates when a field loses focus (not
  per keystroke, and `validationMode` / `reValidateMode` change it), puts every
  DRF error shape on its field, shows a focusable summary when more than one
  thing fails, words 401/403/409/429/5xx and offline failures in a banner with
  "Try again", never loses typed input, shows a skeleton shaped like the form,
  "You can't edit this event" on a 403, disables the fields while saving
  (`PendingButton`), submits with Enter and Ctrl/Cmd+Enter, autofocuses on
  create, and wires labels, `aria-invalid`, `aria-describedby` and
  `aria-required` for every field kind. Unsaved changes: `beforeunload` while
  dirty (`guardUnsavedChanges`), `onDirtyChange`, and
  `useUnsavedChangesGuard` for a router's blocker. New `slots`
  (`defaultResourceFormSlots`), `submitLabel`, `autoFocus`, `resourceLabel`.
  Fixed: an empty optional email or URL field no longer blocks the submit, and
  a created form now starts over after saving (it kept the typed values).
  `ResourceSelect` pages through the API instead of showing one page (scroll,
  "Load more", keyboard), renders only the rows in view, keeps results while
  a search loads, says when search is unavailable, tells "no venues yet" from
  "no match", has loading, error, 403 and offline states, labels preselected
  ids in one `?id__in=` request where the API has it, never shows a bare id,
  forwards its ref and takes `onBlur`, `aria-*`, `slots`
  (`defaultResourceSelectSlots`), `searchable`, `idsFilter`. Input, Textarea,
  Select, Checkbox, Switch and FileUpload draw `aria-invalid` with the
  destructive tokens. `Select` and `FileUpload` take `aria-describedby`,
  `aria-invalid` and `onBlur`. A slow `PendingButton` keeps its accessible
  name. `useSchema` returns `refetch` and `isFetching`.
- `@karni/ui` unhappy-state kit: `describeError` words any failure in plain
  words (never a status code), `ErrorState`, `PermissionDenied`,
  `PendingButton` (progress after 500ms, keeps its width), `useDelayedFlag`,
  `useOnlineStatus`. Dark mode for apps: `ThemeProvider`, `ThemeToggle` and
  `KARNI_THEME_SCRIPT` (follows the system until the user chooses), and
  `karniTheme()` from the new `@karni/ui/vite` entry, which puts the script
  first in `index.html`'s `<head>`. A project from `karni new` has all of it
  wired, with the toggle in the sidebar footer.
- `karni ui detect`: adopts the frontend's design system as `@karni/ui`'s
  tokens, in one file the project owns (`karni-theme.css`, imported after
  `@karni/ui/styles.css`). shadcn/ui: every token references the project's
  own variable (`var(--primary)`, or `hsl(var(--primary))` for Tailwind 3
  HSL channels) on `:root, .dark`, and `karni-primitives.tsx` registers the
  project's shadcn components as Karni's primitives. Otherwise a Tailwind
  theme (`@theme`, or the `tailwind.config` Node evaluates), a Material UI,
  Chakra UI or Mantine theme (literal values read statically), or Karni's
  defaults listed for editing. The report lists every token mapped and every
  value not mapped with the reason (`--json` for agents, `--dry-run` to
  preview). An edited file is never overwritten without `--force`. New error
  codes C301-C304. `karni new` does not write the file (nothing to detect in
  a fresh project). See [docs/theming.md](docs/theming.md).
- `@karni/ui` ResourceDetail, ResourceImport, ChangeHistory, LoginForm and
  AuthGuard handle every unhappy state through the kit, each with `slots`
  (and `defaultXSlots` to wrap). ResourceDetail shows a loading placeholder in
  the record's own layout, header included (no layout shift). A 404 shows
  "Couldn't find this event" (worded so an out-of-scope record is not
  confirmed to exist) with a `back` action, and a 403 shows "You can't view
  this event". Retry refetches the schema when that failed, and offline
  reloads by itself. `title`/`actions` may be functions of the record. Edit
  and Delete come with `onEdit`/`canEdit`, `enableDelete`/`canDelete`/`onDeleted`
  (delete asks first and reports a refusal in the dialog). A field the role
  may not read has no row at all. An empty value is the new shared `EmptyValue` (an en
  dash read as "empty"), also used by ResourceTable (which now treats `""`
  as empty) and ChangeHistory. ResourceImport shows no form when the role may
  not import, keeps the file after a failed upload, confirms a commit with
  its counts, announces progress by the quarter, and its tables have
  captions and header scopes. LoginForm tells wrong credentials from
  throttling, server errors and a dropped connection, wires the message to
  the fields and focuses the email (`autoFocus`). AuthGuard can explain a
  refusal (`explain` gives a sign-in prompt for anonymous visitors and
  PermissionDenied for a role without access, and `anonymous`/`denied` replace
  one case). Deprecated: a guard with no `fallback` and no `explain` still
  renders nothing, as in 0.3, and warns once in development. Version 1.0 makes
  `explain` the default (`fallback={null}` keeps rendering nothing).
  Behaviour changes: a non-HTTP sign-in failure no longer reads as wrong
  credentials. ResourceDetail's empty dash is "–" (was "—"), and its error
  panel no longer shows a raw error message.
- `@karni/ui` primitive registry: `<KarniProvider primitives={{ button: Button,
  input: Input, select: {...} }}>` renders every Karni component with the
  project's own primitives (roles `button`, `input`, `textarea`, `checkbox`,
  `switch`, `label`, `skeleton` and the `select` family), keeping Karni's
  schema-driven behaviour. shadcn/ui's components fit the contract as they
  are. `KarniPrimitivesProvider` and `useKarniPrimitives` are exported.
- `@karni/ui` design tokens: every visual value in every component now
  resolves from a CSS custom property in `--karni-color-*`, `--karni-space-*`,
  `--karni-radius-*`, `--karni-font-*` or `--karni-shadow-*` (plus stacking,
  opacity, motion and line widths). The preset maps Tailwind's scales onto
  them, so one stylesheet rethemes every component. Colours take any CSS
  colour. Motion drops to 0ms under `prefers-reduced-motion`. New ESLint rule
  `karni/no-style-literals` and a test that compiles every component class
  keep literals out, and `npm run build` runs the lint. Every Storybook story
  renders pixel-identical before and after, light and dark. The 0.3 HSL
  triplet names (`--karni-primary`, ...) still work and are deprecated
  ([docs/migrations/0.4.md](docs/migrations/0.4.md)). ResourceDetail's section
  background now uses the shared `muted-subtle` shade (50% muted, was 40%).
- `@karni/ui` app shell, keyboard and screen readers: `Layout`, `Page`,
  `Modal`, `Toaster`, `EmptyState`, `Stat`, `DataChart` and `FileUpload` take
  `className` and `slots` (`slots={{ NavLink: RouterLink }}`), with exported
  slot contracts and `default*Slots`. `ModalTitle` and `ModalDescription` are
  exported. Layout's mobile drawer is a modal dialog (focus trapped and
  returned to the menu button, Escape closes, labelled) and the shell starts
  with a skip link. Nav links, SelectTrigger and the toast close buttons show
  a keyboard focus ring. Toasts are announced by urgency (errors assertive)
  and pause while hovered or focused. FileUpload announces refused files,
  takes `error`, `uploading`, `aria-invalid`, `aria-describedby` and
  `aria-labelledby`. DataChart is focusable (the arrow keys read point by
  point), gets a generated summary and `loading`, and keeps its axis labels
  legible on phones. Stat takes `loading`, and a zero delta reads "Unchanged"
  (it read "Increased by +0"). `Input`, `Textarea`, `SelectTrigger` and
  `Checkbox` show a destructive border under `aria-invalid`. Contrast: token
  values change so every pair the components use reaches WCAG AA in both
  themes (in light `muted-foreground`, `destructive`, `input`, `chart-2` and
  `chart-3`, in dark `destructive`, `destructive-foreground` and `input`), checked by
  a new test, and the dark theme's modal and drawer scrim dims the page (it
  lightened it). axe-core runs over every Storybook story in both themes in
  CI (WCAG 2.x A and AA) and fails the build on any violation. A story turns
  one rule off only with a written reason. Dialogs are never taller than the
  viewport (they scroll inside), and a busy pagination button keeps its name.
- `@karni/ui` ResourceTable in every state and at real size. Each state is its
  own screen and a replaceable slot (`slots`, `defaultResourceTableSlots`):
  a loading outline of the real layout (nothing moves when data arrives),
  "No events yet" with the create action (`onCreate`, `createLabel`) apart
  from "No events match" with "Clear filters", errors in plain words with a
  retry, a failed refresh that keeps the rows, "You can't view events" for a
  403 (4xx are no longer retried, except 408 and 429. Anything else retries as
  the app's QueryClient `retry` default says, so `retry: false` shows the
  error at once), offline, and progress
  after 500ms with controls that do not double-fire. Row actions follow the
  schema's `x-karni-access` rules for the signed-in user (`canCreate`,
  `canEdit`, `canDelete` override). Delete failures are reported (row delete
  now confirms in a dialog instead of `window.confirm`). Bulk actions confirm
  destructive work with the count, may return `{ failed: [{ id, reason }] }`
  to mark failed rows, and show progress. Page, page size, sort, search and
  filters live in the URL (namespaced, and Back works), with `syncUrl`,
  `urlNamespace` and `stateStore` for a router. There is a page size
  choice, first/last and jump to page. Wide tables scroll in their own box with
  a sticky header and a frozen first column. Compact rows and hidden columns
  are remembered per user. Below `cardBreakpoint` (the table's own width), rows
  render as cards. Rows open
  from the keyboard, checkboxes are named after their row, and page, sort,
  selection and loading changes are announced. The parsed schema now carries
  each operation's `access` rule. Changed wording: the empty screen says "No
  events yet" (was "Nothing here yet"), the select-all checkbox "Select all
  events on this page", row checkboxes "Select <row>", filter "All" items
  "Status: All", and list errors read like every other error ("Something went
  wrong on our side", "Try again").
- The README opens with why Karni exists, then says what problem it solves,
  how, what you get and what you still write. The canonical description now
  leads with the same framing (your agent writes only your domain, and the rest
  is a package you upgrade) on the GitHub About, PyPI, npm, the docs homepage,
  the FAQ and llms.txt. `scripts/check_description.py` also checks the FAQ's
  first answer and the README's first two sections (order, the story's
  180-word limit, the four answers in order, no marketing words), and writes
  the homepage's description quoted.
- All five Python packages (`karni`, `karni-cli`, `karni-payments`,
  `karni-approvals`, `karni-impersonation`) are on PyPI (0.3.1). The README's quickstart installs them with a plain `pip install`.
- **Security: a row outside the requester's row scope stays hidden on every
  response.** An audit probed row-scope denials (a user who may list a
  resource but not one row in it). The row itself was already treated as
  missing everywhere (404 on detail and the write verbs, absent from lists,
  filters, search, ordering, exports and the admin). Four paths leaked
  *related* rows and are fixed:
  - A write's response (`PATCH`/`PUT`/`POST …?expand=`), and any response of
    a viewset with `optimize = False` or a `select_related` /
    `prefetch_related` hint, embedded related rows (and listed to-many ids)
    outside the target's read scope. The generated serializers now check
    related rows at render time (`karni.api.related`): no extra query on the
    optimised path, one per related model and page otherwise.
  - An export named an unreadable related row by its natural key (a venue's
    name where the API shows only its id). It now keeps the id, and the
    admin's export names related rows as far as the admin's row scope shows
    them.
  - `?ordering=` on a to-many relation repeated each row once per related
    row, readable or not (and pushed others off the page), and on a forward
    relation sorted by the related model's `Meta.ordering`. Behaviour change
    for API clients: to-many and reverse relations are no longer orderable
    by default, and `?ordering=<relation>` sorts by its key column. An
    explicit `ordering_fields` is unchanged.
  - A relation in explicit `filterset_fields` filtered by the key of a row the
    requester cannot read (200) but refused a missing one (400). Its choices
    are now the readable rows (`KarniFilterSet`), so both answer 400.
- `karni.testing.assert_row_hidden(client, "/api/events/", row, visible=…)`
  proves in one line that a row outside the client's row scope behaves as
  "does not exist" on every API surface: detail and write verbs (compared
  with a missing key), detail actions, the list and its count, filters,
  search, ordering, `?expand=` and id lists from every related resource
  (writes included), and every export format.
  `assert_admin_row_hidden(staff, row, visible=…)` does the same for the
  admin's changelist, change, history and delete views. Each check runs on
  its own (`checks=["export"]`), `probe=` takes a `HiddenRowProbe` subclass,
  and a run that proves nothing (the client cannot list, or sees no row)
  fails with the new code `E616`. `assert_isolated` now runs the same probe on
  the other principal's row (and probes PUT, where a 403 on a write passes only when
  a missing row gets 403 too), so tests `karni make test` writes get it
  without a change.
- `karni check` exits 1 when only eslint fails (a raw `<table>` in a page, any
  `karni/*` rule). It printed `FAILED` but exited 0, so CI let it through.
- `karni` commands no longer end in Django's traceback when the project's
  database is not ready. On the host, a command that starts Django first
  checks that the database driver loads, and one that opens the database
  (`migrate`, `seed`, `sync-roles`, `createsuperuser`, `serve --local`,
  `test`, `beat`, `manage`) that the server answers. A missing driver is
  `C012` (install `psycopg[binary]` into the project interpreter, or use
  Docker) and an unreachable database is `C013` (with the address, the
  driver's error, and a note when `.env` is missing or `db` is the compose
  host). Captured commands (`karni context`, `karni types`) are checked only
  after they fail, so they cost nothing when the project works.
  `KARNI_DB_CHECK=false` skips the check. `karni check` still runs the
  frontend checks when the backend cannot start.
- Releases can publish npm with an `NPM_TOKEN` repository secret instead of
  trusted publishing, like `PYPI_API_TOKEN` for PyPI ([releasing](docs/releasing.md)).
- The `karni` command as a container image, `ghcr.io/cbsshekhawat18-lab/karni`
  (linux/amd64 and arm64), built from the PyPI release after every release
  and listed under the repository's Packages. It runs the CLI on machines
  without Python 3.12: `docker run --rm -u "$(id -u):$(id -g)" -v "$PWD:/work"
  ghcr.io/cbsshekhawat18-lab/karni new "Ticket Shop"`.
- `karni`, `karni-cli`, `karni-payments` and `karni-approvals` are on PyPI
  (0.3.1). The README's quickstart installs them with a plain `pip install`.
  Installing from a checkout is for unreleased changes only.
- `@karni/ui` and the three module UIs are on npm (0.3.1). The README's
  quickstart installs the frontend with a plain `npm install`, and `karni new`
  no longer says `@karni/ui` is unpublished.
- Tailwind 4 for new projects: `karni new` sets up Tailwind 4 through
  `@tailwindcss/vite`, loading the same `@karni/ui` preset with `@config`, and
  Vite 8. New `@karni/ui/tailwind-v4.css`, imported after Tailwind in a
  Tailwind 4 project, keeps a bare `border` on the `--karni-border` token.
  `@karni/ui` keeps working with Tailwind 3: every Storybook story (light and
  dark) and every page a new project generates render pixel-identical under
  Tailwind 3 and 4. The form and sign-in field gaps no longer use `space-y`
  (Tailwind 4 moved its margin onto the inline label, which ignores it).
- Development tooling: Vite 8, Vitest 5, Storybook 10 (with
  msw-storybook-addon 3) and Tailwind 4 in `@karni/ui` and the module UIs.
  CI and releases run on Node 24 (Node 20 is out of support, Vitest 5 needs
  22.12 or later, and npm trusted publishing needs npm 11.5). The Pages and
  artifact actions are on their current majors. `npm audit` reports nothing, dev
  dependencies included.

## 0.3.1 (2026-10-20)

A patch release: security updates to the development tooling, Vite 6.4 for
new projects, and publishing to PyPI. No public API changes.

- The release workflow publishes to each registry separately:
  `KARNI_PUBLISHING` names the registries that are set up (`pypi`, `npm`,
  `pypi,npm` or `true`), and PyPI uploads one project at a time, core first,
  with `skip-existing`, so a missing trusted publisher cannot half-publish a
  release. The GitHub release carries the npm tarballs too.
- Development tooling upgraded, closing every Dependabot alert (52, all in
  build and test tools, none in what the packages ship): Vite 6.4, Vitest 4.1
  (which drops tinypool), vite-plugin-dts 5 (API Extractor, and with it
  sprintf-js, is no longer installed), typescript-eslint 8 in the module UIs,
  and overrides for `uuid` (Storybook 8) and `postcss-selector-parser`
  (Tailwind 3). New projects get Vite 6.4 and the same override. The
  generated type declarations and Tailwind's output are unchanged. Vitest 4
  hands a jsdom `FormData` to Node's fetch without file names, so the UI test
  setup restores them the way a browser sends them.

## 0.3.0 (2026-10-20)

See [docs/migrations/0.3.md](docs/migrations/0.3.md) for the two breaking
changes and how to upgrade.

- Membership scoping and generated tests, from the social-leads practice project:
  `own` takes an owner path through a many-to-many
  (`owner_field = "workspace__members"`), now documented as the way to scope
  rows to a workspace's members. The test factories accept one row for a
  many-to-many, so `assert_crud` and `assert_isolated` drive it. A new
  check, `E214`, resolves every path a role's grants filter on (owner paths,
  scope paths, custom scopes) at boot, so a scope that names a missing path
  fails `karni check` instead of answering 500. `karni make test` says, in
  its output and the test file, why it leaves `assert_isolated` out.
- Django 5.2 LTS: karni requires `Django>=5.2.8,<5.3` (5.1 is out of
  support, and pip-audit reported ten unpatched advisories against 5.1.15) and
  django-unfold 0.110. Python 3.14 is supported and tested. On Django 5.1,
  every admin page failed under 3.14. Projects pinned to Django 5.1 upgrade
  Django with karni. No project code changes were needed in EventHub,
  Social Leads or the modules. Dropping Django 5.1 is a minor-release
  change under the [stability promise](docs/stability.md), released as 0.3.0.
- `karni seed` can run again on a seeded database. Each run is a new process
  that draws the same UUID keys from the same seed, so a second run failed
  with `E612` on the primary key (found by running the README quickstart, then
  adding a model and seeding again). A key an earlier run used is now replaced
  by one derived from it. An empty database still gets the same rows.
- A generated reference: `scripts/gen_reference.py` writes `docs/REFERENCE.md`
  (every command, base class, `class Karni` key, setting, component, hook,
  module, error code, make target and slash command, with each capability's
  status) and the README's generated blocks from the source, and CI fails when
  either is stale. `karni.meta.OPTIONS` (and a module's `KARNI_OPTIONS`) now
  documents each `class Karni` key, and the generator fails on a key that code
  reads but no list declares. Every `@karni/ui` export has a one-line JSDoc.
- The README is rewritten: a demo recorded from a real quickstart run
  (`scripts/demo/`), a cheat sheet, the generated command table and per-area
  reference, an honest comparison and status. The quickstart (README and
  docs) adds `karni make page login --kind login`: a new project had no
  sign-in page for the React app. Package READMEs link absolutely, so their
  links work on PyPI.

## 0.2.0 (2026-10-20)

See [docs/migrations/0.2.md](docs/migrations/0.2.md) for every breaking
change and its migration note.

- Roles as data: `KARNI_ROLES`, `karni sync-roles`, `user.can()`,
  `@requires()`, `Can("app.model:action")` in `access` declarations
  (ADR 0002).
- Row-level scoping (ADR 0002, P2): `access = Granted()` is the default
  `karni make viewset` writes and scopes rows by the roles' grants. The
  admin shows only the rows the user's grants reach. `scope_exempt` takes a
  reason that `karni check` lists. `assert_isolated` gains the `grant`
  dimension and probes expansion, filters, search, ordering and the admin.
- Welcome page: `/` on first boot (`karni.welcome.welcome_urls()`, mounted
  last by the scaffold) shows the project live: models with admin and API
  links, modules, seven status checks each with the command that fixes a
  cross, the `karni context` output and the first agent prompt. It is `DEBUG`
  only and gone once the project owns `/`, and `karni.E505` guards production.
- Field-level visibility (ADR 0002, P3): `class Karni: field_roles` hides
  fields per role on the API (absent, never `null`), in `?expand=`, in the
  per-role OpenAPI schema and in the admin. Write-protected fields are
  refused naming the roles that may. `?ordering=`, filters and `?search=`
  ignore hidden fields. `@karni/ui` refetches the schema on identity
  change. `assert_crud` checks visibility. `?ordering=` now accepts only
  serializer-visible fields, `search_fields` may not name a write-only
  field (`E131`), and `E212` validates `field_roles`.
- Change history (ADR 0002, P4): the `karni.audit` app records, for models
  that opt in with `class Karni: audit = True`, who changed what from what
  to what, captured at the model layer so the API, admin, commands and the
  shell all leave the same entry. Sensitive fields are redacted. The history
  shows on the admin History tab, `GET /<resource>/<id>/history/` and
  `<ChangeHistory/>`. Retention pruning is off by default. `karni check` flags
  `update()`/`bulk_update()` on audited models (`audited-bulk-write`, `K113`).
- Permission matrix (ADR 0002, P5): Roles → *Permission matrix* in the
  admin changes who may do what with no deploy (roles across, models down,
  a scope selector per action, bulk selectors, a confirmation diff), with
  the guard rails (system roles keep their declared grants, nobody grants
  what they do not hold, nobody removes their own last permission to change
  permissions) and the matrix's own change history. *Effective permissions*
  answers "why can this person see this?" per user. The same is available as
  an API under `api/auth/permissions/` for custom UIs, fixtures and tests
  (`E213`). `RolePermission.origin` tells the sync which grants the matrix
  owns. Also new: `KARNI_MATRIX_EXCLUDE`.
- Import and export (ADR 0002, P6): `GET /<resource>/export/?format=csv|xlsx`
  on every resource (the list as the request sees it, filters and scope and
  field visibility included, relations as natural keys) and a four-step
  import (`/<resource>/import/…`): upload, map columns (remembered per model
  per user), the mandatory dry run with exact counts and per-row errors,
  then one transaction recorded as one audit batch. Large files run in
  Celery with progress. Per-model hooks live in `class Karni` (`natural_key`,
  `import_key`, `import_lookup`, `import_transform`, `after_import`), and
  there is a downloadable template per model. Every Karni admin gets export
  actions and an Import page, and `@karni/ui` gets `<ResourceImport/>` and
  export buttons on `<ResourceTable>`. Settings `KARNI_IMPORT_INLINE_ROWS`,
  `KARNI_IMPORT_MAX_ROWS` and `KARNI_EXPORT_MAX_ROWS`, codes `E801`–`E803`.
- Write interception: every `BaseModel` save and delete sends
  `karni.signals.pre_write`. A receiver that raises `KarniWriteDeferred`
  stops the write before any SQL: the API answers 202 with its payload, and
  the admin shows its message. The hook behind the new `karni-approvals`
  module (M1): `class Karni: requires_approval = [...]` turns a maker's
  guarded change into a pending change a second person approves or
  rejects (never the maker, in code), with per-model approvals count,
  approver roles and timeouts, an admin queue, `/api/pending-changes/`,
  Celery notifications, every decision in `karni.audit`, and
  `@karni/approvals-ui` (`<ApprovalsQueue/>`, `<ApprovalsBadge/>`).
- Vetoes: `karni.vetoes.register_veto` refuses an action at the API and
  admin gates after the access declaration admitted it (a maintenance
  freeze, a read-only tenant), plus `KarniAdminMixin.vetoed()`. The hook behind
  the new `karni-impersonation` module (M2): "log in as user" for support
  with an explicit `impersonate` permission never implied by staff status,
  no privilege escalation (a target holding anything the actor lacks is
  refused), a banner naming both identities with a one-click exit, a
  session record, every write attributed to both identities in
  `karni.audit` (the row's actor is the target, the batch's actor the
  impersonator), a configurable time limit, a hard block on deleting,
  exporting and payment changes while impersonating, the target notified
  and a reason required by default, a threat model in the README. Also new:
  `karni.audit.capture.within_batch`, `@karni/impersonation-ui`
  (`<ImpersonationBanner/>`) and `useAuth().adoptTokens` in `@karni/ui`.
- `karni check` and the architecture suite now scan a project's apps
  without `BASE_DIR` (the audit's "enforcement scans zero files" finding).
- The launch audit's remaining findings: `karni migrate` creates `pg_trgm`
  (`?search=` no longer 500s on a fresh PostgreSQL). `KARNI_CACHE=locmem`
  runs a project without Redis and the quickstart uses it, with pytest in
  its install line. `karni.welcome.media_urls()` serves uploads in
  development. Also fixed: `karni --version`, `karni doctor` with the venv
  outside the project, and `karni context` (and the MCP `context` tool) from
  the interpreter running karni-cli. `karni serve`/`karni worker` pass SIGTERM
  on to the server. `karni test` says when pytest is missing (`C011`).
  `karni check` runs the frontend's ESLint next to jscpd. The scaling check
  also measures every list with `?expand=`. A `KARNI_*` dotted path that
  cannot be imported is `E506` naming the setting (`E507` for `KARNI_CACHE`).
  Generated detail pages expand their relations. A required relation left
  empty says "Required" and an optional one clears. A new project's pyproject
  has `[tool.karni] baseline`, so `karni upgrade` never reports changes a fresh
  scaffold already satisfies. `LOGIN_REDIRECT_URL` defaults to the admin.
  The seed login says "superuser". The two schema warnings are gone. The
  cosmetics too: choice labels from the schema's choice list instead of raw
  markdown help text (`FieldDef.enumLabels`), one casing for every table
  header, `karni rules` trimmed (402 cl100k tokens, measured), and the
  admin's *All* rows counted once. The EventHub Playwright journeys ran
  (three passed) and every package built, installed into a clean venv and
  dry-run published.
- Every `BaseViewSet` declares `access`. Relation fields and `?expand=`
  follow the target's read scope. Query budgets fail tests.
- Errors that teach: every error carries a code, `karni explain <code>`,
  the generated error reference.
- `karni make …` generators and the project runners (`karni serve`,
  `migrate`, `test`, `seed`, …), and `karni upgrade` with codemods.
- The documentation site, the EventHub reference application, release
  automation, the brand assets.

## 0.1.0

The first cut: `BaseModel` and scopes, the `access` declaration, generated
serializers and viewsets, the derived admin, accounts, events and schedules,
`@karni/ui`, the scaffold and the agent adapters.
