// Sign in and registration.
import { useState, type ChangeEvent, type FormEvent, type InputHTMLAttributes } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { customers } from "../api/endpoints";
import { Notice, errorText } from "../components/Feedback";
import { PASSWORD_MAX, PASSWORD_MIN, emailProblem, passwordProblem } from "../lib/validate";
import { useAuth } from "../state/auth";

function safeNext(value: string | null, fallback: string): string {
  return value && value.startsWith("/") && !value.startsWith("//") ? value : fallback;
}

export function SignIn() {
  const { signIn, session } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = params.get("next");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);

  if (session.kind === "customer") {
    const target = safeNext(next, "/account/orders");
    if (!target.startsWith("/staff")) return <Navigate to={target} replace />;
  }

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
    try {
      const s = await signIn(username, password);
      if (s.kind === "customer") navigate(next?.startsWith("/staff") ? "/account/orders" : safeNext(next, "/account/orders"), { replace: true });
      else if (s.kind === "staff" && s.inventory) navigate(safeNext(next?.startsWith("/staff") ? next : null, "/staff/inventory"), { replace: true });
      else navigate(safeNext(next?.startsWith("/staff/orders") ? next : null, "/staff/orders"), { replace: true });
    } catch (err) {
      setError(err instanceof ApiError && err.status === 401 ? "That email and password do not match an account." : errorText(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="wrap auth-page">
      <section className="auth-col" aria-labelledby="signin-title">
        <h1 id="signin-title">Sign in</h1>
        {next === "/checkout" ? <p className="muted">Sign in to check out. Your cart is kept.</p> : null}
        {session.kind === "staff" ? (
          <Notice tone="warn">Signed in as staff ({session.username}). <Link to="/staff" className="text-link">Go to staff pages</Link></Notice>
        ) : null}
        <form onSubmit={submit} className="form-stack" noValidate>
          <div className="field">
            <label htmlFor="si-user">Email or username</label>
            <input id="si-user" className="input" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} />
          </div>
          <div className="field">
            <label htmlFor="si-pass">Password</label>
            <input id="si-pass" className="input" type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </div>
          {error ? <p className="field-error" role="alert">{error}</p> : null}
          <button type="submit" className="btn btn-block" disabled={busy || !username || !password}>{busy ? "Signing in" : "Sign in"}</button>
        </form>
      </section>
      <section className="auth-col auth-alt" aria-labelledby="new-title">
        <h2 id="new-title">New customer</h2>
        <p className="muted">An account keeps your addresses, order history and tracking in one place. Business and personal buyers use the same account.</p>
        <Link to={`/register${next ? `?next=${encodeURIComponent(next)}` : ""}`} className="btn btn-outline">Create account</Link>
      </section>
    </div>
  );
}

export function Register() {
  const { signIn } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const next = safeNext(params.get("next"), "/account/orders");
  const [form, setForm] = useState({ name: "", email: "", phone: "", password: "", line1: "", line2: "", postal_code: "" });
  const [error, setError] = useState<ApiError | Error>();
  const [local, setLocal] = useState<Partial<Record<keyof typeof form, string>>>({});
  const [busy, setBusy] = useState(false);

  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => {
    setForm((f) => ({ ...f, [key]: e.target.value }));
    if (local[key]) setLocal((l) => ({ ...l, [key]: undefined }));
  };

  // Checked here first, so obvious mistakes show at once; the server checks again.
  const check = () => {
    const found: Partial<Record<keyof typeof form, string>> = {
      name: form.name.trim() ? undefined : "Enter your name.",
      email: emailProblem(form.email),
      phone: form.phone.trim() ? undefined : "Enter your mobile number.",
      password: passwordProblem(form.password),
      line1: form.line1.trim() ? undefined : "Enter the first line of your address.",
      postal_code: /^\d{6}$/.test(form.postal_code.trim()) ? undefined : "Enter a 6-digit postal code.",
    };
    setLocal(found);
    return !Object.values(found).some(Boolean);
  };

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(undefined);
    if (!check()) return;
    setBusy(true);
    try {
      await customers.register({
        name: form.name.trim(),
        email: form.email.trim(),
        phone: form.phone.trim(),
        password: form.password,
        address: { line1: form.line1.trim(), line2: form.line2.trim() || undefined, postal_code: form.postal_code.trim() },
      });
      await signIn(form.email.trim(), form.password);
      navigate(next, { replace: true });
    } catch (err) {
      setError(err as Error);
    } finally {
      setBusy(false);
    }
  };

  // Password rules come back as a form-level list ("__all__"); show them under the password field.
  const fieldError = (name: string) => {
    const mine = local[name as keyof typeof form];
    if (mine) return mine;
    if (!(error instanceof ApiError)) return undefined;
    if (name === "password") return error.fieldMessage("password") ?? error.body.fields?.__all__?.join(" ");
    return error.fieldMessage(name);
  };
  const known = ["name", "email", "phone", "password", "line1", "postal_code"].some((f) => fieldError(f));

  const field = (key: keyof typeof form, label: string, props: InputHTMLAttributes<HTMLInputElement> = {}, hint?: string) => (
    <div className="field">
      <label htmlFor={`r-${key}`}>{label}</label>
      <input id={`r-${key}`} className="input" value={form[key]} onChange={set(key)} aria-invalid={!!fieldError(key)} {...props} />
      {hint ? <span className="field-hint">{hint}</span> : null}
      {fieldError(key) ? <span className="field-error">{fieldError(key)}</span> : null}
    </div>
  );

  return (
    <div className="wrap auth-page">
      <section className="auth-col" aria-labelledby="reg-title" style={{ maxWidth: 560 }}>
        <h1 id="reg-title">Create account</h1>
        <form onSubmit={submit} className="form-stack" noValidate>
          <fieldset>
            <legend>Contact</legend>
            {field("name", "Full name", { required: true, autoComplete: "name" })}
            {field("email", "Email", { required: true, type: "email", autoComplete: "email" })}
            {field("phone", "Mobile number", { required: true, type: "tel", autoComplete: "tel" })}
            {field("password", "Password", { required: true, type: "password", autoComplete: "new-password", minLength: PASSWORD_MIN, maxLength: PASSWORD_MAX }, `At least ${PASSWORD_MIN} characters, not only numbers.`)}
          </fieldset>
          <fieldset>
            <legend>Delivery address</legend>
            {field("line1", "Address line 1", { required: true, autoComplete: "address-line1" })}
            {field("line2", "Address line 2 (optional)", { autoComplete: "address-line2" })}
            {field("postal_code", "Postal code", { required: true, inputMode: "numeric", pattern: "\\d{6}", maxLength: 6, autoComplete: "postal-code", className: "input mono" }, "6 digits")}
          </fieldset>
          {error && !known ? <p className="field-error" role="alert">{errorText(error)}</p> : null}
          <button type="submit" className="btn btn-block" disabled={busy}>{busy ? "Creating account" : "Create account"}</button>
          <p className="small muted">Already have an account? <Link to={`/sign-in${params.get("next") ? `?next=${encodeURIComponent(next)}` : ""}`} className="text-link">Sign in</Link></p>
        </form>
      </section>
    </div>
  );
}
