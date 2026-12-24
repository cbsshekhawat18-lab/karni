import { KarniApiError, KarniProvider, createKarniClient } from "@karni/ui";
import { act, renderHook } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it } from "vitest";
import { z } from "zod";
import {
  installLanguageModel,
  removeLanguageModel,
  type FakeModel,
} from "../tests/fake-language-model";
import { API_BASE, prompt, serverAnswerFixture } from "../tests/msw/server";
import { makeQueryClient } from "../tests/test-utils";
import { resetBrowserAI } from "./browser";
import { KarniAIProvider, type KarniAIProviderProps } from "./KarniAIProvider";
import { AIPromptError, inputMessage, promptRefusal, useAIPrompt } from "./prompt";

afterEach(() => {
  removeLanguageModel();
  resetBrowserAI();
});

type Settings = Omit<KarniAIProviderProps, "children">;

function wrapperFor(settings: Settings = {}) {
  const queryClient = makeQueryClient();
  const client = createKarniClient({ baseUrl: API_BASE });
  return ({ children }: { children: ReactNode }) => (
    <KarniProvider client={client} queryClient={queryClient}>
      <KarniAIProvider {...settings}>{children}</KarniAIProvider>
    </KarniProvider>
  );
}

function setup(task = "summarise", settings: Settings = {}) {
  return renderHook(() => useAIPrompt(task), { wrapper: wrapperFor(settings) });
}

const SUMMARY = prompt.tasks[0];

describe("useAIPrompt on the server", () => {
  it("posts the task and the input where the browser has no LanguageModel", async () => {
    const { result } = setup();
    let answer: unknown;
    await act(async () => {
      answer = await result.current.mutateAsync("A long text.");
    });
    expect(answer).toEqual({
      text: "A summary from the server.",
      data: "A summary from the server.",
      provider: "server",
    });
    expect(prompt.bodies).toEqual([{ task: "summarise", input: "A long text." }]);
    // The task list is only read for the browser's model.
    expect(prompt.taskReads).toBe(0);
  });

  it.each(["unavailable", "downloadable", "downloading"] as const)(
    "posts to the server while the model is %s, and never starts a download",
    async (availability) => {
      const fake = installLanguageModel({ availability });
      const { result } = setup();
      let answer: { provider: string } | undefined;
      await act(async () => {
        answer = await result.current.mutateAsync("A long text.");
      });
      expect(answer?.provider).toBe("server");
      expect(fake.creates).toEqual([]);
    },
  );

  it("posts to the server when preferBrowser is off", async () => {
    const fake = installLanguageModel({ availability: "available" });
    const { result } = setup("summarise", { preferBrowser: false });
    let answer: { provider: string } | undefined;
    await act(async () => {
      answer = await result.current.mutateAsync("A long text.");
    });
    expect(answer?.provider).toBe("server");
    expect(fake.creates).toEqual([]);
  });

  it("sends responseConstraint as the schema", async () => {
    prompt.answer = { ...serverAnswerFixture, text: '"question"', data: "question" };
    const labels = { type: "string", enum: ["question", "praise"] };
    const { result } = renderHook(
      () =>
        useAIPrompt("classify", {
          responseConstraint: labels,
          schema: z.enum(["question", "praise"]),
        }),
      { wrapper: wrapperFor() },
    );
    let data: string | undefined;
    await act(async () => {
      data = (await result.current.mutateAsync("Where is it?")).data;
    });
    expect(data).toBe("question");
    expect(prompt.bodies).toEqual([{ task: "classify", input: "Where is it?", schema: labels }]);
  });

  it("rejects a server answer that fails the Zod schema with AI007", async () => {
    prompt.answer = { ...serverAnswerFixture, text: '"maybe"', data: "maybe" };
    const { result } = renderHook(
      () => useAIPrompt("classify", { responseConstraint: {}, schema: z.enum(["yes", "no"]) }),
      { wrapper: wrapperFor() },
    );
    let error: unknown;
    await act(async () => {
      error = await result.current.mutateAsync("Is it?").catch((caught: unknown) => caught);
    });
    expect(error).toBeInstanceOf(AIPromptError);
    expect(error).toMatchObject({ code: "AI007", provider: "server" });
  });

  it("rejects with the server's refusal, which promptRefusal reads", async () => {
    prompt.answer = { code: "AI017", detail: "No prompt task is registered as 'essay'." };
    prompt.status = 400;
    const { result } = setup("essay");
    let error: unknown;
    await act(async () => {
      error = await result.current.mutateAsync("x").catch((caught: unknown) => caught);
    });
    expect(error).toBeInstanceOf(KarniApiError);
    expect(promptRefusal(error)).toEqual({
      code: "AI017",
      detail: "No prompt task is registered as 'essay'.",
    });
  });

  it("calls onText once with the whole server answer", async () => {
    const { result } = setup();
    const texts: string[] = [];
    await act(async () => {
      await result.current.mutateAsync({ input: "x", onText: (text) => texts.push(text) });
    });
    expect(texts).toEqual(["A summary from the server."]);
  });
});

