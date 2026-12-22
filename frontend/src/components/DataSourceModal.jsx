import { useState } from 'react';
import {
  CheckCircle2,
  Database,
  FileSpreadsheet,
  Globe,
  Layers,
  Upload,
  Webhook,
  X,
} from 'lucide-react';

const SOURCES = [
  {
    id: 'live_web_feed',
    title: 'Live Startup Feed (Show HN / RSS)',
    subtitle: 'Real startups launched today via Hacker News API or custom RSS URL (zero keys needed).',
    icon: Globe,
    needsUrl: true,
    urlLabel: 'Optional Custom RSS/Atom Feed URL (leave blank for live Show HN startups)',
    urlPlaceholder: 'https://news.ycombinator.com/rss (optional)',
  },
  {
    id: 'google_sheets',
    title: 'Google Sheets Live Sync',
    subtitle: 'Paste any public Google Sheet URL — auto-converts to CSV and deduplicates new rows.',
    icon: FileSpreadsheet,
    needsUrl: true,
    urlLabel: 'Google Sheet URL (Shared as "Anyone with link can view")',
    urlPlaceholder: 'https://docs.google.com/spreadsheets/d/.../edit',
  },
  {
    id: 'hubspot',
    title: 'HubSpot CRM Contacts Poller',
    subtitle: 'Polls real unenriched contacts from HubSpot CRM using HUBSPOT_ACCESS_TOKEN in .env.',
    icon: Webhook,
    needsUrl: false,
  },
  {
    id: 'queue',
    title: 'CSV Bulk Upload & Webhook Queue',
    subtitle: 'Upload a .csv file or push leads via POST /api/autopilot/queue for automatic draining.',
    icon: Layers,
    needsUrl: false,
  },
];

const SAMPLE_CSV = `company_name,company_url,contact_name,contact_email,contact_role,inbound_message
Linear,https://linear.app,Karri Saarinen,karri@linear.app,CEO,Scaling enterprise outbound workflows and CRM enrichment
PostHog,https://posthog.com,James Hawkins,james@posthog.com,Co-Founder,Automating inbound B2B lead qualification into HubSpot and Slack`;

