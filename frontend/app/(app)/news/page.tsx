"use client";

import React, { useEffect, useState, useCallback, useMemo } from 'react';
import {
  fetchNews, fetchNewsSummary, fetchNewsEmailCounts, setNewsEmailHold, triggerScrape,
  NewsArticle, NewsSummary, PeriodCount, NewsEmailCounts, NewsEmailFilter, NewsEmailStatus,
} from '@/lib/api';
import { SkeletonBlock } from '@/components/ui/SkeletonBlock';
import { SoWhatPanel } from '@/components/analysis/SoWhatPanel';
import {
  Newspaper, RefreshCw, AlertTriangle, TrendingUp, Tag,
  ChevronDown, ChevronUp, ExternalLink, Brain, Shield, Wifi,
  Globe, Search, CalendarDays, X, Cpu, Briefcase, Hourglass, Send, PauseCircle, PlayCircle
} from 'lucide-react';

const HelpIcon = ({ className }: { className?: string }) => (
  <svg 
    xmlns="http://www.w3.org/2000/svg" 
    viewBox="0 0 24 24" 
    fill="none" 
    stroke="currentColor" 
    strokeWidth="2" 
    strokeLinecap="round" 
    strokeLinejoin="round" 
    className={className}
  >
    <circle cx="12" cy="12" r="10" />
    <path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3" />
    <line x1="12" y1="17" x2="12.01" y2="17" />
  </svg>
);

// ── Helpers & Constants ──────────────────────────────────────────────────────

const CATEGORY_META: Record<string, { label: string; color: string; bg: string; icon: React.ReactNode }> = {
  strategic:    { label: 'Strategic',    color: 'text-red-400',    bg: 'bg-red-400/10 border-red-400/20',       icon: <Shield    className="w-3.5 h-3.5" /> },
  governance:   { label: 'Governance',   color: 'text-slate-400',  bg: 'bg-slate-400/10 border-slate-400/20',   icon: <Briefcase className="w-3.5 h-3.5" /> },
  financial:    { label: 'Financial',    color: 'text-yellow-400', bg: 'bg-yellow-400/10 border-yellow-400/20', icon: <TrendingUp className="w-3.5 h-3.5" /> },
  technology:   { label: 'Technology',   color: 'text-blue-400',   bg: 'bg-blue-400/10 border-blue-400/20',     icon: <Cpu        className="w-3.5 h-3.5" /> },
  operational:  { label: 'Operational',  color: 'text-orange-400', bg: 'bg-orange-400/10 border-orange-400/20', icon: <Wifi       className="w-3.5 h-3.5" /> },
  external:     { label: 'External',     color: 'text-pink-400',   bg: 'bg-pink-400/10 border-pink-400/20',     icon: <Globe     className="w-3.5 h-3.5" /> },
  other:        { label: 'Other',        color: 'text-gray-400',   bg: 'bg-gray-400/10 border-gray-400/20',     icon: <HelpIcon  className="w-3.5 h-3.5" /> },
};

const SUBCATEGORIES: Record<string, string[]> = {
  strategic: [
    "Strategic & Execution",
    "Regulatory & Stakeholders",
    "Products and Innovation",
    "M&A, Divestitures and Strategic Partnerships"
  ],
  governance: [
    "Compliance",
    "Internal Control Environment",
    "Fraud and Financial Crime",
    "Governance",
    "Social and Ethics"
  ],
  financial: [
    "Financial Markets",
    "Liquidity and Funding",
    "Tax",
    "Financial Accounting and Reporting",
    "Credit Risk",
    "Financial Performance & Returns"
  ],
  technology: [
    "Network",
    "Information Technology",
    "Information Security"
  ],
  operational: [
    "Supply Chain",
    "Sales and Distribution",
    "Customer Experience",
    "Continuity Risk",
    "Human Capital",
    "Environment",
    "Reputation, Branding and Marketing"
  ],
  external: [
    "Competition",
    "Legal",
    "Political and Macroeconomy"
  ],
  other: [
    "Other"
  ]
};

const TIER_STYLE: Record<string, { bar: string; label: string }> = {
  Critical: { bar: 'bg-red-500',    label: 'text-red-400' },
  Warning:  { bar: 'bg-orange-400', label: 'text-orange-400' },
  Watch:    { bar: 'bg-yellow-400', label: 'text-yellow-400' },
};

const SENTIMENT_STYLE: Record<string, string> = {
  negative: 'text-red-400 bg-red-400/10',
  neutral:  'text-slate-400 bg-slate-400/10',
  positive: 'text-green-400 bg-green-400/10',
  mixed:    'text-amber-400 bg-amber-400/10',
};