describe("useAIPrompt on the device", () => {
  async function run(fake: FakeModel, input = "A long text.", settings: Settings = {}) {
    const hook = setup("summarise", settings);
    let answer: unknown;
    await act(async () => {
      answer = await hook.result.current.mutateAsync(input);
    });
    return { ...hook, answer, fake };
  }

  it("runs the task's own prompt on the model and sends nothing", async () => {
    const fake = installLanguageModel({ availability: "available" });
    const { answer } = await run(fake);
    expect(answer).toEqual({
      text: "An answer from the device.",
      data: "An answer from the device.",
      provider: "browser",
    });
    expect(prompt.bodies).toEqual([]);
    expect(fake.creates[0]?.initialPrompts).toEqual([
      { role: "system", content: SUMMARY?.instructions },
    ]);
    expect(fake.creates[0]?.expectedInputs).toEqual([{ type: "text", languages: ["en"] }]);
    expect(fake.prompts[0]?.input).toBe(inputMessage("A long text."));
    expect(fake.prompts[0]?.options?.responseConstraint).toBeUndefined();
    // The call ran on a clone, destroyed once it answered; the base session stays.
    expect(fake.sessions.map((session) => session.destroyed)).toEqual([false, true]);
  });

  it("keeps one base session and reads the task list once", async () => {
    const fake = installLanguageModel({ availability: "available" });
    const { result } = await run(fake);
    await act(async () => {
      await result.current.mutateAsync("Another text.");
    });
    expect(fake.creates).toHaveLength(1);
    expect(prompt.taskReads).toBe(1);
    expect(fake.prompts.map((entry) => entry.input)).toEqual([
      inputMessage("A long text."),
      inputMessage("Another text."),
    ]);
  });

  it("uses the provider's own tasks without reading the list", async () => {
    const fake = installLanguageModel({ availability: "available" });
    const local = {
      name: "summarise",
      instructions: "Local prompt.",
      schema: null,
      requires_schema: false,
      max_input_chars: 4000,
    };
    await run(fake, "A long text.", { tasks: { summarise: local } });
    expect(prompt.taskReads).toBe(0);
    expect(fake.creates[0]?.initialPrompts?.[0]?.content).toBe("Local prompt.");
  });

  it("streams with promptStreaming and onText", async () => {
    installLanguageModel({ availability: "available", chunks: ["The ", "inn ", "is open."] });
    const { result } = setup();
    const texts: string[] = [];
    let answer: { text: string; provider: string } | undefined;
    await act(async () => {
      answer = await result.current.mutateAsync({
        input: "Greet the guest.",
        onText: (text) => texts.push(text),
      });
    });
    expect(texts).toEqual(["The ", "The inn ", "The inn is open."]);
    expect(answer).toMatchObject({ text: "The inn is open.", provider: "browser" });
  });

  it("gives responseConstraint to the model and validates the JSON with Zod", async () => {
    const fake = installLanguageModel({ availability: "available", answer: '{"mood":"calm"}' });
    const constraint = { type: "object", properties: { mood: { type: "string" } } };
    const { result } = renderHook(
      () =>
        useAIPrompt("summarise", {
          responseConstraint: constraint,
          schema: z.object({ mood: z.enum(["calm", "angry"]) }),
        }),
      { wrapper: wrapperFor() },
    );
    let data: { mood: "calm" | "angry" } | undefined;
    await act(async () => {
      data = (await result.current.mutateAsync("Hello.")).data;
    });
    expect(data).toEqual({ mood: "calm" });
    expect(fake.prompts[0]?.options?.responseConstraint).toEqual(constraint);
  });

  it("uses the task's own schema as the constraint", async () => {
    const fake = installLanguageModel({ availability: "available", answer: '{"mood":"angry"}' });
    const { result } = setup("mood");
    let answer: { data: unknown } | undefined;
    await act(async () => {
      answer = await result.current.mutateAsync("Grr.");
    });
    expect(answer?.data).toEqual({ mood: "angry" });
    expect(fake.prompts[0]?.options?.responseConstraint).toEqual(prompt.tasks[2]?.schema);
  });

  it("falls back to the server when the answer fails the Zod schema", async () => {
    installLanguageModel({ availability: "available", answer: '"maybe"' });
    prompt.answer = { ...serverAnswerFixture, text: '"yes"', data: "yes" };
    const { result } = renderHook(
      () => useAIPrompt("classify", { responseConstraint: {}, schema: z.enum(["yes", "no"]) }),
      { wrapper: wrapperFor() },
    );
    let answer: { data: string; provider: string } | undefined;
    await act(async () => {
      answer = await result.current.mutateAsync("Is it?");
    });
    expect(answer).toMatchObject({ data: "yes", provider: "server" });
    expect(prompt.bodies).toHaveLength(1);
  });

  it("rejects an answer that fails the schema with AI007 when the fallback is off", async () => {
    installLanguageModel({ availability: "available", answer: "not json" });
    const { result } = renderHook(
      () => useAIPrompt("classify", { responseConstraint: {}, schema: z.enum(["yes", "no"]) }),
      {
        wrapper: wrapperFor({ allowServerFallback: false }),
      },
    );
    let error: unknown;
    await act(async () => {
      error = await result.current.mutateAsync("Is it?").catch((caught: unknown) => caught);
    });
    expect(error).toMatchObject({ code: "AI007", provider: "browser" });
    expect(prompt.bodies).toEqual([]);
  });

  it("falls back to the server when the model fails", async () => {
    const fake = installLanguageModel({
      availability: "available",
      answer: new Error("The model crashed."),
    });
    const { answer } = await run(fake);
    expect(answer).toMatchObject({ provider: "server" });
    expect(prompt.bodies).toEqual([{ task: "summarise", input: "A long text." }]);
  });

  it("falls back to the server for a task the list does not have", async () => {
    installLanguageModel({ availability: "available" });
    const { result } = setup("npc_line");
    let answer: { provider: string } | undefined;
    await act(async () => {
      answer = await result.current.mutateAsync("A guest walks in.");
    });
    expect(answer?.provider).toBe("server");
  });

  it("refuses an input over the task's limit on the device, like the server (AI018)", async () => {
    const fake = installLanguageModel({ availability: "available" });
    const { result } = setup();
    let error: unknown;
    await act(async () => {
      error = await result.current.mutateAsync("x".repeat(41)).catch((caught: unknown) => caught);
    });
    expect(promptRefusal(error)?.code).toBe("AI018");
    expect(fake.prompts).toEqual([]);
    expect(prompt.bodies).toEqual([]);
  });

  it("refuses classify without a schema (AI018)", async () => {
    installLanguageModel({ availability: "available" });
    const { result } = setup("classify");
    let error: unknown;
    await act(async () => {
      error = await result.current.mutateAsync("Is it?").catch((caught: unknown) => caught);
    });
    expect(promptRefusal(error)?.code).toBe("AI018");
  });
});

