/**
 * Experimental. `useAIPrompt(task)`: one prompt task, run by the browser's
 * on-device model when it is there, else by the server's provider.
 *
 * The task is a name the server registered (`summarise`, `rewrite`,
 * `classify`, or one of the project's own in `KARNI_AI_PROMPT_TASKS`). The
 * browser never sends a system prompt: both paths use the task's own.
 *
 * 1. With `preferBrowser` on and `LanguageModel.availability()` answering
 *    `"available"`, it reads the task (`GET /api/ai/prompt/tasks/`, once, or
 *    the provider's `tasks`) and runs it on a clone of one session per hook
 *    (`create()` with the task's system prompt, then `prompt()`, or
 *    `promptStreaming()` when the call passes `onText`). Nothing is sent.
 * 2. Otherwise, or when the on-device model fails, it posts
 *    `{ task, input, schema? }` to `POST /api/ai/prompt/`, unless
 *    `allowServerFallback` is off: then it rejects (AI020).
 *
 * Either way it resolves with `{ text, data, provider }`. A structured answer
 * (`responseConstraint`, or the task's own schema) is decoded from JSON, and
 * `schema` (a Zod schema) validates `data` on both paths: a failure is AI007.
 * An aborted `signal` rejects with the abort and never falls back. The
 * sessions are destroyed when the component unmounts.
 */
import { karniKeys, useKarniClient } from "@karni/ui";
import { useMutation, useQueryClient, type UseMutationResult } from "@tanstack/react-query";
import { useEffect, useRef } from "react";
import type { ZodType } from "zod";
import { browserLanguageModel, checkAvailability, modelOptions } from "./browser";
import { extractRefusal } from "./hooks";
import { useKarniAISettings, type KarniAISettings } from "./KarniAIProvider";
import type { LanguageModelSession, LanguageModelStatic } from "./language-model";
import type {
  AIPromptAnswer,
  AIPromptProvider,
  AIPromptServerAnswer,
  AIPromptTask,
  ExtractRefusal,
  JsonSchema,
} from "./types";

/** The prompt endpoint, relative to the client's base URL (it carries `/api`). */
export const PROMPT_PATH = "/ai/prompt/";
/** The task list the browser's model reads. */
export const PROMPT_TASKS_PATH = "/ai/prompt/tasks/";
/** The query key of the task list. */
export const PROMPT_TASKS_KEY = ["karni-ai", "prompt-tasks"] as const;

/** A prompt task's options: the answer's JSON Schema and the Zod schema `data` must pass. */
export interface AIPromptOptions<T> {
  /** The answer's JSON Schema: the browser's `responseConstraint`, the server's `schema`. */
  responseConstraint?: JsonSchema;
  /** Validates `data` on both paths. A failure rejects with AI007. */
  schema?: ZodType<T>;
}

/** One call: the input text, an optional abort signal, and `onText` to stream. */
export interface AIPromptRequest {
  input: string;
  signal?: AbortSignal;
  /** Called with the text so far as it arrives (once, whole, from the server). */
  onText?: (text: string) => void;
}

/** A failure with an AI code, on either path. `provider` is where it happened. */
export class AIPromptError extends Error {
  readonly code: string;
  readonly provider: AIPromptProvider | null;

  constructor(code: string, message: string, provider: AIPromptProvider | null) {
    super(message);
    this.name = "AIPromptError";
    this.code = code;
    this.provider = provider;
  }
}

/** The `{code, detail}` of a refused prompt, on either path, else undefined. */
export function promptRefusal(error: unknown): ExtractRefusal | undefined {
  if (error instanceof AIPromptError) return { code: error.code, detail: error.message };
  return extractRefusal(error);
}

function aborted(signal: AbortSignal | undefined): void {
  if (signal?.aborted === true) {
    throw signal.reason instanceof Error
      ? signal.reason
      : new DOMException("The prompt was aborted.", "AbortError");
  }
}

function isAbort(error: unknown, signal: AbortSignal | undefined): boolean {
  return signal?.aborted === true || (error instanceof DOMException && error.name === "AbortError");
}

