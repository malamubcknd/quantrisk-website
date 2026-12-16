import type {
  Kpi, Scenario, ScenarioOutput, ReverseStressResult, ReverseStressInput,
  ForecastPoint, MonteCarloResult, BoardBrief, PipelineHealth,
  QuarterlySeries, MonthlySeries,
  KpiId, MacroOverlays, ScenarioFormData,
  FeedbackPayload, BaseCaseLogEntry, UploadResult, PdfKpiCandidate,
} from './types';
import { User, Role, getAccessToken, getStoredUser, forceLogout, isTokenExpired } from './auth';

const USE_MOCK_API = false;
const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? 'http://127.0.0.1:8001';

async function apiFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAccessToken();
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(init?.headers ?? {}),
    },
  });
  if (res.status === 401) {
    void forceLogout('expired');
    throw new Error('Session expired — please sign in again.');
  }
  if (!res.ok) {
    const body = await res.text();
    throw new Error(`API ${path} → ${res.status}: ${body.slice(0, 200)}`);
  }
  if (res.status === 204) return undefined as unknown as T;
  return res.json() as Promise<T>;
}

export async function fetchKpis(period?: '2025FY' | '2026Q1'): Promise<Kpi[]> {
  if (USE_MOCK_API) {
    const { MOCK_KPIS } = await import('./mockData');
    return MOCK_KPIS;
  }
  return apiFetch<Kpi[]>(`/api/kpis${period ? `?period=${period}` : ''}`);
}

export async function fetchScenarios(): Promise<Scenario[]> {
  if (USE_MOCK_API) {
    const { MOCK_SCENARIOS } = await import('./mockData');
    return MOCK_SCENARIOS;
  }
  return apiFetch<Scenario[]>('/api/scenarios');
}

export async function fetchScenarioById(id: string): Promise<Scenario> {
  if (USE_MOCK_API) {
    const { MOCK_SCENARIOS } = await import('./mockData');
    const scenario = MOCK_SCENARIOS.find(s => s.id === id);
    if (!scenario) throw new Error('Scenario not found');
    return scenario;
  }
  return apiFetch<Scenario>(`/api/scenarios/${id}`);
}

export async function runScenario(id: string, severityMultiplier: number, macroOverlays: MacroOverlays): Promise<ScenarioOutput> {
  if (USE_MOCK_API) {
    const { mockRunScenario } = await import('./mockGenerators');
    return mockRunScenario(id, severityMultiplier, macroOverlays);
  }
  return apiFetch<ScenarioOutput>(`/api/scenarios/${id}/run`, {
    method: 'POST',
    body: JSON.stringify({ severityMultiplier, macroOverlays }),
  });
}

export async function reverseStress(input: ReverseStressInput): Promise<ReverseStressResult> {
  if (USE_MOCK_API) {
    const { mockReverseStress } = await import('./mockGenerators');
    return mockReverseStress(input);
  }
  return apiFetch<ReverseStressResult>('/api/reverse-stress', {
    method: 'POST',
    body: JSON.stringify(input),
  });
}

export async function fetchForecast(kpiId: KpiId, horizon: 7 | 30 | 90): Promise<ForecastPoint[]> {
  if (USE_MOCK_API) {
    const { MOCK_FORECAST } = await import('./mockData');
    return MOCK_FORECAST;
  }
  return apiFetch<ForecastPoint[]>(`/api/forecast/${kpiId}?horizon=${horizon}`);
}

export async function fetchMonteCarlo(): Promise<MonteCarloResult | null> {
  return null;
}

export async function generateBoardBrief(scenarioIds: string[]): Promise<BoardBrief> {
  if (USE_MOCK_API) {
    const { mockGenerateBoardBrief } = await import('./mockGenerators');
    return mockGenerateBoardBrief(scenarioIds);
  }
  return apiFetch<BoardBrief>('/api/briefs/generate', {
    method: 'POST',
    body: JSON.stringify({ scenarioIds }),
  });
}

