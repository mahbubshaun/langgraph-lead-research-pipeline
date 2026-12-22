import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Globe,
  Mail,
  RefreshCw,
  Search,
  ShieldCheck,
  Webhook,
} from 'lucide-react';

const MAIN_NODES = [
  {
    id: 'scraper_agent',
    title: 'Agent 1: Scraper',
    subtitle: 'Inbound URL & signal extraction',
    icon: Globe,
  },
  {
    id: 'research_agent',
    title: 'Agent 2: Research',
    subtitle: 'Web Search APIs & ICP scoring',
    icon: Search,
    cyclicLabel: 'Re-search if conf < 65%',
  },
  {
    id: 'outreach_agent',
    title: 'Agent 3: Outreach',
    subtitle: 'Hyper-personalized email draft',
    icon: Mail,
  },
  {
    id: 'quality_check',
    title: 'Quality Gate',
    subtitle: 'Personalization & brevity critic',
    icon: ShieldCheck,
    cyclicLabel: 'Rewrite if score < 75',
  },
  {
    id: 'webhook_dispatcher',
    title: 'HubSpot & Slack',
    subtitle: 'CRM sync & Block Kit webhooks',
    icon: Webhook,
  },
];

function summarizeNodeState(nodeId, trace = []) {
  const steps = trace.filter((t) => t.node === nodeId);
  if (steps.length === 0) {
    return { executed: false, attempts: 0, status: 'idle', latencyMs: 0 };
  }
  const totalLatency = steps.reduce((acc, s) => acc + (s.latency_ms || 0), 0);
  const last = steps[steps.length - 1];
  const hadRetry = steps.length > 1 || steps.some((s) => s.status === 'retried' || s.status === 'failed');
  return {
    executed: true,
    attempts: steps.length,
    status: last.status,
    hadRetry,
    latencyMs: totalLatency,
  };
}