/** The input as both paths send it: between tags it cannot close itself. */
export function inputMessage(input: string): string {
  return `<input>\n${input.replaceAll("</input>", "</ input>")}\n</input>`;
}

/** Refuse an empty input, or one over the task's limit, as the server does (AI018). */
function checkInput(task: AIPromptTask, input: string): void {
  if (input.trim() === "") throw new AIPromptError("AI018", "The input is empty.", "browser");
  if (input.length > task.max_input_chars) {
    throw new AIPromptError(
      "AI018",
      `The input has ${input.length} characters and the ${task.name} task takes at most ` +
        `${task.max_input_chars}. Shorten it: it is refused, never cut.`,
      "browser",
    );
  }
}

/** The answer's JSON Schema, by the server's rules (AI018). */
function constraintFor(task: AIPromptTask, requested: JsonSchema | undefined): JsonSchema | null {
  if (requested === undefined) {
    if (task.requires_schema) {
      throw new AIPromptError(
        "AI018",
        `The ${task.name} task needs a schema with the allowed answers.`,
        "browser",
      );
    }
    return task.schema;
  }
  if (task.schema !== null) {
    throw new AIPromptError(
      "AI018",
      `The ${task.name} task has its own schema. Send the request without one.`,
      "browser",
    );
  }
  return requested;
}

function validated<T>(
  value: unknown,
  schema: ZodType<T> | undefined,
  provider: AIPromptProvider,
): unknown {
  if (schema === undefined) return value;
  const result = schema.safeParse(value);
  if (result.success) return result.data;
  const issues = result.error.issues.map((issue) => issue.message).join("; ");
  throw new AIPromptError("AI007", `The answer does not pass the schema: ${issues}`, provider);
}

function decoded(text: string, structured: boolean): unknown {
  if (!structured) return text;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    throw new AIPromptError("AI007", "The answer is not the JSON the schema asks for.", "browser");
  }
}

async function readStream(
  stream: ReadableStream<string>,
  onText: (text: string) => void,
): Promise<string> {
  const reader = stream.getReader();
  let text = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) return text;
    // Each chunk is the next piece of the answer.
    text += value;
    onText(text);
  }
}

interface BaseSession {
  key: string;
  session: Promise<LanguageModelSession>;
}

/**
 * Runs `task` (a registered task's name) on the on-device model or the server.
 *
 * With `schema`, `data` is typed and validated. The variables are the input
 * text, or `{ input, signal, onText }`.
 */
