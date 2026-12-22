import { setupServer } from "msw/node";
import { handlers } from "./handlers";

export const server = setupServer(...handlers);

export {
  API_BASE,
  extractFixture,
  handlers,
  jobFixture,
  prompt,
  promptTasksFixture,
  resetMswData,
  serverAnswerFixture,
  state,
} from "./handlers";