export async function fetchBriefs(): Promise<BoardBrief[]> {
  if (USE_MOCK_API) {
    const { MOCK_BRIEFS } = await import('./mockData');
    return MOCK_BRIEFS;
  }
  return apiFetch<BoardBrief[]>('/api/briefs');
}

export async function fetchQuarterly(kpiId: KpiId): Promise<QuarterlySeries> {
  return apiFetch<QuarterlySeries>(`/api/quarterly/${kpiId}`);
}

export async function fetchMonthly(kpiId: KpiId, nMonths: number = 36): Promise<MonthlySeries> {
  return apiFetch<MonthlySeries>(`/api/monthly/${kpiId}?n_months=${nMonths}`);
}

export async function createScenario(data: ScenarioFormData): Promise<Scenario> {
  return apiFetch<Scenario>('/api/scenarios', {
    method: 'POST',
    body: JSON.stringify(data),
  });
}

export async function updateScenario(id: string, data: ScenarioFormData): Promise<Scenario> {
  return apiFetch<Scenario>(`/api/scenarios/${id}`, {
    method: 'PUT',
    body: JSON.stringify(data),
  });
}

export async function deleteScenario(id: string): Promise<void> {
  await apiFetch<void>(`/api/scenarios/${id}`, { method: 'DELETE' });
}

export async function fetchPipelineHealth(): Promise<PipelineHealth> {
  if (USE_MOCK_API) {
    const { MOCK_PIPELINE_HEALTH } = await import('./mockData');
    return MOCK_PIPELINE_HEALTH;
  }
  return apiFetch<PipelineHealth>('/api/health');
}

// ── Upload ─────────────────────────────────────────────────────────────────────

