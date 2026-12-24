# karni-ai

Structured extraction for Karni: rows for any resource read from text, a web page or a PDF by a language model, always through the import preview.

[![PyPI](https://img.shields.io/pypi/v/karni-ai)](https://pypi.org/project/karni-ai/) [![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue)](https://github.com/cbsshekhawat18-lab/karni/blob/main/LICENSE) [![Docs](https://img.shields.io/badge/docs-online-FB5D08)](https://cbsshekhawat18-lab.github.io/karni/ai-extraction/)

A language model reads a source (text, a web page or a PDF) into rows of any of your resources. The rows always go through Karni's import preview: nothing is saved until a user confirms the preview through the import's own commit. Every call is logged with its tokens and cost, and monthly budgets cap the spending.

The full guide is [AI extraction](https://cbsshekhawat18-lab.github.io/karni/ai-extraction/).

```bash
pip install "karni-ai[anthropic]"   # or karni-ai[openai], or neither for the test provider
karni add ai
karni migrate
```

`karni add ai` adds the app. The API rides the auto-router, so there is no
URL include. Karni core never imports this module.

## Main features

- Rows for any resource, validated against the resource's own schema
- Text, a web page or a PDF as the source, with URL fetching that never reaches the server's own network
- Always through the import preview: a user commits, never the model
- Every call logged with its tokens and cost, monthly token budgets and a per-user rate limit
- A test provider for CI, and checks `AI001` to `AI005` and `AI019`
- React components in [`@karni/ai-ui`](https://www.npmjs.com/package/@karni/ai-ui)
- Small prompt tasks (summarise, classify, rewrite) on the browser's on-device model, with the server as fallback

## The endpoint

`POST /api/ai/extract/` with `resource` (a router prefix, `products`) and one
of `text`, `url` or `file` (a PDF, multipart) answers `201` with the proposed
`rows`, a `problems` list (`row`, `field`, `message`, `source`: `schema` or
`preview`), the preview's counts, the import job's `id` and its `commit` path.
`POST /api/<resource>/import/<id>/commit/` saves the rows. Only a signed-in
user the resource's `access` lets create may call it, at most 30 times an
hour (throttle scope `ai.extract`). `GET /api/ai/` lists the caller's own
calls.

## Settings

| Setting | Env var | Default | Meaning |
| --- | --- | --- | --- |
| `KARNI_AI_PROVIDER` | same | `""` | `anthropic`, `openai`, `test` or a dotted path to a `Provider` subclass. No default: `karni check` fails without it (AI001) |
| `ANTHROPIC_API_KEY`, `ANTHROPIC_MODEL` | same | `""` | the anthropic provider's key and model. Environment only, no default model (AI004, AI005) |
| `OPENAI_API_KEY`, `OPENAI_MODEL` | same | `""` | the openai provider's key and model. Environment only, no default model (AI004, AI005) |
| `KARNI_AI_TIMEOUT` | same | `60` | seconds one provider call may take |
| `KARNI_AI_MAX_RETRIES` | same | `1` | retries after a rate limit, an overload or a network failure |
| `KARNI_AI_MAX_OUTPUT_TOKENS` | same | `16000` | the longest answer |
| `KARNI_AI_MAX_ROWS` | same | `50` | rows proposed at once |
| `KARNI_AI_MAX_SOURCE_CHARS` | same | `100000` | the longest source text. Longer is refused, never cut |
| `KARNI_AI_MAX_UPLOAD_BYTES`, `KARNI_AI_MAX_PDF_PAGES` | same | `10 MB`, `50` | PDF limits |
| `KARNI_AI_FETCH_TIMEOUT`, `KARNI_AI_FETCH_MAX_BYTES`, `KARNI_AI_FETCH_MAX_REDIRECTS`, `KARNI_AI_FETCH_PORTS` | same | `10`, `5 MB`, `3`, `[80, 443]` | URL fetch limits |
| `KARNI_AI_PRICES` | | `{}` | `{"<model>": {"input": "1.00", "output": "4.00"}}`, per million tokens, or per million of the entry's `"unit"` (`"characters"`) |
| `KARNI_AI_MONTHLY_TOKENS_PER_USER`, `KARNI_AI_MONTHLY_TOKENS` | same | `None` | monthly token budgets (AI013, AI014) |
| `KARNI_AI_FETCHER`, `KARNI_AI_EXTRACTOR`, `KARNI_AI_PROMPTER` | same | Karni's classes | escape hatches: dotted paths to subclasses |
| `KARNI_AI_PROMPT_TASKS` | | `{}` | prompt tasks over the built-in ones, `None` removes one (AI019) |

In karni.yaml, `modules: ai: {provider: anthropic}` sets the provider. The
key and the model name are never options there: they stay in the
environment.

## Prompt tasks and the browser's on-device model

> **Experimental.** What this section names may change in a minor release, with a CHANGELOG entry ([stability](https://cbsshekhawat18-lab.github.io/karni/stability/#experimental-names)).

`useAIPrompt(task)` from `@karni/ai-ui` runs a small task (`summarise`,
`rewrite`, `classify`, or one of your own) on the browser's on-device model,
Gemini Nano through Chrome's Prompt API, when it is available, and posts it
to `POST /api/ai/prompt/` (`task`, `input`, an optional `schema`) when it is
not. The server runs it with the configured provider, logs it as an
`AICall` of kind `prompt`, applies the monthly budgets and the throttle scope
`ai.prompt` (60 an hour). The browser names a task and never sends a system
prompt: tasks live in `karni_ai.prompts` and `KARNI_AI_PROMPT_TASKS`.
`GET /api/ai/prompt/tasks/` lists them for the browser. Codes `AI017` to
`AI020`. The fallback sends the user's text to your provider. See
[Browser AI](https://cbsshekhawat18-lab.github.io/karni/browser-ai/).

## Jobs other than extraction

> **Experimental.** What this section names may change in a minor release, with a CHANGELOG entry ([stability](https://cbsshekhawat18-lab.github.io/karni/stability/#experimental-names)). The rest of karni-ai is stable.

karni-ai ships one job, extraction. A job of your own, such as a plain
translation service, uses the same parts: its own `Provider` subclass
(`get_provider("<dotted path>")` loads it beside the extraction provider),
its parameters in `StructuredRequest.metadata` (passed to the provider as
given, never read by Karni), the unit its service bills in
(`Usage(..., unit="characters")`), and its line in the usage log
(`log_call(..., kind="translation")`, the `kind` and `unit` columns of
`AICall`). A price in `KARNI_AI_PRICES` names its unit, and the token
budgets count tokens only, so units never mix. Karni ships no such job. See
[jobs other than extraction](https://cbsshekhawat18-lab.github.io/karni/ai-extraction/#jobs-other-than-extraction).

## Escape hatches

- A provider Karni does not ship: subclass `karni_ai.providers.base.Provider`
  and point `KARNI_AI_PROVIDER` at it. Subclass `AnthropicProvider` or
  `OpenAIProvider` and override `request_params()` to add request options.
- The prompt, the schema, the access check or the budget rule: subclass
  `karni_ai.extraction.Extractor` and point `KARNI_AI_EXTRACTOR` at it.
- URL fetching (through a proxy, other addresses): subclass
  `karni_ai.services.fetch.Fetcher` and point `KARNI_AI_FETCHER` at it.
- Prompt tasks: `KARNI_AI_PROMPT_TASKS`, and a `karni_ai.prompts.Prompter`
  subclass named by `KARNI_AI_PROMPTER`.
- The rates: `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]["ai.extract"]` and
  `["ai.prompt"]`.
- The admin: unregister `AICall` and register your own `KarniModelAdmin`.

## Tests

The `test` provider needs no network and no key. Without a queued answer it
reads `field: value` lines, one record per paragraph.
`TestProvider.answer_with(...)` and `TestProvider.fail_with(...)` script its
next answers, and `TestProvider.reset()` clears them.

```bash
cd modules/karni-ai && python -m pytest
```

## Links

- AI extraction: <https://cbsshekhawat18-lab.github.io/karni/ai-extraction/>
- Browser AI: <https://cbsshekhawat18-lab.github.io/karni/browser-ai/>
- React components: <https://www.npmjs.com/package/@karni/ai-ui>
- Karni, the framework this package is part of: <https://github.com/cbsshekhawat18-lab/karni>
- Changelog: <https://github.com/cbsshekhawat18-lab/karni/blob/main/CHANGELOG.md>
- Issues: <https://github.com/cbsshekhawat18-lab/karni/issues>
- License: Apache-2.0. karni-ai is released with every other Karni package, at one version.
