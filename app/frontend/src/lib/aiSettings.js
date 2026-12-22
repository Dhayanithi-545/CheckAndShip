// The user's own AI key stays in THIS browser only. It is sent with a check and never saved on our server.
const AI_STORAGE = "csh_ai_settings";

export const aiSettings = {
  load() {
    try {
      return JSON.parse(localStorage.getItem(AI_STORAGE)) || null;
    } catch {
      return null;
    }
  },
  save(value) {
    try {
      localStorage.setItem(AI_STORAGE, JSON.stringify(value));
    } catch {
      /* private window: settings last for this visit only */
    }
  },
  clear() {
    try {
      localStorage.removeItem(AI_STORAGE);
    } catch {
      /* nothing to clear */
    }
  },
};
