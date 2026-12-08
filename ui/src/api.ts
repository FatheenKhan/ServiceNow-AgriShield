import type { GeneratorStatus, Preview, Run, ScenarioConfig, SystemStatus } from "./types";

export class ApiError extends Error {
  constructor(public status: number, public code: string, message: string, public details?: unknown) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, {
      ...init,
      headers: { "Content-Type": "application/json", Accept: "application/json", ...init?.headers },
    });
  } catch {
    throw new ApiError(0, "ORCHESTRATOR_UNREACHABLE", "Cannot reach the Scenario Orchestrator. Is it running on port 8000?");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) {
    const error = body?.error ?? {};
    throw new ApiError(response.status, error.code ?? `HTTP_${response.status}`, error.message ?? `Request failed (${response.status})`, error.details);
  }
  return body as T;
}

const post = <T,>(path: string, data?: unknown) => request<T>(path, { method: "POST", body: data === undefined ? undefined : JSON.stringify(data) });

export const api = {
  scenarios: () => request<{ scenarios: ScenarioConfig[] }>("/api/scenarios").then((r) => r.scenarios),
  systems: () => request<{ systems: SystemStatus[] }>("/api/systems").then((r) => r.systems),
  generator: () => request<GeneratorStatus>("/api/generator"),
  generate: (description: string) =>
    post<{ config: ScenarioConfig | null; valid: boolean; errors: { field: string; message: string }[]; notes: string[] }>("/api/scenarios/generate", { description }),
  preview: (config: unknown, startedBy: string) => post<Preview>("/api/scenarios/preview", { config, started_by: startedBy || null }),
  startRun: (config: unknown, startedBy: string) => post<Run>("/api/runs", { config, started_by: startedBy || null }),
  run: (id: string) => request<Run>(`/api/runs/${encodeURIComponent(id)}`),
  runs: () => request<{ runs: Run[] }>("/api/runs?limit=15").then((r) => r.runs),
  resetRun: (id: string) => post<Run>(`/api/runs/${encodeURIComponent(id)}/reset`),
  farmState: (farmId: string) => request<Record<string, unknown>>(`/api/farms/${encodeURIComponent(farmId)}/state`),
};