export default function WorkflowGraph({ activeRun, isRunning }) {
  const trace = activeRun?.execution_trace || [];
  const errorStats = summarizeNodeState('error_handler', trace);
  const selfCorrections = activeRun?.self_corrections || 0;

  return (
    <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 shadow-xl">
      <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
        <div className="flex items-center gap-2">
          <span className="inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400 animate-pulse" />
          <h2 className="text-sm font-semibold text-slate-100 tracking-tight">
            LangGraph StateGraph — Live Multi-Agent Topology
          </h2>
          <span className="text-[11px] px-2 py-0.5 rounded-full bg-indigo-500/15 text-indigo-300 border border-indigo-500/30 font-medium">
            Stateful + Cyclic Routing
          </span>
        </div>

        <div className="flex items-center gap-2 text-xs">
          {activeRun ? (
            <>
              <span className="px-2.5 py-1 rounded-lg bg-slate-800 text-slate-300 border border-slate-700">
                Run <span className="font-mono text-indigo-300">{activeRun.run_id}</span>
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-slate-800 text-slate-300 border border-slate-700">
                {activeRun.duration_ms} ms
              </span>
              {selfCorrections > 0 && (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-amber-500/15 text-amber-300 border border-amber-500/30 font-medium">
                  <RefreshCw className="w-3 h-3" />
                  {selfCorrections} Self-Correction{selfCorrections > 1 ? 's' : ''}
                </span>
              )}
            </>
          ) : (
            <span className="text-slate-400">
              Run a lead below to inspect live state transitions
            </span>
          )}
        </div>
      </div>

      {/* Main horizontal node pipeline */}
      <div className="grid grid-cols-1 md:grid-cols-5 gap-2.5 items-stretch">
        {MAIN_NODES.map((node, idx) => {
          const Icon = node.icon;
          const stats = summarizeNodeState(node.id, trace);
          const isDisqualifiedSkip =
            activeRun?.status === 'disqualified' &&
            (node.id === 'outreach_agent' || node.id === 'quality_check');

          let cardClass = 'bg-slate-950/70 border-slate-800 text-slate-400';
          let badge = null;

          if (isRunning) {
            cardClass = 'bg-indigo-950/30 border-indigo-500/40 text-indigo-200 animate-pulse';
          } else if (isDisqualifiedSkip) {
            cardClass = 'bg-slate-950/40 border-slate-800/70 border-dashed text-slate-500 opacity-70';
            badge = (
              <span className="text-[10px] px-1.5 py-0.5 rounded bg-slate-800 text-slate-400">
                Skipped
              </span>
            );
          } else if (stats.executed) {
            if (stats.hadRetry) {
              cardClass = 'bg-amber-950/25 border-amber-500/50 text-amber-100';
              badge = (
                <span className="inline-flex items-center gap-0.5 text-[10px] px-1.5 py-0.5 rounded bg-amber-500/20 text-amber-300 font-semibold">
                  <RefreshCw className="w-2.5 h-2.5" />
                  {stats.attempts}x
                </span>
              );
            } else {
              cardClass = 'bg-emerald-950/20 border-emerald-500/40 text-emerald-100';
              badge = (
                <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0" />
              );
            }
          }

          return (
            <div key={node.id} className="relative flex items-stretch">
              <div
                className={`w-full rounded-xl border p-3 transition-all flex flex-col justify-between ${cardClass}`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2 min-w-0">
                    <div className="p-1.5 rounded-lg bg-slate-900/90 border border-slate-700/70 shrink-0">
                      <Icon className="w-3.5 h-3.5 text-indigo-400" />
                    </div>
                    <div className="min-w-0">
                      <p className="text-xs font-semibold truncate">{node.title}</p>
                      <p className="text-[10px] text-slate-400 leading-tight mt-0.5">
                        {node.subtitle}
                      </p>
                    </div>
                  </div>
                  {badge}
                </div>

                <div className="mt-2.5 pt-2 border-t border-slate-800/80 flex items-center justify-between text-[10px]">
                  {node.cyclicLabel ? (
                    <span className="inline-flex items-center gap-1 text-indigo-300/90">
                      <RefreshCw className="w-2.5 h-2.5" />
                      {node.cyclicLabel}
                    </span>
                  ) : (
                    <span className="text-slate-500 font-mono">{node.id}</span>
                  )}
                  {stats.executed && (
                    <span className="font-mono text-slate-400">{stats.latencyMs}ms</span>
                  )}
                </div>
              </div>

              {idx < MAIN_NODES.length - 1 && (
                <div className="hidden md:flex items-center justify-center -mx-1.5 z-10 text-slate-600">
                  <ArrowRight className="w-4 h-4" />
                </div>
              )}
            </div>
          );
        })}
      </div>

      {/* Bottom Error-Handling & Self-Correction Loop bar */}
      <div
        className={`mt-3 rounded-xl border px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 transition-all ${
          errorStats.executed
            ? 'bg-amber-950/30 border-amber-500/50 text-amber-100'
            : 'bg-slate-950/60 border-slate-800 border-dashed text-slate-400'
        }`}
      >
        <div className="flex items-center gap-2.5">
          <div
            className={`p-1.5 rounded-lg ${
              errorStats.executed ? 'bg-amber-500/20 text-amber-300' : 'bg-slate-900 text-slate-500'
            }`}
          >
            <AlertTriangle className="w-4 h-4" />
          </div>
          <div>
            <p className="text-xs font-semibold flex items-center gap-2">
              Error-Handling Node & Automatic Self-Correction Loop
              <span className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-slate-900 text-slate-400 border border-slate-700">
                error_handler
              </span>
            </p>
            <p className="text-[11px] text-slate-400">
              Catches scrape timeouts, API failures, or malformed outputs, switches to fallback strategy, and cyclically retries the failed agent.
            </p>
          </div>
        </div>
        <div className="text-xs font-medium">
          {errorStats.executed ? (
            <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-amber-500/20 text-amber-200 border border-amber-500/40">
              <RefreshCw className="w-3.5 h-3.5" />
              Recovered {errorStats.attempts} fault{errorStats.attempts > 1 ? 's' : ''} ({errorStats.latencyMs}ms)
            </span>
          ) : (
            <span className="text-[11px] text-slate-500">Standby — zero unhandled faults</span>
          )}
        </div>
      </div>
    </div>
  );
}

