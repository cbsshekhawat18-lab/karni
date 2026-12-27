/**
 * `KarniAIProvider`: where `useAIPrompt` runs a prompt task, for the tree below it.
 *
 * - `preferBrowser` (default true): run the task on the browser's on-device
 *   model when it is available. `false` always posts to the server.
 * - `allowServerFallback` (default true): post to `POST /api/ai/prompt/` when
 *   the on-device model is not there or fails. `false` keeps every text on the
 *   user's machine: the call then rejects with AI020 where there is no model.
 * - `languages` (default `["en"]`): the languages of the input and the answer,
 *   given to the on-device model's `availability()` and `create()`.
 * - `tasks`: task definitions the browser uses instead of
 *   `GET /api/ai/prompt/tasks/` (the same shape), for a page that must work
 *   offline. Register the same tasks on the server for the fallback.
 *
 * Without a provider the defaults apply.
 */
import { createContext, useContext, useMemo, type ReactElement, type ReactNode } from "react";
import type { AIPromptTask } from "./types";

export interface KarniAISettings {
  preferBrowser: boolean;
  allowServerFallback: boolean;
  languages: readonly string[];
  tasks: Readonly<Record<string, AIPromptTask>> | undefined;
}

export interface KarniAIProviderProps extends Partial<KarniAISettings> {
  children: ReactNode;
}

const DEFAULT_LANGUAGES: readonly string[] = ["en"];

export const DEFAULT_AI_SETTINGS: KarniAISettings = {
  preferBrowser: true,
  allowServerFallback: true,
  languages: DEFAULT_LANGUAGES,
  tasks: undefined,
};

const KarniAIContext = createContext<KarniAISettings>(DEFAULT_AI_SETTINGS);

export function KarniAIProvider({
  children,
  preferBrowser = true,
  allowServerFallback = true,
  languages = DEFAULT_LANGUAGES,
  tasks,
}: KarniAIProviderProps): ReactElement {
  const languageKey = languages.join(",");
  const value = useMemo<KarniAISettings>(
    () => ({
      preferBrowser,
      allowServerFallback,
      languages: languageKey === "" ? DEFAULT_LANGUAGES : languageKey.split(","),
      tasks,
    }),
    [preferBrowser, allowServerFallback, languageKey, tasks],
  );
  return <KarniAIContext.Provider value={value}>{children}</KarniAIContext.Provider>;
}

/** The settings of the nearest `KarniAIProvider`, else the defaults. */
export function useKarniAISettings(): KarniAISettings {
  return useContext(KarniAIContext);
}
