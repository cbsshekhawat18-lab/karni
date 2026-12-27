---
description: "karni-ai's prompt tasks: small AI tasks (summarise, classify, rewrite, a line of a game character) run by the browser's on-device model when it is there, and by the project's server provider when it is not, with one call. Requirements, the first download, privacy and the settings."
---

# Browser AI (Gemini Nano)

!!! warning "Experimental"
    Prompt tasks, the browser's on-device model and the names on this page
    (`useAIPrompt`, `useBrowserAI`, `KarniAIProvider`, `POST /api/ai/prompt/`,
    `GET /api/ai/prompt/tasks/`, `KARNI_AI_PROMPT_TASKS`, `KARNI_AI_PROMPTER`,
    `karni_ai.prompts`) are [experimental](stability.md#experimental-names): a
    name may change in a minor release, with a CHANGELOG entry. Chrome's Prompt
    API itself is new and has changed several times.

A prompt task is a small job on a short text: summarise a review, classify
a support message, rewrite a sentence, write one line of a game character.
`useAIPrompt(task)` from `@karni/ai-ui` runs it on the browser's on-device
model (Gemini Nano, through Chrome's
[Prompt API](https://developer.chrome.com/docs/ai/prompt-api)) when the
browser has it, and posts it to the project's server provider (`anthropic`,
`openai` or `test`, the one [AI extraction](ai-extraction.md) uses) when it
does not. The answer is the same shape either way, so the calling code never
needs to know which model ran. On the device the task costs nothing and
works offline.

It is part of the karni-ai module (`karni add ai`). Karni core and
`@karni/ui` never import it.

## Use it

```tsx
import { useAIPrompt } from "@karni/ai-ui";
import { Button } from "@karni/ui";

function ReviewSummary({ review }: { review: string }) {
  const summarise = useAIPrompt("summarise");
  return (
    <>
      <Button onClick={() => summarise.mutate(review)} disabled={summarise.isPending}>
        Summarise
      </Button>
      {summarise.data && <p>{summarise.data.text}</p>}
    </>
  );
}
```

The answer is `{ text, data, provider }`. `provider` is `"browser"` or
`"server"`, for a log or a test, never for a branch in the feature.

A structured answer takes a JSON Schema as `responseConstraint` (the
on-device model's own option, the server's `schema`) and a Zod schema that
validates `data` on both paths:

```tsx
import { z } from "zod";

const labels = ["question", "complaint", "praise"] as const;
const classify = useAIPrompt("classify", {
  responseConstraint: { type: "string", enum: [...labels] },
  schema: z.enum(labels),
});

const { data } = await classify.mutateAsync(message); // "question" | "complaint" | "praise"
```

An answer that does not pass the Zod schema is `AI007`. To stream the text
as it arrives, pass `onText`: the on-device model streams with
`promptStreaming()`, and the server calls it once with the whole text.
`signal` (an `AbortSignal`) stops the call, on either path, and an aborted
call never falls back to the server. The hook destroys its sessions when the
component unmounts.

```tsx
const line = useAIPrompt("npc_line");
const controller = new AbortController();
line.mutate({ input: "A guest walks in.", signal: controller.signal, onText: setText });
```

## Tasks

The browser names a task. It never sends a system prompt: the task's
instructions come from the server, so a user cannot turn the project's
provider into a general chatbot on the project's bill. Three tasks ship:

| Task | Answer |
| --- | --- |
| `summarise` | at most three short sentences, in the input's language |
| `rewrite` | the input rewritten plainly, same meaning, language and about the same length |
| `classify` | one of the values the request's schema allows. The schema is required |

Add, replace or remove tasks in `KARNI_AI_PROMPT_TASKS`:

```python
KARNI_AI_PROMPT_TASKS = {
    "npc_line": {
        "instructions": "Write one short line the innkeeper says, in a warm voice.",
        "schema": None,              # plain text, or a JSON Schema the answer follows
        "max_input_chars": 500,      # a longer input is refused, never cut
        "max_output_tokens": 120,
    },
    "translate_fr": {"instructions": "Translate the input into French. Answer with the translation only."},
    "rewrite": None,                 # removes a built-in task
}
```

A task with its own `schema` refuses a request that sends one. A task with
`requires_schema: True` refuses a request without one. An entry that is not a
valid task fails `karni check` with `AI019`.

## How a call runs

1. With `preferBrowser` on (the default) and `LanguageModel.availability()`
   answering `"available"`, the hook reads the task from
   `GET /api/ai/prompt/tasks/` (once per page), creates one session with the
   task's system prompt (`LanguageModel.create()`) and runs each call on a
   copy of it (`clone()`, then `prompt()` or `promptStreaming()`). Nothing is
   sent to the server.
2. Otherwise, or when the on-device model fails or answers something the
   schema refuses, it posts `{task, input, schema?}` to
   `POST /api/ai/prompt/`. The server runs the same system prompt with the
   configured provider.
3. With `allowServerFallback` off, step 2 never happens: the call rejects
   with `AI020` where step 1 could not answer.

Both paths refuse an empty input, or one over the task's `max_input_chars`,
with `AI018`. The device never tries a call the server would refuse.

The hook never starts the model's download. A browser where the model is
`downloadable` or `downloading` uses the server until the download is done.

## The server endpoint

`POST /api/ai/prompt/` takes `task`, `input` and an optional `schema` (a JSON
Schema, at most 8000 characters of JSON) and answers `{task, text, data,
provider: "server", usage}`. Only a signed-in user may call it, at most 60
times an hour (throttle scope `ai.prompt`, separate from `ai.extract`). Every
call is an `AICall` row of kind `prompt`, with the task's name as its
`resource`, its tokens and its cost, failed calls included, and it counts
towards the same monthly budgets (`AI013`, `AI014`). Change the rate, or turn
it off with `None`:

```python
REST_FRAMEWORK = {
    "DEFAULT_THROTTLE_RATES": {"ai.prompt": "300/hour"},
}
```

`GET /api/ai/prompt/tasks/` lists the tasks with the system prompt the
on-device model gets. A task's instructions are sent to every signed-in
browser, so they must never hold a secret.

| Code | When |
| --- | --- |
| `AI017` | no task has this name (400) |
| `AI018` | the input is empty or too long, or the schema is refused (400) |
| `AI019` | an entry of `KARNI_AI_PROMPT_TASKS` is not a valid task (`karni check`) |
| `AI020` | no model may answer in this browser: no on-device model and `allowServerFallback={false}` (in the browser only) |

`AI001` to `AI007`, `AI013` and `AI014` mean what they mean for an
extraction. All are in [the error list](errors.md#ai017).

## Requirements

What Chrome's docs say, as read on 2026-12-22
([get started](https://developer.chrome.com/docs/ai/get-started),
[Prompt API](https://developer.chrome.com/docs/ai/prompt-api)):

- **Browser:** desktop Chrome. The Prompt API is in Chrome 148 for web pages
  (Chrome 138 for extensions). Chrome for Android, iOS, and ChromeOS on
  devices other than Chromebook Plus are not supported. Other browsers,
  Firefox and Safari among them, do not have this API: Karni sees no
  `LanguageModel` there and uses the server.
- **Operating system:** Windows 10 or 11, macOS 13 (Ventura) or later, Linux,
  or ChromeOS from Platform 16389.0.0 on a Chromebook Plus.
- **Disk:** at least 22 GB free on the volume that holds the Chrome profile.
  Chrome removes the model when the free space falls below 10 GB, and
  downloads it again once there is room.
- **GPU or CPU:** a GPU with strictly more than 4 GB of video memory, or a CPU
  with 16 GB of memory or more and 4 cores or more.
- **Network:** an unmetered connection for the first download only. After
  that the model runs offline.
- **Pages:** not in Web Workers. A cross-origin iframe needs
  `allow="language-model"`.

`chrome://on-device-internals` shows the model's state and size on a machine.

## The first download

The model is several gigabytes, and the browser downloads it once, for every
site. `useBrowserAI()` tells the page where it stands and starts the
download:

```tsx
import { useBrowserAI } from "@karni/ai-ui";
import { Button } from "@karni/ui";

function OnDeviceSetting() {
  const { availability, download, progress } = useBrowserAI();
  if (availability === "downloadable") {
    return <Button onClick={() => void download()}>Use the on-device model (a large download)</Button>;
  }
  if (availability === "downloading") {
    return <p>Downloading the on-device model: {Math.round((progress ?? 0) * 100)}%</p>;
  }
  return null;
}
```

`availability` is `"unsupported"` (no `LanguageModel` in this browser: Karni
detects the feature and never reads the user agent), or what
`LanguageModel.availability()` answers: `"unavailable"`, `"downloadable"`,
`"downloading"` or `"available"`. It is `"unavailable"` until the first check
answers. `download()` runs only from a user's click
(`navigator.userActivation.isActive`), as Chrome asks, and rejects otherwise.
`progress` runs from 0 to 1 while a download this page started runs.

Offer the download, never start it on your own: ask in a setting or next to
the feature, say it is large, and keep the feature working through the
server meanwhile.

## Privacy

On the device, the text stays on the user's machine. Chrome's docs say no
data is sent to Google or any third party when the model is used.

**The fallback sends the text to your server, and your server sends it to
the provider you configured** (`anthropic` or `openai`), which processes it
under its own terms. The text a user types reaches a third party whenever the
on-device model is not there: on every phone, in every browser other than
desktop Chrome, and on a machine below the requirements above. Say so in
your privacy notice.

Set `allowServerFallback={false}` when the text must never leave the machine
(private notes, health or legal text, anything your notice promises stays
local). The feature then works only where the on-device model is available,
so show it only then (`useBrowserAI().availability === "available"`) and
offer the user another way everywhere else. Leave it on everywhere else.

`preferBrowser={false}` sends every call to the server: for a task the small
on-device model does badly, or to have every answer from one model.

```tsx
import { KarniAIProvider } from "@karni/ai-ui";

<KarniAIProvider allowServerFallback={false} languages={["en", "es"]}>
  <PrivateNotes />
</KarniAIProvider>;
```

| Prop | Default | Meaning |
| --- | --- | --- |
| `preferBrowser` | `true` | run on the on-device model when it is available |
| `allowServerFallback` | `true` | post to `POST /api/ai/prompt/` when it is not, or when it fails |
| `languages` | `["en"]` | the languages of the input and the answer, given to `availability()` and `create()` |
| `tasks` | none | task definitions in the shape `GET /api/ai/prompt/tasks/` answers, for a page that must work offline. Register the same tasks on the server |

## Escape hatches

- **The tasks:** `KARNI_AI_PROMPT_TASKS` adds, replaces and removes them.
- **The rules:** subclass `karni_ai.prompts.Prompter` (`task()`,
  `schema_for()`, `check_input()`, `check_budget()`, `instructions()`,
  `input_message()`) and point `KARNI_AI_PROMPTER` at it.
- **The provider:** the one `KARNI_AI_PROVIDER` names, as for extraction.
- **Where it runs:** `preferBrowser` and `allowServerFallback` on
  `KarniAIProvider`.

## Tests

On the server the `test` provider answers a text task with its input, and a
structured task with the simplest value its schema allows (the first allowed
value, `0`, `false`, an empty list). `TestProvider.answer_with({"answer":
...})` scripts it. In the browser tests, put a fake `LanguageModel` on `self`
(`availability()` and `create()`, whose sessions answer `prompt()`,
`promptStreaming()`, `clone()` and `destroy()`), or leave it out to test the
server path.
