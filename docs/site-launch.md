---
description: "karni launch --domain example.org: the site launch checklist as checks (environment file, hosts and DNS, the certificate of the domain and its www name, robots.txt and the sitemap, settings that override the launch, the deploy checks, form email, placeholder text, empty details), then indexing on, HSTS at one year and KARNI_SITE_URL in the environment file, with a dry run and an undo."
---

# Launching a public site (experimental)

A public site made with [karni-site](public-site.md) runs on its server closed
to search engines until the client says it may open: the environment file sets
`KARNI_SITE_ALLOW_INDEXING=False`, and often a short `SECURE_HSTS_SECONDS`
while the domain is tried out. Opening it is three lines in that file. What
goes wrong at launch is everything else: a www name without a certificate, a
form whose email reaches nobody, a page that still says "email us for our
payment details" where the details should be.

[`karni launch`](cli.md#karni-launch) runs the checks below, and writes the three lines only when
none of them finds anything missing:

```bash
karni launch --domain example.org --dry-run   # list what is missing, change nothing
karni launch --domain example.org             # check, then write the environment file
karni launch --undo                           # put the previous values back
```

Run it in the project on the server, where the server's environment file is:
`.env.prod` for `karni make deploy compose`, `.env` in the release folder for
`karni make deploy systemd-nginx` (it links the server's file there).
`--env-file` names another file. It runs manage.py the way every `karni`
command does: in the project's virtual environment with the file's values, or
in the running compose service (`--docker`, with `COMPOSE_FILE=docker-compose.prod.yml`
in the environment on a server that runs the production stack only).

## The checklist

Each line is one check, in the order the command runs them. Each finding is one
line with its code, and `karni explain <code>` says why and how to fix it.

| Check | Code | What it asks |
|---|---|---|
| `check_env_file` | C891 | The environment file is there and sets `DJANGO_ENV=prod`. |
| `check_hosts` | C892 | `ALLOWED_HOSTS` names the domain, `CSRF_TRUSTED_ORIGINS` names `https://<domain>`, and the domain and its www name resolve. |
| `check_certificate` | C893 | The certificate each name shows verifies, covers the name, and has 14 days or more left. |
| `check_live_files` | C894 | `https://<domain>/robots.txt` and `/sitemap.xml` answer 200. |
| `check_overrides` | C895 | No line in `config/settings*.py` sets what the launch writes without reading the environment, and no web server file (Caddyfile, `deploy/*.conf`, `deploy/*.nginx`) adds `X-Robots-Tag: noindex` or a short `Strict-Transport-Security` of its own. |
| `check_deploy` | C897 | `karni check --deploy` passes with the file's values and the launch's: a mail server for the forms (`SITE050`), real captcha keys (`SITE052`), the secret key, the hosts, the cookies. |
| `check_site` | SITE055 to SITE058 | `manage.py karni_site_launch --domain <domain>`, with indexing allowed and `KARNI_SITE_URL` at the domain: see below. |

The last check runs inside the project, because it needs the project's pages,
settings and database:

- **Form email** (`SITE055`): every `notify_recipients()` call has addresses
  in its setting, `EMAIL_URL` is set, the mail server takes a connection
  (nothing is sent), and `DEFAULT_FROM_EMAIL` is an address at the domain.
  `karni mail test <address>` sends one real email.
- **robots.txt and the sitemap as launched** (`SITE056`): robots.txt lets
  crawlers in and names the sitemap, and every address the sitemap lists is
  on `https://<domain>/`.
- **Placeholder text** (`SITE057`): the words of every page the site serves
  (the pages `karni check --seo` finds) matched against
  `KARNI_SITE_LAUNCH_PLACEHOLDERS`: sample text, TODO and TBD, a run of X,
  `[your name]`, an unfilled `{{ variable }}`, an address at example.com, and
  a line that asks visitors to email for the payment details. A form field's
  placeholder hint is not read.
- **Empty details** (`SITE058`): the site's name and email in Site settings,
  and every setting `KARNI_SITE_LAUNCH_SETTINGS` names, such as the payment
  details a donate page shows.

A project changes the last two through its settings. Start from the defaults
to add or remove an entry:

```python
from karni_site.launch import PLACEHOLDERS

KARNI_SITE_LAUNCH_PLACEHOLDERS = {**PLACEHOLDERS, "a run of X": None, "draft": r"\bDRAFT\b"}
KARNI_SITE_LAUNCH_SETTINGS = ["PAYMENT_ACCOUNT_ID"]
```

## What it writes, and where

With nothing missing, the command writes these lines in the environment file,
each in place of the line it replaces, or at the end:

```bash
KARNI_SITE_ALLOW_INDEXING=True        # robots.txt, the X-Robots-Tag header and the robots meta tag let search engines in
SECURE_HSTS_SECONDS=31536000          # one year
KARNI_SITE_URL=https://example.org
```

It writes the environment file and not `config/settings.py`. The values
differ between the server and a staging copy, `config/settings.py` is shared
by both, and Karni reads all three from the environment. The values the file
held before go to `.karni/local/launch.json` (never committed), or beside the
file when it lives outside the project, as the `shared/.env` of
systemd-nginx does. `karni launch --undo` puts them back: a line the launch added is removed, a
line it changed gets its old value, and a line someone changed since is left
as it is and named.

The command never restarts or deploys anything. Restart the site the way you
deploy it, so that it reads the file. The `X-Robots-Tag` header goes away with
the restart, because the site's redirect middleware sends it only while
indexing is off. A header a web server file adds by hand stays: `check_overrides`
names its line, and removing it is yours to do.

A raised `SECURE_HSTS_SECONDS` is a promise browsers keep for a year: every
name under the domain must serve HTTPS for that long. That is why the
certificate check covers the www name too.

## What it does not check

- That the email arrives. The probe opens a connection to the mail server.
  `karni mail test <address>` sends one email, and only someone reading that
  inbox sees it arrive.
- That a search engine has read the sitemap. Submit it in the search engine's
  webmaster tools after the launch.
- Text that is wrong but not a blank: a phone number with a typo, an old
  address. A person reads the pages.

[Karni's own launch checklist](launch-checklist.md) is a different list: where
the Karni project itself is announced (lists, forums, posts). None of its lines
is a check a site can run, so `karni launch` does not read it.
