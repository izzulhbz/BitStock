// Who is signed in. The API uses HTTP Basic, so the credentials live in sessionStorage
// (cleared when the tab closes) and are handed to the API client.
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { ApiError, getToken, setCredentials, setToken } from "../api/client";
import { customers, inventory } from "../api/endpoints";
import type { Customer } from "../api/types";

const STORAGE_KEY = "bc.auth";

export type Session =
  | { kind: "guest" }
  | { kind: "customer"; username: string; customer: Customer }
  | { kind: "staff"; username: string; roles: string[]; inventory: boolean };

interface AuthValue {
  session: Session;
  ready: boolean;
  signIn: (username: string, password: string) => Promise<Session>;
  signOut: () => void;
  refreshCustomer: () => Promise<void>;
}

const AuthContext = createContext<AuthValue | null>(null);

/** Works out the role from the endpoints the credentials can open. */
async function identify(username: string): Promise<Session> {
  try {
    const customer = await customers.me();
    return { kind: "customer", username, customer };
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 403) throw err;
  }
  try {
    const me = await inventory.me();
    return { kind: "staff", username: me.username, roles: me.roles, inventory: true };
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 403) throw err;
    // Signed in, but only to the Orders staff tools: nothing in this storefront for them.
    return { kind: "staff", username, roles: [], inventory: false };
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session>({ kind: "guest" });
  const [ready, setReady] = useState(false);

  useEffect(() => {
    const saved = sessionStorage.getItem(STORAGE_KEY);
    if (!saved) {
      setReady(true);
      return;
    }
    const { token, username } = JSON.parse(saved) as { token: string; username: string };
    setToken(token);
    identify(username)
      .then(setSession)
      .catch(() => {
        setToken(null);
        sessionStorage.removeItem(STORAGE_KEY);
      })
      .finally(() => setReady(true));
  }, []);

  const signIn = useCallback(async (username: string, password: string) => {
    setCredentials(username.trim(), password);
    try {
      const next = await identify(username.trim());
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify({ token: getToken(), username: username.trim() }));
      setSession(next);
      return next;
    } catch (err) {
      setCredentials(null);
      throw err;
    }
  }, []);

  const signOut = useCallback(() => {
    setCredentials(null);
    sessionStorage.removeItem(STORAGE_KEY);
    setSession({ kind: "guest" });
  }, []);

  const refreshCustomer = useCallback(async () => {
    const customer = await customers.me();
    setSession((s) => (s.kind === "customer" ? { ...s, customer } : s));
  }, []);

  const value = useMemo(() => ({ session, ready, signIn, signOut, refreshCustomer }), [session, ready, signIn, signOut, refreshCustomer]);
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("useAuth needs AuthProvider");
  return value;
}
