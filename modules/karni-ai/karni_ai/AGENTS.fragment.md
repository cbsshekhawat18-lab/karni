## AI extraction (karni-ai)
- `POST /api/ai/extract/` with `resource` (a router prefix) and one of `text`, `url`, `file` (PDF)
  answers the import preview of the rows a language model read. It writes nothing: the user
  confirms with `POST /api/<resource>/import/<id>/commit/`. Never save extracted rows another way.
- The schema comes from the resource's own writable fields. Change the model or its serializer,
  never write a schema or a prompt by hand. Never call a provider SDK directly.
- Settings: KARNI_AI_PROVIDER (anthropic|openai|test|dotted path), and in the environment only
  ANTHROPIC_API_KEY + ANTHROPIC_MODEL or OPENAI_API_KEY + OPENAI_MODEL. No default model:
  `karni check` fails (AI001-AI005) until they are set. Use `test` in tests and CI.
- Budgets and prices: KARNI_AI_MONTHLY_TOKENS_PER_USER, KARNI_AI_MONTHLY_TOKENS, KARNI_AI_PRICES.
  Every call is logged (AICall, read-only in the admin).
- React: `useExtract` and `ExtractButton` from `@karni/ai-ui`.

## Small AI tasks in the browser (karni-ai prompt tasks)
- For a small task on a short text (summarise, classify, rewrite, translate, a line of a game
  character), use `useAIPrompt(task)` from `@karni/ai-ui`. It runs on the browser's on-device
  model (Gemini Nano in desktop Chrome) when it is available and on the server provider when it
  is not. Never call `LanguageModel` or a provider SDK yourself, never use fetch for it.
- The server fallback is required. Every feature must work in a browser without the on-device
  model (phones, Firefox, Safari, machines below its requirements). Never ship a feature that
  only works when the on-device model is present, never branch the feature on
  `answer.provider`, and test the server path. `allowServerFallback={false}` is only for text
  that must never leave the machine: then show the feature only when
  `useBrowserAI().availability === "available"` and offer another way.
- The browser names a task, never a system prompt. Add a task in KARNI_AI_PROMPT_TASKS
  (`{"<name>": {"instructions": "...", "schema": None, "max_input_chars": 4000}}`), and register
  the same task on the server even when only the browser uses it.
- Structured answers: pass `responseConstraint` (a JSON Schema) and `schema` (the Zod schema
  that validates `data`). `classify` needs the allowed values in `responseConstraint`.
- `useBrowserAI().download()` only from a user's click, with a note that it is a large download.
  Never start it on page load.