export async function uploadCsv(file: File): Promise<UploadResult> {
  const form = new FormData();
  form.append('file', file);
  const token = getAccessToken();
  const res = await fetch(`${API_BASE}/api/upload/csv`, {
    method: 'POST',
    body: form,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (res.status === 401) { void forceLogout('expired'); throw new Error('Session expired — please sign in again.'); }
  if (!res.ok) { const t = await res.text(); throw new Error(`Upload failed: ${t.slice(0, 200)}`); }
  return res.json();
}

export async function uploadPdf(file: File): Promise<UploadResult> {
  const form = new FormData();
  form.append('file', file);
  const token = getAccessToken();
  const res = await fetch(`${API_BASE}/api/upload/pdf`, {
    method: 'POST',
    body: form,
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (res.status === 401) { void forceLogout('expired'); throw new Error('Session expired — please sign in again.'); }
  if (!res.ok) { const t = await res.text(); throw new Error(`Upload failed: ${t.slice(0, 200)}`); }
  return res.json();
}

export async function applyPdfCandidates(filename: string, candidates: PdfKpiCandidate[]): Promise<UploadResult> {
  return apiFetch<UploadResult>('/api/upload/pdf/apply', {
    method: 'POST',
    body: JSON.stringify({ filename, candidates }),
  });
}

// ── Monte Carlo ────────────────────────────────────────────────────────────────

export async function runMonteCarlo(
  scenarioId: string,
  nSimulations = 1000,
  severityMultiplier = 1.0,
  uncertaintyPct = 0.20,
): Promise<MonteCarloResult> {
  return apiFetch<MonteCarloResult>('/api/monte-carlo', {
    method: 'POST',
    body: JSON.stringify({ scenarioId, nSimulations, severityMultiplier, uncertaintyPct }),
  });
}

// ── Retrain ────────────────────────────────────────────────────────────────────

export async function retrainModels(): Promise<{ success: boolean; stdout: string; stderr: string }> {
  return apiFetch('/api/retrain', { method: 'POST', body: '{}' });
}

// ── Feedback ───────────────────────────────────────────────────────────────────

export async function submitFeedback(payload: FeedbackPayload): Promise<void> {
  await apiFetch('/api/feedback', { method: 'POST', body: JSON.stringify(payload) });
}

export async function fetchFeedback(): Promise<FeedbackPayload[]> {
  return apiFetch('/api/feedback');
}

// ── Logs ───────────────────────────────────────────────────────────────────────

export async function fetchBaseCaseLogs(): Promise<BaseCaseLogEntry[]> {
  return apiFetch('/api/logs/base-case');
}

// ── "So what?" analyst view (generated once per article by the backend) ───────

export interface SoWhatAnalysis {
  what_happening: string;
  why_happening: string;
  why_it_matters_to_mtn: string;
  impact: 'positive' | 'negative' | 'neutral' | 'mixed';
  impact_reason: string;
  outlook: string;
  recommended_actions: string[];
  if_we_act: string;
  if_we_dont: string;
  confidence?: 'high' | 'medium' | 'low';
  generated_by?: string;   // "llm:<model>" or "rules"
}

// ── News Feed ──────────────────────────────────────────────────────────────────

export interface NewsArticle {
  id: string;
  /** Email digest status: next (goes out on the next run) | ready (queued) | pending_ai | held | null */
  emailStatus?: NewsEmailStatus | null;
  /** true when the email digest is holding this article back, waiting for the AI */
  emailPending?: boolean;
  /** true when a user put this article on hold (never emailed until released) */
  emailHeld?: boolean;
  url: string;
  title: string;
  summary?: string | null;  // AI Summary
  analysis?: SoWhatAnalysis | null;  // "So what?" analyst view (null for older articles)
  body?: string;
  sourceName: string | null;
  /** world cyber / tech / AI / telecom news with no Ghana angle (shown with a "Global" label) */
  isGlobal?: boolean;
  publishedAt: string | null;
  scrapedAt: string | null;
  category: string | null;
  subcategory: string | null;
  severity: number | null;
  confidence: number | null;
  mtnRelevance: number | null;
  alertTier: string | null;
  sentiment: string | null;
  impactGhsMin: number | null;
  impactGhsMid: number | null;
  impactGhsMax: number | null;
  entities: { orgs: string[]; money: string[]; locations: string[]; persons: string[] } | null;
  keywordHits?: Record<string, number>;
}

/** Articles PUBLISHED in a GMT period. `from` is inclusive, `to` is exclusive (naive UTC ISO strings). */
export interface PeriodCount {
  count: number;
  from: string;
  to: string;
}

export interface NewsSummary {
  articlesToday: number;
  totalArticles: number;
  topRiskCategory: string | null;
  categoryBreakdown: Record<string, number>;
  sourceBreakdown: Record<string, number>;
  /** today | yesterday | thisWeek | lastWeek | lastMonth | thisMonth */
  periodCounts?: Record<string, PeriodCount>;
}

export async function fetchNews(params: {
  category?: string;
  source?: string;
  keyword?: string;
  dateFrom?: string;
  dateTo?: string;
  limit?: number;
  offset?: number;
  /** ready | pending_ai | held — only articles with that email digest status */
  emailStatus?: NewsEmailFilter;
} = {}): Promise<NewsArticle[]> {
  const qs = new URLSearchParams();
  if (params.category) qs.set('category', params.category);
  if (params.source)   qs.set('source',   params.source);
  if (params.keyword)  qs.set('q', params.keyword);
  if (params.dateFrom) qs.set('date_from', params.dateFrom);
  if (params.dateTo)   qs.set('date_to', params.dateTo);
  if (params.limit)    qs.set('limit',    String(params.limit));
  if (params.offset)   qs.set('offset',   String(params.offset));
  if (params.emailStatus) qs.set('email_status', params.emailStatus);
  return apiFetch<NewsArticle[]>(`/api/news?${qs}`);
}

export type NewsEmailStatus = 'next' | 'ready' | 'pending_ai' | 'held';
export type NewsEmailFilter = 'ready' | 'pending_ai' | 'held';

export interface NewsEmailCounts {
  /** passes every rule, only waiting for the digest to send it */
  ready: number;
  /** of those, how many go out on the next digest run (top NEWS_TOP_N per category) */
  next: number;
  pendingAi: number;
  held: number;
}

export async function fetchNewsEmailCounts(): Promise<NewsEmailCounts> {
  return apiFetch<NewsEmailCounts>('/api/news/email-status/counts');
}

/** Hold (true) or release (false) an article from the email digest. */
export async function setNewsEmailHold(
  articleId: string,
  hold: boolean,
): Promise<{ articleId: string; held: boolean; heldBy: string | null; heldAt: string | null }> {
  return apiFetch(`/api/news/${encodeURIComponent(articleId)}/email-hold`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ hold }),
  });
}

export async function fetchNewsArticle(id: string): Promise<NewsArticle> {
  return apiFetch<NewsArticle>(`/api/news/${id}`);
}

export async function fetchNewsSummary(
  keyword?: string,
  dateFrom?: string,
  dateTo?: string,
): Promise<NewsSummary> {
  const qs = new URLSearchParams();
  if (keyword)  qs.set('q', keyword);
  if (dateFrom) qs.set('date_from', dateFrom);
  if (dateTo)   qs.set('date_to', dateTo);
  const query = qs.toString();
  return apiFetch<NewsSummary>(`/api/news/summary${query ? `?${query}` : ''}`);
}

export async function triggerScrape(): Promise<{ newArticles: number; status: string }> {
  return apiFetch('/api/news/scrape', { method: 'POST' });
}

// ── Alerts ─────────────────────────────────────────────────────────────────────

export interface NewsAlert {
  id: string;
  articleId: string;
  articleUrl: string | null; 
  summary?: string | null;  // AI Summary
  analysis?: SoWhatAnalysis | null;  // "So what?" analyst view (null for older articles)
  tier: 'Critical' | 'Warning' | 'Watch';
  category: string;
  subcategory: string | null;
  headline: string;
  sourceName: string | null;
  /** world cyber / tech / AI / telecom news with no Ghana angle (shown with a "Global" label) */
  isGlobal?: boolean;
  severity: number;
  impactGhsMid: number | null;
  mtnRelevance: number | null;
  acknowledged: boolean;
  acknowledgedAt: string | null;
  createdAt: string;
}

export interface AlertSummary {
  total_active: number;
  critical: number;
  warning: number;
  watch: number;
}

export async function fetchAlerts(params: {
  tier?: string;
  acknowledged?: boolean;
  limit?: number;
} = {}): Promise<NewsAlert[]> {
  const qs = new URLSearchParams();
  if (params.tier !== undefined)         qs.set('tier',         params.tier);
  if (params.acknowledged !== undefined) qs.set('acknowledged', String(params.acknowledged));
  if (params.limit !== undefined)        qs.set('limit',        String(params.limit));
  return apiFetch<NewsAlert[]>(`/api/alerts?${qs}`);
}

export async function fetchAlertSummary(): Promise<AlertSummary> {
  return apiFetch<AlertSummary>('/api/alerts/summary');
}

export async function acknowledgeAlert(alertId: string): Promise<NewsAlert> {
  return apiFetch<NewsAlert>(`/api/alerts/${alertId}/acknowledge`, { method: 'PATCH' });
}

// ── Ghana Economics (World Bank) ───────────────────────────────────────────────

export interface EconomicIndicator {
  latest: number | null;
  year: number | null;
  unit: string;
  description: string;
  history: { year: number; value: number }[];
  period?: string | null;
  source?: string;
  sourceUrl?: string;
  frequency?: 'Daily' | 'Monthly' | 'Quarterly' | 'Annual';
}

export interface GhanaEconomics {
  lastUpdated: string;
  source: string;
  country: string;
  indicators: {
    inflation:    EconomicIndicator;
    gdp_growth:   EconomicIndicator;
    fx_usd_ghs:   EconomicIndicator;
    unemployment: EconomicIndicator;
    debt_service:  EconomicIndicator;
    fdi_inflows:  EconomicIndicator;
  };
}

export interface EconomicsRiskContext {
  inflation_risk: 'Critical' | 'Warning' | 'Watch' | 'Normal' | 'Unavailable';
  growth_risk:    'Critical' | 'Warning' | 'Normal' | 'Unavailable';
  fx_risk:        'Critical' | 'Warning' | 'Watch' | 'Normal' | 'Unavailable';
  summary: string;
  raw: GhanaEconomics;
}

export async function fetchGhanaEconomics(refresh = false): Promise<GhanaEconomics> {
  return apiFetch<GhanaEconomics>(`/api/economics${refresh ? '?refresh=true' : ''}`);
}

export async function fetchEconomicsRiskContext(): Promise<EconomicsRiskContext> {
  return apiFetch<EconomicsRiskContext>('/api/economics/risk-context');
}

// ── Intelligence Briefing ──────────────────────────────────────────────────────

export interface IntelligenceTopArticle {
  title: string;
  source: string | null;
  url: string | null;
  tier: string | null;
  severity: number | null;
  sentiment: string | null;
  impact_ghs_mid: number | null;
  coverage_count?: number;
  sources?: string[];
}

export interface IntelligenceSection {
  category: string;
  label: string;
  icon: string;
  article_count: number;
  unique_event_count: number;
  critical_count: number;
  summary: string;
  movement: { current: number; previous: number; change: number; direction: 'up' | 'down' | 'flat' };
  top_articles: IntelligenceTopArticle[];
}

export interface IntelligenceSummary {
  generated_at: string;
  period: string;
  total_articles: number;
  relevant_articles: number;
  unique_events: number;
  source_count: number;
  executive_summary: string;
  recommended_actions: string[];
  category_movement: Record<string, { current: number; previous: number; change: number; direction: 'up' | 'down' | 'flat' }>;
  tier_counts: { Critical: number; Warning: number; Watch: number };
  overall_risk: string;
  risk_color: string;
  headline: {
    title: string;
    source: string | null;
    tier: string;
    severity: number | null;
    url: string | null;
  } | null;
  sections: IntelligenceSection[];
  used_llm: boolean;
}

export async function fetchIntelligenceSummary(): Promise<IntelligenceSummary> {
  return apiFetch<IntelligenceSummary>('/api/intelligence/summary');
}

// ── Current Logged-In User ─────────────────────────────────────────────────────

export async function fetchCurrentUser(): Promise<User | null> {
  const token = getAccessToken();
  // No token, or token past its expiry → not authenticated
  if (!token || isTokenExpired(token)) return null;

  const stored = getStoredUser();
  try {
    const res = await fetch(`${API_BASE}/api/auth/me`, {
      method: 'GET',
      headers: {
        'Content-Type': 'application/json',
        Authorization: `Bearer ${token}`,
      },
      cache: 'no-store',
    });

    // Backend rejected the token (expired / invalid / unknown user) → not authenticated
    if (res.status === 401 || res.status === 403 || res.status === 404) return null;

    if (res.ok) {
      const data = (await res.json()) as { email?: string; name?: string; role?: string };
      if (data.email) {
        return {
          id: data.email,
          email: data.email,
          name: data.name || data.email.split('@')[0] || 'User',
          role: (data.role as Role) || 'risk',
        };
      }
      return null;
    }
  } catch (error) {
    // Network error: backend unreachable. The token itself is still valid (checked above),
    // so keep the session alive using the cookie copy rather than logging the user out.
    console.error('Failed to fetch current user:', error);
  }

  if (stored?.email) {
    return {
      id: stored.email,
      email: stored.email,
      name: stored.name || stored.email.split('@')[0] || 'User',
      role: (stored.role as Role) || 'risk',
    };
  }
  return null;
}







// 
export interface TvSlideshowData {
  daysLimit: number;
  generatedAt: string;
  categories: Record<string, {
    news: Array<{
      id: string;
      title: string;
      summary: string;
      sourceName: string;
      publishedAt: string | null;
      severity: number;
      mtnRelevance: number;
      sentiment: string;
      subcategory: string;
    }>;
    alerts: Array<{
      id: string;
      headline: string;
      summary: string;
      tier: string;
      severity: number;
      impactGhsMid: number | null;
      sourceName: string;
      createdAt: string | null;
      subcategory: string;
    }>;
  }>;
}

type TvCategoryBucket = TvSlideshowData['categories'][string];

/**
 * Fetches compiled news & alerts segmented by categories for the office TV display.
 * Uses direct backend endpoint with fallback to existing authenticated news/alerts feeds.
 */
export async function fetchTvSlideshow(days: number = 10): Promise<TvSlideshowData> {
  const API_BASE = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api';
  
  let token = '';
  if (typeof window !== 'undefined') {
    token = localStorage.getItem('token') || 
            localStorage.getItem('auth_token') || 
            localStorage.getItem('quantrisk_token') || 
            sessionStorage.getItem('token') || '';
  }

  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
  };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }

  // 1. Attempt direct backend TV aggregation endpoint
  try {
    const res = await fetch(`${API_BASE}/tv/slideshow?days=${days}`, {
      method: 'GET',
      headers,
      credentials: 'include',
      cache: 'no-store'
    });

    if (res.ok) {
      return await res.json();
    }
  } catch {
    // If direct endpoint fails, seamlessly assemble from working feeds below
  }

  // 2. Direct fallback: Assemble from existing authenticated news & alert feeds
  const [allNews, allAlerts] = await Promise.all([
    fetchNews({ limit: 100 }).catch(() => []),
    fetchAlerts({ limit: 100 }).catch(() => [])
  ]);

  const cutoffTime = Date.now() - days * 24 * 60 * 60 * 1000;
  const categories: Record<string, TvCategoryBucket> = {
    Strategic:   { news: [], alerts: [] },
    Governance:  { news: [], alerts: [] },
    Financial:   { news: [], alerts: [] },
    Technology:  { news: [], alerts: [] },
    Operational: { news: [], alerts: [] },
    External:    { news: [], alerts: [] },
    Other:       { news: [], alerts: [] },
  };

  allNews.forEach((item: NewsArticle) => {
    const itemDate = new Date(item.publishedAt || item.scrapedAt || 0).getTime();
    if (itemDate >= cutoffTime || days >= 30) {
      const rawCat = item.category ? String(item.category).trim() : 'Other';
      const catKey = rawCat.charAt(0).toUpperCase() + rawCat.slice(1).toLowerCase();
      const targetCat = categories[catKey] ? catKey : 'Other';
      const bucket = categories[targetCat];

      if (bucket) {
        bucket.news.push({
          id: String(item.id || ''),
          title: item.title || 'Untitled Article',
          summary: item.summary || 'Summary not available',
          sourceName: item.sourceName || 'Unknown Source',
          publishedAt: item.publishedAt || item.scrapedAt || null,
          severity: Number(item.severity ?? 5.0),
          mtnRelevance: Number(item.mtnRelevance ?? 0.5),
          sentiment: item.sentiment || 'neutral',
          subcategory: item.subcategory || ''
        });
      }
    }
  });

  allAlerts.forEach((item: NewsAlert) => {
    const itemDate = new Date(item.createdAt || 0).getTime();
    if (itemDate >= cutoffTime || days >= 30) {
      const rawCat = item.category ? String(item.category).trim() : 'Other';
      const catKey = rawCat.charAt(0).toUpperCase() + rawCat.slice(1).toLowerCase();
      const targetCat = categories[catKey] ? catKey : 'Other';
      const bucket = categories[targetCat];

      if (bucket) {
        bucket.alerts.push({
          id: String(item.id || ''),
          headline: item.headline || 'Untitled Alert',
          summary: item.summary || item.headline || 'Alert details unavailable',
          tier: item.tier || 'Warning',
          severity: Number(item.severity ?? 5.0),
          impactGhsMid: item.impactGhsMid != null ? Number(item.impactGhsMid) : null,
          sourceName: item.sourceName || 'Unknown Source',
          createdAt: item.createdAt || null,
          subcategory: item.subcategory || ''
        });
      }
    }
  });

  // Keep only active categories
  const activeCategories: TvSlideshowData['categories'] = {};
  Object.entries(categories).forEach(([cat, content]) => {
    if (content && (content.news.length > 0 || content.alerts.length > 0)) {
      activeCategories[cat] = content;
    }
  });

  return {
    daysLimit: days,
    generatedAt: new Date().toISOString(),
    categories: activeCategories
  };
}