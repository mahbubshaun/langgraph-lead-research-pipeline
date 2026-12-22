import { useCallback, useEffect, useRef, useState } from 'react';
import axios from 'axios';
import {
  Activity,
  BarChart3,
  Calculator,
  Cpu,
  Database,
  Download,
  GitBranch,
  ListChecks,
  Radio,
  RefreshCw,
  Trash2,
  Webhook,
} from 'lucide-react';
import WorkflowGraph from './components/WorkflowGraph';
import LeadInputPanel, { DEMO_PRESETS } from './components/LeadInputPanel';
import PipelineInspector from './components/PipelineInspector';
import IntegrationsPanel from './components/IntegrationsPanel';
import RoiCalculatorModal from './components/RoiCalculatorModal';
import DataSourceModal from './components/DataSourceModal';

const API_BASE = (import.meta.env.VITE_API_URL || 'http://127.0.0.1:8000').replace(/\/$/, '');

const SOURCE_LABELS = {
  live_web_feed: 'Live Startup Feed',
  google_sheets: 'Google Sheets',
  hubspot: 'HubSpot CRM',
  queue: 'CSV / Queue',
};

const TIER_BADGE = {
  Hot: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
  Warm: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
  Nurture: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
  Disqualified: 'bg-rose-500/15 text-rose-300 border-rose-500/30',
};

