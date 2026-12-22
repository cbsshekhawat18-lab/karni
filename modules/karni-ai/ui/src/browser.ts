/**
 * Experimental. The browser's on-device model (the Prompt API, `LanguageModel`):
 * whether it is there, and its download.
 *
 * `useBrowserAI()` answers `{ availability, download, progress }`:
 *
 * - `availability`: `"unsupported"` when the browser has no `LanguageModel`
 *   (feature detection only, never the user agent), else what
 *   `LanguageModel.availability()` answers: `"unavailable"`, `"downloadable"`,
 *   `"downloading"` or `"available"`. It is `"unavailable"` until the first
 *   check answers.
 * - `download()`: starts the model's download with `LanguageModel.create()`.
 *   The model is several gigabytes, so it runs only from a user's click
 *   (`navigator.userActivation.isActive`), and rejects otherwise.
 * - `progress`: from 0 to 1 while a download this page started runs, else null.
 *
 * Every component reads one shared state per language list, so a download
 * started in a settings page shows its progress everywhere.
 */
import { useCallback, useEffect, useSyncExternalStore } from "react";
import { useKarniAISettings } from "./KarniAIProvider";
import type {
  LanguageModelAvailability,
  LanguageModelAvailabilityOptions,
  LanguageModelStatic,
} from "./language-model";

/** The on-device model's state, `"unsupported"` when the browser has no Prompt API. */
export type BrowserAIAvailability = "unsupported" | LanguageModelAvailability;

export interface BrowserAI {
  availability: BrowserAIAvailability;
  /** Start the download. Call it from a click handler only. */
  download: () => Promise<void>;
  /** From 0 to 1 while a download runs, else null. */
  progress: number | null;
}

interface BrowserAIState {
  availability: BrowserAIAvailability;
  progress: number | null;
}

/** The browser's `LanguageModel`, by feature detection, else undefined. */
export function browserLanguageModel(): LanguageModelStatic | undefined {
  if (typeof self === "undefined" || !("LanguageModel" in self)) return undefined;
  return (self as unknown as { LanguageModel: LanguageModelStatic }).LanguageModel;
}

/** The options both `availability()` and `create()` get: text in and out, in `languages`. */
export function modelOptions(languages: readonly string[]): LanguageModelAvailabilityOptions {
  return {
    expectedInputs: [{ type: "text", languages: [...languages] }],
    expectedOutputs: [{ type: "text", languages: [...languages] }],
  };
}

/** Whether the page is handling a user's click (transient activation). */
export function hasUserActivation(): boolean {
  return typeof navigator !== "undefined" && navigator.userActivation?.isActive === true;
}

/** What `availability()` answers, `"unavailable"` when it throws. */
export async function checkAvailability(
  model: LanguageModelStatic,
  languages: readonly string[],
): Promise<LanguageModelAvailability> {
  try {
    return await model.availability(modelOptions(languages));
  } catch {
    return "unavailable";
  }
}

// --- the shared state ---------------------------------------------------------

const UNSUPPORTED: BrowserAIState = { availability: "unsupported", progress: null };
const UNCHECKED: BrowserAIState = { availability: "unavailable", progress: null };

const states = new Map<string, BrowserAIState>();
const listeners = new Set<() => void>();

function snapshot(key: string): BrowserAIState {
  return states.get(key) ?? (browserLanguageModel() === undefined ? UNSUPPORTED : UNCHECKED);
}

function update(key: string, patch: Partial<BrowserAIState>): void {
  states.set(key, { ...snapshot(key), ...patch });
  listeners.forEach((listener) => listener());
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener);
  return () => {
    listeners.delete(listener);
  };
}

/** Forget every state (tests, or after the user changed browser settings). */
export function resetBrowserAI(): void {
  states.clear();
  listeners.forEach((listener) => listener());
}

async function refresh(languages: readonly string[], key: string): Promise<void> {
  const model = browserLanguageModel();
  if (model === undefined) {
    update(key, UNSUPPORTED);
    return;
  }
  const availability = await checkAvailability(model, languages);
  // A download this page runs reports its own state.
  if (snapshot(key).progress === null) update(key, { availability });
}

async function download(languages: readonly string[], key: string): Promise<void> {
  const model = browserLanguageModel();
  if (model === undefined) {
    throw new Error("This browser has no on-device model (LanguageModel is not defined).");
  }
  if (!hasUserActivation()) {
    throw new Error(
      "download() starts a download of several gigabytes, so it runs only from a user's " +
        "click: call it in an onClick handler.",
    );
  }
  if (snapshot(key).availability === "available") return;
  update(key, { availability: "downloading", progress: 0 });
  try {
    const session = await model.create({
      ...modelOptions(languages),
      monitor(monitor) {
        monitor.addEventListener("downloadprogress", (event) => {
          update(key, { progress: event.loaded });
        });
      },
    });
    session.destroy();
    update(key, { availability: "available", progress: null });
  } catch (error) {
    update(key, { progress: null });
    await refresh(languages, key);
    throw error;
  }
}

/** The on-device model's availability, its download and the download's progress. */
export function useBrowserAI(): BrowserAI {
  const { languages } = useKarniAISettings();
  const key = languages.join(",");
  const state = useSyncExternalStore(
    subscribe,
    () => snapshot(key),
    () => snapshot(key),
  );
  useEffect(() => {
    void refresh(key.split(","), key);
  }, [key]);
  const start = useCallback(() => download(key.split(","), key), [key]);
  return { availability: state.availability, download: start, progress: state.progress };
}