describe("useAIPrompt without a server fallback", () => {
  it.each(["unsupported", "unavailable", "downloadable", "downloading"] as const)(
    "rejects with AI020 and sends nothing while the model is %s",
    async (availability) => {
      if (availability !== "unsupported") installLanguageModel({ availability });
      const { result } = setup("summarise", { allowServerFallback: false });
      let error: unknown;
      await act(async () => {
        error = await result.current
          .mutateAsync("Private notes.")
          .catch((caught: unknown) => caught);
      });
      expect(error).toBeInstanceOf(AIPromptError);
      expect(error).toMatchObject({ code: "AI020", provider: null });
      expect(prompt.bodies).toEqual([]);
    },
  );
});

describe("useAIPrompt abort and unmount", () => {
  it("an abort during the device's answer rejects and never falls back", async () => {
    const fake = installLanguageModel({ availability: "available", hang: true });
    const { result } = setup();
    const controller = new AbortController();
    let pending: Promise<unknown> = Promise.resolve();
    await act(async () => {
      pending = result.current
        .mutateAsync({ input: "A long text.", signal: controller.signal })
        .catch((caught: unknown) => caught);
      await new Promise((resolve) => setTimeout(resolve, 10));
      controller.abort();
    });
    const error = await pending;
    expect(error).toBeInstanceOf(DOMException);
    expect((error as DOMException).name).toBe("AbortError");
    expect(fake.prompts[0]?.options?.signal).toBe(controller.signal);
    expect(prompt.bodies).toEqual([]);
    // The clone the call ran on is destroyed.
    expect(fake.sessions[1]?.destroyed).toBe(true);
  });

  it("an aborted signal never reaches the server", async () => {
    const { result } = setup();
    const controller = new AbortController();
    controller.abort();
    let error: unknown;
    await act(async () => {
      error = await result.current
        .mutateAsync({ input: "x", signal: controller.signal })
        .catch((caught: unknown) => caught);
    });
    expect((error as Error).name).toBe("AbortError");
    expect(prompt.bodies).toEqual([]);
  });

  it("destroys the sessions on unmount", async () => {
    const fake = installLanguageModel({ availability: "available", hang: true });
    const { result, unmount } = setup();
    await act(async () => {
      void result.current.mutateAsync("A long text.").catch(() => undefined);
      await new Promise((resolve) => setTimeout(resolve, 10));
    });
    expect(fake.sessions.map((session) => session.destroyed)).toEqual([false, false]);
    unmount();
    await act(async () => undefined);
    expect(fake.sessions.map((session) => session.destroyed)).toEqual([true, true]);
  });
});
