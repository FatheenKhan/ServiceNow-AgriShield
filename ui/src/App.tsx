import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "./api";
import { ClaudeBox } from "./components/ClaudeBox";
import { ConfirmDialog } from "./components/ConfirmDialog";
import { JsonBlock } from "./components/JsonBlock";
import { RecentRuns } from "./components/RecentRuns";
import { RunResults } from "./components/RunResults";
import { RunTimeline } from "./components/RunTimeline";
import { ScenarioOverview } from "./components/ScenarioOverview";
import { RunBadge } from "./components/Status";
import { SystemsBar } from "./components/SystemsBar";
import { Tabs } from "./components/Tabs";
import type { GeneratorStatus, Preview, Run, ScenarioConfig, SystemStatus } from "./types";

const OPERATOR_KEY = "agrishield.operator";
const RUN_STATUS_TEXT: Record<string, string> = {
  PENDING: "Run started.",
  ACTIVATING: "Activating the four systems.",
  SENDING_EVENTS: "Systems activated. Sending events to ServiceNow.",
  ACTIVE: "Scenario is active. All events were delivered.",
  ACTIVE_WITH_ERRORS: "Scenario is active, but some events were not delivered. Check the timeline.",
  FAILED: "Activation failed. All systems were rolled back.",
  RESETTING: "Resetting the farm.",
  RESET: "Reset complete. The farm is back to its previous state.",
  RESET_INCOMPLETE: "Reset did not finish in every system. Check the timeline.",
  SUPERSEDED: "This run was replaced by a newer run on the same farm.",
};

const message = (e: unknown) => (e instanceof ApiError ? e.message : String(e));