export function useAIPrompt<T>(
  task: string,
  options: AIPromptOptions<T> & { schema: ZodType<T> },
): UseMutationResult<AIPromptAnswer<T>, unknown, string | AIPromptRequest>;
export function useAIPrompt(
  task: string,
  options?: Omit<AIPromptOptions<unknown>, "schema">,
): UseMutationResult<AIPromptAnswer<unknown>, unknown, string | AIPromptRequest>;
export function useAIPrompt<T>(
  task: string,
  options: AIPromptOptions<T> = {},
): UseMutationResult<AIPromptAnswer<unknown>, unknown, string | AIPromptRequest> {
  const client = useKarniClient();
  const queryClient = useQueryClient();
  const settings = useKarniAISettings();
  const current = useRef<{ settings: KarniAISettings; options: AIPromptOptions<T> }>({
    settings,
    options,
  });
  current.current = { settings, options };
  const base = useRef<BaseSession | null>(null);
  const live = useRef(new Set<LanguageModelSession>());
  const mounted = useRef(true);

  useEffect(() => {
    mounted.current = true;
    const sessions = live.current;
    return () => {
      mounted.current = false;
      sessions.forEach((session) => session.destroy());
      sessions.clear();
      const held = base.current;
      base.current = null;
      void held?.session.then(
        (session) => session.destroy(),
        () => undefined,
      );
    };
  }, []);

  async function taskFor(name: string, tasks: KarniAISettings["tasks"]): Promise<AIPromptTask> {
    const local = tasks?.[name];
    if (local !== undefined) return local;
    const list = await queryClient.fetchQuery({
      queryKey: PROMPT_TASKS_KEY,
      queryFn: () => client.request<{ results: AIPromptTask[] }>(PROMPT_TASKS_PATH),
      staleTime: Infinity,
    });
    const found = list.results.find((entry) => entry.name === name);
    if (found === undefined) {
      throw new AIPromptError("AI017", `No prompt task is registered as '${name}'.`, "browser");
    }
    return found;
  }

  function baseSession(
    model: LanguageModelStatic,
    definition: AIPromptTask,
    languages: readonly string[],
  ): Promise<LanguageModelSession> {
    const key = `${definition.instructions}\u0000${languages.join(",")}`;
    const held = base.current;
    if (held !== null && held.key === key) return held.session;
    void held?.session.then(
      (session) => session.destroy(),
      () => undefined,
    );
    const session = model
      .create({
        ...modelOptions(languages),
        initialPrompts: [{ role: "system", content: definition.instructions }],
      })
      .then((created) => {
        if (!mounted.current) created.destroy();
        return created;
      });
    base.current = { key, session };
    return session;
  }

  async function inBrowser(
    model: LanguageModelStatic,
    request: AIPromptRequest,
  ): Promise<AIPromptAnswer<unknown>> {
    const { settings: now, options: asked } = current.current;
    const definition = await taskFor(task, now.tasks);
    checkInput(definition, request.input);
    const constraint = constraintFor(definition, asked.responseConstraint);
    const parent = await baseSession(model, definition, now.languages);
    aborted(request.signal);
    const session = await parent.clone({ signal: request.signal });
    live.current.add(session);
    try {
      const promptOptions = {
        signal: request.signal,
        ...(constraint !== null ? { responseConstraint: constraint } : {}),
      };
      const message = inputMessage(request.input);
      const text =
        request.onText !== undefined
          ? await readStream(session.promptStreaming(message, promptOptions), request.onText)
          : await session.prompt(message, promptOptions);
      const data = validated(decoded(text, constraint !== null), asked.schema, "browser");
      return { text, data, provider: "browser" };
    } finally {
      live.current.delete(session);
      session.destroy();
    }
  }

  async function onServer(request: AIPromptRequest): Promise<AIPromptAnswer<unknown>> {
    const asked = current.current.options;
    const body: Record<string, unknown> = { task, input: request.input };
    if (asked.responseConstraint !== undefined) body["schema"] = asked.responseConstraint;
    const answer = await client.request<AIPromptServerAnswer>(PROMPT_PATH, {
      method: "POST",
      body,
      signal: request.signal,
    });
    request.onText?.(answer.text);
    const data = validated(answer.data, asked.schema, "server");
    return { text: answer.text, data, provider: "server" };
  }

  return useMutation<AIPromptAnswer<unknown>, unknown, string | AIPromptRequest>({
    mutationFn: async (variables) => {
      const request = typeof variables === "string" ? { input: variables } : variables;
      const now = current.current.settings;
      aborted(request.signal);
      let failure: unknown = undefined;
      const model = now.preferBrowser ? browserLanguageModel() : undefined;
      if (model !== undefined && (await checkAvailability(model, now.languages)) === "available") {
        try {
          return await inBrowser(model, request);
        } catch (error) {
          if (isAbort(error, request.signal)) throw error;
          // Refused on both paths alike: the server would refuse it too.
          if (error instanceof AIPromptError && error.code === "AI018") throw error;
          failure = error;
        }
      }
      if (!now.allowServerFallback) {
        throw (
          failure ??
          new AIPromptError(
            "AI020",
            "The on-device model is not available in this browser, and the server fallback " +
              "is off (allowServerFallback={false}).",
            null,
          )
        );
      }
      aborted(request.signal);
      return onServer(request);
    },
    onSuccess: (answer) => {
      // A server call is one more row in the caller's usage list (GET /api/ai/).
      if (answer.provider === "server") {
        void queryClient.invalidateQueries({ queryKey: karniKeys.resource("ai") });
      }
    },
  });
}
