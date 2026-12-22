/** Experimental. @karni/ai-ui public barrel: explicit exports only. */
import { registerAiRoles } from "./roles";

export { ExtractButton } from "./ExtractButton";
export type { ExtractButtonProps, ExtractButtonSlots, ExtractErrorProps } from "./ExtractButton";

export { ExtractPreview, defaultExtractPreviewSlots, rowFields } from "./ExtractPreview";
export type {
  ExtractPreviewProps,
  ExtractPreviewSlots,
  ExtractProblemsProps,
  ExtractRowsProps,
} from "./ExtractPreview";

export { EXTRACT_PATH, extractRefusal, useExtract } from "./hooks";

export { KarniAIProvider, useKarniAISettings } from "./KarniAIProvider";
export type { KarniAIProviderProps, KarniAISettings } from "./KarniAIProvider";

export { browserLanguageModel, resetBrowserAI, useBrowserAI } from "./browser";
export type { BrowserAI, BrowserAIAvailability } from "./browser";

export {
  AIPromptError,
  PROMPT_PATH,
  PROMPT_TASKS_KEY,
  PROMPT_TASKS_PATH,
  promptRefusal,
  useAIPrompt,
} from "./prompt";
export type { AIPromptOptions, AIPromptRequest } from "./prompt";

export type {
  LanguageModelAvailability,
  LanguageModelSession,
  LanguageModelStatic,
} from "./language-model";

export type {
  AIPromptAnswer,
  AIPromptProvider,
  AIPromptServerAnswer,
  AIPromptTask,
  JsonSchema,
  ExtractInput,
  ExtractProblem,
  ExtractRefusal,
  ExtractResult,
  ExtractSourceKind,
  ExtractUsage,
} from "./types";

export { AI_COMPONENT_ROLES, registerAiRoles } from "./roles";
export type { ComponentRoleDefinition } from "./roles";

registerAiRoles();
