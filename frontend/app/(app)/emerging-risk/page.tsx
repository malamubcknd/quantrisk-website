"use client";

import React, { useCallback, useEffect, useState } from 'react';
import {
  Radar, RefreshCw, AlertTriangle, ExternalLink, CalendarDays, X, Search, Siren,
  FileDown, ListChecks, Lightbulb, ShieldAlert, FileText, BookOpen, ChevronDown, ChevronUp, Sheet, Newspaper,
} from 'lucide-react';
import { SkeletonBlock } from '@/components/ui/SkeletonBlock';
import {
  fetchEmergingRiskReport, fetchEmergingRiskStatus, fetchEmergingRiskNewsletters,
  startEmergingRiskScan, downloadEmergingRiskNewsletter, downloadEmergingRiskExcel,
  EmergingRiskReport, EmergingRiskStatus, EmergingRiskNewsletter, EmergingRiskArticle,
  RiskAreaRow, SignalTrend, ImplicationType,
} from '@/lib/emergingRisk';

// ── Display helpers ──────────────────────────────────────────────────────────

const RATING_STYLE: Record<string, string> = {
  critical: 'bg-red-700/30 border-red-500/50 text-red-200',
  high:     'bg-red-500/15 border-red-400/40 text-red-300',
  medium:   'bg-amber-400/15 border-amber-400/40 text-amber-300',
  low:      'bg-green-500/15 border-green-400/40 text-green-300',
};

const TREND_STYLE: Record<SignalTrend, { symbol: string; label: string; cls: string }> = {
  upward:    { symbol: '↑', label: 'Upward',    cls: 'text-red-400' },
  no_change: { symbol: '⇔', label: 'No change', cls: 'text-slate-300' },
  downward:  { symbol: '↓', label: 'Downward',  cls: 'text-green-400' },
  new:       { symbol: '●', label: 'New',       cls: 'text-mtn-yellow' },
};

const IMPLICATION_STYLE: Record<ImplicationType, string> = {
  revenue:      'text-amber-300 bg-amber-400/10 border-amber-400/25',
  operational:  'text-blue-300 bg-blue-400/10 border-blue-400/25',
  regulatory:   'text-purple-300 bg-purple-400/10 border-purple-400/25',
  reputational: 'text-pink-300 bg-pink-400/10 border-pink-400/25',
  customer:     'text-teal-300 bg-teal-400/10 border-teal-400/25',
  security:     'text-red-300 bg-red-400/10 border-red-400/25',
};

function fmtDate(iso: string | null): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
}

function fmtDateTime(iso: string | null): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleString('en-GB', { day: '2-digit', month: 'short', hour: '2-digit', minute: '2-digit' });
}

function RatingChip({ rating }: { rating: string }) {
  const cls = RATING_STYLE[rating.toLowerCase()] ?? 'bg-white/5 border-white/10 text-on-surface-variant';
  return <span className={`inline-block px-2 py-0.5 rounded-full border text-[11px] font-mono font-bold ${cls}`}>{rating}</span>;
}

function TrendCell({ trend }: { trend: SignalTrend }) {
  const t = TREND_STYLE[trend];
  return (
    <span className={`inline-flex items-center gap-1.5 font-mono text-xs font-bold ${t.cls}`}>
      <span className="text-sm leading-none">{t.symbol}</span>{t.label}
    </span>
  );
}

function RiskBadge({ label }: { label: string }) {
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-mono font-bold bg-mtn-yellow text-black">
      {label}
    </span>
  );
}

function TriggerFlag() {
  return (
    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-mono font-bold border border-red-400/40 bg-red-500/15 text-red-300">
      <Siren className="w-3 h-3" /> Trigger event
    </span>
  );
}

// ── Summary table ────────────────────────────────────────────────────────────

