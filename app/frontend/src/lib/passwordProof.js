// The password never leaves this page. We send a *proof* instead:
// PBKDF2-SHA256(password, salt = "checkandship-v1:" + email, 100 000 rounds) -> 64 hex characters.
// The network tab, HAR files and logging proxies see only that proof, never the real password
// (which people often reuse on other sites). The server hashes the proof again before storing it.
// Same computation as app/backend/tests/helpers.py: proof().

const ROUNDS = 100_000;

export async function passwordProof(email, password) {
  if (!window.crypto?.subtle) {
    throw new Error("This browser cannot protect your password (no WebCrypto). Use a current browser over https.");
  }
  const enc = new TextEncoder();
  const salt = enc.encode("checkandship-v1:" + email.trim().toLowerCase());
  const key = await crypto.subtle.importKey("raw", enc.encode(password), "PBKDF2", false, ["deriveBits"]);
  const bits = await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt, iterations: ROUNDS }, key, 256);
  return [...new Uint8Array(bits)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

// Checks the server can no longer do (it never sees the password). Returns a message, or "".
const COMMON = ["password", "12345678", "123456789", "qwertyui", "iloveyou", "11111111", "password1", "abc12345",
  "qwerty123", "letmein1", "welcome1", "admin123", "sunshine", "football", "monkey12", "dragon12"];

export function passwordProblem(password, email = "") {
  if (password.length < 10) return "Use at least 10 characters.";
  if (password.length > 128) return "Use 128 characters or fewer.";
  const lower = password.toLowerCase();
  if (COMMON.some((c) => lower.includes(c))) return "That password is too common. Pick something only you would use.";
  const name = email.split("@")[0].toLowerCase();
  if (name.length >= 4 && lower.includes(name)) return "Don't use your email name in the password.";
  if (new Set(password).size < 5) return "Use more different characters.";
  return "";
}
