/**
 * A scripted `LanguageModel` global for the browser path's tests.
 *
 * `installLanguageModel(script)` puts it on `self` (feature detection reads
 * `"LanguageModel" in self`), `removeLanguageModel()` takes it away. The fake
 * records what was created and prompted, and every session's destroy.
 */
import type {
  LanguageModelAvailability,
  LanguageModelCreateOptions,
  LanguageModelDownloadProgressEvent,
  LanguageModelPromptOptions,
  LanguageModelSession,
  LanguageModelStatic,
} from "../src/language-model";

export interface FakeScript {
  availability: LanguageModelAvailability | Error;
  /** What `prompt()` answers, or throws. */
  answer?: string | Error;
  /** What `promptStreaming()` yields, chunk by chunk. */
  chunks?: string[];
  /** The `downloadprogress` values `create()` reports. */
  progress?: number[];
  /** `create()` rejects with this. */
  createError?: Error;
  /** `prompt()` waits until its signal aborts. */
  hang?: boolean;
}

export interface FakeSession extends LanguageModelSession {
  readonly id: number;
  destroyed: boolean;
}

export interface FakeModel {
  model: LanguageModelStatic;
  script: FakeScript;
  creates: LanguageModelCreateOptions[];
  prompts: Array<{ input: string; options: LanguageModelPromptOptions | undefined }>;
  sessions: FakeSession[];
}

function abortError(): DOMException {
  return new DOMException("The operation was aborted.", "AbortError");
}

export function fakeLanguageModel(script: FakeScript): FakeModel {
  const fake: FakeModel = {
    model: {} as LanguageModelStatic,
    script,
    creates: [],
    prompts: [],
    sessions: [],
  };

  function session(): FakeSession {
    const made: FakeSession = {
      id: fake.sessions.length + 1,
      destroyed: false,
      async prompt(input, options) {
        if (made.destroyed)
          throw new DOMException("The session is destroyed.", "InvalidStateError");
        fake.prompts.push({ input: String(input), options });
        if (options?.signal?.aborted === true) throw abortError();
        if (fake.script.hang === true) {
          return new Promise<string>((_, reject) => {
            options?.signal?.addEventListener("abort", () => reject(abortError()));
          });
        }
        const answer = fake.script.answer ?? "An answer from the device.";
        if (answer instanceof Error) throw answer;
        return answer;
      },
      promptStreaming(input, options) {
        fake.prompts.push({ input: String(input), options });
        const chunks = [...(fake.script.chunks ?? ["An ", "answer."])];
        return new ReadableStream<string>({
          pull(controller) {
            const next = chunks.shift();
            if (next === undefined) controller.close();
            else controller.enqueue(next);
          },
        });
      },
      async clone(options) {
        if (options?.signal?.aborted === true) throw abortError();
        return session();
      },
      destroy() {
        made.destroyed = true;
      },
    };
    fake.sessions.push(made);
    return made;
  }

  fake.model = {
    async availability() {
      if (fake.script.availability instanceof Error) throw fake.script.availability;
      return fake.script.availability;
    },
    async create(options) {
      fake.creates.push(options ?? {});
      if (fake.script.createError !== undefined) throw fake.script.createError;
      const listeners: Array<(event: LanguageModelDownloadProgressEvent) => void> = [];
      options?.monitor?.({
        addEventListener: (_type, listener) => {
          listeners.push(listener);
        },
      });
      for (const loaded of fake.script.progress ?? []) {
        const event = Object.assign(new Event("downloadprogress"), { loaded });
        listeners.forEach((listener) => listener(event));
      }
      if (
        fake.script.availability === "downloadable" ||
        fake.script.availability === "downloading"
      ) {
        fake.script.availability = "available";
      }
      return session();
    },
  };
  return fake;
}

/** Put a fake `LanguageModel` on `self`, the way a browser with the Prompt API has one. */
export function installLanguageModel(script: FakeScript): FakeModel {
  const fake = fakeLanguageModel(script);
  Object.defineProperty(self, "LanguageModel", {
    value: fake.model,
    configurable: true,
    writable: true,
  });
  return fake;
}

export function removeLanguageModel(): void {
  Reflect.deleteProperty(self, "LanguageModel");
}

/** Whether the page is handling a click, as `navigator.userActivation` says. */
export function setUserActivation(isActive: boolean): void {
  Object.defineProperty(navigator, "userActivation", {
    value: { isActive, hasBeenActive: isActive },
    configurable: true,
  });
}
