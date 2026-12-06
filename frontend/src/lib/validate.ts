// Form checks that run before a request is sent. The server checks the same rules (and more,
// such as common passwords), so these only save a round trip and give a clearer message.

export const PASSWORD_MIN = 8;
export const PASSWORD_MAX = 128;

// name@domain.tld: no spaces, one @, and a dot in the domain.
const EMAIL = /^[^\s@]+@[^\s@]+\.[^\s@.]{2,}$/;

export function emailProblem(value: string): string | undefined {
  const email = value.trim();
  if (!email) return "Enter your email address.";
  if (email.length > 254 || !EMAIL.test(email)) return "Enter a valid email address, like name@example.com.";
  return undefined;
}

export function passwordProblem(value: string): string | undefined {
  if (!value) return "Enter a password.";
  if (value.length < PASSWORD_MIN) return `Use at least ${PASSWORD_MIN} characters.`;
  if (value.length > PASSWORD_MAX) return `Use at most ${PASSWORD_MAX} characters.`;
  if (/^\d+$/.test(value)) return "Use more than just numbers.";
  return undefined;
}
