// The staff assistant: a chat bubble on every staff page. It answers questions about stock and orders and
// drafts purchase orders, within the user's role. It only drafts: a person sends them on the Restock page.
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { assistant } from "../api/endpoints";
import type { AssistantStep, AssistantTurn } from "../api/types";
import type { Session } from "../state/auth";
import { useApi } from "../lib/useApi";
import { errorText } from "./Feedback";
import { ChatIcon, CloseIcon } from "./Icons";

const POLL_MS = 1200;

function describe({ tool, arguments: args, purchase_order_id }: AssistantStep): string {
  switch (tool) {
    case "search_catalogue": return args.text ? `Searched the catalogue for “${args.text}”` : "Searched the catalogue";
    case "get_stock": return `Checked the stock of ${args.sku_code}`;
    case "list_low_stock": return "Listed low stock";
    case "get_supplier_options": return `Compared suppliers for ${args.sku_code}`;
    case "list_purchase_orders": return "Looked at purchase orders";
    case "draft_purchase_order": return purchase_order_id ? `Drafted purchase order ${purchase_order_id}` : "Tried to draft a purchase order";
    case "list_orders": return "Looked at customer orders";
    case "get_order_progress": return `Checked order ${args.order_no}`;
    case "list_late_orders": return "Listed late orders";
    default: return tool;
  }
}

/** Questions to start with, that this role's tools can answer. */
function ideas(session: Session): string[] {
  if (session.kind !== "staff") return [];
  if (session.inventory) return ["What is low on stock?", "Draft restock orders", "Which orders are waiting to be picked?"];
  return ["Which orders are waiting to be picked?", "Which graphics cards are in stock?"];
}