const EMAIL_STATUS_META: Record<NewsEmailStatus, { label: string; title: string; cls: string; icon: React.ReactNode }> = {
  next: {
    label: 'Ready · next email',
    title: 'Passes every email rule and is in the top picks for its category — it goes out on the next digest run.',
    cls: 'border-green-400/30 bg-green-400/10 text-green-300',
    icon: <Send className="w-3 h-3" />,
  },
  ready: {
    label: 'Ready · queued',
    title: 'Passes every email rule but other articles in its category rank higher this run — it goes out on a later run (while still within the age limit).',
    cls: 'border-emerald-400/20 bg-emerald-400/5 text-emerald-300/80',
    icon: <Send className="w-3 h-3" />,
  },
  pending_ai: {
    label: 'Waiting for AI · email pending',
    title: 'Passes the email rules but its AI summary / implications are not finished. It will be emailed on a later run.',
    cls: 'border-amber-400/30 bg-amber-400/10 text-amber-300',
    icon: <Hourglass className="w-3 h-3" />,
  },
  held: {
    label: 'On hold · not emailed',
    title: 'You put this article on hold. It is skipped by the email digest until you release it.',
    cls: 'border-slate-300/30 bg-slate-300/10 text-slate-200',
    icon: <PauseCircle className="w-3 h-3" />,
  },
};

const EMAIL_FILTERS: { key: NewsEmailFilter; label: string; countKey: keyof NewsEmailCounts; help: string; active: string; icon: React.ReactNode }[] = [
  {
    key: 'ready', label: 'Ready to send', countKey: 'ready',
    help: 'Articles that passed every stage and are only waiting for the email digest to run. Once emailed they drop off this list. “Next email” ones go out on the next run; “queued” ones rank lower in their category and go out later.',
    active: 'bg-green-400/15 border-green-400/40 text-green-300', icon: <Send className="w-3.5 h-3.5" />,
  },
  {
    key: 'pending_ai', label: 'Waiting for AI', countKey: 'pendingAi',
    help: 'Articles that pass every email rule but are still waiting for the AI summary / implications. They will be sent on a later digest run once the AI finishes.',
    active: 'bg-amber-400/15 border-amber-400/40 text-amber-300', icon: <Hourglass className="w-3.5 h-3.5" />,
  },
  {
    key: 'held', label: 'On hold', countKey: 'held',
    help: 'Articles you marked “Hold from email”. They are always skipped by the digest until you release them.',
    active: 'bg-slate-300/15 border-slate-300/40 text-slate-200', icon: <PauseCircle className="w-3.5 h-3.5" />,
  },
];

const CATEGORIES = ['strategic', 'governance', 'financial', 'technology', 'operational', 'external', 'other'];

function cleanSubcategory(subcat: string | null | undefined): string {
  if (!subcat) return '';
  return subcat.replace(/^\d+\s*-\s*/, '').trim();
}

function fmtDate(iso: string | null): string {
  if (!iso) return '—';
  return new Date(iso).toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' });
}

function fmtGhs(v: number | null): string {
  if (v == null) return '—';
  return `GHS ${v.toFixed(1)}m`;
}

// ── Summary bar ───────────────────────────────────────────────────────────────

function SummaryBar({ summary }: { summary: NewsSummary }) {
  const catMeta = summary.topRiskCategory ? CATEGORY_META[summary.topRiskCategory.toLowerCase()] : null;
  return (
    <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
      {[
        { label: 'Articles Today',    value: summary.articlesToday,  sub: 'scraped in last 24h' },
        { label: 'Total Articles',    value: summary.totalArticles,  sub: 'matching filters' },
        { label: 'Top Risk Category', value: catMeta?.label ?? summary.topRiskCategory ?? '—', sub: 'by article count' },
      ].map(({ label, value, sub }) => (
        <div key={label} className="rounded-xl border p-4"
          style={{ background: 'rgba(255,255,255,0.02)', borderColor: 'rgba(255,255,255,0.07)' }}>
          <p className="text-xs font-mono uppercase tracking-widest text-on-surface-variant mb-1">{label}</p>
          <p className="text-2xl font-hero font-bold text-on-surface">{value}</p>
          <p className="text-xs text-on-surface-variant mt-0.5">{sub}</p>
        </div>
      ))}
    </div>
  );
}

// ── Articles published per period (GMT) ──────────────────────────────────────

const PERIODS: { key: string; label: string }[] = [
  { key: 'today',     label: 'Today' },
  { key: 'yesterday', label: 'Yesterday' },
  { key: 'thisWeek',  label: 'This Week' },
  { key: 'lastWeek',  label: 'Last Week' },
  { key: 'lastMonth', label: 'Last Month' },
  { key: 'thisMonth', label: 'This Month' },
];

/** Format a naive-UTC ISO string (as sent by the API) in GMT. */
function fmtGmt(iso: string, opts: Intl.DateTimeFormatOptions): string {
  return new Date(`${iso}Z`).toLocaleDateString('en-GB', { ...opts, timeZone: 'UTC' });
}

function periodSubLabel(key: string, p: PeriodCount): string {
  if (key === 'today' || key === 'yesterday') {
    return fmtGmt(p.from, { weekday: 'short', day: '2-digit', month: 'short' });
  }
  if (key === 'thisWeek' || key === 'lastWeek') {
    // `to` is exclusive, so the last day shown is one day earlier
    const lastDay = new Date(new Date(`${p.to}Z`).getTime() - 86_400_000).toISOString().slice(0, 19);
    return `${fmtGmt(p.from, { day: '2-digit', month: 'short' })} – ${fmtGmt(lastDay, { day: '2-digit', month: 'short' })}`;
  }
  return fmtGmt(p.from, { month: 'long', year: 'numeric' });
}

