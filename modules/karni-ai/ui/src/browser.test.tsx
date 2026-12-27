import { act, renderHook, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, describe, expect, it } from "vitest";
import {
  installLanguageModel,
  removeLanguageModel,
  setUserActivation,
} from "../tests/fake-language-model";
import { resetBrowserAI, useBrowserAI } from "./browser";
import { KarniAIProvider } from "./KarniAIProvider";

afterEach(() => {
  removeLanguageModel();
  setUserActivation(false);
  resetBrowserAI();
});

describe("useBrowserAI", () => {
  it("is unsupported where the browser has no LanguageModel", async () => {
    const { result } = renderHook(() => useBrowserAI());
    expect(result.current.availability).toBe("unsupported");
    await expect(result.current.download()).rejects.toThrow(/no on-device model/);
  });

  it.each(["unavailable", "downloadable", "downloading", "available"] as const)(
    "reads %s from LanguageModel.availability()",
    async (state) => {
      installLanguageModel({ availability: state });
      const { result } = renderHook(() => useBrowserAI());
      await waitFor(() => expect(result.current.availability).toBe(state));
      expect(result.current.progress).toBeNull();
    },
  );

  it("is unavailable when availability() throws", async () => {
    installLanguageModel({ availability: new Error("broken") });
    const { result } = renderHook(() => useBrowserAI());
    await act(async () => undefined);
    expect(result.current.availability).toBe("unavailable");
  });

  it("asks for the provider's languages, text in and out", async () => {
    const fake = installLanguageModel({ availability: "downloadable" });
    const wrapper = ({ children }: { children: ReactNode }) => (
      <KarniAIProvider languages={["en", "ja"]}>{children}</KarniAIProvider>
    );
    const { result } = renderHook(() => useBrowserAI(), { wrapper });
    await waitFor(() => expect(result.current.availability).toBe("downloadable"));
    setUserActivation(true);
    await act(() => result.current.download());
    expect(fake.creates[0]?.expectedInputs).toEqual([{ type: "text", languages: ["en", "ja"] }]);
    expect(fake.creates[0]?.expectedOutputs).toEqual([{ type: "text", languages: ["en", "ja"] }]);
  });

  it("refuses to download outside a user's click", async () => {
    const fake = installLanguageModel({ availability: "downloadable" });
    const { result } = renderHook(() => useBrowserAI());
    await waitFor(() => expect(result.current.availability).toBe("downloadable"));
    await expect(result.current.download()).rejects.toThrow(/user's click/);
    expect(fake.creates).toEqual([]);
    expect(result.current.availability).toBe("downloadable");
  });

  it("downloads from a click, with its progress, shared by every component", async () => {
    const fake = installLanguageModel({ availability: "downloadable", progress: [0, 0.5] });
    const first = renderHook(() => useBrowserAI());
    const second = renderHook(() => useBrowserAI());
    await waitFor(() => expect(first.result.current.availability).toBe("downloadable"));
    const seen: Array<number | null> = [];
    setUserActivation(true);
    let done: Promise<void> = Promise.resolve();
    act(() => {
      done = first.result.current.download();
    });
    seen.push(second.result.current.progress);
    expect(second.result.current.availability).toBe("downloading");
    await act(() => done);
    expect(seen).toEqual([0.5]);
    expect(first.result.current.availability).toBe("available");
    expect(second.result.current.availability).toBe("available");
    expect(second.result.current.progress).toBeNull();
    // The session that made the download is not kept.
    expect(fake.sessions.map((session) => session.destroyed)).toEqual([true]);
  });

  it("a failed download reads the availability again and rejects", async () => {
    installLanguageModel({
      availability: "downloadable",
      createError: new DOMException("Not enough space.", "QuotaExceededError"),
    });
    const { result } = renderHook(() => useBrowserAI());
    await waitFor(() => expect(result.current.availability).toBe("downloadable"));
    setUserActivation(true);
    await act(async () => {
      await expect(result.current.download()).rejects.toThrow(/space/);
    });
    expect(result.current.availability).toBe("downloadable");
    expect(result.current.progress).toBeNull();
  });

  it("does nothing when the model is already there", async () => {
    const fake = installLanguageModel({ availability: "available" });
    const { result } = renderHook(() => useBrowserAI());
    await waitFor(() => expect(result.current.availability).toBe("available"));
    setUserActivation(true);
    await act(() => result.current.download());
    expect(fake.creates).toEqual([]);
  });
});
