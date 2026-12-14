// Emerging Risk API client (separate from lib/api.ts, which is left unchanged).
import { getAccessToken, forceLogout } from './auth';

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? 'http://127.0.0.1:8001';

export type SignalTrend = 'upward' | 'no_change' | 'downward' | 'new';
export type ImplicationType = 'revenue' | 'operational' | 'regulatory' | 'reputational' | 'customer' | 'security';

export interface RiskAreaRow {
  id: string;
  name: string;
  short_label: string;
  key_concerns: string;
  baseline_rating: string;
  baseline_velocity: string;
  baseline_trend: SignalTrend;
  article_count: number;
  trigger_count: number;
  previous_article_count: number;
  previous_trigger_count: number;
  signal_trend: SignalTrend;
  signal_symbol: string;
  signal_label: string;
  suggested_velocity: string | null;
}

export interface EmergingRiskArticle {
  id: string;
  url: string;
  title: string;
  source: string | null;
  publishedAt: string | null;
  scannedAt: string | null;
  riskId: string;
  riskLabel: string;
  riskName: string;
  relevance: number;
  summary: string;
  scenario: string;
  implications: { type: ImplicationType; text: string }[];
  actions: string[];
  isTriggerEvent: boolean;
  triggerId: string | null;
  trigger: string | null;
  newsletterId: string | null;
  duplicateOf: string | null;
  /** Same story reported by other outlets (grouped here so it is not repeated) */
  alsoReportedBy: { source: string | null; title: string; url: string; publishedAt: string | null }[];
}

export interface EmergingRiskReport {
  period: { from: string; to: string; label: string };
  settings: { lookback_days: number; relevance_threshold: number };
  velocityLegend: Record<string, string>;
  trendLegend: Record<SignalTrend, { symbol: string; label: string }>;
  dashboard: RiskAreaRow[];
  groups: { area: RiskAreaRow; badge: string; articles: EmergingRiskArticle[] }[];
  triggerEvents: EmergingRiskArticle[];
  articleCount: number;
  triggerCount: number;
  executiveSummary: string;
  keyTerms: { term: string; definition: string }[];
}

export interface EmergingRiskStatus {
  lastScan: {
    startedAt: string | null;
    finishedAt: string | null;
    status: string;
    source: string | null;
    error: string | null;
    counts: Record<string, number>;
  } | null;
  lastNewsletter: { id: string; issue: number; createdAt: string | null; articleCount: number; triggerCount: number } | null;
  waitingForNextIssue: number;
  scanRunning: boolean;
}

export interface EmergingRiskNewsletter {
  id: string;
  issue: number;
  createdAt: string | null;
  periodFrom: string | null;
  periodTo: string | null;
  articleCount: number;
  triggerCount: number;
  fileName: string;
  fileAvailable: boolean;
}

async function readError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    return typeof data?.detail === 'string' ? data.detail : `HTTP ${res.status}`;
  } catch {
    return `HTTP ${res.status}`;
  }
}

async function erFetch(path: string, init?: RequestInit): Promise<Response> {
  const token = getAccessToken();
  const res = await fetch(`${API_BASE}/api/emerging-risk${path}`, {
    ...init,
    headers: {
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (res.status === 401) {
    void forceLogout('expired');
    throw new Error('Session expired — please sign in again.');
  }
  if (!res.ok) throw new Error(await readError(res));
  return res;
}

export async function fetchEmergingRiskReport(params: {
  riskId?: string | null;
  triggersOnly?: boolean;
  dateFrom?: string;
  dateTo?: string;
} = {}): Promise<EmergingRiskReport> {
  const qs = new URLSearchParams();
  if (params.riskId) qs.set('risk_id', params.riskId);
  if (params.triggersOnly) qs.set('triggers_only', 'true');
  if (params.dateFrom) qs.set('date_from', params.dateFrom);
  if (params.dateTo) qs.set('date_to', params.dateTo);
  const query = qs.toString();
  return (await erFetch(`/report${query ? `?${query}` : ''}`)).json();
}

export async function fetchEmergingRiskStatus(): Promise<EmergingRiskStatus> {
  return (await erFetch('/status')).json();
}

export async function startEmergingRiskScan(): Promise<{ started: boolean; message: string }> {
  return (await erFetch('/scan', { method: 'POST' })).json();
}

export async function fetchEmergingRiskNewsletters(): Promise<EmergingRiskNewsletter[]> {
  return (await erFetch('/newsletters')).json();
}

function saveBlob(blob: Blob, fileName: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = fileName;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/** Excel copy of all Emerging Risk data (current + historic). */
export async function downloadEmergingRiskExcel(): Promise<void> {
  const res = await erFetch('/export.xlsx');
  const match = /filename="([^"]+)"/.exec(res.headers.get('Content-Disposition') ?? '');
  saveBlob(await res.blob(), match?.[1] ?? 'Emerging_Risk_Database.xlsx');
}

export async function downloadEmergingRiskNewsletter(item: EmergingRiskNewsletter): Promise<void> {
  const res = await erFetch(`/newsletters/${encodeURIComponent(item.id)}/pdf`);
  saveBlob(await res.blob(), item.fileName || `Emerging_Risks_issue_${item.issue}.pdf`);
}