export default function App() {
  const [presets, setPresets] = useState<ScenarioConfig[]>([]);
  const [config, setConfig] = useState<ScenarioConfig | null>(null);
  const [draftNote, setDraftNote] = useState<string | null>(null);
  const [editorText, setEditorText] = useState("");
  const [editorError, setEditorError] = useState<string | null>(null);
  const [preview, setPreview] = useState<Preview | null>(null);
  const [tab, setTab] = useState("overview");
  const [operator, setOperator] = useState(() => localStorage.getItem(OPERATOR_KEY) ?? "");
  const [systems, setSystems] = useState<SystemStatus[] | null>(null);
  const [systemsError, setSystemsError] = useState<string | null>(null);
  const [generator, setGenerator] = useState<GeneratorStatus | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [run, setRun] = useState<Run | null>(null);
  const [starting, setStarting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [announcement, setAnnouncement] = useState("");
  const [confirmReset, setConfirmReset] = useState(false);
  const [farmState, setFarmState] = useState<Record<string, unknown> | null>(null);
  const lastStatus = useRef<string | null>(null);

  const refreshSystems = useCallback(() => {
    api.systems().then((s) => { setSystems(s); setSystemsError(null); }).catch((e) => setSystemsError(message(e)));
  }, []);
  const refreshRuns = useCallback(() => {
    api.runs().then(setRuns).catch(() => undefined);
  }, []);

  useEffect(() => {
    api.scenarios().then(setPresets).catch((e) => setError(message(e)));
    api.generator().then(setGenerator).catch(() => setGenerator({ configured: false, model: null, message: "Claude status unavailable." }));
    refreshSystems();
    refreshRuns();
  }, [refreshSystems, refreshRuns]);

  // Validate and build the four payloads whenever the configuration changes.
  useEffect(() => {
    if (!config) return;
    let cancelled = false;
    api.preview(config, operator).then((p) => { if (!cancelled) setPreview(p); }).catch((e) => !cancelled && setError(message(e)));
    return () => { cancelled = true; };
    // operator only affects the placeholder scenario ID, so it is not a dependency.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config]);

  // Poll the open run while it is working; announce each status change once.
  useEffect(() => {
    if (!run) return;
    if (run.status !== lastStatus.current) {
      lastStatus.current = run.status;
      const incidents = run.results.servicenow?.incident_numbers ?? [];
      const suffix = run.status === "ACTIVE" && incidents.length ? ` ServiceNow incident ${incidents.join(", ")}.` : "";
      setAnnouncement((RUN_STATUS_TEXT[run.status] ?? run.status) + suffix);
      if (!run.busy) refreshRuns();
    }
    if (!run.busy) return;
    const timer = window.setTimeout(() => {
      api.run(run.scenario_id).then(setRun).catch((e) => setError(message(e)));
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [run, refreshRuns]);

  function load(next: ScenarioConfig, note: string | null = null) {
    setConfig(next);
    setEditorText(JSON.stringify(next, null, 2));
    setEditorError(null);
    setPreview(null);
    setDraftNote(note);
    setError(null);
  }

  function applyEditor() {
    try {
      const parsed = JSON.parse(editorText) as ScenarioConfig;
      setConfig({ ...parsed, source: parsed.source === "PRESET" ? "CUSTOM" : parsed.source });
      setEditorError(null);
      setTab("overview");
    } catch (e) {
      setEditorError(`Not valid JSON: ${(e as Error).message}`);
    }
  }

  async function startRun() {
    if (!config) return;
    setStarting(true);
    setError(null);
    setFarmState(null);
    lastStatus.current = null;
    try {
      setRun(await api.startRun(config, operator));
    } catch (e) {
      setError(message(e));
    } finally {
      setStarting(false);
    }
  }

  async function openRun(id: string) {
    setError(null);
    setFarmState(null);
    lastStatus.current = null;
    try {
      const r = await api.run(id);
      lastStatus.current = r.status; // opening an old run is not a status change
      setRun(r);
      if (r.config) load(r.config);
    } catch (e) {
      setError(message(e));
    }
  }

  async function resetClosed(confirmed: boolean) {
    setConfirmReset(false);
    if (!confirmed || !run) return;
    setError(null);
    setFarmState(null);
    try {
      setRun(await api.resetRun(run.scenario_id));
    } catch (e) {
      setError(message(e));
    }
  }

  async function checkState() {
    if (!run) return;
    try {
      setFarmState(await api.farmState(run.farm_id));
    } catch (e) {
      setError(message(e));
    }
  }

  const unreachable = (systems ?? []).filter((s) => !s.reachable);
  const canRun = !!config && !!preview?.valid && !starting && !run?.busy;

  return (
    <>
      <header className="app-header">
        <div>
          <h1>AgriShield Scenario Control Centre</h1>
          <p className="muted small">Set up one scenario across the Drone, IoT, Weather and Resource systems, then send its events to ServiceNow.</p>
        </div>
        <span className="badge tone-warn" title="Every farm, drone, sensor and reading here is simulated test data.">Simulated data</span>
      </header>
      <SystemsBar systems={systems} error={systemsError} onRefresh={refreshSystems} />

      <p className="visually-hidden" aria-live="polite">{announcement}</p>
      {error && <p role="alert" className="banner tone-bad">{error}</p>}

      <div className="layout">
        <aside className="sidebar" aria-label="Choose a scenario">
          <h2>1. Choose a scenario</h2>
          <ul className="plain presets">
            {presets.map((p) => (
              <li key={p.scenario_key}>
                <button
                  type="button"
                  className="preset"
                  aria-pressed={config?.scenario_key === p.scenario_key && config.source === "PRESET"}
                  onClick={() => load(p)}
                >
                  <strong>{p.title}</strong>
                  <span className="small">{p.farm.farm_id} · {p.farm.farm_name}</span>
                  <span className="small muted">{p.summary}</span>
                </button>
              </li>
            ))}
          </ul>
          <ClaudeBox status={generator} onDraft={(c, note) => { load(c, note); setTab("overview"); }} />
          <div className="card">
            <label htmlFor="operator">Your name</label>
            <input
              id="operator"
              autoComplete="name"
              value={operator}
              maxLength={80}
              onChange={(e) => { setOperator(e.target.value); localStorage.setItem(OPERATOR_KEY, e.target.value); }}
              aria-describedby="operator-hint"
            />
            <p id="operator-hint" className="small muted">Recorded on each run so runs can be filtered by person.</p>
          </div>
        </aside>

        <main className="main">
          {!config ? (
            <section className="card empty">
              <h2>2. Review and run</h2>
              <p>Pick a preset scenario on the left, or describe one to Claude. You will see exactly what each system receives before anything runs.</p>
            </section>
          ) : (
            <section aria-labelledby="scenario-title">
              <div className="scenario-head">
                <div>
                  <p className="eyebrow">2. Review and run · {config.source === "PRESET" ? "Preset" : config.source === "CLAUDE" ? "Drafted by Claude" : "Edited"}</p>
                  <h2 id="scenario-title">{config.title}</h2>
                  <p>{config.summary}</p>
                  {draftNote && <p className="banner tone-info">{draftNote}</p>}
                </div>
              </div>

              <Tabs
                label="Scenario details"
                selected={tab}
                onSelect={setTab}
                tabs={[
                  { id: "overview", label: "Overview", content: <ScenarioOverview config={config} /> },
                  {
                    id: "payloads",
                    label: "Payloads",
                    content: preview?.payloads ? (
                      <div className="payloads">
                        <p className="small muted">{preview.note ?? "The exact activation request for each system. IDs are placeholders until the run starts."}</p>
                        {Object.entries(preview.payloads).map(([system, payload]) => (
                          <details key={system} open>
                            <summary>{system}</summary>
                            <JsonBlock value={payload} label={`${system} activation payload`} />
                          </details>
                        ))}
                        {preview.events && preview.events.length > 0 && (
                          <>
                            <h3>Events sent to ServiceNow after activation</h3>
                            {preview.events.map((ev, i) => (
                              <details key={i}>
                                <summary>{ev.system}: <code>{ev.path}</code> - {ev.condition}</summary>
                                <JsonBlock value={ev.payload} label={`${ev.system} event payload`} />
                              </details>
                            ))}
                          </>
                        )}
                      </div>
                    ) : (
                      <p className="muted">Payloads appear once the configuration is valid.</p>
                    ),
                  },
                  {
                    id: "edit",
                    label: "Edit JSON",
                    content: (
                      <div className="editor">
                        <label htmlFor="config-editor">Scenario configuration (JSON)</label>
                        <textarea
                          id="config-editor"
                          spellCheck={false}
                          rows={22}
                          value={editorText}
                          onChange={(e) => setEditorText(e.target.value)}
                          aria-describedby={editorError ? "editor-error" : undefined}
                          aria-invalid={editorError ? true : undefined}
                        />
                        {editorError && <p id="editor-error" className="error-text">{editorError}</p>}
                        <button type="button" className="button" onClick={applyEditor}>Validate changes</button>
                      </div>
                    ),
                  },
                ]}
              />

              <section className="card validation" aria-labelledby="validation-h">
                <h3 id="validation-h">Validation</h3>
                {!preview ? (
                  <p className="muted">Checking…</p>
                ) : preview.valid ? (
                  <p><span className="badge tone-good"><span aria-hidden="true">✓</span> Valid</span> All four payloads are consistent (same farm, scenario and correlation ID).</p>
                ) : (
                  <>
                    <p><span className="badge tone-bad"><span aria-hidden="true">✕</span> Not valid</span> Fix these before running:</p>
                    <ul>
                      {preview.errors.map((e, i) => <li key={i}><code>{e.field || "config"}</code>: {e.message}</li>)}
                    </ul>
                  </>
                )}
                {preview && preview.warnings.length > 0 && (
                  <ul className="warnings">
                    {preview.warnings.map((w, i) => <li key={i}><span className="badge tone-warn">! Warning</span> {w}</li>)}
                  </ul>
                )}
                <div className="actions">
                  <button type="button" className="button primary" onClick={startRun} disabled={!canRun}>
                    {starting ? "Starting…" : `Run on ${config.farm.farm_id}`}
                  </button>
                  {unreachable.length > 0 && (
                    <span className="small">Unreachable: {unreachable.map((s) => s.label).join(", ")}. The run will fail and roll back.</span>
                  )}
                </div>
              </section>
            </section>
          )}

          {run && (
            <section className="card run" aria-labelledby="run-h">
              <div className="run-head">
                <div>
                  <h2 id="run-h">3. Run {run.scenario_id}</h2>
                  <p className="small muted">
                    {run.title} · {run.farm_id} · correlation <code>{run.correlation_id}</code>
                    {run.started_by ? ` · by ${run.started_by}` : ""}
                  </p>
                </div>
                <RunBadge status={run.status} />
              </div>
              {run.busy && <progress aria-label="Run in progress" />}

              {run.results.servicenow && (
                <p className="sn-summary">
                  ServiceNow:{" "}
                  {run.results.servicenow.incident_numbers.length > 0
                    ? <>incident <strong>{run.results.servicenow.incident_numbers.join(", ")}</strong></>
                    : "no incident created"}
                  {run.results.servicenow.all_delivered ? "" : " · some events were not delivered"}
                </p>
              )}

              <RunResults run={run} />

              <h3>What happened, step by step</h3>
              <RunTimeline steps={run.steps ?? []} />

              <div className="actions">
                <button type="button" className="button" onClick={checkState} disabled={run.busy}>Check live state of {run.farm_id}</button>
                {run.live && (
                  <button type="button" className="button danger" onClick={() => setConfirmReset(true)} disabled={run.busy}>Reset {run.farm_id}</button>
                )}
              </div>
              {farmState && (
                <details open>
                  <summary>Live state of {run.farm_id} in each system</summary>
                  <JsonBlock value={farmState} label={`Live state of ${run.farm_id}`} />
                </details>
              )}
            </section>
          )}

          <section className="card" aria-labelledby="recent-h">
            <div className="run-head">
              <h2 id="recent-h">Recent runs</h2>
              <button type="button" className="button ghost small" onClick={refreshRuns}>Refresh</button>
            </div>
            <RecentRuns runs={runs} currentId={run?.scenario_id ?? null} onOpen={openRun} />
          </section>
        </main>
      </div>

      <ConfirmDialog open={confirmReset} title={`Reset ${run?.farm_id ?? "farm"}?`} confirmLabel="Reset farm" onClose={resetClosed}>
        <p>This restores {run?.farm_id} to its state before run <code>{run?.scenario_id}</code> in all four systems. Open resource requests from this run are cancelled, not deleted.</p>
        <p>ServiceNow records are kept for audit. Other farms are not affected.</p>
      </ConfirmDialog>
    </>
  );
}