export default function DataSourceModal({
  autopilot,
  onSaveSource,
  onUploadCsv,
  onClose,
}) {
  const [selectedSource, setSelectedSource] = useState(
    autopilot?.source_type || 'live_web_feed'
  );
  const [sourceUrl, setSourceUrl] = useState(autopilot?.source_url || '');
  const [csvText, setCsvText] = useState('');
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState('');
  const [errorMsg, setErrorMsg] = useState('');

  const activeMeta = SOURCES.find((s) => s.id === selectedSource) || SOURCES[0];

  const handleFilePick = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    const reader = new FileReader();
    reader.onload = (ev) => {
      setCsvText(String(ev.target?.result || ''));
    };
    reader.readAsText(file);
  };

  const handleApplySource = async (startNow) => {
    setSaving(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      await onSaveSource({
        enabled: startNow,
        source_type: selectedSource,
        source_url: sourceUrl,
      });
      setStatusMsg(
        startNow
          ? `Connected to ${activeMeta.title} and started Autopilot!`
          : `Saved ${activeMeta.title} as active data source.`
      );
      if (startNow) {
        setTimeout(() => onClose(), 650);
      }
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'Failed to update data source.');
    } finally {
      setSaving(false);
    }
  };

  const handleCsvSubmit = async () => {
    if (!csvText.trim()) {
      setErrorMsg('Upload a CSV file or paste CSV rows first.');
      return;
    }
    setSaving(true);
    setErrorMsg('');
    setStatusMsg('');
    try {
      const res = await onUploadCsv(csvText);
      setStatusMsg(
        `Queued ${res.rows_enqueued} real leads and started Autopilot automatically!`
      );
      setTimeout(() => onClose(), 800);
    } catch (err) {
      setErrorMsg(err?.response?.data?.detail || 'CSV upload failed.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-2xl w-full p-6 shadow-2xl space-y-5 max-h-[90vh] overflow-y-auto custom-scroll">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-indigo-500/15 border border-indigo-500/30 text-indigo-400">
              <Database className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-white">
                Configure Real Autopilot Data Source
              </h2>
              <p className="text-xs text-slate-400">
                Connect a live external source so the LangGraph pipeline ingests and enriches real leads automatically
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-slate-400 hover:text-white p-1"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Source Cards */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
          {SOURCES.map((src) => {
            const Icon = src.icon;
            const active = selectedSource === src.id;
            return (
              <button
                key={src.id}
                type="button"
                onClick={() => {
                  setSelectedSource(src.id);
                  setErrorMsg('');
                  setStatusMsg('');
                }}
                className={`text-left p-3.5 rounded-xl border transition-all ${
                  active
                    ? 'bg-indigo-950/40 border-indigo-500 text-white shadow-lg shadow-indigo-500/10'
                    : 'bg-slate-950/70 border-slate-800 text-slate-300 hover:border-slate-700'
                }`}
              >
                <div className="flex items-center gap-2 mb-1">
                  <Icon
                    className={`w-4 h-4 ${
                      active ? 'text-indigo-400' : 'text-slate-400'
                    }`}
                  />
                  <span className="text-xs font-semibold">{src.title}</span>
                </div>
                <p className="text-[11px] text-slate-400 leading-relaxed">
                  {src.subtitle}
                </p>
              </button>
            );
          })}
        </div>

        {/* Source-specific Configuration */}
        {activeMeta.needsUrl && (
          <div className="space-y-1.5 bg-slate-950/70 border border-slate-800 rounded-xl p-3.5">
            <label className="block text-xs font-medium text-slate-200">
              {activeMeta.urlLabel}
            </label>
            <input
              type="text"
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              placeholder={activeMeta.urlPlaceholder}
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
        )}

        {selectedSource === 'hubspot' && (
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 text-xs text-slate-300 space-y-1">
            <p className="font-semibold text-white">HubSpot Private App Token</p>
            <p className="text-slate-400">
              Set <code className="text-indigo-300">HUBSPOT_ACCESS_TOKEN</code> in{' '}
              <code className="text-slate-300">backend/.env</code> with{' '}
              <code className="text-slate-300">crm.objects.contacts.read</code> scope. Autopilot
              will automatically poll new contacts and skip already-processed IDs.
            </p>
          </div>
        )}

        {selectedSource === 'queue' && (
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-xs font-semibold text-slate-200 flex items-center gap-1.5">
                <Upload className="w-3.5 h-3.5 text-indigo-400" />
                Upload or Paste Real Lead CSV ({autopilot?.pending_queue_count || 0} pending in queue)
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setCsvText(SAMPLE_CSV)}
                  className="text-[11px] text-indigo-300 hover:text-indigo-200 underline"
                >
                  Load Real Sample CSV
                </button>
                <label className="cursor-pointer text-[11px] px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700">
                  Choose .csv file
                  <input
                    type="file"
                    accept=".csv,text/csv"
                    onChange={handleFilePick}
                    className="hidden"
                  />
                </label>
              </div>
            </div>
            <textarea
              rows={5}
              value={csvText}
              onChange={(e) => setCsvText(e.target.value)}
              placeholder="company_name,company_url,contact_name,contact_email,contact_role,inbound_message"
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-3 py-2 text-[11px] font-mono text-slate-200 focus:outline-none focus:border-indigo-500"
            />
            <button
              type="button"
              disabled={saving}
              onClick={handleCsvSubmit}
              className="w-full py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-xs font-semibold transition"
            >
              {saving ? 'Queueing...' : 'Enqueue CSV Leads & Start Autopilot'}
            </button>
          </div>
        )}

        {errorMsg && (
          <div className="text-xs text-rose-300 bg-rose-950/40 border border-rose-500/40 rounded-xl px-3 py-2">
            {errorMsg}
          </div>
        )}
        {statusMsg && (
          <div className="text-xs text-emerald-300 bg-emerald-950/40 border border-emerald-500/40 rounded-xl px-3 py-2 flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 shrink-0" />
            {statusMsg}
          </div>
        )}

        {selectedSource !== 'queue' && (
          <div className="flex items-center justify-end gap-2 pt-2 border-t border-slate-800">
            <button
              type="button"
              disabled={saving}
              onClick={() => handleApplySource(false)}
              className="px-3.5 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-medium"
            >
              Save Only
            </button>
            <button
              type="button"
              disabled={saving}
              onClick={() => handleApplySource(true)}
              className="px-4 py-2 rounded-xl bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow-lg shadow-emerald-600/20"
            >
              {saving ? 'Connecting...' : 'Save & Start Autopilot'}
            </button>
          </div>
        )}
      </div>
    </div>
  );
}