function PeriodBoxes({ counts, keyword }: { counts: Record<string, PeriodCount>; keyword: string }) {
  return (
    <div className="space-y-2">
      <p className="text-[10px] font-mono uppercase tracking-wider text-on-surface-variant">
        Articles published (GMT){keyword ? ` · matching “${keyword}”` : ''}
      </p>
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
        {PERIODS.map(({ key, label }) => {
          const p = counts[key];
          if (!p) return null;
          return (
            <div
              key={key}
              className="rounded-xl border p-3 flex flex-col justify-between"
              style={{ background: 'rgba(255,255,255,0.01)', borderColor: 'rgba(255,255,255,0.06)' }}
            >
              <div className="flex items-center gap-1.5 text-on-surface-variant mb-1">
                <CalendarDays className="w-3.5 h-3.5 text-mtn-yellow" />
                <span className="text-[10px] font-mono uppercase tracking-wider truncate">{label}</span>
              </div>
              <div className="mt-1">
                <span className="text-2xl font-hero font-bold text-on-surface">{p.count}</span>
                <span className="text-[10px] text-on-surface-variant ml-1">articles</span>
              </div>
              <p className="text-[10px] font-mono text-on-surface-variant/70 mt-1 truncate">{periodSubLabel(key, p)}</p>
            </div>
          );
        })}
      </div>
    </div>
  );
}

// ── Severity bar ──────────────────────────────────────────────────────────────

function SeverityBar({ value }: { value: number }) {
  const pct = (value / 10) * 100;
  const color = value >= 8 ? '#ef4444' : value >= 6 ? '#f97316' : value >= 4 ? '#facc15' : '#22c55e';
  return (
    <div className="flex items-center gap-2">
      <div className="flex-1 h-1.5 rounded-full overflow-hidden" style={{ background: 'rgba(255,255,255,0.08)' }}>
        <div className="h-full rounded-full transition-all duration-500" style={{ width: `${pct}%`, background: color }} />
      </div>
      <span className="text-xs font-mono font-bold" style={{ color }}>{value.toFixed(1)}</span>
    </div>
  );
}

// ── Article card with inline expansion ───────────────────────────────────────

