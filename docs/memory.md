---
description: "How much memory a Karni site, site with a staff app, and app use per gunicorn worker, measured after start and after the first requests, what a worker imports, the settings that lower it (one worker, one process, validating settings in the checks), why preload does not help, and how to count how many sites fit on a 1 GB server."
---

# Memory per site

On a small server, memory decides how many sites fit. This page gives the
memory a new Karni project uses, measured, what takes it, and the settings
that lower it. Measure your own project the same way before you plan a
server: your models, templates and modules add to these numbers.

## What one site holds

One gunicorn worker of a new project, after it started and after the first
requests, with the production command of the image (uvicorn workers, Redis
cache, `DJANGO_ENV=prod`). Resident memory (RSS), median of 5 runs, the
spread under 1.5 MB:

| Project (`karni new`) | Worker after start | Worker after the first requests | gunicorn master |
|---|---|---|---|
| `--kind site --no-staff-app` | 90.3 MB | 104.2 MB | 32.3 MB |
| `--kind site` | 90.5 MB | 104.4 MB | 32.3 MB |
| `--kind app` | 88.7 MB | 94.9 MB | 32.2 MB |

The staff app adds nothing to the worker: it is static files. A site grows
more than an app on its first requests because its pages read the site's
settings from the cache, which loads the Redis client.

Each more worker (`WEB_CONCURRENCY`) holds the application again. With two
workers, the private memory of the master and the workers together was
207 MB, against 118 MB with one (median of 3 runs).

A Celery worker and beat load the application too. Their main processes
held 119 MB and 117 MB (median of 3 runs), and each pool process of the
worker holds its own copy as it runs tasks. A deploy briefly needs one more copy:
`karni_check --deploy`, `migrate` and `collectstatic` each peaked at 91 to
92 MB.

### How it was measured

Karni 0.8.0, Python 3.12, gunicorn 27, one worker, PostgreSQL and Redis on
the same machine, on macOS. Linux numbers differ somewhat (smaller memory
pages, other shared libraries), so measure on your server too:

```sh
gunicorn config.asgi:application -k uvicorn_worker.UvicornWorker -w 1 -b 127.0.0.1:8001 &
sleep 5                                              # "after start"
for path in / /healthz /admin/login/; do curl -s -o /dev/null -H "X-Forwarded-Proto: https" "http://127.0.0.1:8001$path"; done
ps -o pid,rss,command --ppid "$(pgrep -f 'gunicorn config.asgi' | head -1)"   # RSS in KiB
```

"After the first requests" is after `/`, `/healthz` and the admin's sign-in
page, twice each. The private memory of several processes together is
macOS's `footprint` total, and on Linux the sum of `Pss` in each process's
`/proc/<pid>/smaps_rollup`.

## What a worker loads

About 63 MB of a worker is Python, Django with its admin, Django REST
framework, the PostgreSQL driver, gunicorn and uvicorn. Of the rest, the
largest parts are below, each measured as what importing it adds to a
process that has Django and Django REST framework loaded:

