import { useId, useState } from "react";
import { api, ApiError } from "../api";
import type { GeneratorStatus, ScenarioConfig } from "../types";

// Claude drafts simulated input data only. The draft is loaded for review; nothing runs until a person presses Run.
export function ClaudeBox({ status, onDraft }: { status: GeneratorStatus | null; onDraft: (config: ScenarioConfig, note: string) => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const id = useId();
  const configured = status?.configured ?? false;

  async function generate(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const result = await api.generate(text);
      if (!result.config) {
        setError(result.errors.map((e) => e.message).join("; ") || "Claude returned no configuration.");
      } else {
        onDraft(result.config, result.valid ? "Claude draft loaded - review it before running." : "Claude draft needs fixes: see the validation panel.");
      }
    } catch (e) {
      setError(e instanceof ApiError ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form className="card claude" onSubmit={generate} aria-labelledby={`${id}-h`}>
      <h3 id={`${id}-h`}>Describe a scenario to Claude</h3>
      <p id={`${id}-hint`} className="small muted">
        Claude drafts simulated input data. Outcomes are still decided by the systems' rules, and approvals by people in ServiceNow.
      </p>
      <label htmlFor={`${id}-text`}>Scenario description</label>
      <textarea
        id={`${id}-text`}
        rows={3}
        value={text}
        onChange={(e) => setText(e.target.value)}
        aria-describedby={`${id}-hint ${id}-status`}
        placeholder="e.g. Brown planthopper on 6 acres of a 20-acre farm; drone battery low"
        disabled={!configured}
        minLength={10}
        required
      />
      <p id={`${id}-status`} className="small">
        {configured ? `Model: ${status?.model}` : status?.message ?? "Checking Claude configuration…"}
      </p>
      {error && <p role="alert" className="error-text">{error}</p>}
      <button type="submit" className="button" disabled={!configured || busy || text.trim().length < 10}>
        {busy ? "Drafting…" : "Draft with Claude"}
      </button>
      {busy && <progress aria-label="Claude is drafting the scenario" />}
    </form>
  );
}