export default function App() {
  const [health, setHealth] = useState(null);
  const [runs, setRuns] = useState([]);
  const [activeRun, setActiveRun] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [webhookConfig, setWebhookConfig] = useState(null);
  const [deliveries, setDeliveries] = useState([]);
  const [form, setForm] = useState({ ...DEMO_PRESETS[0].data });
  const [activeTab, setActiveTab] = useState('inspector');
  const [isRunning, setIsRunning] = useState(false);
  const [errorBanner, setErrorBanner] = useState('');
  const [showRoiModal, setShowRoiModal] = useState(false);
  const [showSourceModal, setShowSourceModal] = useState(false);
  const [autopilot, setAutopilot] = useState({
    enabled: false,
    source_type: 'live_web_feed',
    source_url: '',
    interval_seconds: 15,
    runs_completed: 0,
    pending_queue_count: 0,
    currently_processing: false,
    current_lead_label: '',
    last_source_message: '',
    last_run_id: null,
    next_run_in_seconds: null,
  });
  const [togglingAutopilot, setTogglingAutopilot] = useState(false);
  const lastAutopilotRunRef = useRef(null);

  const loadAll = useCallback(async (selectNewest = false) => {
    try {
      const [hRes, rRes, aRes, cRes, dRes, apRes] = await Promise.all([
        axios.get(`${API_BASE}/health`),
        axios.get(`${API_BASE}/api/pipeline/runs`),
        axios.get(`${API_BASE}/api/analytics`),
        axios.get(`${API_BASE}/api/webhooks/config`),
        axios.get(`${API_BASE}/api/webhooks/deliveries`),
        axios.get(`${API_BASE}/api/autopilot/status`),
      ]);
      setHealth(hRes.data);
      setRuns(rRes.data);
      setAnalytics(aRes.data);
      setWebhookConfig(cRes.data);
      setDeliveries(dRes.data);
      setAutopilot(apRes.data);
      if (apRes.data?.last_run_id) {
        lastAutopilotRunRef.current = apRes.data.last_run_id;
      }
      setActiveRun((prev) => (selectNewest ? rRes.data[0] || prev : prev || rRes.data[0] || null));
    } catch (err) {
      console.error('Failed loading dashboard state:', err);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  // Poll autopilot status while Autopilot Mode is enabled so runs appear hands-free
  useEffect(() => {
    if (!autopilot.enabled) return undefined;
    const timer = setInterval(async () => {
      try {
        const res = await axios.get(`${API_BASE}/api/autopilot/status`);
        const nextStatus = res.data;
        setAutopilot(nextStatus);
        if (
          nextStatus.last_run_id &&
          nextStatus.last_run_id !== lastAutopilotRunRef.current
        ) {
          lastAutopilotRunRef.current = nextStatus.last_run_id;
          await loadAll(true);
        }
      } catch (err) {
        console.error('Autopilot poll error:', err);
      }
    }, 1500);
    return () => clearInterval(timer);
  }, [autopilot.enabled, loadAll]);

  const updateAutopilot = async (patch) => {
    setTogglingAutopilot(true);
    setErrorBanner('');
    try {
      const payload = {
        enabled: patch.enabled ?? autopilot.enabled,
        source_type: patch.source_type ?? autopilot.source_type,
        source_url: patch.source_url ?? autopilot.source_url,
        interval_seconds: patch.interval_seconds ?? autopilot.interval_seconds,
      };
      const res = await axios.post(`${API_BASE}/api/autopilot/toggle`, payload);
      setAutopilot(res.data);
    } catch (err) {
      setErrorBanner(
        err?.response?.data?.detail || 'Could not update Autopilot mode.'
      );
      throw err;
    } finally {
      setTogglingAutopilot(false);
    }
  };

  const handleUploadCsv = async (csvText) => {
    const res = await axios.post(`${API_BASE}/api/autopilot/upload-csv`, {
      csv_text: csvText,
      source_name: 'CSV Bulk Upload',
      auto_start: true,
    });
    if (res.data?.autopilot) {
      setAutopilot(res.data.autopilot);
    }
    return res.data;
  };

  const handleRunPipeline = async (payload) => {
    setIsRunning(true);
    setErrorBanner('');
    try {
      const res = await axios.post(`${API_BASE}/api/pipeline/run`, payload);
      setActiveRun(res.data);
      setActiveTab('inspector');
      await loadAll();
    } catch (err) {
      setErrorBanner(
        err?.response?.data?.detail ||
          'Could not execute pipeline. Ensure the FastAPI backend is running on port 8000.'
      );
    } finally {
      setIsRunning(false);
    }
  };

  const handleRedispatch = async (runId) => {
    await axios.post(`${API_BASE}/api/pipeline/runs/${runId}/redispatch`);
    await loadAll();
  };

  const handleDeleteRun = async (runId) => {
    await axios.delete(`${API_BASE}/api/pipeline/runs/${runId}`);
    if (activeRun?.run_id === runId) {
      setActiveRun(null);
    }
    await loadAll();
  };

  const handleSaveWebhookConfig = async (payload) => {
    const res = await axios.put(`${API_BASE}/api/webhooks/config`, payload);
    setWebhookConfig(res.data);
  };

  const handleTestWebhook = async (target) => {
    await axios.post(`${API_BASE}/api/webhooks/test`, { target });
    await loadAll();
  };

  const handleExportCsv = () => {
    if (!runs.length) return;
    const headers = [
      'Run ID',
      'Company',
      'Contact',
      'Email',
      'ICP Score',
      'Tier',
      'Self Corrections',
      'Status',
      'Draft Subject',
    ];
    const rows = runs.map((r) => [
      r.run_id,
      r.lead_profile?.company_name || '',
      r.lead_profile?.contact_name || '',
      r.lead_profile?.contact_email || '',
      r.icp_score,
      r.icp_tier,
      r.self_corrections,
      r.status,
      r.outreach_draft?.subject || '',
    ]);
    const csv = [headers, ...rows]
      .map((row) => row.map((v) => `"${String(v).replace(/"/g, '""')}"`).join(','))
      .join('\n');
    const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = 'leadflow-multi-agent-runs.csv';
    a.click();
    URL.revokeObjectURL(url);
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100 flex flex-col">
      {/* Top Executive Navigation Bar */}
      <header className="sticky top-0 z-30 bg-slate-950/90 backdrop-blur border-b border-slate-800/90">
        <div className="max-w-[1440px] mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div className="h-9 w-9 rounded-xl bg-gradient-to-br from-indigo-500 to-violet-600 flex items-center justify-center shadow-lg shadow-indigo-500/20">
              <GitBranch className="w-5 h-5 text-white" />
            </div>
            <div>
              <h1 className="text-sm sm:text-base font-bold text-white tracking-tight flex items-center gap-2">
                LeadFlow AI
                <span className="hidden sm:inline-block text-[10px] font-semibold uppercase tracking-wider px-2 py-0.5 rounded-full bg-emerald-500/15 text-emerald-300 border border-emerald-500/30">
                  LangGraph Multi-Agent
                </span>
              </h1>
              <p className="text-[11px] text-slate-400">
                Autonomous Lead Scraping → Web Research & ICP Scoring → HubSpot & Slack Outreach
              </p>
            </div>
          </div>

          <div className="flex items-center gap-2">
            {/* Autopilot Toggle Control */}
            <div className="flex items-center gap-1.5 bg-slate-900 border border-slate-800 rounded-xl p-1">
              <button
                type="button"
                disabled={togglingAutopilot}
                onClick={() => updateAutopilot({ enabled: !autopilot.enabled })}
                className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs font-semibold transition ${
                  autopilot.enabled
                    ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/40 shadow-sm shadow-emerald-500/20'
                    : 'bg-slate-800 text-slate-300 hover:text-white border border-slate-700'
                }`}
                title="Automatically ingest & process leads from your real data source"
              >
                <Radio
                  className={`w-3.5 h-3.5 ${
                    autopilot.enabled ? 'text-emerald-400 animate-pulse' : 'text-slate-400'
                  }`}
                />
                Autopilot: {autopilot.enabled ? 'ON' : 'OFF'}
              </button>
              <button
                type="button"
                onClick={() => setShowSourceModal(true)}
                className="inline-flex items-center gap-1 px-2 py-1 rounded-lg bg-slate-950 hover:bg-slate-800 border border-slate-800 text-[11px] text-indigo-300 font-medium transition"
                title="Configure real Autopilot data source (Show HN, Google Sheets, HubSpot, CSV)"
              >
                <Database className="w-3 h-3" />
                <span className="hidden md:inline">
                  {SOURCE_LABELS[autopilot.source_type] || 'Data Source'}
                </span>
              </button>
              <select
                value={autopilot.interval_seconds}
                onChange={(e) =>
                  updateAutopilot({ interval_seconds: Number(e.target.value) })
                }
                aria-label="Autopilot interval"
                className="bg-slate-950 border border-slate-800 rounded-lg px-1.5 py-1 text-[11px] text-slate-300 focus:outline-none focus:border-indigo-500"
              >
                <option value={10}>10s</option>
                <option value={15}>15s</option>
                <option value={30}>30s</option>
                <option value={60}>60s</option>
              </select>
            </div>

            {health && (
              <div className="hidden xl:flex items-center gap-1.5 text-[11px]">
                <span className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-800 text-slate-300">
                  LLM: <strong className="text-indigo-300">{health.llm_provider}</strong>
                </span>
                <span className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-800 text-slate-300">
                  Search: <strong className="text-emerald-300">{health.search_provider}</strong>
                </span>
              </div>
            )}
            <button
              type="button"
              onClick={() => setShowRoiModal(true)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-600/20 hover:bg-emerald-600/30 border border-emerald-500/40 text-emerald-300 text-xs font-semibold transition"
            >
              <Calculator className="w-3.5 h-3.5" />
              <span className="hidden sm:inline">€ ROI Calculator</span>
              <span className="sm:hidden">ROI</span>
            </button>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-[1440px] w-full mx-auto px-4 sm:px-6 py-5 space-y-5 flex-1">
        {errorBanner && (
          <div className="bg-rose-950/40 border border-rose-500/40 text-rose-200 px-4 py-3 rounded-xl text-xs">
            {errorBanner}
          </div>
        )}

        {autopilot.enabled && (
          <div className="bg-emerald-950/30 border border-emerald-500/40 rounded-2xl px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-2.5">
              <span className="inline-flex h-2.5 w-2.5 rounded-full bg-emerald-400 animate-ping" />
              <span className="font-semibold text-emerald-200">
                Autopilot [{SOURCE_LABELS[autopilot.source_type] || autopilot.source_type}]
              </span>
              <span className="text-emerald-300/90">
                {autopilot.currently_processing
                  ? `Processing ${autopilot.current_lead_label || 'real lead'} through LangGraph...`
                  : `Next poll in ${autopilot.next_run_in_seconds ?? autopilot.interval_seconds}s`}
              </span>
              <span className="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-300 font-mono text-[11px]">
                {autopilot.runs_completed} auto-run{autopilot.runs_completed === 1 ? '' : 's'}
              </span>
              {autopilot.last_source_message && (
                <span className="hidden lg:inline text-[11px] text-slate-300 truncate max-w-md">
                  · {autopilot.last_source_message}
                </span>
              )}
            </div>

            <button
              type="button"
              onClick={() => setShowSourceModal(true)}
              className="text-[11px] px-2.5 py-1 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/30 text-emerald-200 font-medium transition"
            >
              Switch Source / Upload CSV
            </button>
          </div>
        )}

        {/* Live LangGraph Visualizer */}
        <WorkflowGraph
          activeRun={activeRun}
          isRunning={isRunning || autopilot.currently_processing}
        />

        {/* Two-Column Command Console */}
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Left Column: Lead Ingestion & Fault Simulator */}
          <div className="lg:col-span-4 xl:col-span-3">
            <LeadInputPanel
              form={form}
              setForm={setForm}
              onRun={handleRunPipeline}
              isRunning={isRunning}
            />
          </div>

          {/* Right Column: Tabbed Inspector / CRM / Webhooks / Analytics */}
          <div className="lg:col-span-8 xl:col-span-9 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 bg-slate-900/70 border border-slate-800 rounded-xl p-1.5">
              <div className="flex flex-wrap items-center gap-1">
                {[
                  { id: 'inspector', label: 'Pipeline Inspector', icon: Cpu },
                  { id: 'runs', label: `Runs & CRM (${runs.length})`, icon: ListChecks },
                  { id: 'webhooks', label: `HubSpot & Slack (${deliveries.length})`, icon: Webhook },
                  { id: 'analytics', label: 'Analytics & Savings', icon: BarChart3 },
                ].map((tab) => {
                  const Icon = tab.icon;
                  const active = activeTab === tab.id;
                  return (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setActiveTab(tab.id)}
                      className={`inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition ${
                        active
                          ? 'bg-indigo-600 text-white shadow'
                          : 'text-slate-400 hover:text-slate-200 hover:bg-slate-800/70'
                      }`}
                    >
                      <Icon className="w-3.5 h-3.5" />
                      {tab.label}
                    </button>
                  );
                })}
              </div>

              {activeTab === 'runs' && runs.length > 0 && (
                <button
                  type="button"
                  onClick={handleExportCsv}
                  className="inline-flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
                >
                  <Download className="w-3.5 h-3.5" />
                  Export CSV
                </button>
              )}
            </div>

            {activeTab === 'inspector' && (
              <PipelineInspector run={activeRun} onRedispatch={handleRedispatch} />
            )}

            {activeTab === 'runs' && (
              <div className="bg-slate-900/80 border border-slate-800 rounded-2xl overflow-hidden">
                {runs.length === 0 ? (
                  <p className="text-xs text-slate-400 text-center py-10">
                    No pipeline runs yet. Trigger a demo lead from the left panel.
                  </p>
                ) : (
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="bg-slate-950/70 text-slate-400 border-b border-slate-800">
                        <tr>
                          <th className="px-4 py-3 font-medium">Company / Contact</th>
                          <th className="px-4 py-3 font-medium">ICP Score</th>
                          <th className="px-4 py-3 font-medium">Self-Corrections</th>
                          <th className="px-4 py-3 font-medium">Latency</th>
                          <th className="px-4 py-3 font-medium text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-800/80">
                        {runs.map((r) => (
                          <tr
                            key={r.run_id}
                            onClick={() => {
                              setActiveRun(r);
                              setActiveTab('inspector');
                            }}
                            className="hover:bg-slate-800/50 cursor-pointer transition"
                          >
                            <td className="px-4 py-3">
                              <p className="font-semibold text-slate-100">
                                {r.lead_profile?.company_name || r.input_data?.company_name}
                              </p>
                              <p className="text-[11px] text-slate-400">
                                {r.lead_profile?.contact_name} · {r.lead_profile?.contact_role}
                              </p>
                            </td>
                            <td className="px-4 py-3">
                              <span
                                className={`inline-flex items-center px-2 py-0.5 rounded-full border text-[11px] font-semibold ${
                                  TIER_BADGE[r.icp_tier] || TIER_BADGE.Warm
                                }`}
                              >
                                {r.icp_tier} · {r.icp_score}
                              </span>
                            </td>
                            <td className="px-4 py-3">
                              {r.self_corrections > 0 ? (
                                <span className="inline-flex items-center gap-1 text-amber-300 font-medium">
                                  <RefreshCw className="w-3 h-3" />
                                  {r.self_corrections} loop{r.self_corrections > 1 ? 's' : ''}
                                </span>
                              ) : (
                                <span className="text-slate-500">0</span>
                              )}
                            </td>
                            <td className="px-4 py-3 font-mono text-slate-400">
                              {r.duration_ms}ms
                            </td>
                            <td
                              className="px-4 py-3 text-right"
                              onClick={(e) => e.stopPropagation()}
                            >
                              <button
                                type="button"
                                onClick={() => handleDeleteRun(r.run_id)}
                                className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-500/10"
                                title="Delete run"
                              >
                                <Trash2 className="w-3.5 h-3.5" />
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            {activeTab === 'webhooks' && (
              <IntegrationsPanel
                apiBase={API_BASE}
                config={webhookConfig}
                deliveries={deliveries}
                onSaveConfig={handleSaveWebhookConfig}
                onTestWebhook={handleTestWebhook}
              />
            )}

            {activeTab === 'analytics' && analytics && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                  {[
                    { label: 'Total Leads Processed', value: analytics.total_runs, accent: 'text-white' },
                    { label: 'Avg ICP Fit Score', value: `${analytics.avg_icp_score}/100`, accent: 'text-indigo-300' },
                    { label: 'Fault Recovery Rate', value: `${analytics.recovery_rate}%`, accent: 'text-amber-300' },
                    { label: 'Est. Ops Value Saved', value: `€${analytics.estimated_value_eur}`, accent: 'text-emerald-400' },
                  ].map((kpi) => (
                    <div
                      key={kpi.label}
                      className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4"
                    >
                      <p className="text-[11px] text-slate-400">{kpi.label}</p>
                      <p className={`text-2xl font-bold mt-1 ${kpi.accent}`}>{kpi.value}</p>
                    </div>
                  ))}
                </div>

                <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-5 space-y-3">
                  <h3 className="text-sm font-semibold text-slate-100 flex items-center gap-2">
                    <Activity className="w-4 h-4 text-emerald-400" />
                    ICP Tier Distribution & Automation Impact
                  </h3>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
                    {['Hot', 'Warm', 'Nurture', 'Disqualified'].map((tier) => (
                      <div
                        key={tier}
                        className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 flex items-center justify-between"
                      >
                        <span className="text-slate-300">{tier}</span>
                        <span className="font-mono font-bold text-white">
                          {analytics.tier_breakdown?.[tier] || 0}
                        </span>
                      </div>
                    ))}
                  </div>
                  <p className="text-xs text-slate-400 pt-1">
                    Estimated <strong className="text-slate-200">{analytics.estimated_hours_saved} hours</strong> of manual scraping, web research, ICP scoring, and HubSpot/Slack entry eliminated across {analytics.total_runs} autonomous runs ({analytics.total_self_corrections} automatic self-correction loops executed without human intervention).
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>
      </main>

      {showRoiModal && <RoiCalculatorModal onClose={() => setShowRoiModal(false)} />}
      {showSourceModal && (
        <DataSourceModal
          autopilot={autopilot}
          onSaveSource={updateAutopilot}
          onUploadCsv={handleUploadCsv}
          onClose={() => setShowSourceModal(false)}
        />
      )}
    </div>
  );
}
