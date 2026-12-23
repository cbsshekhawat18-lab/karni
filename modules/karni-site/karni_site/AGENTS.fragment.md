## Public site (karni-site)
- Templates `{% load static karni_site %}` (rule K309). A designer's pages, never by hand:
  `karni import design <dir> --app <app> --editable`, again for a new version (`--diff` first).
- Content that repeats (cards, detail pages, galleries): `karni rules --procedure site-from-design`
  (analyze, models, extract, load). Never retype it. Later pages: `karni make view`.
- Never hard-code what a client may change: `{% editable "<page>.<name>" %}...{% endeditable %}`,
  `{% editable_image %}`, and `site` (`{{ site.name }}`, `site.phone_href`, `site.hours`).
- Menus: `{% get_menu "header" as items %}` looped in the design's markup (`item.url`, `item.title`,
  `item.active`, `item.children`). Outside a menu: `{% ifactive "<app>:<name>" %}`.
- Inline scripts: `{% csp_hash %}`, another origin: `{% csp_allow %}`. Never 'unsafe-inline'. Pages swap in place with KARNI_SITE_INSTANT_NAV.
- A public form: `karni make form <name> <field:type> ... [--notify SETTING]`, then
  `{% karni_form "<name>" %}`, a gift form `{% karni_gift %}`. Select labels: `area:choice:a=Alpha|b=Beta`, its empty option `choose="..."`, not `placeholders=` (SITE031). Never hand-write a form view, throttle, script or captcha (keys in .env only). Then `karni mail test`.
- Redirects, page titles, roles: the admin (plain words: `karni add admin-simple`). Bank/giving details: `{% editable "<key>" role="owner" %}`.
  `{% karni_seo %}` in base.html. Uploads: `{% image obj.photo width=400 alt=... %}`. `karni check --seo` renders every page (SITE010-SITE018).
- A client's copy review: `karni content export --docx`, then `karni content import FILE --dry-run`. A staff app for a site made `--no-staff-app`: `karni add staff-app`. Unused blocks (SITE025): `manage.py karni_site_orphans`.
