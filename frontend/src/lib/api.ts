import type { HostInfo, KeybrSummary, Layout, Report } from "./types";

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
