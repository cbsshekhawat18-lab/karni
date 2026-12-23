/**
 * Shapes of the karni_ai API (`POST /api/ai/extract/`, `POST /api/ai/prompt/`).
 *
 * The extraction answers the import preview of the rows a language model read
 * from a source. Nothing is saved until the import's own commit
 * (`POST /api/<resource>/import/<id>/commit/`).
 */
import type { ImportJob, ImportResult } from "@karni/ui";

/** Where the rows were read from. */
export type ExtractSourceKind = "text" | "url" | "pdf";

/** What to read: exactly one of the three. */
export type ExtractInput = { text: string } | { url: string } | { file: File };

/**
 * One thing wrong with one proposed row. `row` is the row's position in `rows`, from 1.
 * `source` is `schema` (the answer did not fit the field) or `preview` (the import refused it).
 */
export interface ExtractProblem {
  row: number;
  field: string;
  message: string;
  source: "schema" | "preview";
}

/** The tokens and cost of the provider call (`cost` null: no price). */
export interface ExtractUsage {
  provider: string;
  model: string;
  input_tokens: number;
  output_tokens: number;
  cost: string | null;
}

/** The answer of `POST /api/ai/extract/` (201). */
export interface ExtractResult {
  /** The import job's id: commit it to save the rows. */
  id: string;
  resource: string;
  source: { kind: ExtractSourceKind; label: string };
  status: ImportJob["status"];
  /** The proposed rows, field to value, as the preview read them. */
  rows: Array<Record<string, unknown>>;
  problems: ExtractProblem[];
  /** The preview's counts: what the commit will do. */
  result: ImportResult | null;
  /** The import's own commit path, relative to the site. */
  commit: string;
  /** The import job, as `GET /api/<resource>/import/<id>/` answers it. */
  job: ImportJob;
  usage: ExtractUsage;
}

/** The body of a refused extraction: an AI code (AI008, AI010...) and why. */
export interface ExtractRefusal {
  code: string;
  detail: string;
}

/** A JSON Schema: a prompt's `responseConstraint`, a task's fixed schema. */
export type JsonSchema = { [key: string]: unknown };

/**
 * One prompt task, as `GET /api/ai/prompt/tasks/` lists it. `instructions` is
 * the whole system prompt both paths give the model. `schema` is the task's own
 * answer schema (null: plain text, or the caller's `responseConstraint`).
 */
export interface AIPromptTask {
  name: string;
  instructions: string;
  schema: JsonSchema | null;
  requires_schema: boolean;
  max_input_chars: number;
}

/** Which model answered: the browser's on-device model, or the server's provider. */
export type AIPromptProvider = "browser" | "server";

/**
 * A prompt task's answer. `text` is the model's text (JSON text for a
 * structured answer). `data` is the answer validated by the caller's Zod
 * schema: the decoded JSON for a structured answer, else the text.
 */
export interface AIPromptAnswer<T> {
  text: string;
  data: T;
  provider: AIPromptProvider;
}

/** The answer of `POST /api/ai/prompt/` (200). */
export interface AIPromptServerAnswer {
  task: string;
  text: string;
  data: unknown;
  provider: "server";
  usage: ExtractUsage;
}
