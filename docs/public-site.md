---
description: "Where a client's public website goes in a Karni project: a Django site app with views, templates and static files at /, a designer's static pages imported with the design kept as written, every text, image, menu and contact detail editable in the admin, the karni-site runtime, content read through the default manager, SEO by default (titles, share tags, JSON-LD, sitemap.xml, robots.txt, sized images, karni check --seo), a page test with assert_pages, and public forms from karni make form and the karni_form tag."
---

# Public server-rendered pages

Karni gives a project an API, an admin and React app screens. Many projects
also need a public website: pages that search engines index, rendered on the
server, in the client's own HTML and CSS. That site is a plain Django app in
the project, called a site app here. `karni make site` creates one,
`karni import design` fills it from a designer's static pages, and `karni
make view` adds pages to it. Its runtime (the template tags, the error
pages, and everything the client edits in the admin: the text, the images,
the menus, the contact details, the redirects) is the `karni-site` module.
Rule K309 (`karni rules --explain K309`) states the convention for agents.

## App pages or a site app

| | React app pages | A site app |
|---|---|---|
| For | signed-in users who work with data | the public, and search engines |
| Lives in | `frontend/src/pages/` | `<app>/views.py`, `<app>/templates/<app>/` |
| Built from | `@karni/ui` components | the client's own HTML, CSS and JavaScript |
| Rules | K201 (no raw form or input), K202 (50 lines per page), K206 (token classes) | K309 |
| Generator | `karni make page` | `karni make site`, `karni import design`, `karni make view` |

The React rules exist so that app screens stay small and consistent. They
would make a pixel-faithful marketing design impossible, so they do not apply
to a site app. The reverse also holds: a list, a form or a detail screen for
signed-in users is an app screen, even when it looks like a web page.

A project can have both. The site answers `/`, the admin stays at
`KARNI_ADMIN_PATH`, and the React app keeps its own routes.

## Start a site project

`karni new` asks what kind of project it is, and `--kind` says it without
the question:

```bash
karni new "Crumb Bakery" --kind site                    # a public website
karni new "Crumb Bakery" --kind site --design ../design # built from a designer's pages
karni new "Field Notes" --kind app                      # an API and a React app
karni new "Bake Club" --kind site+app                   # both
karni new "Block Hopper" --kind game                    # a game first
karni new "Reading Club" --kind app+game                # an app with a game in it
```

| Kind | What `karni new` sets up |
|---|---|
| `site` | the site app `website` at `/` on the [`karni-site` module](#the-karni-site-module), the admin as the place the client edits every text, image, menu and page title, registration off (`KARNI_ACCOUNTS_REGISTRATION = False`, staff create the accounts), the roles `staff` and `editor`, and the staff app in `frontend/` for staff (`--no-staff-app` leaves it out, and staff work in the admin) |
| `app` | the API and the React app in `frontend/` for signed-in users, as `karni new` always made |
| `site+app` | both: the site app and karni-site, and the app with its registration and roles |
| `game` | a game first: the game in `game/<slug>/` on [`@karni/game`](game-client.md), served at `/play/<slug>/` and at `/`, [karni-game](game.md) wired with the game declared in `content/game.yaml`, the API and the admin, and no staff app unless `--staff-app` ([apps and games](apps-and-games.md)) |
| `app+game` | an app with a game in it, what `--kind game` made in 0.6.0: karni-game wired, a small game you can play at `/game` in the app, and its portal build in `frontend/portal/` ([a new game project](game.md#a-new-game-project)) |

Every kind has the same security defaults (the
[Content-Security-Policy and headers](security.md#security-headers), the
public-create throttle, `karni check --deploy`) and the production stack. Run
in a terminal, `karni new` asks for the kind. Run by a script or an agent, it
makes an app, or a site with `--design`. `--site-app` names the site app
something other than `website`, and `--here` writes the project into the
current folder (empty but for version control and editor files) instead of
a new one.

The kind is recorded in pyproject.toml, next to the release the project was
made for:

```toml
[tool.karni]
baseline = "0.5.0"
kind = "site"
```

`karni context` prints it first (`KIND: site (...)`), and the agent files
(`AGENTS.md` and the others, [Karni for AI agents](agents.md)) open with the
kind and its stack, so an agent never asks which technology to use. A
project made before kinds has none recorded, and Karni infers it:
`karni_site` installed makes a site, `frontend/` a staff app.

`--design <folder>` runs, on the new project, the first steps of the
[site-from-design procedure](design-content.md): `karni design analyze`
writes the draft content map `content/design-map.json` and prints the models
it proposes, then `karni import design --editable --map
content/design-map.json` builds the site app, makes everything the client
sees editable and themes the staff app and the admin from the design's
stylesheets. It prints the rest of the procedure as the next steps, with the
project's own paths: the decisions, the models, the content and the loops.
The design is copied into the project's `design/` folder first (see [the
design folder](#the-design-folder)), so a design given from a temporary
folder leaves nothing behind that points at it.

### An app that gets a site

`karni add site` turns an app into a site+app: it wires karni-site into the
project and sets `kind = "site+app"`, then `karni make site website` (or
`karni import design`) makes the site app. `karni make site` and `karni
import design` change the kind the same way when they wire the module. To go
back, set `kind = "app"` again and run `karni rules sync`. The site's files
stay until you delete them: the site app and its include in
`config/urls.py`, and karni-site in pyproject.toml and config/settings.py.

### The staff app of a site (experimental)

A site made with `--no-staff-app` gets its staff app later, in place:

```sh
karni add staff-app
```

It writes what `karni new` writes for a site with a staff app: `frontend/`
from the project template, the `frontend` service in `docker-compose.yml`,
and the production stack at `/app/` when `docker-compose.prod.yml`, the
`Caddyfile` and `.env.prod.example` are still as `karni new` wrote them (else
it says to run `karni make deploy compose --force`). The design's theme moves
from `karni-theme.css` to `frontend/src/karni-theme.css`, the file both the
staff app and the admin read, and the `KARNI_THEME_CSS` line leaves
`config/settings.py`. A project that has `frontend/package.json` is left as
it is, so the command runs again safely. A `frontend/` folder that holds
other files stops it (C920).

What every site's staff app gets, from `karni new` or `karni add staff-app`:

- **A lock `npm ci` accepts.** The template's `frontend/package-lock.json`
  leaves out `@karni/ui`, whose version is the project's. `karni new` runs
  `npm install --package-lock-only` in `frontend/`, which writes it in and
  installs nothing. Without npm or the network it says so in one line: run
  `npm install` in `frontend/` once and commit the lock.
- **The site's brand.** `{% site_defaults %}` in the site app's `base.html`
  holds the design's name, logo and favicon. The staff app gets the same:
  the logo and the favicon are copied to `frontend/public/` (`logo.<ext>`,
  `favicon.<ext>`), `index.html` gets the name as its title and the favicon,
  and the side menu in `src/layout.tsx` shows the logo and the name instead
  of the placeholder square. `karni import design` writes them again after
  each import. A file edited since is left as it is, and the report says what
  to change by hand.
- **Light only.** Like the admin, a site's staff app has one light theme:
  `<ThemeProvider only="light">` in `src/App.tsx`, under which
  `<ThemeToggle>` renders nothing, and `karniTheme({ only: "light" })` in
  `vite.config.ts`, which adds no script. Remove both `only`s for light, dark
  or the system's choice. An app's staff app keeps the choice, and its
  theme script is a file of the app (`assets/karni-theme-<hash>.js`), which
  a policy of `script-src 'self'` allows wherever the app is served.
- **Menu entries named after the models.** Each page of a resource is named
  in the menu after its model's `verbose_name_plural` (the schema's
  `x-karni-label`, read by `useRouteLabel()` in `src/layout.tsx`), so
  `/faqs` reads "Questions (FAQ)", not "Faqs".

### One sign-in (experimental)

A site signs its staff in once. The staff app at `/app/` uses the admin's
session (`KARNI_AUTH_MODE=session`): the session cookie belongs to the site's
own origin, so signing in to the admin signs in to the staff app and back, and
signing out of one signs out of both. A site made by `karni new` has it in
three places:

- `.env.example`: `KARNI_AUTH_MODE=session`,
- `.env.prod.example`, which `karni make deploy compose` writes from it,
- `config/settings.py`, as the default when the environment sets nothing:
  `KARNI_AUTH_MODE = os.environ.get("KARNI_AUTH_MODE", "session")`, above
  `karni_settings(globals())`, which computes other settings from it.

The staff app follows the admin while it is open: `<AuthProvider>` asks
`/me/` again when its window regains focus or its tab becomes visible. Signing
out of the admin in another tab shows the staff app's sign-in form when the
person comes back to it. `<AuthProvider recheckOnFocus={false}>` turns that
off.

Escape hatch: `KARNI_AUTH_MODE=jwt` in `.env` (and in the production
environment) gives the staff app tokens of its own, with a sign-in of its own,
as an app has. Do it when other clients, such as a mobile app, use the API with
tokens.

An app project keeps `jwt`. A site made before Karni 0.8.0 keeps the mode it
has: its `.env.example` says `jwt` and its settings set no default.
`karni add staff-app` does not change it, and says which mode the project uses.
To opt in, set `KARNI_AUTH_MODE=session` in `.env`, `.env.example` and the
production environment, then restart. People signed in to the staff app sign
in once more. Nothing else changes: the URLs, the API and the migrations are
the same in both modes ([auth modes](accounts.md#auth-modes)).

## Create the site

```bash
karni make site website
karni make view about --app website
karni make view service --app website --path "/services/<slug:slug>/"
```

`karni make site website` writes:

```text
website/
  views.py                    home(request), and every view `karni make view` adds
  urls.py                     app_name = "website", a `# karni:urls` marker
  templates/website/base.html the layout: {% karni_seo %} (title, description, share tags), header, footer
  templates/website/home.html
  templates/404.html          shown for unknown URLs while DEBUG is off
  templates/500.html          shown when a view fails while DEBUG is off
  static/website/site.css     the site's stylesheet
  tests/test_pages.py         assert_pages on every URL in its PAGES list