function ArticleCard({
  article,
  isExpanded,
  onToggle,
  onHoldChange,
}: {
  article: NewsArticle & { subcategory?: string | null };
  isExpanded: boolean;
  onToggle: () => void;
  onHoldChange: (id: string, hold: boolean) => Promise<void>;
}) {
  const [showFull, setShowFull] = useState(false);
  const [holdBusy, setHoldBusy] = useState(false);
  const emailMeta = article.emailStatus ? EMAIL_STATUS_META[article.emailStatus] : null;
  const cat  = article.category  ? CATEGORY_META[article.category.toLowerCase()]  : null;
  const tier = article.alertTier ? TIER_STYLE[article.alertTier]     : null;
  const bodyFull = article.body ?? '';
  const displaySummary = article.summary?.trim() || 'Summary not available';
  const BODY_PREVIEW = 500;
  const cleanedSubcat = cleanSubcategory(article.subcategory);

  return (
    <div
      className="rounded-xl border transition-all duration-200 overflow-hidden"
      style={{
        background:  isExpanded ? 'rgba(255,208,0,0.025)' : 'rgba(255,255,255,0.02)',
        borderColor: isExpanded ? 'rgba(255,208,0,0.25)'  : 'rgba(255,255,255,0.07)',
        boxShadow:   isExpanded ? '0 4px 24px rgba(255,208,0,0.04)' : 'none',
      }}
    >
      <button onClick={onToggle} className="w-full text-left p-4 group">
        <div className="flex items-start gap-3">
          <div
            className={`w-1 rounded-full shrink-0 ${tier ? tier.bar : 'bg-transparent'}`}
            style={{ minHeight: '1.25rem', alignSelf: 'stretch' }}
          />
          <div className="flex-1 min-w-0">
            <div className="flex items-start gap-2">
              <p className={`flex-1 text-sm font-semibold leading-snug transition-colors ${
                isExpanded ? 'text-mtn-yellow' : 'text-on-surface group-hover:text-mtn-yellow'
              } ${isExpanded ? '' : 'line-clamp-2'}`}>
                {article.title}
              </p>
              <div className="shrink-0 mt-0.5">
                {isExpanded
                  ? <ChevronUp   className="w-4 h-4 text-mtn-yellow" />
                  : <ChevronDown className="w-4 h-4 text-on-surface-variant group-hover:text-on-surface" />}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2 mt-2 text-xs text-on-surface-variant">
              {article.isGlobal && (
                <span
                  className="flex items-center gap-1 px-2 py-0.5 rounded-full border font-mono font-bold text-cyan-300 border-cyan-400/40 bg-cyan-400/10"
                  title="World cyber / tech / AI / telecom news - no Ghana angle"
                >
                  <Globe className="w-3 h-3" /> Global
                </span>
              )}
              <span className="font-medium">{article.sourceName ?? 'Unknown source'}</span>
              <span>·</span>
              <span>{fmtDate(article.publishedAt)}</span>
              {cat && (
                <span className={`flex items-center gap-1 px-2 py-0.5 rounded-full border font-mono font-medium ${cat.color} ${cat.bg}`}>
                  {cat.icon} {cat.label}
                </span>
              )}
              {cleanedSubcat && cleanedSubcat.toLowerCase() !== 'other' && (
                <span className="px-2 py-0.5 rounded-full border border-white/5 bg-white/5 font-mono text-[10px]">
                  {cleanedSubcat}
                </span>
              )}
              {article.alertTier && (
                <span className={`px-2 py-0.5 rounded-full font-mono font-bold border border-current ${tier?.label ?? ''}`}>
                  {article.alertTier}
                </span>
              )}
              {article.sentiment && (
                <span className={`px-2 py-0.5 rounded-full font-mono ${SENTIMENT_STYLE[article.sentiment] ?? ''}`}>
                  {article.sentiment}
                </span>
              )}
              {article.impactGhsMid != null && (
                <span className="font-mono text-mtn-yellow"></span> // ~{fmtGhs(article.impactGhsMid)} impact
              )}
              {emailMeta && (
                <span
                  title={emailMeta.title}
                  className={`flex items-center gap-1 px-2 py-0.5 rounded-full border font-mono ${emailMeta.cls}`}
                >
                  {emailMeta.icon} {emailMeta.label}
                </span>
              )}
            </div>
          </div>
        </div>
      </button>

      {isExpanded && (
        <div className="px-5 pb-5 space-y-4 border-t" style={{ borderColor: 'rgba(255,208,0,0.1)' }}>
          {/* AI Summary Box */}
          <div className="mt-4 rounded-lg p-3.5 border border-mtn-yellow/25 bg-mtn-yellow/5 space-y-1.5">
            <div className="flex items-center gap-2 text-mtn-yellow text-xs font-mono font-bold uppercase tracking-wider">
              <Brain className="w-4 h-4" />
              AI Summary
            </div>
            <p className="text-xs font-sans text-on-surface leading-relaxed">
              {displaySummary}
            </p>
          </div>

          {/* So what? analyst view (what / why / good-or-bad / next / action / consequences) */}
          <SoWhatPanel analysis={article.analysis} defaultOpen />

          {/* Risk Scores & Impact */}
          {(article.severity != null || article.mtnRelevance != null || article.impactGhsMid != null) && (
            <div className="rounded-lg border p-4 space-y-3"
              style={{ borderColor: 'rgba(255,208,0,0.15)', background: 'rgba(255,208,0,0.02)' }}>
              <p className="text-xs font-mono uppercase tracking-widest text-mtn-yellow/70">AI Risk Scores</p>
              <div className="grid grid-cols-1 gap-3">
                {article.severity != null && (
                  <div>
                    <div className="flex justify-between text-xs text-on-surface-variant mb-1">
                      <span>Severity</span>
                      <span className="font-mono">/ 10</span>
                    </div>
                    <SeverityBar value={article.severity} />
                  </div>
                )}
                {article.mtnRelevance != null && (
                  <div>
                    <div className="flex justify-between text-xs text-on-surface-variant mb-1">
                      <span>MTN Relevance</span>
                      <span className="font-mono font-bold text-on-surface">{(article.mtnRelevance * 100).toFixed(0)}%</span>
                    </div>
                    <div className="h-1.5 rounded-full overflow-hidden" style={{ background: 'rgba(255,255,255,0.08)' }}>
                      <div className="h-full rounded-full bg-blue-400 transition-all duration-500"
                        style={{ width: `${article.mtnRelevance * 100}%` }} />
                    </div>
                  </div>
                )}
              </div>
              {article.impactGhsMid != null && (
                <div className="pt-1 grid grid-cols-3 gap-2 text-center">
                  {[
                    { label: 'Min Impact',  value: fmtGhs(article.impactGhsMin) },
                    { label: 'Mid Impact',  value: fmtGhs(article.impactGhsMid) },
                    { label: 'Max Impact',  value: fmtGhs(article.impactGhsMax) },
                  ].map(({ label, value }) => (
                    <div key={label} className="rounded-lg p-2" style={{ background: 'rgba(255,255,255,0.03)' }}>
                      <p className="text-[10px] text-on-surface-variant font-mono">{label}</p>
                      <p className="text-sm font-mono font-bold text-mtn-yellow mt-0.5">{value}</p>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}

          {/* Full Body / Excerpt */}
          {bodyFull && (
            <div className="space-y-2">
              <p className="text-xs font-mono uppercase tracking-widest text-on-surface-variant">Full Article Content</p>
              <div className="text-sm text-on-surface-variant leading-relaxed space-y-2"
                style={{ maxHeight: showFull ? 'none' : '180px', overflow: 'hidden', position: 'relative' }}>
                {bodyFull.split(/\n+/).filter(Boolean).map((para, i) => (
                  <p key={i}>{para}</p>
                ))}
                {!showFull && bodyFull.length > BODY_PREVIEW && (
                  <div className="absolute bottom-0 left-0 right-0 h-12"
                    style={{ background: 'linear-gradient(to bottom, transparent, rgba(10,10,20,0.95))' }} />
                )}
              </div>
              {bodyFull.length > BODY_PREVIEW && (
                <button
                  onClick={() => setShowFull(v => !v)}
                  className="text-xs font-mono text-mtn-yellow hover:underline mt-1"
                >
                  {showFull ? '▲ Show less' : '▼ Show full article text'}
                </button>
              )}
            </div>
          )}

          {/* Named Entities */}
          {article.entities && Object.values(article.entities).some((arr: string[] | undefined) => (arr?.length ?? 0) > 0) && (
            <div className="space-y-2">
              <p className="text-xs font-mono uppercase tracking-widest text-on-surface-variant flex items-center gap-1.5">
                <Tag className="w-3 h-3" /> Named Entities
              </p>
              <div className="flex flex-wrap gap-1.5">
                {[
                  ...(article.entities.orgs?.map((e: string)      => ({ label: e, color: 'text-blue-400 bg-blue-400/10 border-blue-400/20' })) ?? []),
                  ...(article.entities.locations?.map((e: string) => ({ label: e, color: 'text-green-400 bg-green-400/10 border-green-400/20' })) ?? []),
                  ...(article.entities.persons?.map((e: string)   => ({ label: e, color: 'text-purple-400 bg-purple-400/10 border-purple-400/20' })) ?? []),
                  ...(article.entities.money?.map((e: string)     => ({ label: e, color: 'text-mtn-yellow bg-mtn-yellow/10 border-mtn-yellow/20' })) ?? []),
                ].map(({ label, color }, i) => (
                  <span key={i} className={`px-2 py-0.5 rounded-full border text-xs font-mono ${color}`}>{label}</span>
                ))}
              </div>
            </div>
          )}

          {/* Link out button */}
          <div className="pt-2 flex items-center gap-3">
            <a
              href={article.url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-semibold border transition-all duration-150 hover:bg-mtn-yellow/10 active:scale-95"
              style={{ borderColor: 'rgba(255,208,0,0.35)', color: '#FFD000' }}
            >
              <ExternalLink className="w-4 h-4" />
              Read Original Article
            </a>
            <span className="text-xs text-on-surface-variant font-mono">
              Opens source ({article.sourceName ?? 'External'}) in new tab
            </span>
            <button
              type="button"
              disabled={holdBusy}
              onClick={async () => {
                setHoldBusy(true);
                try { await onHoldChange(article.id, !article.emailHeld); } finally { setHoldBusy(false); }
              }}
              title={article.emailHeld
                ? 'Release: let the email digest send this article again (if it still passes every rule).'
                : 'Hold: the email digest will skip this article until you release it.'}
              className={`ml-auto inline-flex items-center gap-2 px-3 py-2 rounded-lg text-xs font-semibold border transition-all disabled:opacity-50 ${
                article.emailHeld
                  ? 'border-green-400/30 text-green-300 hover:bg-green-400/10'
                  : 'border-slate-300/25 text-slate-200 hover:bg-white/5'
              }`}
            >
              {article.emailHeld
                ? <><PlayCircle className="w-4 h-4" /> {holdBusy ? 'Releasing…' : 'Release for email'}</>
                : <><PauseCircle className="w-4 h-4" /> {holdBusy ? 'Holding…' : 'Hold from email'}</>}
            </button>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Page Component ────────────────────────────────────────────────────────────

const PAGE_SIZE = 20;
const EMPTY_FILTERS = { keyword: '', dateFrom: '', dateTo: '' };

export default function NewsPage() {
  const [articles,       setArticles]       = useState<NewsArticle[]>([]);
  const [summary,        setSummary]        = useState<NewsSummary | null>(null);
  const [loading,        setLoading]        = useState(true);
  const [loadingMore,    setLoadingMore]    = useState(false);
  const [hasMore,        setHasMore]        = useState(true);
  const [scraping,       setScraping]       = useState(false);
  const [activeCategory, setActiveCategory] = useState<string | null>(null);
  const [activeSubcategory, setActiveSubcategory] = useState<string | null>(null);
  const [expandedId,     setExpandedId]     = useState<string | null>(null);
  const [error,          setError]          = useState<string | null>(null);
  const [keyword,        setKeyword]        = useState('');
  const [dateFrom,       setDateFrom]       = useState('');
  const [dateTo,         setDateTo]         = useState('');
  const [filters,        setFilters]        = useState(EMPTY_FILTERS);
  const [emailFilter,    setEmailFilter]    = useState<NewsEmailFilter | null>(null);
  const [emailCounts,    setEmailCounts]    = useState<NewsEmailCounts | null>(null);
  const offsetRef = React.useRef(0);

  const loadData = useCallback(async (
    category?: string,
    applied = EMPTY_FILTERS,
    emailStatus: NewsEmailFilter | null = null,
  ) => {
    setLoading(true);
    setError(null);
    offsetRef.current = 0;
    try {
      const [arts, sum] = await Promise.all([
        fetchNews({
          category,
          keyword: applied.keyword || undefined,
          dateFrom: applied.dateFrom || undefined,
          dateTo: applied.dateTo || undefined,
          limit: PAGE_SIZE,
          offset: 0,
          emailStatus: emailStatus ?? undefined,
        }),
        fetchNewsSummary(
          applied.keyword || undefined,
          applied.dateFrom || undefined,
          applied.dateTo || undefined
        ) as Promise<NewsSummary>,
      ]);

      setArticles(arts);
      setSummary(sum);
      // Badge count is informational: never block the feed if it fails
      fetchNewsEmailCounts().then(setEmailCounts).catch(() => setEmailCounts(null));
      setHasMore(arts.length === PAGE_SIZE);
      offsetRef.current = arts.length;
    } catch (e) {
      setError(String(e));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadMore = useCallback(async () => {
    setLoadingMore(true);
    try {
      const activeFilter = activeSubcategory || activeCategory || undefined;
      const more = await fetchNews({
        category: activeFilter,
        keyword: filters.keyword || undefined,
        dateFrom: filters.dateFrom || undefined,
        dateTo: filters.dateTo || undefined,
        limit: PAGE_SIZE,
        offset: offsetRef.current,
        emailStatus: emailFilter ?? undefined,
      });
      setArticles(prev => [...prev, ...more]);
      setHasMore(more.length === PAGE_SIZE);
      offsetRef.current += more.length;
    } catch (e) {
      setError(String(e));
    } finally {
      setLoadingMore(false);
    }
  }, [activeCategory, activeSubcategory, filters, emailFilter]);

  useEffect(() => {
    const timer = window.setTimeout(() => void loadData(), 0);
    return () => window.clearTimeout(timer);
  }, [loadData]);

  async function handleScrape() {
    setScraping(true);
    try {
      const result = await triggerScrape();
      await loadData(activeSubcategory || activeCategory || undefined, filters, emailFilter);
      alert(`Scrape complete — ${result.newArticles} new articles ingested.`);
    } catch (e) {
      alert(`Scrape failed: ${e}`);
    } finally {
      setScraping(false);
    }
  }

  function handleCategoryFilter(cat: string | null) {
    setActiveCategory(cat);
    setActiveSubcategory(null);
    setExpandedId(null);
    loadData(cat ?? undefined, filters, emailFilter);
  }

  function handleSubcategoryFilter(subcat: string | null) {
    setActiveSubcategory(subcat);
    setExpandedId(null);
    const filterToUse = subcat || activeCategory || undefined;
    loadData(filterToUse, filters, emailFilter);
  }

  function applySearch() {
    const next = { keyword: keyword.trim(), dateFrom, dateTo };
    setFilters(next);
    setExpandedId(null);
    void loadData(activeSubcategory || activeCategory || undefined, next, emailFilter);
  }

  function clearSearch() {
    setKeyword('');
    setDateFrom('');
    setDateTo('');
    setFilters(EMPTY_FILTERS);
    setExpandedId(null);
    void loadData(activeSubcategory || activeCategory || undefined, EMPTY_FILTERS, emailFilter);
  }

  function toggleEmailFilter(key: NewsEmailFilter) {
    const next = emailFilter === key ? null : key;
    setEmailFilter(next);
    setExpandedId(null);
    void loadData(activeSubcategory || activeCategory || undefined, filters, next);
  }

  async function handleHoldChange(id: string, hold: boolean) {
    try {
      await setNewsEmailHold(id, hold);
    } catch (e) {
      alert(`Could not ${hold ? 'hold' : 'release'} the article: ${e}`);
      return;
    }
    // Statuses shift (another article may move up to "next"), so reload this view
    // but keep the article open if it is still in the list.
    const keepOpen = expandedId;
    await loadData(activeSubcategory || activeCategory || undefined, filters, emailFilter);
    setExpandedId(keepOpen);
  }

  const sortedArticles = useMemo(() => {
    return [...articles].sort((a, b) => {
      const dateA = new Date(a.publishedAt || a.scrapedAt || 0).getTime();
      const dateB = new Date(b.publishedAt || b.scrapedAt || 0).getTime();
      return dateB - dateA;
    });
  }, [articles]);

  return (
    <div className="space-y-6 animate-in fade-in duration-500">
      {/* Header */}
      <div className="flex justify-between items-end">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-blue-400/10 border border-blue-400/20 flex items-center justify-center">
            <Newspaper className="w-5 h-5 text-blue-400" />
          </div>
          <div>
            <h1 className="text-3xl font-hero font-bold text-on-surface">News Feed</h1>
            <p className="text-on-surface-variant mt-0.5">
              Live-scraped Ghanaian news classified for MTN risk · click any article to expand
            </p>
          </div>
        </div>
        <button
          onClick={handleScrape}
          disabled={scraping}
          className="flex items-center gap-2 px-4 py-2 rounded-lg text-sm font-medium border transition-all duration-150 disabled:opacity-50"
          style={{ background: 'rgba(255,208,0,0.08)', borderColor: 'rgba(255,208,0,0.2)', color: '#FFD000' }}
        >
          <RefreshCw className={`w-4 h-4 ${scraping ? 'animate-spin' : ''}`} />
          {scraping ? 'Scraping…' : 'Scrape Now'}
        </button>
      </div>

      {/* Summary bar */}
      {summary && <SummaryBar summary={summary} />}

      {/* Category Counters */}
      <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-7 gap-3 mt-4">
        {CATEGORIES.map(cat => {
          const meta = CATEGORY_META[cat]!;
          const count = summary?.categoryBreakdown?.[cat] ?? 0;
          return (
            <div
              key={cat}
              className="rounded-xl border p-3 flex flex-col justify-between transition-all duration-200 animate-in fade-in zoom-in-95 duration-300"
              style={{ background: 'rgba(255,255,255,0.01)', borderColor: 'rgba(255,255,255,0.06)' }}
            >
              <div className="flex items-center gap-1.5 text-on-surface-variant mb-1">
                <span className={`${meta.color}`}>{meta.icon}</span>
                <span className="text-[10px] font-mono uppercase tracking-wider truncate">{meta.label}</span>
              </div>
              <div className="mt-1">
                <span className="text-2xl font-hero font-bold text-on-surface">{count}</span>
                <span className="text-[10px] text-on-surface-variant ml-1">articles</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Articles published per period (GMT) — directly under the category counters */}
      {summary?.periodCounts && <PeriodBoxes counts={summary.periodCounts} keyword={filters.keyword} />}

      {/* Search and publication-date filters */}
      <div className="rounded-xl border border-white/7 bg-white/[0.02] p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-end">
          <label className="flex-1 space-y-1.5">
            <span className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant">Keyword or source</span>
            <span className="flex items-center gap-2 rounded-lg border border-white/10 bg-black/20 px-3 focus-within:border-mtn-yellow/40">
              <Search className="h-4 w-4 shrink-0 text-on-surface-variant" />
              <input
                value={keyword}
                onChange={event => setKeyword(event.target.value)}
                onKeyDown={event => { if (event.key === 'Enter') applySearch(); }}
                placeholder="e.g. MTN, cedi, NCA, data prices…"
                className="w-full bg-transparent py-2.5 text-sm text-on-surface placeholder:text-on-surface-variant/50 focus:outline-none"
              />
            </span>
          </label>
          <label className="space-y-1.5">
            <span className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant">From date</span>
            <span className="flex items-center gap-2 rounded-lg border border-white/10 bg-black/20 px-3 focus-within:border-mtn-yellow/40">
              <CalendarDays className="h-4 w-4 text-on-surface-variant" />
              <input type="date" value={dateFrom} max={dateTo || undefined} onChange={event => setDateFrom(event.target.value)} className="bg-transparent py-2.5 text-xs text-on-surface [color-scheme:dark] focus:outline-none" />
            </span>
          </label>
          <label className="space-y-1.5">
            <span className="text-[10px] font-mono uppercase tracking-widest text-on-surface-variant">To date</span>
            <span className="flex items-center gap-2 rounded-lg border border-white/10 bg-black/20 px-3 focus-within:border-mtn-yellow/40">
              <CalendarDays className="h-4 w-4 text-on-surface-variant" />
              <input type="date" value={dateTo} min={dateFrom || undefined} onChange={event => setDateTo(event.target.value)} className="bg-transparent py-2.5 text-xs text-on-surface [color-scheme:dark] focus:outline-none" />
            </span>
          </label>
          <div className="flex gap-2">
            <button onClick={applySearch} className="flex items-center gap-2 rounded-lg bg-mtn-yellow px-4 py-2.5 text-xs font-bold text-black transition hover:bg-mtn-yellow-bright"><Search className="h-3.5 w-3.5" /> Search</button>
            {(filters.keyword || filters.dateFrom || filters.dateTo) && <button onClick={clearSearch} title="Clear filters" className="rounded-lg border border-white/10 px-3 py-2.5 text-on-surface-variant transition hover:text-on-surface"><X className="h-4 w-4" /></button>}
          </div>
        </div>
        {(filters.keyword || filters.dateFrom || filters.dateTo) && (
          <p className="mt-3 text-[10px] font-mono text-on-surface-variant">
            Showing {sortedArticles.length} result{sortedArticles.length === 1 ? '' : 's'}
            {filters.keyword ? ` matching “${filters.keyword}”` : ''}
            {filters.dateFrom ? ` from ${filters.dateFrom}` : ''}
            {filters.dateTo ? ` through ${filters.dateTo}` : ''}
          </p>
        )}
      </div>

      {/* Email status filters */}
      <div className="space-y-2">
        <p className="text-[10px] font-mono uppercase tracking-wider text-on-surface-variant">Email status</p>
        <div className="flex flex-wrap items-center gap-2">
          {EMAIL_FILTERS.map(f => {
            const isActive = emailFilter === f.key;
            const count = emailCounts?.[f.countKey];
            return (
              <button
                key={f.key}
                onClick={() => toggleEmailFilter(f.key)}
                aria-pressed={isActive}
                title={f.help}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-mono border transition-all ${
                  isActive ? f.active : 'border-white/10 text-on-surface-variant hover:border-white/20'
                }`}
              >
                {f.icon}
                {f.label}{count != null ? ` (${count})` : ''}
                {f.key === 'ready' && emailCounts && emailCounts.ready > 0 ? ` · ${emailCounts.next} next` : ''}
                {isActive && <X className="w-3 h-3 ml-0.5" />}
              </button>
            );
          })}
        </div>
        {emailFilter && (
          <p className="text-[11px] text-on-surface-variant">
            {EMAIL_FILTERS.find(f => f.key === emailFilter)?.help}
          </p>
        )}
      </div>

      {/* Risk Categories (Layer 1) */}
      <div className="space-y-2 animate-in fade-in duration-200">
        <p className="text-[10px] font-mono uppercase tracking-wider text-on-surface-variant">Risk Categories (Layer 1)</p>
        <div className="flex flex-wrap gap-2">
          <button
            onClick={() => handleCategoryFilter(null)}
            className={`px-3 py-1.5 rounded-full text-xs font-mono border transition-all ${
              activeCategory == null
                ? 'bg-mtn-yellow/15 border-mtn-yellow/30 text-mtn-yellow'
                : 'border-white/10 text-on-surface-variant hover:border-white/20'
            }`}
          >
            All Categories
          </button>
          {CATEGORIES.map(cat => {
            const meta = CATEGORY_META[cat]!;
            const isActive = activeCategory === cat;
            return (
              <button
                key={cat}
                onClick={() => handleCategoryFilter(cat)}
                className={`flex items-center gap-1.5 px-3 py-1.5 rounded-full text-xs font-mono border transition-all ${
                  isActive ? `${meta.bg} ${meta.color}` : 'border-white/10 text-on-surface-variant hover:border-white/20'
                }`}
              >
                {meta.icon} {meta.label}
              </button>
            );
          })}
        </div>
      </div>

      {/* Subcategories (Layer 2) */}
      {activeCategory && SUBCATEGORIES[activeCategory] && (
        <div className="space-y-2 p-3 rounded-xl bg-white/[0.01] border border-white/5 animate-in slide-in-from-top-1 duration-250">
          <p className="text-[10px] font-mono uppercase tracking-wider text-on-surface-variant">
            Subcategories under {CATEGORY_META[activeCategory]?.label} (Layer 2)
          </p>
          <div className="flex flex-wrap gap-1.5">
            <button
              onClick={() => handleSubcategoryFilter(null)}
              className={`px-2.5 py-1 rounded-full text-[11px] font-mono border transition-all ${
                activeSubcategory == null
                  ? 'bg-white/10 border-white/25 text-on-surface'
                  : 'border-white/5 text-on-surface-variant/70 hover:border-white/10 hover:text-on-surface'
              }`}
            >
              All Subcategories
            </button>
            {SUBCATEGORIES[activeCategory].map(sub => (
              <button
                key={sub}
                onClick={() => handleSubcategoryFilter(sub)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-mono border transition-all ${
                  activeSubcategory === sub
                    ? 'bg-mtn-yellow/15 border-mtn-yellow/25 text-mtn-yellow'
                    : 'border-white/5 text-on-surface-variant/70 hover:border-white/10 hover:text-on-surface'
                }`}
              >
                {sub}
              </button>
            ))}
          </div>
        </div>
      )}

      {/* Error */}
      {error && (
        <div className="flex items-center gap-2 p-4 rounded-xl border border-red-400/20 bg-red-400/05 text-red-400 text-sm">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          {error}
        </div>
      )}

      {/* Article List */}
      {loading ? (
        <div className="space-y-3">
          {Array.from({ length: 6 }).map((_, i) => <SkeletonBlock key={i} className="h-20" />)}
        </div>
      ) : sortedArticles.length === 0 ? (
        <div className="flex flex-col items-center justify-center py-20 text-on-surface-variant gap-3">
          <Newspaper className="w-10 h-10 opacity-30" />
          <p className="text-sm">
            {emailFilter === 'ready' && 'No articles are ready to send right now — nothing has passed every email rule yet, or everything ready has already been emailed.'}
            {emailFilter === 'pending_ai' && 'No articles are waiting for the AI — everything eligible for the email digest has its AI summary.'}
            {emailFilter === 'held' && 'No articles are on hold. Open an article and click “Hold from email” to keep it out of the digest.'}
            {!emailFilter && <>No articles found. Adjust the filters or click &quot;Scrape Now&quot; to fetch the latest news.</>}
          </p>
        </div>
      ) : (
        <div className="space-y-2">
          {sortedArticles.map(a => (
            <ArticleCard
              key={a.id}
              article={a}
              isExpanded={expandedId === a.id}
              onToggle={() => setExpandedId(prev => prev === a.id ? null : a.id)}
              onHoldChange={handleHoldChange}
            />
          ))}

          {sortedArticles.length > 0 && (
            <div className="flex flex-col items-center gap-2 pt-4 pb-2">
              {hasMore ? (
                <button
                  onClick={loadMore}
                  disabled={loadingMore}
                  className="flex items-center gap-2 px-6 py-2.5 rounded-xl text-sm font-semibold border transition-all duration-150 disabled:opacity-50 hover:bg-white/05 active:scale-95"
                  style={{ borderColor: 'rgba(255,255,255,0.12)', color: 'rgba(255,255,255,0.7)' }}
                >
                  <RefreshCw className={`w-4 h-4 ${loadingMore ? 'animate-spin' : ''}`} />
                  {loadingMore ? 'Loading…' : `Load more articles`}
                </button>
              ) : (
                <p className="text-xs font-mono text-on-surface-variant">
                  All {sortedArticles.length} articles loaded
                </p>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