function RiskSummaryTable({
  rows, activeId, onSelect, legend,
}: {
  rows: RiskAreaRow[];
  activeId: string | null;
  onSelect: (id: string | null) => void;
  legend: Record<string, string>;
}) {
  return (
    <div className="rounded-xl border overflow-hidden" style={{ background: 'rgba(255,255,255,0.02)', borderColor: 'rgba(255,255,255,0.07)' }}>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-[10px] font-mono uppercase tracking-wider text-mtn-yellow bg-black/40">
              <th className="text-left px-3 py-2.5">ID</th>
              <th className="text-left px-3 py-2.5">Emerging risk area</th>
              <th className="text-left px-3 py-2.5">Baseline rating</th>
              <th className="text-left px-3 py-2.5">Baseline velocity</th>
              <th className="text-left px-3 py-2.5">News signal</th>
              <th className="text-left px-3 py-2.5">Suggested velocity</th>
              <th className="text-right px-3 py-2.5">Articles</th>
              <th className="text-right px-3 py-2.5">Triggers</th>
            </tr>
          </thead>
          <tbody>
            {rows.map(r => {
              const active = activeId === r.id;
              const differs = r.suggested_velocity && r.suggested_velocity !== r.baseline_velocity;
              return (
                <tr
                  key={r.id}
                  onClick={() => onSelect(active ? null : r.id)}
                  title={`${r.key_concerns}\nClick to ${active ? 'show all areas' : 'filter to this area'}`}
                  className={`border-t cursor-pointer transition-colors ${active ? 'bg-mtn-yellow/[0.07]' : 'hover:bg-white/[0.03]'}`}
                  style={{ borderColor: 'rgba(255,255,255,0.05)' }}
                >
                  <td className={`px-3 py-2.5 font-mono font-bold ${r.trigger_count ? 'border-l-2 border-red-400' : 'border-l-2 border-transparent'}`}>{r.id}</td>
                  <td className="px-3 py-2.5">
                    <p className="font-semibold text-on-surface">{r.short_label}</p>
                    <p className="text-[11px] text-on-surface-variant">{r.name}</p>
                  </td>
                  <td className="px-3 py-2.5"><RatingChip rating={r.baseline_rating} /></td>
                  <td className="px-3 py-2.5 text-on-surface-variant">{r.baseline_velocity}</td>
                  <td className="px-3 py-2.5"><TrendCell trend={r.signal_trend} /></td>
                  <td className={`px-3 py-2.5 ${differs ? 'font-bold text-mtn-yellow' : 'text-on-surface-variant'}`}
                    title={differs ? 'News suggests a different velocity than the baseline — for the risk team to review' : undefined}>
                    {r.suggested_velocity ?? '—'}
                  </td>
                  <td className="px-3 py-2.5 text-right font-mono">
                    {r.article_count}<span className="text-[10px] text-on-surface-variant ml-1">(prev {r.previous_article_count})</span>
                  </td>
                  <td className={`px-3 py-2.5 text-right font-mono ${r.trigger_count ? 'text-red-300 font-bold' : 'text-on-surface-variant'}`}>{r.trigger_count}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <div className="px-3 py-2 border-t text-[10px] font-mono text-on-surface-variant flex flex-wrap gap-x-4 gap-y-1"
        style={{ borderColor: 'rgba(255,255,255,0.05)' }}>
        <span>Signal: <b className="text-red-400">↑</b> upward · <b className="text-slate-300">⇔</b> no change · <b className="text-green-400">↓</b> downward · <b className="text-mtn-yellow">●</b> new (vs previous period)</span>
        {Object.entries(legend).map(([k, v]) => <span key={k}>{k} = {v}</span>)}
        <span>Baseline ratings come from the risk register and are never changed automatically.</span>
      </div>
    </div>
  );
}

// ── Article card ─────────────────────────────────────────────────────────────

function ArticleCard({ article }: { article: EmergingRiskArticle }) {
  return (
    <div
      className="rounded-xl border p-4 space-y-3"
      style={{
        background: 'rgba(255,255,255,0.02)',
        borderColor: article.isTriggerEvent ? 'rgba(248,113,113,0.35)' : 'rgba(255,255,255,0.07)',
        borderLeft: `3px solid ${article.isTriggerEvent ? '#f87171' : '#FFCC00'}`,
      }}
    >
      <div className="flex flex-wrap items-center gap-2">
        {article.isTriggerEvent && <TriggerFlag />}
        <RiskBadge label={article.riskLabel} />
        <span className="px-2 py-0.5 rounded-full text-[10px] font-mono border border-white/10 text-on-surface-variant">
          Relevance {article.relevance}
        </span>
        {article.newsletterId && (
          <span className="px-2 py-0.5 rounded-full text-[10px] font-mono border border-white/10 text-on-surface-variant"
            title="Already included in a newsletter issue">
            In newsletter
          </span>
        )}
      </div>

      <div>
        <a href={article.url} target="_blank" rel="noopener noreferrer"
          className="group inline-flex items-start gap-1.5 text-sm font-semibold text-on-surface hover:text-mtn-yellow">
          <span>{article.title}</span>
          <ExternalLink className="w-3.5 h-3.5 mt-0.5 shrink-0 opacity-50 group-hover:opacity-100" />
        </a>
        <p className="text-xs text-on-surface-variant mt-1">{article.source ?? 'Unknown source'} · {fmtDate(article.publishedAt)}</p>
        {article.isTriggerEvent && article.trigger && (
          <p className="text-xs text-red-300 mt-1"><b>Trigger:</b> {article.trigger}</p>
        )}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <div className="space-y-1">
          <p className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant">Summary</p>
          <p className="text-xs text-on-surface leading-relaxed">{article.summary}</p>
        </div>
        <div className="space-y-1">
          <p className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant flex items-center gap-1">
            <ShieldAlert className="w-3 h-3" /> Risk scenario for MTN Ghana
          </p>
          <p className="text-xs text-on-surface leading-relaxed">{article.scenario}</p>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-3">
        <div className="space-y-1.5">
          <p className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant flex items-center gap-1">
            <Lightbulb className="w-3 h-3" /> Implications
          </p>
          {article.implications.map((imp, i) => (
            <div key={i} className="flex items-start gap-2 text-xs">
              <span className={`shrink-0 px-1.5 py-0.5 rounded border font-mono text-[10px] uppercase ${IMPLICATION_STYLE[imp.type] ?? ''}`}>
                {imp.type}
              </span>
              <span className="text-on-surface leading-relaxed">{imp.text}</span>
            </div>
          ))}
        </div>
        <div className="space-y-1.5">
          <p className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant flex items-center gap-1">
            <ListChecks className="w-3 h-3" /> Recommended actions
          </p>
          <ol className="space-y-1 text-xs text-on-surface leading-relaxed list-decimal pl-4">
            {article.actions.map((a, i) => <li key={i}>{a}</li>)}
          </ol>
        </div>
      </div>

      {article.alsoReportedBy.length > 0 && (
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 pt-2 border-t border-white/5 text-[11px]">
          <span className="flex items-center gap-1 font-mono text-on-surface-variant">
            <Newspaper className="w-3 h-3" /> Also reported by ({article.alsoReportedBy.length}):
          </span>
          {article.alsoReportedBy.map((o, i) => (
            <a key={i} href={o.url} target="_blank" rel="noopener noreferrer" title={o.title}
              className="text-blue-300 hover:text-mtn-yellow hover:underline">
              {o.source || 'link'}
            </a>
          ))}
        </div>
      )}
    </div>
  );
}

function KeyTermsPanel({ terms }: { terms: { term: string; definition: string }[] }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-xl border" style={{ background: 'rgba(255,255,255,0.02)', borderColor: 'rgba(255,255,255,0.07)' }}>
      <button onClick={() => setOpen(v => !v)} className="w-full flex items-center justify-between gap-2 px-4 py-3 text-left">
        <span className="flex items-center gap-2 text-sm font-semibold text-on-surface">
          <BookOpen className="w-4 h-4 text-mtn-yellow" /> Key terms — how to read this page
          <span className="text-[11px] font-normal text-on-surface-variant">ER codes, baseline rating, velocity, signal trend, trigger events…</span>
        </span>
        {open ? <ChevronUp className="w-4 h-4 text-on-surface-variant" /> : <ChevronDown className="w-4 h-4 text-on-surface-variant" />}
      </button>
      {open && (
        <dl className="grid grid-cols-1 md:grid-cols-2 gap-x-6 gap-y-3 px-4 pb-4">
          {terms.map(t => (
            <div key={t.term}>
              <dt className="text-xs font-bold text-mtn-yellow">{t.term}</dt>
              <dd className="text-xs text-on-surface-variant leading-relaxed">{t.definition}</dd>
            </div>
          ))}
        </dl>
      )}
    </div>
  );
}

// ── Page ─────────────────────────────────────────────────────────────────────

const EMPTY_DATES = { dateFrom: '', dateTo: '' };

export default function EmergingRiskPage() {
  const [report, setReport] = useState<EmergingRiskReport | null>(null);
  const [status, setStatus] = useState<EmergingRiskStatus | null>(null);
  const [newsletters, setNewsletters] = useState<EmergingRiskNewsletter[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [riskId, setRiskId] = useState<string | null>(null);
  const [triggersOnly, setTriggersOnly] = useState(false);
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [dates, setDates] = useState(EMPTY_DATES);
  const [scanning, setScanning] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const load = useCallback(async (area: string | null, trig: boolean, applied = EMPTY_DATES) => {
    setLoading(true);
    setError(null);
    try {
      const [rep, st, letters] = await Promise.all([
        fetchEmergingRiskReport({
          riskId: area, triggersOnly: trig,
          dateFrom: applied.dateFrom || undefined, dateTo: applied.dateTo || undefined,
        }),
        fetchEmergingRiskStatus().catch(() => null),
        fetchEmergingRiskNewsletters().catch(() => []),
      ]);
      setReport(rep);
      setStatus(st);
      setNewsletters(letters);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => void load(null, false), 0);
    return () => window.clearTimeout(timer);
  }, [load]);

  function selectArea(id: string | null) {
    setRiskId(id);
    void load(id, triggersOnly, dates);
  }

  function toggleTriggers() {
    const next = !triggersOnly;
    setTriggersOnly(next);
    void load(riskId, next, dates);
  }

  function applyDates() {
    const next = { dateFrom, dateTo };
    setDates(next);
    void load(riskId, triggersOnly, next);
  }

  function clearDates() {
    setDateFrom('');
    setDateTo('');
    setDates(EMPTY_DATES);
    void load(riskId, triggersOnly, EMPTY_DATES);
  }

  async function handleScan() {
    setScanning(true);
    try {
      const res = await startEmergingRiskScan();
      setNotice(res.message);
      window.setTimeout(() => void load(riskId, triggersOnly, dates), 15000);
    } catch (e) {
      setNotice(`Scan failed to start: ${e instanceof Error ? e.message : e}`);
    } finally {
      setScanning(false);
    }
  }

  async function handleExcel() {
    try {
      setNotice('Preparing the Excel file…');
      await downloadEmergingRiskExcel();
      setNotice(null);
    } catch (e) {
      setNotice(`Excel download failed: ${e instanceof Error ? e.message : e}`);
    }
  }

  async function handleDownload(item: EmergingRiskNewsletter) {
    try {
      await downloadEmergingRiskNewsletter(item);
    } catch (e) {
      setNotice(`Download failed: ${e instanceof Error ? e.message : e}`);
    }
  }

  const filtered = Boolean(riskId || triggersOnly || dates.dateFrom || dates.dateTo);

  return (
    <div className="space-y-6 animate-in fade-in duration-500">
      {/* Header */}
      <div className="flex flex-wrap justify-between items-end gap-4">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-mtn-yellow/10 border border-mtn-yellow/25 flex items-center justify-center">
            <Radar className="w-5 h-5 text-mtn-yellow" />
          </div>
          <div>
            <h1 className="text-3xl font-hero font-bold text-on-surface">Emerging Risk</h1>
            <p className="text-on-surface-variant mt-0.5">
              News signals against MTN Ghana&apos;s 8 emerging risk areas · Google News, AI-labelled
            </p>
          </div>
        </div>
        <div className="flex items-center gap-3">
          {status?.lastScan && (
            <span className="text-[11px] font-mono text-on-surface-variant text-right">
              Last scan {fmtDateTime(status.lastScan.finishedAt ?? status.lastScan.startedAt)} · {status.lastScan.status}
              <br />{status.waitingForNextIssue} article(s) waiting for the next newsletter
            </span>
          )}
          <button
            onClick={handleExcel}
            title="Excel copy of all Emerging Risk data: current status, every article, newsletters, trend history, scan runs and the risk register"
            className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border border-white/10 text-on-surface-variant hover:text-on-surface hover:border-white/20 transition-all"
          >
            <Sheet className="w-4 h-4" /> Download Excel
          </button>
          <button
            onClick={handleScan}
            disabled={scanning || status?.scanRunning}
            className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border transition-all duration-150 disabled:opacity-50"
            style={{ background: 'rgba(255,208,0,0.08)', borderColor: 'rgba(255,208,0,0.2)', color: '#FFD000' }}
          >
            <RefreshCw className={`w-4 h-4 ${scanning || status?.scanRunning ? 'animate-spin' : ''}`} />
            {status?.scanRunning ? 'Scanning…' : 'Scan now'}
          </button>
        </div>
      </div>

      {notice && (
        <div className="flex items-center justify-between gap-2 p-3 rounded-xl border border-mtn-yellow/20 bg-mtn-yellow/5 text-xs text-on-surface">
          <span>{notice}</span>
          <button onClick={() => setNotice(null)} className="text-on-surface-variant hover:text-on-surface"><X className="w-4 h-4" /></button>
        </div>
      )}

      {status?.lastScan?.error && (
        <div className="flex items-center gap-2 p-3 rounded-xl border border-amber-400/25 bg-amber-400/5 text-amber-200 text-xs">
          <AlertTriangle className="w-4 h-4 shrink-0" /> Last scan: {status.lastScan.error}
        </div>
      )}

      {error && (
        <div className="flex items-center gap-2 p-4 rounded-xl border border-red-400/20 bg-red-400/5 text-red-400 text-sm">
          <AlertTriangle className="w-4 h-4 shrink-0" /> {error}
        </div>
      )}

      {loading && !report ? (
        <div className="space-y-3">
          <SkeletonBlock className="h-64" />
          {Array.from({ length: 3 }).map((_, i) => <SkeletonBlock key={i} className="h-40" />)}
        </div>
      ) : report && (
        <>
          {/* Summary table */}
          <div className="space-y-2">
            <p className="text-[10px] font-mono uppercase tracking-wider text-on-surface-variant">
              Risk areas · {report.period.label} · {report.articleCount} article(s) · {report.triggerCount} trigger event(s)
            </p>
            <RiskSummaryTable rows={report.dashboard} activeId={riskId} onSelect={selectArea} legend={report.velocityLegend} />
          </div>

          {report.keyTerms?.length > 0 && <KeyTermsPanel terms={report.keyTerms} />}

          {/* Executive summary */}
          <div className="rounded-xl border-l-4 border-mtn-yellow p-4 bg-mtn-yellow/[0.04]">
            <p className="text-[10px] font-mono uppercase tracking-widest text-mtn-yellow mb-1">What moved this period</p>
            <p className="text-sm text-on-surface leading-relaxed">{report.executiveSummary}</p>
          </div>

          {/* Filters */}
          <div className="rounded-xl border border-white/7 bg-white/[0.02] p-4 space-y-3">
            <div className="flex flex-wrap gap-2">
              <button
                onClick={() => selectArea(null)}
                className={`px-3 py-1.5 rounded-full text-xs font-mono border transition-all ${
                  riskId == null ? 'bg-mtn-yellow/15 border-mtn-yellow/30 text-mtn-yellow' : 'border-white/10 text-on-surface-variant hover:border-white/20'
                }`}
              >
                All risk areas
              </button>
              {report.dashboard.map(r => (
                <button
                  key={r.id}
                  onClick={() => selectArea(r.id)}
                  title={r.name}
                  className={`px-3 py-1.5 rounded-full text-xs font-mono border transition-all ${
                    riskId === r.id ? 'bg-mtn-yellow/15 border-mtn-yellow/30 text-mtn-yellow' : 'border-white/10 text-on-surface-variant hover:border-white/20'
                  }`}
                >
                  {r.id} · {r.short_label}{r.article_count ? ` (${r.article_count})` : ''}
                </button>
              ))}
            </div>
            <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
              <button
                onClick={toggleTriggers}
                aria-pressed={triggersOnly}
                className={`flex items-center gap-1.5 px-3 py-2 rounded-lg text-xs font-mono border transition-all ${
                  triggersOnly ? 'bg-red-500/15 border-red-400/40 text-red-300' : 'border-white/10 text-on-surface-variant hover:border-white/20'
                }`}
              >
                <Siren className="w-3.5 h-3.5" /> Trigger events only
              </button>
              <label className="space-y-1.5">
                <span className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant">From date</span>
                <span className="flex items-center gap-2 rounded-lg border border-white/10 bg-black/20 px-3">
                  <CalendarDays className="h-4 w-4 text-on-surface-variant" />
                  <input type="date" value={dateFrom} max={dateTo || undefined} onChange={e => setDateFrom(e.target.value)}
                    className="bg-transparent py-2 text-xs text-on-surface [color-scheme:dark] focus:outline-none" />
                </span>
              </label>
              <label className="space-y-1.5">
                <span className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant">To date</span>
                <span className="flex items-center gap-2 rounded-lg border border-white/10 bg-black/20 px-3">
                  <CalendarDays className="h-4 w-4 text-on-surface-variant" />
                  <input type="date" value={dateTo} min={dateFrom || undefined} onChange={e => setDateTo(e.target.value)}
                    className="bg-transparent py-2 text-xs text-on-surface [color-scheme:dark] focus:outline-none" />
                </span>
              </label>
              <div className="flex gap-2">
                <button onClick={applyDates} className="flex items-center gap-2 rounded-lg bg-mtn-yellow px-4 py-2 text-xs font-bold text-black transition hover:bg-mtn-yellow-bright">
                  <Search className="h-3.5 w-3.5" /> Apply dates
                </button>
                {(dates.dateFrom || dates.dateTo) && (
                  <button onClick={clearDates} title="Back to the default period" className="rounded-lg border border-white/10 px-3 py-2 text-on-surface-variant hover:text-on-surface">
                    <X className="h-4 w-4" />
                  </button>
                )}
              </div>
            </div>
            <p className="text-[10px] font-mono text-on-surface-variant">
              Default period: last {report.settings.lookback_days} days. Only articles scoring at least {report.settings.relevance_threshold}/100
              against a risk area are kept — every article shown has a risk label.
            </p>
          </div>

          {/* Articles grouped by risk area */}
          {loading ? (
            <div className="space-y-3">{Array.from({ length: 3 }).map((_, i) => <SkeletonBlock key={i} className="h-40" />)}</div>
          ) : report.groups.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-16 text-on-surface-variant gap-3">
              <Radar className="w-10 h-10 opacity-30" />
              <p className="text-sm text-center">
                {filtered
                  ? 'No emerging-risk signals match these filters.'
                  : 'No significant emerging-risk signals in this period. The scan runs automatically, or click “Scan now”.'}
              </p>
            </div>
          ) : (
            <div className="space-y-6">
              {report.groups.map(g => (
                <section key={g.area.id} className="space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl px-4 py-3 bg-black/40 border-b-2 border-mtn-yellow">
                    <div>
                      <p className="text-base font-bold text-on-surface">{g.area.id} · {g.area.name}</p>
                      <p className="text-[11px] text-on-surface-variant">Key concerns: {g.area.key_concerns}</p>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <RatingChip rating={g.area.baseline_rating} />
                      <span className="px-2 py-0.5 rounded-full border border-white/10 font-mono text-on-surface-variant">Velocity {g.area.baseline_velocity}</span>
                      <TrendCell trend={g.area.signal_trend} />
                      <span className="font-mono text-on-surface-variant">{g.articles.length} shown</span>
                    </div>
                  </div>
                  {g.articles.map(a => <ArticleCard key={a.id} article={a} />)}
                </section>
              ))}
            </div>
          )}

          {/* Newsletters */}
          <div className="rounded-xl border p-4 space-y-3" style={{ background: 'rgba(255,255,255,0.02)', borderColor: 'rgba(255,255,255,0.07)' }}>
            <div className="flex items-center gap-2">
              <FileText className="w-4 h-4 text-mtn-yellow" />
              <p className="text-sm font-semibold text-on-surface">Newsletter issues (PDF)</p>
            </div>
            {newsletters.length === 0 ? (
              <p className="text-xs text-on-surface-variant">No issues yet.</p>
            ) : (
              <div className="divide-y divide-white/5">
                {newsletters.map(n => (
                  <div key={n.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                    <div className="text-xs">
                      <span className="font-bold text-on-surface">Issue {n.issue}</span>
                      <span className="text-on-surface-variant"> · {fmtDate(n.createdAt)} · {n.articleCount} article(s) · {n.triggerCount} trigger event(s)</span>
                    </div>
                    <button
                      onClick={() => handleDownload(n)}
                      disabled={!n.fileAvailable}
                      title={n.fileAvailable ? n.fileName : 'The PDF file is no longer on the server'}
                      className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border border-mtn-yellow/30 text-mtn-yellow hover:bg-mtn-yellow/10 disabled:opacity-40"
                    >
                      <FileDown className="w-3.5 h-3.5" /> Download
                    </button>
                  </div>
                ))}
              </div>
            )}
            <p className="text-[10px] font-mono text-on-surface-variant">
              New issues are created from the backend folder with <code className="text-on-surface">python -m app.scripts.run_emerging_risk newsletter</code>
              {' '}(add <code className="text-on-surface">--preview</code> to check it first). Each issue only includes articles not in an earlier issue.
            </p>
          </div>
        </>
      )}
    </div>
  );
}