```

It also inserts `path("", include("website.urls"))` at the `# karni:urls`
marker of `config/urls.py` and sets `handler404` and `handler500` there to
the views of the [`karni-site` module](#the-karni-site-module), which it
wires into the project as `karni add site` would (the dependency in
`pyproject.toml`, `karni_site` in the `# karni:apps` block, its redirect
middleware in the `# karni:middleware` block and its `site` context
processor), and includes its URLs (robots.txt and sitemap.xml) before the
site's own. Install it afterwards and run `karni migrate`. The generated
`base.html` shows the site's name from `site`, which the client changes in
the admin, and its `<head>` is [`{% karni_seo %}`](#seo-by-default). A new app first gets the `karni make app` skeleton and its
`# karni:apps` entry. An existing local app gets only the missing site
files, and its `views.py` and `urls.py` are extended in place.

`karni make view <name>` adds a function view, a template that extends
`base.html`, the URL at the marker in the site's `urls.py`, and the same URL
in the page test (see [The page test](#the-page-test)). Its path defaults to
`/<name>/`. A capture such as `<slug:slug>` becomes a view parameter and a
template variable. A view with a capture usually replaces the pages of one
folder (a model's detail pages becoming one view): an `{% ifactive %}` that
named those pages' views gets the folder's path instead (`"/services/*"`),
so the menu item stays marked on every page of the folder. Both commands take `--dry-run`, and `--no-route` when you
want to wire the URL yourself.

A designer's static pages go in with [`karni import design`](#import-a-design),
never by hand. For a site written from scratch, put the client's files under
`static/website/` unchanged and link them from `base.html` with
`{% static %}`. Split the header and footer into
`templates/website/partials/` once they grow. Text and images the client may
change are [blocks](#everything-the-client-edits), menus are
`{% get_menu %}`, and the site's details are `site`: no project writes a
template tag, a filter or a model for them. The client's other content goes
in models and comes from the design with [`karni design analyze` and
`karni design extract`](design-content.md), then [`karni load`](content-loading.md):
never a hand-written loading command.

## Import a design

A designer delivers a folder of static pages: `index.html`, `about.html`,
`services/web.html`, with `css/`, `js/` and image folders next to them
(or a single file of pages switched by `#hash`: see
[A single-file design](#a-single-file-design)).
`karni import design` turns that folder into the site app, with the design
kept as written:

```bash
karni make site website                       # optional: import design runs it when needed
karni design analyze ../design --map content/design-map.json   # the content that repeats
karni import design ../design --app website --editable --map content/design-map.json
karni migrate
karni test
```

With `--editable`, every text, image, menu and contact detail becomes
editable in the admin, with the design's own as the defaults (see
[Everything the client edits](#everything-the-client-edits)). Without it the
pages are plain templates.

With `--map`, the content map `karni design analyze` wrote, the content that
becomes rows has no blocks: the items of each list the map holds (the cards,
the list of courses) and the values of a model's detail pages (a title, an
image, a gallery). The templates render those from the rows once they loop
over them ([Load, then loop](design-content.md#load-then-loop)), and the
client edits the rows in the admin. A block over the same text would be a
copy that the page never shows. The rest of each page (its headings, its
own text) stays a block, and the copy a model's detail pages share has one
key on all of them, which starts with the model's name (`course.`), so the
one template that replaces them keeps it. That holds for detail pages in one
folder (`courses/pottery.html`, `courses/drawing.html`). Pages the map puts
in one model from anywhere else keep their own names as their keys' prefix
(`involved.main.…`), never a model's name the client never sees. The record remembers the
map. Delete a source from the map and import again, and its markup is
editable again.

What it does, page by page:

- **Copies the files.** Everything that is not an HTML page goes under
  `static/website/` unchanged, at the same relative path, so the
  stylesheets' own `url(...)` references keep working. The report names the
  files no page or stylesheet references (a script may still load them).
- **Finds the shared markup.** The header, navigation and footer that every
  page starts and ends with go into `base.html`, each in a named block
  (`{% block header %}`, `{% block footer %}`). A page that has a different
  header keeps its own in a block override, and a page that has none leaves
  the block empty. A block that two or more pages share in the middle (a
  call to action) becomes `templates/website/partials/<name>.html`, included
  where it was. One page alone shares nothing: `base.html` holds the
  `<head>` and each page its whole body. The report says what was shared and
  on which pages.
- **Makes a template, a view and a route per page.** `index.html` answers
  `/` (view `home`), `about.html` `/about/`, `services/web.html`
  `/services/web/` (view `services_web`), `blog/index.html` `/blog/`. The
  template extends `base.html`, fills `{% block title %}` and
  `{% block description %}` from the page's `<title>` and `<meta
  name="description">`, puts the `<head>` elements only this page has into
  `{% block head %}`, and its body into `{% block content %}`. Every page
  joins `PAGES` in the page test.
- **Puts `{% karni_seo %}` where the design's head tags were.** In
  `base.html` it takes the place of the design's first title, description,
  canonical link or share tag, with the title and description blocks inside
  as the defaults, and any share tag every page has (an `og:image`, a
  `twitter:card`). The tags it writes from each page's title, description
  and address (`og:title`, `og:url` and the like) are dropped, and a share
  tag only one page has goes into that page's `{% block seo %}`. Every other
  head tag stays where it was. See [SEO by default](#seo-by-default).
- **Sizes the design's images.** An `<img>` of the design without `width`
  and `height` gets them from its file, so the page does not jump while it
  loads. A JPEG, PNG or WebP wider than 320 pixels, without a `srcset` of
  its own, gets smaller WebP copies next to it under `static/<app>/`
  (`hero.jpg.640w.webp`) and a `srcset` and `sizes`. A picture shown much
  smaller than its file (a 192 pixel logo shown at 40) also gets a copy at
  twice its shown width, so `karni check --seo` (SITE016) finds a copy near
  the displayed size. A lazily loaded image
  gets `sizes="auto, ..."`, so the browser loads the copy that fits the
  layout: a card's picture at the card's size. The copies need Pillow where
  `karni` runs (`pip install pillow`). Without it the import writes the
  sizes only and says how many images could have copies. The images keep
  their shape whatever the design's CSS sets: `{% karni_seo %}` gives them
  `height: auto`. A `404.html` or `500.html` in the design becomes
  `templates/404.html` or `500.html`, extending the layout, with no route.
- **Rewrites links and paths.** A link to another page becomes `{% url %}`
  with its anchor and query string kept (`menu.html#cakes` becomes
  `{% url 'website:menu' %}#cakes`). A path to a file of the design becomes
  `{% static %}`, in `href`, `src`, `srcset`, `poster`, `content`, `data-*`
  attributes and in `url(...)` inside `style` attributes and `<style>`
  blocks. Relative paths from a nested folder resolve first. A link to a
  page or file the design does not have is kept and reported.
- **Turns a stub into a redirect.** A page whose `<meta http-equiv="refresh">`
  sends the browser elsewhere becomes a permanent redirect
  (`RedirectView`, query string kept), and links to it go straight to its
  target.
- **Marks the current page.** Designers mark the current menu item on the
  page it links to, with `class="active"`, `class="is-current"`,
  `aria-current="page"` or whatever the design uses. The import compares
  the shared markup across pages, finds each marker and the pages it is on,
  and writes `{% ifactive "website:about" %} class="active"{% endifactive %}`
  around it: the marker appears on exactly the pages it appeared on. A
  folder of pages that all carry a marker gets a path pattern
  (`"/services/*"`). The markers found are listed in the report.
- **Keeps the design safe under the policy.** An inline script is wrapped
  in `{% csp_hash %}`, an event handler attribute moves into the site's
  script file (see [inline event handlers](#inline-event-handlers)), and
  the origins a template loads from (a font service, a CDN, a form that
  posts elsewhere) are declared with `{% csp_allow %}`. See
  [the design under the Content-Security-Policy](#the-design-under-the-content-security-policy).
- **Escapes what Django would read as a tag.** `{{`, `{%` and `{#` in the
  design's own text become `{% templatetag %}` tags, so the page renders the
  characters.
- **Gives the staff app and the admin the design's brand.** The design's
  stylesheets go through `karni ui detect --css`, which writes the
  project's `frontend/src/karni-theme.css`: colours, radius and fonts taken
  from the CSS custom properties, then from the body, link, button and input
  rules. The admin loads the same file, so the brand is set once. A theme
  file edited since Karni wrote it is kept, and the report says how to
  replace it. A project without a `frontend/` is left as it is. See
  [theming](theming.md#any-stylesheet-css).
- **Reports what it could not map.** A broken link, a `<body>` attribute
  that differs between pages in a way that is not present or absent, a
  page without a description (the page test fails until the template
  fills `{% block description %}`).

The command never changes what the browser receives: a block's markup is a
slice of the source file, whitespace, attribute order and comments
included, with only the rewrites above applied.

### The design folder

!!! warning "Experimental"
    The `design/` copy, `--copy-design/--no-copy-design` and
    `karni_cli.design.folder` are [experimental](stability.md#experimental-names):
    new in 0.8, and they may change in a minor release.

`karni import design <folder>` and `karni new --design <folder>` copy the
design into the project's `design/` folder and record `design` in
`.karni/design.json` and in the content map (`"design": "../design"`, relative
to the map). Commit it with the project: the next import runs from it
(`karni import design design`), and nothing points at a folder that may be
gone, such as one under `/tmp`. The copy leaves out the `.git`, `.hg`, `.svn`,
`node_modules` and `__pycache__` folders, `.DS_Store` and `Thumbs.db`, and
any file over 20 MB (a video or an archive), and the report names what it
left out. A file `design/` holds with the same bytes is not written again,
and a file the new version no longer has is kept and named. Nothing is
copied when the folder given is `design/` already.

`--no-copy-design` keeps the folder where it is and records its absolute
path, which stays right wherever the project moves. `karni design analyze
--map` writes the same: a path relative to the map for a folder inside the
project, an absolute one for a folder outside it.
### A single-file design

Some designs arrive as one HTML file: each page is a `<section
class="page" id="about">` that a script shows when the address ends in
`#about`, and the photos are inside the file as `data:` URIs, in the
markup or in a script's map (`var IMGS = {team: "data:..."}` with `<img
data-img="team">`). Pass the file where a folder goes:

```bash
karni new "Riverside Pantry" --kind site --design ~/Downloads/riverside.html
karni import design ~/Downloads/riverside-v2.html      # in a project: a new version
```

The command first splits the file into the project's `design/` folder, the
folder a multi-page design would be, then imports that folder as above:

- `index.html` for the page the file shows first, `<id>.html` for each
  other page (`/about/` on the site). Each holds only its own page
  section, shown with the class the design shows a page with, and the
  menu's link to it marked current, as the design's script did.
- A link to a page (`href="#about"`) links to its file, and a link to an
  element of another page (`#team`) becomes `about.html#team`.
- Each page's `<title>` and `<meta name="description">` come from the maps
  the script sets them from (`document.title = "Name | " + titles[id]`, a
  `descriptions` map). Without a map, the title is the site's name and the
  menu's text for the page, and the description the page's first
  paragraph. The report says which.
- The images become files under `img/`, one per distinct image, named
  from the script's key or the image's `alt` text.
- The `<style>` blocks become `css/site.css`. The inline scripts become
  `js/site.js`, without the part that switched pages on the `#hash`. A
  top-level statement that reaches for an element of one page
  (`document.querySelector("[role=tablist]").addEventListener(...)`) runs
  only where the element is, so the other pages load without an error.

`design/.karni-split.json` lists the files the split wrote. The next split
replaces those and nothing else. The split refuses a `design/` folder that
holds files of its own (C150). `--dry-run` and `--diff` split into a
temporary folder and write nothing. `karni design analyze <file>` splits
the same way. Commit `design/`: it is the design the import and the map
read from then on.

The split is what puts a single file in `design/`, so the import does not
[copy the design](#the-design-folder) again, and `--copy-design` and
`--no-copy-design` do not change it. A `design/` that a folder design was
copied into holds files the split did not write: the split refuses it
(C150) rather than mix the two.

### Re-importing a new version

`.karni/design.json` records the import (commit it): the pages with their
routes, titles and sections, the shared blocks and partials, the redirects,
the markers, every asset with its hash, and the hash of every file the
import wrote. When the designer sends a new version:

```bash
karni import design ../design-v2 --diff     # what changed, nothing written
karni import design ../design-v2            # apply it: design/ now holds design-v2
```

The diff lists pages added and removed, sections changed, partials and
assets changed. Applying writes the files the project has not edited since
the import and keeps the edited ones, naming them. `--force` replaces
those too. A page the new design no longer has keeps its view, route and
template, and the diff says so. The import never deletes anything.

### What stays yours

`karni make view` adds a page later. It extends the imported `base.html`
and passes the same page test. The content that repeats in the pages (cards,
detail pages, galleries) becomes models and rows with
[`karni design analyze`, `karni design extract` and `karni load`](design-content.md),
and the templates loop over the rows. The import is a starting point that
runs again, not a build step: edit the templates freely, and the next import
keeps your edits.

## Everything the client edits

A client changes their site in the admin: a sentence on the home page, a
photo, a menu entry, the phone number, the opening hours, a page's title.
No project models each paragraph for that. `karni import design --editable`
marks it all in the design's pages with the `karni-site` tags, and the same
tags work in a template written by hand:

```django
{% load static karni_site %}{% site_defaults name="Crumb & Co" phone="01234 567890" email="hello@example.com" %}
...
<a class="brand" href="{% url 'website:home' %}">{% site_image "logo" %}<img src="{% static 'website/img/logo.svg' %}" alt="{{ site.name }}">{% endsite_image %}</a>
{% get_menu "header" seed="website/menus/header.html" as items %}<nav>
  {% for item in items %}<a href="{{ item.url }}"{% if item.active %} class="active"{% endif %}>{{ item.title }}</a>{% endfor %}
</nav>
<h1>{% editable "home.hero.title" %}Bread worth the walk{% endeditable %}</h1>
{% editable_image "home.hero.photo" %}<img src="{% static 'website/img/oven.jpg' %}" alt="The wood oven">{% endeditable_image %}
<p><a href="{{ site.phone_href }}">{{ site.phone }}</a></p>
```

- **The template is the default.** The first render stores each block's
  text or image, the menu's links (from its `seed` template, the design's
  own navigation) and the site's details (`{% site_defaults %}`). Until the
  client changes one, it follows the template: a new version of the design
  changes it. Once they change it, their version stays. `manage.py
  karni_site_seed` renders every page once in a deploy, so that first
  render is not a visitor's request (the deploy files Karni writes run it),
  and storing a default leaves no entry in the change history: it is
  nobody's edit. The [module's README](https://github.com/cbsshekhawat18-lab/karni/tree/main/modules/karni-site#managepy-karni_site_seed-the-defaults-stored-in-a-deploy)
  says how it relates to `KARNI_SITE_SEED_ON_RENDER`.
- **Text** is edited as plain text: a new line is a line break, and words
  between the highlight markers (`==fresh every morning==`) render in the design's
  highlight (a backslash before the marker keeps it as typed). A template's
  default reads the markers too: `{% editable "home.title" %}Bread ==worth==
  the walk{% endeditable %}` shows the highlight before anyone edits it. Model fields
  rendered with `{{ value|highlight }}` read the same markers. Bold, emphasis and links are kept, and everything else is
  removed when it is saved: scripts, styles, event attributes, `javascript:`
  links.
- **Images** are uploaded in place of the design's. The `<img>` keeps its
  classes and attributes, and only its address and alternative text change.
- **Menus** loop over the items in the design's own markup. An item goes to
  one of the site's pages (by URL name), a row's page, or an address, and
  can list the rows of a model as its children, so a submenu of services
  follows the services the client adds. A menu seeded from the design's
  navigation follows that template: a new link, a new text or a renamed
  page reaches every item nobody changed, and an item the client changed,
  added or deleted stays theirs.
- **The site's details** (`site`): name, tagline, logo, favicon, the default
  share image, address, phone, email, map link, opening hours and social
  links. `{% site_defaults %}` gives the logo, the favicon and the share
  image as static paths (`share_image="website/img/share.jpg"`), used until
  the client uploads their own.
- **Redirects** for old addresses, and **page titles and descriptions** per
  page.
- **Blocks no page shows any more.** A block stays when its tag leaves the
  template. *Page content* marks it (*in a template*: no) and filters on it,
  and `python manage.py karni_site_orphans` lists such blocks (`--delete`
  removes those nobody edited). They are found by reading the templates, so
  a key built while the page renders is *not seen*, never called an orphan,
  and a key your own Python code stores goes in `KARNI_SITE_CODE_BLOCKS`
  ([the module's README](https://github.com/cbsshekhawat18-lab/karni/tree/main/modules/karni-site#blocks-no-template-shows-any-more)
  says what the scan reads).

What the import marks:

- each run of text, with the inline markup a block keeps, becomes a block.
  Its key is the page, the section and the first words:
  `home.hero.bread_worth_the_walk`, or `shared.footer.opening_hours` for
  what every page shares. A text that is exactly the site's name becomes
  `{{ site.name }}`. The texts of a `<select>`'s options are blocks too,
  their `value`s stay as written.
- a `data-` attribute beside a block that repeats its text
  (`data-amount="25"` on the button that shows `$25`, `data-copy` on the
  Copy button beside the account number) is reported as C153: after an
  edit in the admin the page would show one value and its script use the
  other. Where the attribute is outside the block and the block is plain
  text, the template writes the attribute from the block, less the
  characters it leaves out (`{% filter striptags|cut:'$'|force_escape %}`
  around the block), so an edit changes both, and the report says so.
- each `<img>` and `<picture>`, and each image in a `style` attribute,
  becomes an image block. The image in the header or footer that links home
  (or is named like a logo) is the site's logo, and the first
  `<link rel="icon">` its favicon. The footer's copy is an
  `{% editable_image %}` of its own. A logo that is an inline `<svg>` is
  written as `static/<app>/img/logo.svg` and shown as an `<img>` of it, so it
  is the same `{% site_image "logo" %}` the client replaces in the admin (its
  `currentColor` no longer follows the page's CSS, and a style rule on `svg`
  needs `img`: the import says so).
- the first `tel:`, `mailto:` and map link and every link to a social
  profile take their addresses from `site`.
- the business's address becomes `site.address`, seeded with the design's
  text: an `<address>` of text and line breaks, or a block that reads like a
  postal address (two to six parts parted by commas or line breaks, with a
  street and its number, a flat or box number, or a postcode) beside the
  phone, email or map link or shown on another page too. A date
  (`Effective December 6, 2026`) is never an address.
  A block with line breaks renders `{{ site.address|linebreaksbr }}`, one
  with commas `{{ site.address_lines|join:", " }}`, so each place keeps its
  look and the client enters the address once. Places that show different
  addresses stay text blocks, and the report says so.
- opening hours a table, a definition list, a list or lines of text show
  (days, then times or a word for closed, in English, German, French,
  Spanish, Italian, Dutch or Portuguese) become a loop over `site.hours` in
  the design's own markup, seeded once with `{% site_defaults hours="..." %}`.
  When the footer and the contact page both show them, both loop over the
  same rows, seeded from the one whose markup parts days from times, so the
  client enters them once. Lists that show different hours, or a row that
  does not read as hours, stay text blocks, and the report says so.
- an `og:image` every page has becomes the site's default share image
  (`share_image` in `{% site_defaults %}`, with the logo and the favicon),
  so the client replaces it in *Site settings*. Without one, the one image
  no page uses that is named for sharing (`share.jpg`, `og-image.png`) is
  taken, and the report says so.
- a navigation whose items share one markup (a list of links, nested lists
  for a submenu, or links side by side) becomes `{% get_menu %}` and a
  loop, seeded from `templates/<app>/menus/<name>.html`. Links written
  straight inside a `<nav>` beside a button and a dropdown, or after a
  heading (`<nav><h3>Explore</h3><a>…</a><a>…</a></nav>`), become a menu
  of their own: the longest run of links that share one markup, with the
  button, the dropdown and the heading kept as written around it. A link
  that differs (a "Give" button styled as a link) stays beside the menu,
  its text a block. A menu is named from its navigation's `aria-label` or
  `id` (`aria-label="Main navigation"` is `main`, `id="givingdrop"` is
  `giving`), else from where it is (`header`, `footer-quick-links`). A
  menu the last import named keeps that name, so the client's changes to
  it stay. One whose items all differ keeps its markup and each link's
  text becomes a block of its own, and the report says where. With `--map`, a list whose links are exactly one model's
  detail pages, each once and by its title (a footer's list of every
  treatment, or a submenu), is seeded as that model's rows, so a treatment
  the client adds appears in it by itself. The report names each one.
- headings that highlight words with the same element and class
  (`<span class="highlight">`), or the same element without one (`<em>`),
  set `KARNI_SITE_HIGHLIGHT` in config/settings.py once, so the client
  types `==words==` for the same. Characters a design writes around words
  (`*whole*`) are its text, not a highlight. A `==` in the design's own text
  is written `\==`, so the page shows it as written.

`.karni/design.json` records each block's key and where it was. The next
import gives the same place the same key, so the client's edits stay
attached when the designer changes the text, and the record keeps the
import editable until `--no-editable`. Left as written: `<pre>` (its
whitespace is its meaning), text in attributes (a form field's
placeholder, an `aria-label`), images in stylesheets, and the `<title>` and
description, which are the page's [SEO entry](#seo-by-default).

The client needs the admin and a role. The module declares `editor`:
staff status and the role let a person change the site's content, menus,
details and page titles, and nothing else (no enquiries, users, settings
or redirects). `KARNI_SITE_EDITOR_GRANTS = {"website.article:*": "all"}` in
settings.py adds the project's own content to the role. The [module's README](https://github.com/cbsshekhawat18-lab/karni/tree/main/modules/karni-site)
has the settings and every escape hatch.

### Adding a link to a live site

A menu follows its seed template, so the template is where a link is added. Put
the link in the seed (`templates/<app>/menus/<name>.html`) and deploy: the menu
takes it on the next render, and the items the client changed, added or deleted
stay theirs. Or add the link in the admin's Menus. Never write a data migration
that creates the same menu item: the seed adds its own copy, and the link shows
twice. `karni check` prints `SITE027`, a warning that never fails the run, for
a migration or `seeds.py` that creates a menu item with the title of a link its
seed template has. To remove a duplicate that is already live, delete the
second item in the admin.

### Review the copy in a document (experimental)

Clients review a site's copy in a word processor. [`karni content export`](cli.md#karni-content-export)
writes every block a page shows to a document, and [`karni content import`](cli.md#karni-content-import)
reads the reviewed document back as a change per block:

```sh
karni content export --docx -o review.docx      # or --md; --pages home,about for some pages
karni content import review.docx --dry-run      # the words that change, per block
karni content import review.docx --as owner@example.com   # applies them
```

The document has a heading per page and each block in the order its page
shows it: a text as its words (bold, italic and links kept, the highlight
as its marker, `==words==`), a picture as its file name and alt text. In
the `.docx` each block is a box (a content control) whose hidden tag is its
key, locked so that it cannot be deleted while its text stays editable. The
reviewer types inside the box and never touches the key, so an edit cannot
break it. The key is also printed in grey above each box, so the reviewer
knows where the text is and a tool that drops the boxes still leaves the
key next to its text. The file is a zip of XML parts, written and read with
the standard library: no document library is needed.

The export also records the text it gave each block. The import counts a
block as changed by the reviewer only when the file differs from that
record, so an edit made in the admin after the export is never undone. A
block changed in the file and on the site since is left alone and printed
(`SITE042`) until `--force`. The import also prints:

- keys the site does not have, and exported blocks the file no longer has
  (`SITE041`);
- what is for a person (`SITE043`): a note written in a picture's box, a
  comment, text outside every box. A picture pasted into a picture's box
  becomes its new image;
- a block whose HTML has markup the file cannot carry, which the new text
  drops (`SITE046`), and a file that lost the record (`SITE044`).

The reviewer's formatting is reduced to what a block keeps, tracked changes
are read as accepted, and the new HTML is cleaned as an admin edit is. A
text set back to the template's own text follows the template again.
Without `--dry-run` the changes are written in one transaction, one history
entry per block in one change batch named after the file, attributed to
`--as`, and each page's cached blocks are cleared.

A designer's new text and a staff edit can also meet. A block someone
edited keeps their text when the template's text changes, and the new text
waits beside it. *Page content* marks the block (*the design has newer
text*, and a filter of that name), and `karni check` counts such blocks
(`SITE045`). *Compare with the design* on the block shows the page's text,
the design's newer text and the words that differ, and takes the design's
text or keeps the page's. The list's action *Take the design's newer text*
does it for many blocks.

The functions behind the commands are importable for code of your own:
`karni_site.review.export_document`, `write_docx`, `write_markdown`,
`read_file`, `plan_import` and `apply_import`.

### Owner, editor and viewer

!!! warning "Experimental"
    The owner and viewer roles, `role=` on `{% editable %}` and
    `{% editable_image %}`, `KARNI_SITE_OWNER_ROLE`, `KARNI_SITE_VIEWER_ROLE`,
    `KARNI_SITE_OWNER_CONFIRM` and `karni_site.guard` are new in 0.8 and no
    real site uses them yet. Their names may still change.

A site starts with three roles, declared by the module. Give a person staff
status and one of them in the admin's *People*:

| Role | What it may do |
| --- | --- |
| `owner` | Everything, and the only role that changes the blocks a template keeps for it. Approves the pending changes of those blocks. |
| `editor` | The content: text, images, menus, the site's details, page titles. |
| `viewer` | Reads the inbox (the rows every public form brings in) and exports it as CSV or XLSX. Changes nothing. |

`KARNI_SITE_OWNER_ROLE` and `KARNI_SITE_VIEWER_ROLE` rename a role, or remove
it with `None`, like `KARNI_SITE_EDITOR_ROLE`. A role of the same slug in
`KARNI_ROLES` replaces the module's.

Giving and bank details need more care than the rest. `role=` keeps a block
for the holders of one role:

```django
{% editable "give.bank" role="owner" %}Account 0000 1111 at the Invented Savings Bank{% endeditable %}
{% editable_image "give.qr" role="owner" %}<img src="{% static 'img/qr.png' %}" alt="A code to scan">{% endeditable_image %}
```

- Everyone else sees the block read-only in *Page content*, with the role that
  changes it in the *only for* column. A save or delete by someone without the
  role is refused before anything is written (`SITE060`), from the admin, an
  API of the project's own or code. Superusers may change it.
- A holder's change is not written at once. With
  [karni-approvals](https://github.com/cbsshekhawat18-lab/karni/tree/main/modules/karni-approvals)
  installed (`karni add approvals`), the admin opens a confirmation page:
  the change, and a password field. The other holders of the role get an
  email that a change waits. Once it is confirmed, every holder of the role,
  the person who made it too, gets an email with the old and the new text.
- `KARNI_SITE_OWNER_CONFIRM` decides what confirmation means. `"maker"`, the
  default, lets the person who made the change confirm it by typing their
  password again, or another owner approve it in *Pending changes*. A charity
  often has one owner, and a second person who does not exist cannot
  approve anything. The password tells the owner from someone at their open
  session, and the email tells the other owners, who can restore the earlier
  text from the block's history. `"checker"` asks another owner to approve
  every change, for a site with two owners or more that wants no change
  written by one person.

The role is stored with the block when its page renders, and read from the
templates until then, so a block is kept from the first deploy of its tag.
`karni check` refuses a role nobody declared (`SITE062`) and a
`KARNI_SITE_OWNER_CONFIRM` that is not `maker` or `checker` (`SITE063`). It
warns when blocks are kept for a role without karni-approvals (`SITE061`):
the role still decides who changes them, but a change is written without a
confirmation. It also warns when a form's `field_roles` hide its status and
notes from the owner (`SITE064`): `karni make form` on a site writes
`("staff", "owner", "viewer")`, and a form made before 0.8 names `"staff"`
only.

### Versions and preview

> **Experimental.** The block preview is new in 0.8 and may change before 1.0.

Every block, menu, page title and setting of the site keeps its change
history (`class Karni: audit`), and its History tab offers **Restore this
version** on each earlier version ([change history](change-history.md#restore-this-version)).
A restore is a change like any other: the editor cannot restore a block kept
for the owner, and an owner's restore of one waits for the confirmation and
emails every owner.

A text block's form has **Preview on the page**. It opens the page that shows
the block in a new tab, as a visitor sees it, with the text from the form,
cleaned as a save would clean it. Nothing is saved. The page is the last
address that showed the block's page (each page view keeps it in the site's
cache, one write a page). Before any visit there is nothing to preview, and
the preview says so. An image is previewed after it is saved: an upload is
not stored before the save.

## The karni-site module

A site app loads its runtime from the `karni-site` module
([modules](modules.md)), never from project code. `{% load static
karni_site %}` at the top of a template gives it every tag and filter below.
`karni explain <tag>` prints one of them (`karni explain image`), from the
same source as this table.

<!-- generated:site-tags -->
| Tag | Write | What it does |
| --- | --- | --- |
| `{% karni_seo %}` | `{% karni_seo %}<title>...</title><meta name="description" content="...">{% endkarni_seo %}` | In base.html's &lt;head&gt;, around the design's own title and description. It writes the page's title, description, canonical link, robots for a hidden page (and noindex, nofollow on every page of a site closed to search engines), the Open Graph and Twitter tags and the site's JSON-LD. Each value is the first of: the admin's entry for the page (Page titles and descriptions), `seo` in the view's context (a dict), the page's row, the tags written inside, the site's settings. The page's row is `seo` or `object` in the context when it is a row, else the row in the context whose get_absolute_url() is the page's path. Its fields are the ones `class Karni: seo` names, else seo_title, seo_description and seo_image, else a title, description or image field by a usual name. A detail page that has its row in the context needs no title of its own. |
| `{% image %}` | `{% image obj.photo alt=obj.title width=800 %}` | An &lt;img&gt; of an uploaded image: src, srcset and sizes from its WebP copies, width and height in its proportions, lazy loading. alt is required (alt="" for an image that only decorates). eager=True, or eager=forloop.first in a loop, for the image at the top of a page. sizes="..." replaces the one worked out from width. Any other name=value becomes an attribute, an underscore a hyphen (data_index=1 is data-index="1"). An empty field renders nothing, and the original is shown until its copies exist. |
| `{% editable %}` | `{% editable "home.intro" %}<default HTML>{% endeditable %}` | Text the client edits in the admin. The content is the default: the first render stores it under the key, and the block follows the template until someone edits it. An edited block shows the edited HTML, cleaned to the inline markup KARNI_SITE_INLINE_TAGS allows. The key's first part is the page the admin groups it under. role="owner" after the key keeps the block for that role: nobody else changes it, and a change waits for a confirmation (giving and bank details). |
| `{% editable_image %}` | `{% editable_image "home.hero" %}<img src="..." alt="...">{% endeditable_image %}` | An image the client replaces. The design's markup stays: an upload changes the &lt;img&gt;'s src (its srcset and &lt;source&gt; elements go), an edited alternative text its alt. With url after the key, it holds a bare address instead, for a style="background-image: url(...)". role="owner" keeps it for that role, as on {% editable %}. |
| `{% site_image %}` | `{% site_image "logo" %}<img src="..." alt="...">{% endsite_image %}` | An image from a file field of the site's settings (logo, favicon, share_image): the design's image until one is uploaded in the admin. |
| `{% site_defaults %}` | `{% site_defaults name="Crumb & Co" phone="01234 567890" %}` | The design's values for the site's details (`site` in every template), stored the first time and followed until someone changes them in the admin. It renders nothing. Put it at the top of the layout, before anything reads `site`. |
| `{% get_menu %}` | `{% get_menu "header" seed="website/menus/header.html" as items %}` | A menu's items for a {% for %} loop in the design's markup: item.title, item.url, item.new_tab, item.current (this page), item.active (this page or one under it) and item.children. With seed, a menu the database does not have yet is created from the links in that template, and it follows that template afterwards: the items nobody changed in the admin take the seed's new links, and those someone changed, added or deleted stay theirs. An item with children from a model lists that model's rows, so a new row appears in the menu by itself, and with no title or address of its own it lists them in its place. karni import design --editable --map seeds a list of a model's detail pages that way. |
| `{% ifactive %}` | `{% ifactive "website:about" %} class="active"{% else %}...{% endifactive %}` | Renders its content when one of its patterns names the current page, else the {% else %} part. A pattern is a URL name, wildcards allowed ("website:service_*"), or a path ("/about/", "/blog/*"). Put it where the design marks the current page: a class, a token inside a class, or a whole attribute. It needs the request in the context. karni check reports a name no URL has (SITE002). |
| `{% karni_form %}` | `{% karni_form "contact" button="Send" classes="bootstrap" %}` | A public form that works with and without JavaScript: the fields a visitor fills (the writable fields of the form viewset's create serializer) with labels, limits and errors, the CSRF token and the honeypot. It posts through the viewset's own create, so the access declaration, rate limit and validation are the API's. Options such as fields, rows, labels, widgets, classes, button and editable fit it to the design. Also {% load karni_forms %}. |
| `{% karni_gift %}` | `{% karni_gift "donation" amounts="25,50,100,250" amount="100" other_ways="website:other_ways" %}` | A gift form, a public form whose model holds an amount and a frequency: the frequency as buttons, the preset amounts as buttons beside the visitor's own amount, the other fields as {% karni_form %} renders them and a summary of the gift. Sent, the gift is saved through the viewset, then a checkout of karni-payments opens for its amount (every month for a monthly gift) and the visitor goes to the provider's page. Until a payment can be taken (no payment key or provider SDK yet) it renders the coming-soon text and a link to other_ways instead. Every {% karni_form %} option applies, with a class for each part of the planner (frequency_class, amounts_class, chosen_class, summary_class...). |
| `{% csp_hash %}` | `<script>{% csp_hash %}...{% endcsp_hash %}</script>` | Renders its content unchanged and adds its SHA-256 hash to the script-src of this response's Content-Security-Policy, so the design's inline script runs under Karni's policy. {% csp_hash attribute %} is for an event handler attribute (onclick="..."). |
| `{% csp_allow %}` | `{% csp_allow "style-src https://fonts.googleapis.com" "font-src https://fonts.gstatic.com" %}` | Adds sources to this response's Content-Security-Policy, one directive per argument, next to the markup that loads from that origin. It renders nothing. KARNI_CSP adds them site-wide instead. |
| `|highlight` | `{{ value|highlight }}` | The words a field keeps between the highlight markers (==marked words==), in KARNI_SITE_HIGHLIGHT's tag and class, everything else escaped. \|highlight:"em" names another markup for one value, \|highlight:"" drops the marks, and a backslash before a marker (\==) keeps it as typed. |
<!-- /generated:site-tags -->

The module also gives a site:

- `site` in every template: the site's details from the admin
  ([everything the client edits](#everything-the-client-edits)).
- the redirect middleware, which answers the admin's redirects where the
  site has no page.
- the admin's side menu, `KARNI_SITE_ADMIN_MENU`: the project's apps, the
  site's pages, then users and roles, with the technical apps for
  superusers only. A site project's settings say `KARNI_ADMIN_MENU =
  KARNI_SITE_ADMIN_MENU`, and a project made before 0.8.0 adds that line
  ([the side menu](admin.md#the-side-menu)).
- `karni_site.views.page_not_found` and `server_error`, which `karni make
  site` sets as `handler404` and `handler500`: they render the site's own
  `404.html` and `500.html` with the request, so the layout's links, menu
  and policy tags work there too, and fall back to the module's plain page
  when the site's page fails to render.

The module's README lists its settings and escape hatches:
`KARNI_SITE_IS_ACTIVE` swaps the rule for the current page, and the two
template lists decide which error pages are tried.

### The design under the Content-Security-Policy

Karni sends a Content-Security-Policy on every response
([security headers](security.md#security-headers)). It runs no inline
script and loads nothing from another origin, and it is enforced in
production. A design's inline scripts and its fonts from a font service
would stop working there. The import handles it, and the same tags are
there for a page you write:

```django
{% load static karni_site %}{% csp_allow "style-src https://fonts.googleapis.com" "font-src https://fonts.gstatic.com" %}
...
<script>{% csp_hash %}document.documentElement.classList.add("js");{% endcsp_hash %}</script>
<button onclick="{% csp_hash attribute %}history.back(){% endcsp_hash %}">Back</button>
```

The import uses the first and the last. It moves event handlers into a
script file instead of the second ([inline event handlers](#inline-event-handlers)).
`{% csp_hash %}` renders its content unchanged and allows exactly that
script by its hash, for that response. An edited script is hashed again on
the next render, so an edit cannot break the page in production only.
`{% csp_allow "<directive> <origin>" %}` declares an origin next to the
markup that loads from it. In a page template, put `{% csp_allow %}` inside
a block (the import puts it at the start of `{% block content %}`): a
child template renders only its blocks. Never add `'unsafe-inline'` to
`script-src` for a site: the browser would ignore the hashes.

### Inline event handlers

An event handler attribute (`onclick="setAmount(25)"`, `onsubmit="return
send(this)"`) is an inline script, and the policy runs none. The import
moves each one into `static/<app>/handlers.js`, which `base.html` loads,
and leaves a data attribute in its place:

```html
<button onclick="setAmount(25)">$25</button>             <!-- the design -->
<button data-on-click="setAmount(25)">$25</button>       <!-- the template -->
```

The file holds each handler's code once, as the body of a function, and
one listener per event type on the document runs the code of the element
the event reached, with `this` the element and `event` the event. `return
false` cancels the event, as it did inline. A `<body onload>` runs on the
window's `load`. The report lists every handler it moved with its file and
line (C151). Edit `handlers.js` freely: the next import keeps an edited
file.

A handler moves when every name it reads is declared by a script of the
design (a function, a variable, `window.name = ...`) or is the browser's
(`document`, `event`, `this`, `setTimeout`). The import stops (C152) on a
handler it cannot move, and lists each with the reason:

- it reads a name no script declares: an inline handler also sees the
  element's own properties (`value`, `checked`, `form`, `submit()`), and a
  script file does not. Write `this.value`, or call a function the
  design's script declares.
- it handles `load` or `error` of an image, a script or a frame, which can
  fire before the file loads. Listen for it in the design's script.

Change the design and import again, or pass `--keep-handlers` to keep such
a handler as written under `{% csp_hash attribute %}`, which allows it by
its hash with `'unsafe-hashes'`.
### Instant navigation (experimental)

Off by default. With `KARNI_SITE_INSTANT_NAV = True` in `config/settings.py`,
a link to another page of the site replaces the page in place instead of
loading a new one: the styles, fonts and scripts already loaded stay.

`{% karni_seo %}` adds one tag to each page's head,
`<script src="/static/karni_site/nav.js" defer data-skip="...">`, a static
file of the site, so the Content-Security-Policy allows it as it is. The
script:

- fetches a link to another page of the site while the pointer rests on it
  (65 ms), when a finger touches it or when the keyboard focuses it, and
  keeps the answer for 30 seconds,
- on click, swaps the page in place: the title, the description, the robots
  tag, the canonical link, the language links, the share tags, the JSON-LD,
  the `lang` of `<html>`, stylesheets the new page adds, and the body. It
  scrolls to the top (or to the link's `#fragment`) and moves the focus to
  `<main>` for screen readers,
- keeps the address bar and the history in step, so Back and Forward swap
  the pages again and restore where the page was scrolled to,
- loads the page as usual on any error: a failed request, an answer that is
  not HTML, or a page without the script.

A link loads as usual when it goes to another origin, has `download` or a
`target`, points at a file (a path that ends in an extension other than
`.html`), carries `data-no-swap`, or starts with a path in `data-skip`:
`/api/`, the staff app (the path of `KARNI_FRONTEND_URL`, `/app/` by
default), `STATIC_URL`, `MEDIA_URL`, then `KARNI_SITE_INSTANT_NAV_SKIP` (a
list of paths from the root, such as `["/downloads/"]`; `karni check` reports
one that is not, SITE080). The admin is not in that list, so its path, kept
secret in production, is never written into a public page: its answer has no
`nav.js`, so it loads as usual.

Scripts. The body's scripts run again after each swap, as on a first load,
so a design's script that binds to the page's elements keeps working. A
script that should run once per visit carries `data-nav-once` and binds
again on `page:load`. `forms.js` does: a form on a page reached by a swap
submits in place as on any page.

Events, on `document`:

- `page:leave` before the swap, `event.detail.url` the page being left,
- `page:load` after it, `event.detail.url` the new page.

```js
document.addEventListener("page:load", () => {
  // bind what the new page needs
});
```

Escape hatches: `data-no-swap` on a link, `KARNI_SITE_INSTANT_NAV_SKIP` for
a whole path, the setting off for the whole site, or
`karni_site.instantnav.script_tag()` to write the tag in a template that does
not use `{% karni_seo %}`.

## The page test

`karni make site` writes `tests/test_pages.py`, which passes a list of the
site's URLs to [`assert_pages`](testing.md#public-pages-assert_pages):

```python
"""The website pages: each answers 200 with a title, a description and alt text on every
image, its links reach pages that exist, and an unknown URL is a 404.
"""

import pytest
from django.test import Client
from karni.testing import assert_pages
from karni_site.sitemaps import declared_pages

# Every page of the site. `karni make view` adds each new URL above the marker. A path
# with a capture, such as /services/<slug:slug>/, needs a real URL here, and the test
# must create the content that page shows first. A view's declared pages (@pages) come
# from declared_pages().
PAGES = [
    "/",
    "/about/",
    # karni:pages
]


@pytest.mark.django_db
def test_every_page_passes_the_page_checks(client: Client) -> None:
    assert_pages(client, [*PAGES, *declared_pages()])
```

For each page it checks a 200, a non-empty `<title>` and `<meta
name="description">`, an `alt` attribute on every `<img>` (`alt=""` for a
decorative one), and that every same-site link, stylesheet and image
answers. It also checks that a URL the site does not have answers 404. The
generated `base.html`, `home.html` and the pages `karni make view` writes
pass it as they are. It fails, naming the page and the problem, when a page
loses its title, its description or an image's alt text, or links to a page
that does not exist.

`karni make view` adds each new URL above the `# karni:pages` marker. It
leaves out a path with a capture, such as `/services/<slug:slug>/`, and says
so, because only you know a URL that has content behind it. Add one by hand,
and create that content in the test first, or declare the view's pages
([below](#pages-behind-a-capture-without-a-model-experimental)).

### Pages behind a capture without a model (experimental)

A view behind a capture with a known, small set of addresses and no model,
such as `/topics/<slug:slug>/` for three topics a dict holds, has no rows
for the sitemap to list, so `karni check --seo` reports each linked page as
left out (`SITE018`). The view declares its pages:

```python
from karni_site.sitemaps import pages

TOPICS = {"tides": "Tides and what they bring in", "harbours": "Harbours along the coast"}


@pages(lambda: [{"slug": slug} for slug in TOPICS])
def topic(request: HttpRequest, slug: str) -> HttpResponse:
    ...
```

Each mapping is the captures of one address (`@pages({"slug": "tides"},
{"slug": "harbours"})` lists them directly), and a function is called each
time the sitemap is built. The pages join sitemap.xml's `pages` section
(`KARNI_SITE_SITEMAP_EXCLUDE` and the admin's *hide from search engines*
still apply), `karni check --seo` requests them, and the page test takes
them from `declared_pages()`. A class-based view takes the decorator on its
class. A mapping that is not an address of the view fails with `SITE019`.
Rows of a model with `get_absolute_url()` need no declaration: they are in
the sitemap already.

The test lists URLs instead of reading them from `urls.py`. A site's
`urls.py` also routes `robots.txt`, a sitemap, redirects and pages behind a
capture, none of which are HTML pages a test could request as they are. A
list stays explicit, and `karni make view` keeps it current. Run it with
`karni test`.

## Read content through the default manager

Content the client edits in the admin lives in ordinary Karni models. A view
reads it with `Model.objects`, the default manager, so the model's scopes
apply and soft-deleted rows stay hidden. The `access` declaration of a
viewset guards the API only. A view decides for itself what the public
sees, so it filters drafts:

```python
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from website.models import Project


def portfolio(request: HttpRequest) -> HttpResponse:
    projects = Project.objects.filter(published=True).prefetch_related("categories")
    return render(request, "website/portfolio.html", {"projects": projects})


def project(request: HttpRequest, slug: str) -> HttpResponse:
    project = get_object_or_404(Project.objects.filter(published=True), slug=slug)
    return render(request, "website/project.html", {"project": project})
```

Never lift a scope (`.without(...)`) in a public view. Fetch the relations a
template loops over with `select_related` or `prefetch_related`, because the
query optimiser that `BaseViewSet` uses does not run for plain views.

## The site replaces the welcome page

The scaffold mounts Karni's welcome page last in `config/urls.py`, and only
while `DEBUG` is on. Django uses the first pattern that matches, so the
site's include at `""` answers `/` and the welcome page is never reached:

```python
urlpatterns = [
    path(settings.KARNI_ADMIN_PATH, admin.site.urls),
    path("api/", include("karni.api.urls")),
    ...,
    *media_urls(),
    # Project routes that `karni make` wires (a public site's include goes here).
    path("", include("website.urls")),
    # karni:urls
    # Only while DEBUG is on, and only until a route above answers "/".
    *welcome_urls(),
]
```

Keep the include after the API, admin and health routes, so that a site URL
can never shadow them. Projects created before Karni 0.5.0 have no marker:
`karni upgrade` adds it ([migration note](migrations/0.5.md)), or add the
include by hand before `*welcome_urls()`.

The scaffold's Caddyfile serves `/static/` and `/media/` from disk and sends
every other path to Django, so the site at `/` works in production with no
change. `collectstatic` copies `static/website/` into `STATIC_ROOT`. A new
site project sets `KARNI_STATIC_STORAGE=manifest` in its production
`.env`, so each file is served under a name that carries its content's hash
and browsers keep it for a year ([static files](deploy.md#14-static-and-media-files)).

## SEO by default

A site built with `karni make site` or `karni import design` is ready for
search engines without project code:

- **The head.** `base.html` has `{% karni_seo %}` around the design's title
  and description. It writes the page's `<title>`, description, canonical
  link, `noindex` for a hidden page, the Open Graph and Twitter tags and the
  site's JSON-LD (an `Organization`, or a `LocalBusiness` with its address,
  phone, opening hours, logo and social profiles, from the site's
  settings). Each value is the first of: the admin's *Page titles and
  descriptions* for the page, `seo` in the view's context, the row the page
  is about, the template's own tags, the site's settings.

  ```django
  {% karni_seo %}<title>{% block title %}{{ site.name }}{% endblock %}</title>
  <meta name="description" content="{% block description %}{% endblock %}">{% block seo %}{% endblock %}{% endkarni_seo %}
  ```

- **Built with Karni.** The head also carries
  `<meta name="generator" content="Karni">`, so tools that list a site's
  technologies (BuiltWith, Wappalyzer and the like) can tell what it runs
  on. The staff app's `frontend/index.html` carries the same line. It names
  no version on purpose, because a version tells an attacker which known
  flaws to try. `KARNI_GENERATOR` changes the text, and `""` turns it off and
  keeps a design's own generator tag (delete the line from `index.html` too).
  It stays on by default. For a site that names only itself, see
  [white label](#white-label-experimental).

- **Detail pages.** A row in the context whose `get_absolute_url()` is the
  page's path gives the page its title ("Wedding cake | Crumb & Co"), its
  description and its share image. `class Karni: seo` names the fields when
  their names are not the usual ones:

  ```python
  class Project(BaseModel):
      class Karni:
          seo = {"title": "name", "description": "intro", "image": "photo"}
  ```

- **sitemap.xml** lists the site's pages and every model's rows that have a
  page, honouring scopes, soft deletes and a published flag (`class Karni:
  sitemap = {"filter": {...}}` to choose).
- **A site in several languages** (`i18n_patterns`, two languages or more in
  `LANGUAGES`): sitemap.xml lists every language's address of each page and
  row, a menu is built and marked in the page's language, and `karni check
  --seo` compares titles and descriptions within one language. Blocks, menu
  item titles and page titles hold one text each, the same in every
  language. The [module's README](https://github.com/cbsshekhawat18-lab/karni/tree/main/modules/karni-site#a-site-in-several-languages)
  says what changes.
- **robots.txt** closes the site outside production (`DJANGO_ENV` other
  than `prod`) and names the sitemap in production.
  `KARNI_SITE_ALLOW_INDEXING` decides otherwise. A closed site also says
  so on every page, because a proxy can rewrite robots.txt: the
  `X-Robots-Tag: noindex, nofollow` header on every response and the
  robots meta tag of `{% karni_seo %}` (`KARNI_SITE_ROBOTS_TAG`).
- **Images.** `{% image project.photo width=400 alt=project.title %}`
  writes `srcset`, `sizes`, `width`, `height` and lazy loading from WebP
  copies made in the background when the image is uploaded (Celery,
  through the project's storage, local or S3). Uploads larger than
  `KARNI_SITE_IMAGE_MAX_SIZE` are scaled down. Until the copies exist the
  original is shown. Pillow is the `karni-site[images]` extra, which `karni
  make site` adds. Without it images are shown as uploaded. The picture at
  the top of a page loads first, not lazily: `eager=True`, or in a loop
  `eager=forloop.first` (a hero slider's first slide).
- **404 and 500 pages.** `templates/404.html` and `500.html` extend the
  site's layout, `karni_site`'s handlers render them with the request while
  `DEBUG` is off, and they are never indexed. With `DEBUG` on you see
  Django's debug page.
- **Set the address in production.** `KARNI_SITE_URL=https://www.example.com`
  in `.env.prod` (or `KARNI_SITE_URL = "https://www.example.com"` in
  settings.py) puts canonical links, share tags and the sitemap on the real
  domain whatever host a request came to. karni-site's settings that differ
  between deployments (`KARNI_SITE_URL`, `KARNI_SITE_ALLOW_INDEXING`,
  `KARNI_SITE_QUEUE_RENDITIONS`, `KARNI_SITE_SEED_ON_RENDER`,
  `KARNI_SITE_ROBOTS_TAG`, `KARNI_SITE_NOTIFY_FROM`) are read from the
  environment, as Karni's own are.

[`karni seo seed`](cli.md#karni-seo-seed) writes a *Page titles and descriptions* row for every page
that has none, from the title and description its template gives, so a client
finds each page in the admin and can change it. It leaves a page that has a row
(of its address or of its URL name), a page that asks not to be indexed, and a
page whose address takes arguments, writes nothing on a second run, and
`--dry-run` lists the rows without writing. Like `karni seed` it writes when
you run it.

`karni check --seo` renders every page through Django's test client and
reports titles and descriptions missing or shared between pages, images
without alt text, without width and height or much larger than shown,
broken internal links, and pages missing from the sitemap (`SITE010` to
`SITE018`). A clean `karni check` of a site project reminds you of it in one line. It makes the smaller copies of the uploads the pages show that
have none yet, in its own process, and names them, so it passes in
development without a Celery worker. The site keeps queueing them. The [karni-site README](https://github.com/cbsshekhawat18-lab/karni/tree/main/modules/karni-site)
lists every setting.

### White label (experimental)

Off by default: a site says it runs on Karni (the generator tag above) and
Karni's names show in its markup, such as the `karni-form` class. A site
built for a client who wants no trace of the tool sets
`KARNI_WHITE_LABEL=True` in `.env` (or `KARNI_WHITE_LABEL = True` in
`config/settings.py`). Then:

- `{% karni_seo %}` writes no generator tag, whatever `KARNI_GENERATOR`
  says, and the design's own generator tag stays.
- `{% karni_form %}` writes neutral names: the classes `site-form`,
  `form-row`, `form-field`, `form-check`, `field-error`, `field-help`,
  `form-message` and `required-mark` (`KARNI_SITE_FORM_CLASSES` still
  changes any of them), the id `<form>-form` (`contact-form`), the hidden
  field `form-next` and the honeypot's class `form-trap`. `{% karni_gift %}`
  does the same, and its parts' default classes lose the tool's name
  (`gift-frequency`, `gift-amounts`, `gift-summary`, `gift-total`,
  `gift-soon`).
- The data attributes the forms and the pages carry take another prefix:
  `data-form-form`, `data-form-field` and so on in place of
  `data-karni-form`. `KARNI_SITE_DATA_PREFIX = "bakery"` gives
  `data-bakery-*` (it works without the white label too). The site
  middleware also renames the ones a design import wrote into the templates
  (`data-karni-image`, `data-karni-children-from`) in each page it sends, so
  the templates need no change. The admin's pages are left as they are.
- The scripts load from the site's own static folder: `/static/site/forms.js`,
  `/static/site/gift.js` and `/static/site/nav.js` in place of
  `/static/karni_site/`.
  `KARNI_SITE_STATIC_DIR` names the folder. `collectstatic` copies them
  there (`karni.whitelabel.AliasFinder`, in `STATICFILES_FINDERS` by
  default).
- The admin's sign-in screen shows the project's name (`KARNI_ADMIN_TITLE`,
  or `PROJECT_NAME` and "admin"). Without either it says "Admin". The tool's
  own mark (`KARNI_ADMIN_LOGO = "karni"`) is left out.

With instant navigation on as well, no page of the site holds the tool's
name in its HTML, its response headers or the names of the files it loads.
What it does not reach: the staff app's `frontend/index.html`, a file the
build writes, carries its own generator line (delete it), and the admin's
pages past the sign-in screen keep Karni's static files and class names.

## Public forms

A contact form, a booking request, a newsletter sign-up and a job application
are the same thing: rows of a model that anyone may create and only staff
read. One command writes the project's side of any of them, and one tag puts
the form in a page:

```bash
karni make form contact name:str email:email subject:str message:text \
    --notify ENQUIRY_RECIPIENTS --app website
karni make form newsletter email:email --app website
karni make form booking_request name:str email:email day:date "service:choice:cut|colour" \
    "phone:phone?" --states "requested>confirmed|requested>declined" --app website
karni make migration --app website && karni test
```

```django
{% load karni_site %}
{% karni_form "contact" %}
```

`karni make form <name> <field:type> ...` takes the fields a visitor fills,
in `karni make model`'s field DSL, and writes:

| File | What |
|---|---|
| `<app>/models.py` | the model: the visitor's fields, a `status` [StateField](models.md) for the inbox (`--states`, by default new moves to replied or archived, and replied to archived), staff-only `notes`, `class Karni` (`field_roles` hides both from visitors, `audit`, `dashboard`), `class AdminMeta` (the admin inbox: newest first, filtered by status, searchable) and a `SearchField` for the search |
| `<app>/viewsets.py` | a `BaseViewSet` with `Access(read=HasRole("staff"), write=HasRole("staff"), create=Public())` (`--role` names another role) |
| `<app>/listeners.py` | with `--notify SETTING`: a queued listener that emails each new row to the addresses in that setting |
| `<app>/templates/<app>/email/<name>_subject.txt`, `_body.txt` | with `--notify`: the email, yours to edit |
| `config/settings.py`, `.env.example`, `.env.prod.example` | with `--notify`: `SETTING = env.list("SETTING", default=[])` and the line to fill in each env file |
| `<app>/tests/test_<name>_form.py` | anonymous submit, the form without JavaScript, the email (or none), the staff-only fields, the rate limit, staff-only reading, and `assert_crud` for the role |
| `frontend/src/pages/` | the staff app's list, detail (with the lifecycle buttons) and form pages |
| `config/urls.py` | `path("", include("karni_site.urls"))`: the view every form posts to |

A form without `--notify` sends nothing. No throttle is written: Karni limits
each visitor's creates on a public `create` (`KARNI_PUBLIC_CREATE_RATE`,
default 10 an hour) and gives it a honeypot field
([security](security.md#what-karni-does-by-default)).

### The tag

`{% karni_form "contact" %}` renders the fields a visitor fills (the writable
fields of the viewset's create serializer, as an anonymous visitor sees them)
with their labels, required marks, limits, choices and help text, the CSRF
token and the honeypot field. It works without JavaScript:

- The browser posts to karni-site's view, which saves through the viewset's
  own `create`. The access declaration, the rate limit, the honeypot,
  validation and change history are the API's.
- A sent form redirects back to the page with `?sent=contact`, where the tag
  shows the success message. A filled honeypot looks sent and saves nothing.
- A refused form renders the page again, by its own view, with the values
  kept and the error under each field: `400` when a value is wrong, `429`
  with the rate-limit message, `403` when the visitor may not send it.

With JavaScript, `karni_site/forms.js` (loaded once per page) posts the same
data in place and shows the same messages and inline errors. It is a static
file with no inline code, so the enforced Content-Security-Policy lets it
run as it is.

A design's own CSS applies through the tag's arguments, the settings and the
templates:

```django
{% karni_form "contact" classes="bootstrap" button="Send message" %}
{% karni_form "booking_request" rows="name,email" labels="day: Preferred day"
   placeholders="name: Jane Doe" widgets="service: radios" field_class="field"
   row_class="form-row" required_class="req" button_class="btn btn-accent" %}
```

`classes="bootstrap"` uses Bootstrap 5's form classes.
`KARNI_SITE_FORM_CLASSES` sets the classes of every form,
`KARNI_SITE_FORM_PRESETS` adds named sets, and
`templates/karni_site/forms/form.html` or `field.html` in the project (or
`karni_site/forms/<form>/<field>.html` for one field) replaces the markup.
The [karni-site README](https://github.com/cbsshekhawat18-lab/karni/blob/main/modules/karni-site/README.md)
lists every argument and setting.

`editable="<key>"` makes the form's texts editable in the admin like the
rest of the page: each field's label and placeholder, the button and the
sent message become blocks under that key (`home.booking.email.label`,
`home.booking.button`), with the tag's own texts as their defaults:

```django
{% karni_form "booking_request" labels="day: Preferred day" button="Book now" editable="home.booking" %}
```

When the site came from `karni import design`, the import lists each
`<form>` of the design (it is in `.karni/design.json` too), and `karni make
form` names the template and the line of the form it replaces, with the tag
that keeps that form's class names, rows, labels, placeholders, button and
the attributes of its controls (a textarea's `rows`, an input's `min`, `max`,
`step` or `pattern`, as `attrs="message: rows=4"`), the whole class of a
field's element where it differs (`row_classes="message: field full"`, so a
2-column grid keeps its full-width rows), the element around the button
(`actions_class`, so a button in a grid is not stretched) and the notes inside
the form that are not fields, such as a consent note (`before=`,
`before_button=`, `after=`, with their markup). `karni make form <name>
--tag` prints that tag again later and writes nothing, so a form made
already does not have to be made again to see it.
A select's options carry their labels too: the import prints
`interest:choice:volunteering=Volunteering & Events|press=Press` for a select
whose labels are not what Django makes of the values, and `choice:value=Label|...`
in the field DSL gives the model those labels (`a|b` alone labels `event_support`
as "Event Support"). A select staff should manage in the admin is `area:list:VolunteerArea`: the command
writes the list model (`name`, `slug`, `position`, read by anyone), a foreign key to it,
and the design's own `<option>` texts as `content/lists.json`, which `karni load` puts
in the list after `karni migrate`. It matches each of the design's controls to a field of the form: by its
name, then by its label and its type (the design's `day` with the label
*Preferred date* fills `preferred_date`), then by its type alone when one
control and one field of that type are left. It says which control fills
which field, and names the controls no field fills and the fields the
design does not show. After an editable import the tag gets `editable=`,
and its arguments are always plain text:

```text
design: website/templates/website/home.html:8: <form action="book.php"> with name, email, day, service (the fields of booking_request)
fields: the design's form fills name -> name, email -> email, day -> day, service -> service.
replace: in website/templates/website/home.html, replace that <form> ... </form> (line 8) with:
    {% karni_form "booking_request" form_class="booking-form" message_class="form-note" row_class="form-row" field_class="field" required_class="req" button_class="btn btn-accent" rows="name,email" labels="day: Preferred day" placeholders="name: Jane Doe" button="Book now" editable="home.booking_request" %}
```

### The email

```python
@on_created(Contact, queued=True)
def notify_contact(contact: Contact) -> None:
    """Emails each new contact to settings.ENQUIRY_RECIPIENTS (after commit)."""
    notify_recipients(
        contact,
        setting="ENQUIRY_RECIPIENTS",
        template="website/email/contact",
        reply_to=contact.email,
    )
```

The listener runs in a Celery worker once the row is committed
([queued listeners](events.md#queued-listeners-shouldqueue)), so the
visitor never waits for the mail server. `notify_recipients` from
`karni_site.notify` renders the two templates, sets `Reply-To` to the
visitor's address so staff answer by replying, and sends to every address in
`ENQUIRY_RECIPIENTS` (a list in settings, comma-separated in `.env`). An
empty setting sends nothing and logs a warning. The body lists the visitor's
fields, leaving out an optional one they left empty, and links the row's
admin page with a full address (`{{ admin_url }}`): on `KARNI_SITE_URL` when
it is set, else on the host the visitor's request came to, which the queued
task carries.

### Forms that deliver (experimental)

The captcha, the privacy line, [`karni mail test`](cli.md#karni-mail-test) and the form email deploy
check are new in 0.8.0, and their settings and texts may still change in a
minor release ([stability](stability.md#experimental-names)).

**The email reaches someone.** `karni check --deploy` fails with
`karni.SITE050` when the project calls `notify_recipients` (every form made
with `--notify`) and production has no mail server: `EMAIL_URL` unset, so
Django sends to SMTP at `localhost:25`, which a web server rarely runs, and
every notification is lost. A backend that delivers nothing (the console) is
`karni.W520`. Then send a real message through the same settings:

```bash
DJANGO_ENV=prod karni mail test you@example.com
# sent to you@example.com through smtp.example.com:587 (TLS), from Example <noreply@example.com>.
karni mail test --probe          # only connect to the server, send nothing
```

A refused connection, sign-in or sender is one `E522` line with the server's
reason, and the command exits 1.

**A privacy line under each form.** Every form ends with *By sending this
form, you agree to our privacy policy.*, the last words linked to the site's
privacy page: `KARNI_SITE_PRIVACY_URL` (a path or a URL name), else the first
URL named `privacy`, `privacy_policy` or `privacy-policy`. A site without
such a page shows no line, and `karni check` says so (`SITE054`, printed).
The words in braces are the link:

```django
{% karni_form "newsletter" privacy="We only use your address for the newsletter. {Read how}." %}
{% karni_form "contact" privacy="off" %}  {# the design has its own note #}
```

`KARNI_SITE_FORM_MESSAGES = {"privacy": "..."}` changes it for every form,
`KARNI_SITE_FORM_PRIVACY = False` removes it, and `privacy_class=` (or the
`privacy` key of `KARNI_SITE_FORM_CLASSES`) styles it. With `editable=` it is
the block `<key>.privacy`, link included. `karni check` names a template that
writes its own privacy note right after a tag, which would show two.

**The sent message.** `success="..."` sets each form's own message (and
`editable=` makes it a block). When the design's form says what happens once
it is sent, in a `data-success` attribute or in the text of its status
element (`role="status"`), `karni make form` puts it in the printed tag as
`success=`.

**A captcha.** Off by default. Set the provider and its two keys in the
environment, never in the repository:

```bash
# .env.prod
KARNI_SITE_CAPTCHA=turnstile          # or hcaptcha
KARNI_SITE_CAPTCHA_SITE_KEY=...       # from the provider's dashboard
KARNI_SITE_CAPTCHA_SECRET=...
```

Every `{% karni_form %}` then shows the provider's widget above its button,
and its script loads once per page. Only a page with a form gets the
provider's sources in its Content-Security-Policy (`script-src` and
`frame-src` for Turnstile, `script-src`, `style-src`, `connect-src` and
`frame-src` for hCaptcha). Every other page keeps the policy as it was. The
form view asks the provider about each answer before the viewset saves
anything: a missing or refused answer shows the `unconfirmed` text (400), and
a provider that does not answer in `KARNI_SITE_CAPTCHA_TIMEOUT` seconds shows
`failed`, saves nothing and logs `SITE053`. `karni check` fails on a
provider it does not know or a missing key (`SITE051`), and `karni check
--deploy` on the providers' published test keys (`SITE052`), which let every
script through. The captcha guards the page's form. The model's API route
keeps the honeypot and the rate limit, as before. Another service is a
`karni_site.captcha.Provider` named by its dotted path in
`KARNI_SITE_CAPTCHA`, and `SiteForm.confirm()` decides per form.

### The API stays the same

The form is an ordinary resource: `/api/contacts/` takes the same create, as
JSON or multipart, for a mobile app or another site. A `201` means the row
was created, a `400` carries `{"field": ["message"]}`, a `429` means the
visitor sent too many. The staff app's pages and the admin read and answer
the submissions.

## Gift forms

!!! warning "Experimental"
    `{% karni_gift %}`, `karni_site.gifts` and `KARNI_SITE_GIFT_CLASS` are
    [experimental](stability.md#experimental-names).

A gift planner is a public form with an amount: how often (once or every
month), a program to support, preset amounts and the visitor's own, their
name and email, a wish to stay anonymous, and a summary of the gift. The model
is an ordinary public form's (`karni make form`, or the
[donation recipe](recipes/donation.md)) with an `amount` field, a `frequency`
choice and a `payment` foreign key to karni-payments' Payment. The tag puts
it in a design's own markup:

```django
{% karni_gift "donation" id="giftform" fields="frequency,program,amount,first_name,last_name,email,anonymous" rows="first_name,last_name" frequencies="once: One-time | monthly: Monthly" amounts="25,50,100,250,500" amount="100" other_ways="website:other_ways" frequency_class="frequency" chosen_class="chosen" amounts_class="gift-options" summary_class="gift-summary" summary_amount_class="summary-amount" row_class="row2" button_class="btn full" editable="give.gift" %}
```

A Django tag stays on one line, so the design's page keeps it long.

- **The frequency** renders as buttons over a hidden input
  (`data-karni-frequency`, `data-form-frequency` under
  [the white label](#white-label-experimental)), labelled and ordered by `frequencies=` (only the
  field's own choices, `SITE070` otherwise). `once` (or `single`, `one_time`)
  is a single payment, `daily`, `weekly`, `monthly` and `yearly` (or `day`,
  `week`, `month`, `year`, `annual`) repeat.
- **The preset amounts** (`amounts=`, the chosen one `amount=`) are buttons
  beside the visitor's own amount, a number input with the field's limits.
- **The other fields** render as `{% karni_form %}` renders them, rows,
  labels and classes included. `choose=` is the empty choice of the program.
- **The summary** (program, frequency, amount) is kept up to date by
  `karni_site/gift.js`, a static file with no inline code.
- **Every option of `{% karni_form %}` applies**, and each part has its class
  argument: `frequency_class`, `frequency_button_class`, `amounts_class`,
  `amount_button_class`, `chosen_class`, `group_label_class`,
  `summary_class`, `summary_label_class`, `summary_amount_class`,
  `soon_class`. The texts (`button`, `success`, `frequency_label`,
  `amounts_label`, `summary`, `supporting`, `frequency_summary`, `soon`,
  `other_ways_label`) are arguments too, and blocks with `editable=`, the
  preset amounts among them.

The form posts to karni-site's view (`/forms/<name>/gift/`), which saves the
row through the viewset's own `create` (access, rate limit, honeypot,
validation and history, as for every public form), then opens the payment
with karni-payments' `create_checkout`: the row's amount, every month for a
monthly gift, `Donation: <program>` as the product's name, and the row named
in the payment's metadata. The visitor goes to the provider's page (a `303`,
or the address in the JSON answer for `forms.js`) and comes back to the page
with `?sent=<name>`, where the tag thanks them. Coming back is not a payment:
the provider's signed webhook moves the payment, and a listener on
`payment_status_changed` moves the row ([the donation recipe](recipes/donation.md)
has one).

**Until a payment can be taken** (karni-payments not installed, or its
provider not ready: no keys, or no SDK), the tag renders the coming-soon
state in its place: the `soon` text and a link to `other_ways=` (a URL name
or a path). It renders no button, and the view refuses a gift with 403. The
test provider is ready while its checkout page is served (`DEBUG`).

`KARNI_SITE_GIFT_CLASS` swaps the class behind the tag
(`karni_site.gifts.GiftForm`: `online()`, `interval()`, `description()`,
`checkout()`, and the field names `amount_field`, `frequency_field`,
`program_field`, `payment_field`), and `karni_site/gifts/form.html`,
`frequency.html`, `amount.html`, `summary.html` and `soon.html` in the
project replace the markup. A form without an amount field, a frequency or a
link the tag cannot use stops the page with `SITE070`.

## Check it

`karni routes` lists the site's views with their names (`website:home`), and
`karni context` prints them on its `SITE:` line. `karni check` covers the
site app like any other app, runs `karni-site`'s checks (`SITE001`: the
templates get the request, `SITE002`: every `{% ifactive %}` names a URL
that exists, `SITE004`: the templates get `site`, `SITE005`: the redirect
middleware is installed, `SITE008`: no block key has two defaults, `SITE020`:
every `{% karni_form %}` names a form that exists), prints `SITE025` for the
blocks no template names any more and `SITE027` for a migration that creates a menu item its seed has (warnings, never failures), and `karni
test` runs its page test and each form's test. `karni check --seo` renders every page
and checks what search engines read ([SEO by default](#seo-by-default)), and
names a menu item whose page is gone (`SITE007`).
