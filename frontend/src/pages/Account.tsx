// Sign in and registration.
import { useState, type ChangeEvent, type FormEvent, type InputHTMLAttributes } from "react";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router-dom";
import { ApiError } from "../api/client";
import { customers } from "../api/endpoints";
import { Notice, errorText } from "../components/Feedback";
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
      else navigate("/", { replace: true });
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
        {session.kind === "staff" && !session.inventory ? (
          <Notice tone="warn">Signed in as {session.username}. This account has no storefront or stock access.</Notice>
        ) : null}
        <form onSubmit={submit} className="form-stack" noValidate>
          <div className="field">
            <label htmlFor="si-user">Email or staff username</label>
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
  const [busy, setBusy] = useState(false);

  const set = (key: keyof typeof form) => (e: ChangeEvent<HTMLInputElement>) => setForm((f) => ({ ...f, [key]: e.target.value }));

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(undefined);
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
        <form onSubmit={submit} className="form-stack">
          <fieldset>
            <legend>Contact</legend>
            {field("name", "Full name", { required: true, autoComplete: "name" })}
            {field("email", "Email", { required: true, type: "email", autoComplete: "email" })}
            {field("phone", "Mobile number", { required: true, type: "tel", autoComplete: "tel" })}
            {field("password", "Password", { required: true, type: "password", autoComplete: "new-password", minLength: 8 }, "At least 8 characters, not only numbers.")}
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