| What | About | When |
|---|---|---|
| Pydantic and Karni's settings model | 8 MB | At start, to validate the settings ([below](#validating-settings-in-the-checks-only-experimental)). |
| The Redis client | 7 MB | At the first cache read, when the cache is Redis. |
| drf-spectacular (the OpenAPI schema) | 4 MB | When the URLs load: the API's views name their schema class as they are defined. |
| Celery and its message library | 1.5 MB | At start: `config/__init__.py` loads the Celery app that sends tasks. |
| unfold (the admin's look) | 0.5 MB | At start, when the admin registers its pages. |

Image libraries (Pillow), the XLSX library (openpyxl), the S3 client (boto3),
PDF reports (WeasyPrint) and the test-data libraries (factory_boy, Faker)
are not loaded by starting a worker or by its first requests. Each loads
when the feature that needs it runs, such as an upload's smaller copies or
an import. A test (`packages/karni/tests/test_startup_imports.py`) fails when
one of them is loaded at startup again.

## The settings that lower it

Measured on `--kind site --no-staff-app`, one worker, after the first
requests, median of 5 runs:

| Setup | Worker | Master | Both, private |
|---|---|---|---|
| The image's command (uvicorn worker, Redis cache) | 104.2 MB | 32.3 MB | 118.5 MB |
| `KARNI_VALIDATE = "checks"` | 97.1 MB | 32.5 MB | 112.2 MB |
| `KARNI_SINGLE_PROCESS=True` | 97.6 MB | 32.4 MB | 111.1 MB |
| `KARNI_SINGLE_PROCESS=True`, one WSGI worker with four threads | 96.5 MB | 29.9 MB | 108.0 MB |
| The same, and `KARNI_VALIDATE = "checks"` | 89.3 MB | 29.9 MB | 102.8 MB |

- **`WEB_CONCURRENCY=1`**: one worker is the largest saving, about 90 MB for
  each worker you leave out. Threads give one worker its concurrency.
- **`KARNI_SINGLE_PROCESS=True`**: the cache lives in the process, so the
  Redis client is never loaded, and there is no Celery worker or beat to
  run ([a small server](deploy.md#a-small-server-one-process)). `karni make
  deploy systemd-nginx --single-process` writes the WSGI worker with four
  threads of the fourth row.
- **`KARNI_VALIDATE = "checks"`**: see the next section.

### Validating settings in the checks only (experimental)

!!! warning "Experimental"
    `KARNI_VALIDATE = "checks"` is new, and no project uses it yet. Its name
    and value may change in a minor release ([stability](stability.md#experimental-names)).

By default every process validates the merged settings as it starts, so a
bad value stops the deploy (`karni explain E504`). That loads Pydantic and
Karni's settings model into each web worker, about 7 MB that stay. In
`config/settings.py`:

```python
KARNI_VALIDATE = "checks"
```

moves the validation into the system checks. A web worker then never loads
Pydantic, and the settings are still validated by `manage.py check`,
`migrate`, `runserver` and the deploy gate: the production image runs
`karni_check --deploy` before the server starts, and so does `deploy.sh`
from `karni make deploy systemd-nginx`. A Celery worker and beat run the
system checks as they start, so they validate either way.

What you give up: a server started without the gate (`gunicorn` by hand, or
the image with `KARNI_SKIP_DEPLOY_CHECK=1`) no longer refuses a bad value at
start. The first request that reads it fails instead. `KARNI_VALIDATE =
True` (the default) validates at start, and `False` skips validation.

### Preload

`gunicorn --preload` loads the application once in the master, and the
workers start as copies of it. It did not save memory here. With one
worker, the master and the worker together used 153 MB of private memory
with `--preload` against 118 MB without. With two workers, 222 MB against
207 MB (median of 3 runs each), and freezing the garbage collector before the fork (`gc.freeze()`)
did not change it (220 MB). Python writes to the objects it shares (their
reference counts), so the shared pages are copied as soon as a worker serves
requests. Leave preload off on a small server, or measure it on yours with
`Pss` as above.

## How many sites fit on 1 GB

Count per site what runs for it:

- the gunicorn master and each worker, after the first requests (table above);
- with the compose stack or Celery, the Celery worker and its pool, and beat;
- PostgreSQL and Redis, when each site has its own.

Then add what the server uses without the sites (`free -m` before you start
them: the system, nginx, a shared PostgreSQL), and keep room for one deploy
(about 92 MB while `karni_check --deploy` or `migrate` runs).

A site with one process (`KARNI_SINGLE_PROCESS=True`, one WSGI worker, a
shared PostgreSQL and nginx) is a master and a worker: 108 MB of private
memory, 103 MB with `KARNI_VALIDATE = "checks"`, measured as above. A
server in the field that ran four sites, about 100 MB per worker, on 1 GB
kept about 270 MB free. The compose stack with its defaults runs two web
workers, a Celery worker with two pool processes, beat, Redis and
PostgreSQL for each site. The web master and workers (207 MB private), the
Celery worker's main process (119 MB) and beat (103 MB private) alone come
to about 430 MB before the pool, Redis and PostgreSQL, so a 1 GB server
holds one such site.
