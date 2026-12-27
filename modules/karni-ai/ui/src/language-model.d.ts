/**
 * Types of the browser's Prompt API (`LanguageModel`), as Chrome's docs give it
 * (developer.chrome.com/docs/ai/prompt-api, read 2026-12-22).
 *
 * Only the parts @karni/ai-ui calls are typed. They are module types, not
 * globals: the page reads the API through `"LanguageModel" in self`, so a
 * project's own global types (or a future DOM lib) never clash with these.
 */

/** What `LanguageModel.availability()` answers. */
export type LanguageModelAvailability =
  "unavailable" | "downloadable" | "downloading" | "available";

/** One kind of input or output the session is created for, with its languages. */
export interface LanguageModelExpected {
  type: "text" | "image" | "audio";
  languages?: string[];
}

/** A message of the conversation: `system` comes first, in `initialPrompts`. */
export interface LanguageModelMessage {
  role: "system" | "user" | "assistant";
  content: string;
  prefix?: boolean;
}

/** The options `availability()` takes. Pass the same ones to `create()`. */
export interface LanguageModelAvailabilityOptions {
  expectedInputs?: LanguageModelExpected[];
  expectedOutputs?: LanguageModelExpected[];
}

/** The `downloadprogress` event: `loaded` runs from 0 to 1. */
export interface LanguageModelDownloadProgressEvent extends Event {
  readonly loaded: number;
}

/** What `monitor(m)` receives during `create()`. */
export interface LanguageModelMonitor {
  addEventListener(
    type: "downloadprogress",
    listener: (event: LanguageModelDownloadProgressEvent) => void,
  ): void;
}

/** The options of `LanguageModel.create()`. `signal` destroys the session when aborted. */
export interface LanguageModelCreateOptions extends LanguageModelAvailabilityOptions {
  signal?: AbortSignal;
  monitor?: (monitor: LanguageModelMonitor) => void;
  initialPrompts?: LanguageModelMessage[];
}

/** A JSON Schema, as `responseConstraint` takes it. */
export type LanguageModelJsonSchema = { [key: string]: unknown };

/** The options of `prompt()` and `promptStreaming()`. */
export interface LanguageModelPromptOptions {
  signal?: AbortSignal;
  responseConstraint?: LanguageModelJsonSchema;
  omitResponseConstraintInput?: boolean;
}

/** One session: a conversation with the on-device model. */
export interface LanguageModelSession {
  prompt(
    input: string | LanguageModelMessage[],
    options?: LanguageModelPromptOptions,
  ): Promise<string>;
  promptStreaming(
    input: string | LanguageModelMessage[],
    options?: LanguageModelPromptOptions,
  ): ReadableStream<string>;
  /** A copy with the same context and initial prompts. `signal` destroys the copy. */
  clone(options?: { signal?: AbortSignal }): Promise<LanguageModelSession>;
  /** Frees the session. A prompt running on it is aborted, later calls reject. */
  destroy(): void;
  readonly contextUsage?: number;
  readonly contextWindow?: number;
}

/** The `LanguageModel` global itself. */
export interface LanguageModelStatic {
  availability(options?: LanguageModelAvailabilityOptions): Promise<LanguageModelAvailability>;
  create(options?: LanguageModelCreateOptions): Promise<LanguageModelSession>;
}
