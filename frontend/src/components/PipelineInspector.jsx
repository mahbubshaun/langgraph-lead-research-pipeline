import { useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Globe,
  Mail,
  RefreshCw,
  Search,
  Send,
  ShieldCheck,
  Sparkles,
} from 'lucide-react';

const TIER_STYLES = {
  Hot: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  Warm: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  Nurture: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  Disqualified: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
};

export default function PipelineInspector({ run, onRedispatch }) {
  const [copied, setCopied] = useState(false);
  const [syncing, setSyncing] = useState(false);

  if (!run) {
    return (
      <div className="bg-slate-900/60 border border-slate-800 rounded-2xl p-10 text-center">
        <Sparkles className="w-10 h-10 text-indigo-400 mx-auto mb-3" />
        <h3 className="text-base font-semibold text-slate-100">
          Select a Demo Scenario & Run the Pipeline
        </h3>
        <p className="text-xs text-slate-400 max-w-md mx-auto mt-1.5">
          Watch Agent 1 scrape inbound signals, Agent 2 score & research the company via web search APIs,
          and Agent 3 draft hyper-personalized outreach into HubSpot & Slack.
        </p>
      </div>
    );
  }

  const profile = run.lead_profile;
  const research = run.company_research;
  const draft = run.outreach_draft;

  const handleCopyEmail = () => {
    if (!draft) return;
    navigator.clipboard.writeText(`Subject: ${draft.subject}\n\n${draft.email_body}`);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  const handleRedispatch = async () => {
    setSyncing(true);
    try {
      await onRedispatch(run.run_id);
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div className="space-y-4">
      {/* Row 1: Agent 1 + Agent 2 */}
      <div className="grid grid-cols-1 xl:grid-cols-2 gap-4">
        {/* Agent 1: Scraped Lead Profile */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Globe className="w-4 h-4 text-indigo-400" />
              <h3 className="text-sm font-semibold text-slate-100">
                Agent 1 — Scraped Inbound Profile
              </h3>
            </div>
            <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-slate-800 text-slate-300 border border-slate-700">
              {profile?.scrape_method || 'direct_http'}
            </span>
          </div>

          {profile && (
            <div className="space-y-3 text-xs">
              <div className="grid grid-cols-2 gap-2 bg-slate-950/70 p-3 rounded-xl border border-slate-800/80">
                <div>
                  <span className="text-slate-500 text-[10px] uppercase">Contact</span>
                  <p className="font-semibold text-slate-100">{profile.contact_name}</p>
                  <p className="text-slate-400 text-[11px]">{profile.contact_role}</p>
                </div>
                <div>
                  <span className="text-slate-500 text-[10px] uppercase">Company</span>
                  <p className="font-semibold text-slate-100">{profile.company_name}</p>
                  <p className="text-indigo-300 text-[11px] truncate">
                    {profile.company_domain || profile.contact_email || 'No domain'}
                  </p>
                </div>
              </div>

              <div>
                <p className="text-[11px] font-medium text-slate-400 mb-1.5">Extracted Signals</p>
                <div className="flex flex-wrap gap-1.5">
                  {(profile.extracted_signals || []).map((sig, i) => (
                    <span
                      key={i}
                      className="text-[11px] px-2 py-0.5 rounded-md bg-indigo-500/10 text-indigo-300 border border-indigo-500/20"
                    >
                      {sig}
                    </span>
                  ))}
                </div>
              </div>

              <div>
                <p className="text-[11px] font-medium text-slate-400 mb-1.5">Detected Pain Points</p>
                <ul className="space-y-1">
                  {(profile.pain_points || []).map((pain, i) => (
                    <li key={i} className="text-slate-300 flex items-start gap-1.5">
                      <span className="text-emerald-400 mt-0.5">•</span>
                      <span>{pain}</span>
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          )}
        </div>

        {/* Agent 2: Company Research & ICP Score */}
        <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Search className="w-4 h-4 text-emerald-400" />
              <h3 className="text-sm font-semibold text-slate-100">
                Agent 2 — Web Research & ICP Score
              </h3>
            </div>
            {research && (
              <span
                className={`text-xs font-semibold px-2.5 py-0.5 rounded-full border ${
                  TIER_STYLES[research.icp_tier] || TIER_STYLES.Warm
                }`}
              >
                {research.icp_tier} · {research.icp_score}/100
              </span>
            )}
          </div>

          {research && (
            <div className="space-y-3 text-xs">
              <p className="text-slate-300 leading-relaxed">{research.company_summary}</p>

              {/* 4-pillar score breakdown */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-2">
                {[
                  { label: 'Industry', val: research.score_breakdown?.industry_fit ?? 0 },
                  { label: 'Size Fit', val: research.score_breakdown?.company_size_fit ?? 0 },
                  { label: 'Intent', val: research.score_breakdown?.buying_intent ?? 0 },
                  { label: 'Tech/Ops', val: research.score_breakdown?.tech_and_ops_signal ?? 0 },
                ].map((item) => (
                  <div
                    key={item.label}
                    className="bg-slate-950/70 border border-slate-800 rounded-lg p-2"
                  >
                    <div className="flex justify-between text-[10px] text-slate-400">
                      <span>{item.label}</span>
                      <span className="font-mono text-slate-200">{item.val}/25</span>
                    </div>
                    <div className="h-1.5 bg-slate-800 rounded-full mt-1.5 overflow-hidden">
                      <div
                        className="h-full bg-emerald-500 rounded-full"
                        style={{ width: `${(item.val / 25) * 100}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                  {research.industry}
                </span>
                <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                  {research.estimated_size}
                </span>
                <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-300">
                  Confidence: {Math.round((research.research_confidence || 0) * 100)}%
                </span>
                <span className="px-2 py-0.5 rounded bg-slate-800 text-indigo-300 font-mono">
                  via {research.search_provider}
                </span>
              </div>

              {research.sources?.length > 0 && (
                <div>
                  <p className="text-[11px] font-medium text-slate-400 mb-1">Web Search Sources</p>
                  <div className="space-y-1">
                    {research.sources.slice(0, 3).map((src, i) => (
                      <div
                        key={i}
                        className="flex items-center justify-between gap-2 bg-slate-950/60 px-2.5 py-1.5 rounded-lg border border-slate-800/70"
                      >
                        <span className="truncate text-slate-300 text-[11px]">{src.title}</span>
                        {src.url && (
                          <a
                            href={src.url}
                            target="_blank"
                            rel="noreferrer"
                            className="text-indigo-400 hover:text-indigo-300 shrink-0"
                          >
                            <ExternalLink className="w-3 h-3" />
                          </a>
                        )}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {/* Row 2: Agent 3 Hyper-Personalized Outreach Draft */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Mail className="w-4 h-4 text-violet-400" />
            <h3 className="text-sm font-semibold text-slate-100">
              Agent 3 — Hyper-Personalized Outreach Draft (HubSpot & Slack Ready)
            </h3>
          </div>

          <div className="flex items-center gap-2">
            {draft && (
              <>
                <span className="inline-flex items-center gap-1 text-[11px] px-2.5 py-1 rounded-lg bg-emerald-500/15 text-emerald-300 border border-emerald-500/30 font-medium">
                  <ShieldCheck className="w-3.5 h-3.5" />
                  Quality {draft.quality_score}/100
                </span>
                <button
                  type="button"
                  onClick={handleCopyEmail}
                  className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700 transition"
                >
                  {copied ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
                  {copied ? 'Copied' : 'Copy Email'}
                </button>
              </>
            )}
            <button
              type="button"
              disabled={syncing}
              onClick={handleRedispatch}
              className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white font-medium transition"
            >
              <Send className="w-3.5 h-3.5" />
              {syncing ? 'Syncing...' : 'Re-Sync HubSpot & Slack'}
            </button>
          </div>
        </div>

        {draft ? (
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            <div className="lg:col-span-2 bg-slate-950/90 border border-slate-800 rounded-xl p-4 space-y-2.5">
              <div className="border-b border-slate-800 pb-2">
                <span className="text-[10px] uppercase text-slate-500">Subject Line</span>
                <p className="text-sm font-semibold text-white mt-0.5">{draft.subject}</p>
              </div>
              <pre className="whitespace-pre-wrap font-sans text-xs text-slate-200 leading-relaxed">
                {draft.email_body}
              </pre>
            </div>

            <div className="space-y-3 text-xs">
              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
                <p className="text-[11px] font-semibold text-slate-300 mb-2">
                  Personalization Hooks Used
                </p>
                <ul className="space-y-1.5">
                  {(draft.personalization_hooks || []).map((hook, i) => (
                    <li key={i} className="text-slate-300 flex items-start gap-1.5">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0 mt-0.5" />
                      <span>{hook}</span>
                    </li>
                  ))}
                </ul>
              </div>

              <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3">
                <p className="text-[11px] font-semibold text-slate-300 mb-1">
                  Quality Gate Assessment
                </p>
                {(draft.quality_notes || []).map((note, i) => (
                  <p key={i} className="text-[11px] text-slate-400 leading-relaxed">
                    {note}
                  </p>
                ))}
              </div>
            </div>
          </div>
        ) : (
          <div className="bg-rose-950/20 border border-rose-500/30 rounded-xl p-4 text-xs text-rose-200 flex items-start gap-2.5">
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
            <div>
              <p className="font-semibold">Outreach Automatically Skipped (Disqualified Lead)</p>
              <p className="text-rose-200/80 mt-0.5">
                LangGraph conditional routing short-circuited Agent 3 because this lead scored{' '}
                <strong>{run.icp_score}/100</strong> (below the minimum ICP threshold), saving LLM
                tokens and keeping your HubSpot/Slack pipeline noise-free.
              </p>
            </div>
          </div>
        )}
      </div>

      {/* Row 3: Chronological LangGraph Execution Trace */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
        <h3 className="text-sm font-semibold text-slate-100 mb-3 flex items-center gap-2">
          <RefreshCw className="w-4 h-4 text-indigo-400" />
          LangGraph State Transitions & Self-Correction Trace
        </h3>
        <div className="space-y-2">
          {(run.execution_trace || []).map((step) => {
            const isWarn = step.status === 'retried' || step.status === 'failed';
            const isRecovered = step.status === 'recovered';
            return (
              <div
                key={step.step_index}
                className={`rounded-xl border px-3.5 py-2.5 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2 ${
                  isWarn
                    ? 'bg-amber-950/25 border-amber-500/40'
                    : isRecovered
                    ? 'bg-indigo-950/25 border-indigo-500/40'
                    : 'bg-slate-950/70 border-slate-800'
                }`}
              >
                <div className="space-y-0.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-300">
                      #{step.step_index}
                    </span>
                    <span className="font-semibold text-slate-100">{step.agent_label}</span>
                    <span className="text-[10px] uppercase font-semibold px-1.5 py-0.5 rounded bg-slate-800/90 text-slate-300">
                      {step.status} · attempt {step.attempt}
                    </span>
                    <span className="font-mono text-[11px] text-indigo-300">
                      {step.routing_decision}
                    </span>
                  </div>
                  <p className="text-slate-300 text-[11px]">{step.summary}</p>
                  {step.error_detail && (
                    <p className="text-amber-300 text-[11px] font-mono">
                      Error caught: {step.error_detail}
                    </p>
                  )}
                </div>
                <span className="font-mono text-[11px] text-slate-400 shrink-0">
                  {step.latency_ms} ms
                </span>
              </div>
            );
          })}
        </div>
      </div>
    </div>
  );
}