export function StaffAssistant({ session, onDrafted }: { session: Session; onDrafted: () => void }) {
  const overview = useApi((signal) => assistant.overview(signal), []);
  const [turns, setTurns] = useState<AssistantTurn[]>([]);
  const [question, setQuestion] = useState("");
  const [asking, setAsking] = useState(false);
  const [error, setError] = useState<string>();
  const [open, setOpen] = useState(false);
  const [unread, setUnread] = useState(false);
  const bubble = useRef<HTMLButtonElement>(null);
  const input = useRef<HTMLInputElement>(null);
  const log = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (overview.data) setTurns(overview.data.turns);
  }, [overview.data]);

  const last = turns.at(-1);
  const running = last?.status === "RUNNING";

  const openRef = useRef(open);
  openRef.current = open;
  const update = useCallback((next: AssistantTurn, before: AssistantTurn) => {
    setTurns((all) => all.map((t) => (t.id === next.id ? next : t)));
    if (next.purchase_order_ids.length > before.purchase_order_ids.length) onDrafted();
    if (next.status !== "RUNNING" && !openRef.current) setUnread(true);
  }, [onDrafted]);

  // While it works, fetch the turn again shortly after each answer.
  useEffect(() => {
    if (!last || !running) return;
    const controller = new AbortController();
    const timer = setTimeout(async () => {
      try {
        update(await assistant.turn(last.id, controller.signal), last);
        setError(undefined);
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(errorText(err));
        update({ ...last }, last); // try again
      }
    }, POLL_MS);
    return () => { clearTimeout(timer); controller.abort(); };
  }, [last, running, update]);

  // Keep the newest message in view.
  useEffect(() => {
    if (open && log.current) log.current.scrollTop = log.current.scrollHeight;
  }, [open, turns, error]);

  const show = () => { setOpen(true); setUnread(false); };
  const hide = () => { setOpen(false); bubble.current?.focus(); };
  const restart = () => { setTurns([]); setError(undefined); input.current?.focus(); };

  const ask = async (text: string) => {
    if (!text || asking || running) return;
    setAsking(true);
    setError(undefined);
    input.current?.focus();
    try {
      const turn = await assistant.ask(text, last?.conversation_id);
      setTurns((all) => [...all, turn]);
      setQuestion("");
    } catch (err) {
      setError(errorText(err));
    } finally {
      setAsking(false);
    }
  };
  const submit = (e: FormEvent) => { e.preventDefault(); void ask(question.trim()); };

  if (overview.error || !overview.data) return null; // the staff pages work without it
  const ready = overview.data.is_set_up;

  return (
    <>
      {open ? (
        <section className="assistant-chat" role="dialog" aria-label="Assistant" onKeyDown={(e) => e.key === "Escape" && hide()}>
          <header className="assistant-head">
            <h2 className="h-small">Assistant</h2>
            {turns.length ? <button type="button" className="text-link small" onClick={restart} disabled={running}>New chat</button> : null}
            <button type="button" className="icon-btn" aria-label="Close" onClick={hide}><CloseIcon size={18} /></button>
          </header>
          <div className="assistant-log small" role="log" aria-label="Conversation" tabIndex={0} ref={log}>
            <div className="assistant-msg">
              {!ready
                ? "I am not set up yet. Add ANTHROPIC_API_KEY to the server's .env file and restart it."
                : session.kind === "staff" && session.inventory
                  ? "Ask me about stock, suppliers and orders. I can also draft purchase orders. Nothing is ordered until you send a draft."
                  : "Ask me about products, availability and orders."}
            </div>
            {ready && !turns.length ? (
              <div className="assistant-ideas">
                {ideas(session).map((idea) => <button type="button" key={idea} onClick={() => ask(idea)} disabled={asking}>{idea}</button>)}
              </div>
            ) : null}
            {turns.map((turn) => <Turn key={turn.id} turn={turn} onReview={hide} />)}
            {error ? <p className="field-error" role="alert">{error}</p> : null}
          </div>
          {ready ? (
            <form className="assistant-form" onSubmit={submit}>
              <label htmlFor="assistant-question" className="visually-hidden">Your question</label>
              <input id="assistant-question" className="input" ref={input} autoFocus autoComplete="off" maxLength={1000} value={question} onChange={(e) => setQuestion(e.target.value)} placeholder="Ask a question" />
              <button type="submit" className="btn btn-sm" disabled={asking || running || !question.trim()}>Send</button>
            </form>
          ) : null}
        </section>
      ) : null}
      <button type="button" className="assistant-bubble" ref={bubble} aria-expanded={open} aria-label={`Assistant${running ? ", working" : unread ? ", answered" : ""}`} onClick={open ? hide : show}>
        {open ? <CloseIcon /> : <ChatIcon size={26} />}
        {!open && (running || unread) ? <span className={`assistant-dot${running ? " is-working" : ""}`} /> : null}
      </button>
    </>
  );
}

function Turn({ turn, onReview }: { turn: AssistantTurn; onReview: () => void }) {
  const drafts = turn.purchase_order_ids;
  return (
    <>
      <div className="assistant-msg is-staff">{turn.question}</div>
      <div className="assistant-msg">
        {turn.status === "RUNNING" ? (
          <>
            <p role="status">Working on it…</p>
            {turn.steps.length ? (
              <ol className="assistant-steps">
                {turn.steps.map((step, i) => (
                  <li key={i}>{describe(step)}{step.error ? <span className="stock-low"> (did not work)</span> : null}</li>
                ))}
              </ol>
            ) : null}
          </>
        ) : turn.status === "FAILED" ? (
          <p className="field-error" role="alert">{turn.error}</p>
        ) : (
          <p className="assistant-answer">{turn.answer}</p>
        )}
        {turn.status !== "RUNNING" && drafts.length ? (
          <Link to="/staff/restock" className="text-link" onClick={onReview}>Review {drafts.length === 1 ? `purchase order ${drafts[0]}` : `purchase orders ${drafts.join(", ")}`}</Link>
        ) : null}
      </div>
    </>
  );
}
