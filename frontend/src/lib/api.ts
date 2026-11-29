import type {
  ExportFile,
  ExportResult,
  HostInfo,
  KeybrSummary,
  Layout,
  ProposalItem,
  Report,
  Simulation,
  TypingData,
} from "./types";

async function get<T>(path: string): Promise<T> {
  const res = await fetch(path);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      detail = (await res.json()).detail ?? detail;
    } catch {
      /* Antwort war kein JSON */
    }
    throw new Error(`${path}: ${detail}`);
  }
  return res.json() as Promise<T>;
}

export const fetchHosts = () => get<HostInfo[]>("/api/hosts");
export const fetchLayout = (host: string) =>
  get<Layout>(`/api/layout?host=${encodeURIComponent(host)}`);
export const fetchKeybrSummary = () => get<KeybrSummary>("/api/keybr/summary");
export const fetchAnalysis = (host: string, mix: { de: number; en: number; shell: number }) =>
  get<Report>(
    `/api/analysis?host=${encodeURIComponent(host)}&de=${mix.de}&en=${mix.en}&shell=${mix.shell}`,
  );

export function fetchTyping(params: {
  layout: string;
  last: number | null;
  textTypes: string[];
  chars: string;
  bucket: string;
}) {
  const q = new URLSearchParams({
    layout: params.layout,
    bucket: params.bucket,
    chars: params.chars,
  });
  if (params.last) q.set("last", String(params.last));
  else q.set("last", "0");
  for (const t of params.textTypes) q.append("text_type", t);
  return get<TypingData>(`/api/typing?${q}`);
}

export const fetchProposals = (host: string) =>
  get<{ proposals: ProposalItem[]; errors: { file: string; error: string }[] }>(
    `/api/proposals?host=${encodeURIComponent(host)}`,
  );
export const fetchProposal = (id: string, host: string) =>
  get<Simulation>(`/api/proposals/${encodeURIComponent(id)}?host=${encodeURIComponent(host)}`);

export async function setProposalStatus(id: string, status: string) {
  const res = await fetch(`/api/proposals/${encodeURIComponent(id)}/status`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
  if (!res.ok) throw new Error(`Status setzen fehlgeschlagen: ${res.statusText}`);
  return res.json();
}

export async function fetchExportPreview(host: string, bump: string | null) {
  const q = new URLSearchParams({ host });
  if (bump) q.set("bump", bump);
  const res = await fetch(`/api/export/preview?${q}`);
  if (res.status === 422) return { error: (await res.json()).detail as string };
  if (!res.ok) throw new Error(res.statusText);
  return (await res.json()) as ExportResult;
}

export async function runExport(host: string, bump: string | null) {
  const res = await fetch(`/api/export?host=${encodeURIComponent(host)}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ bump }),
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.detail ?? res.statusText);
  return data as ExportResult;
}

export const fetchExportFiles = () => get<ExportFile[]>("/api/export/files");
