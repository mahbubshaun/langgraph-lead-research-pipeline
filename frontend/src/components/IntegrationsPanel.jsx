import { useState } from 'react';
import {
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Save,
  Send,
  Terminal,
  Webhook,
} from 'lucide-react';

export default function IntegrationsPanel({
  apiBase,
  config,
  deliveries,
  onSaveConfig,
  onTestWebhook,
}) {
  const [draftConfig, setDraftConfig] = useState(
    config || {
      hubspot_webhook_url: '',
      slack_webhook_url: '',
      custom_webhook_url: '',
      min_icp_score: 45,
    }
  );
  const [saving, setSaving] = useState(false);
  const [savedOk, setSavedOk] = useState(false);
  const [testingTarget, setTestingTarget] = useState('');
  const [expandedId, setExpandedId] = useState(null);
  const [copiedCurl, setCopiedCurl] = useState(false);

  const inboundCurl = `curl -X POST "${apiBase}/api/webhooks/inbound" \\
  -H "Content-Type: application/json" \\
  -d '{
    "source": "Typeform / Webflow Inbound",
    "name": "Elena Vance",
    "email": "elena@vantageops.io",
    "role": "VP of Operations",
    "company": "VantageOps",
    "website": "https://vantageops.io",
    "message": "Looking to automate manual lead research into HubSpot and Slack."
  }'`;

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    try {
      await onSaveConfig({
        hubspot_webhook_url: draftConfig.hubspot_webhook_url || '',
        slack_webhook_url: draftConfig.slack_webhook_url || '',
        custom_webhook_url: draftConfig.custom_webhook_url || '',
        min_icp_score: Number(draftConfig.min_icp_score) || 45,
      });
      setSavedOk(true);
      setTimeout(() => setSavedOk(false), 2000);
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async (target) => {
    setTestingTarget(target);
    try {
      await onTestWebhook(target);
    } finally {
      setTestingTarget('');
    }
  };

  const handleCopyCurl = () => {
    navigator.clipboard.writeText(inboundCurl);
    setCopiedCurl(true);
    setTimeout(() => setCopiedCurl(false), 1800);
  };

  return (
    <div className="space-y-4">
      {/* Outbound Webhook Configuration */}
      <form
        onSubmit={handleSave}
        className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-4"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <Webhook className="w-4 h-4 text-indigo-400" />
            <h3 className="text-sm font-semibold text-slate-100">
              Third-Party Tool Integrations (HubSpot, Slack & n8n/Zapier)
            </h3>
          </div>
          <button
            type="submit"
            disabled={saving}
            className="inline-flex items-center gap-1.5 text-xs px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white font-semibold transition"
          >
            {savedOk ? <Check className="w-3.5 h-3.5" /> : <Save className="w-3.5 h-3.5" />}
            {savedOk ? 'Saved' : saving ? 'Saving...' : 'Save Settings'}
          </button>
        </div>

        <p className="text-xs text-slate-400">
          Leave URLs blank to run in verified <strong className="text-slate-200">Sandbox Mode</strong> (exact HubSpot CRM & Slack Block Kit JSON payloads are generated and logged below). Paste live webhook URLs to stream events in real time.
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3 text-xs">
          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-semibold text-slate-200">HubSpot CRM / Webhook URL</label>
              <button
                type="button"
                disabled={testingTarget === 'hubspot'}
                onClick={() => handleTest('hubspot')}
                className="inline-flex items-center gap-1 text-[11px] text-indigo-300 hover:text-indigo-200"
              >
                <Send className="w-3 h-3" />
                {testingTarget === 'hubspot' ? 'Testing...' : 'Test Ping'}
              </button>
            </div>
            <input
              type="text"
              value={draftConfig.hubspot_webhook_url || ''}
              onChange={(e) =>
                setDraftConfig((p) => ({ ...p, hubspot_webhook_url: e.target.value }))
              }
              placeholder="https://hooks.hubspot.com/... (or set HUBSPOT_ACCESS_TOKEN)"
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>

          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-semibold text-slate-200">Slack Incoming Webhook URL</label>
              <button
                type="button"
                disabled={testingTarget === 'slack'}
                onClick={() => handleTest('slack')}
                className="inline-flex items-center gap-1 text-[11px] text-indigo-300 hover:text-indigo-200"
              >
                <Send className="w-3 h-3" />
                {testingTarget === 'slack' ? 'Testing...' : 'Test Ping'}
              </button>
            </div>
            <input
              type="text"
              value={draftConfig.slack_webhook_url || ''}
              onChange={(e) =>
                setDraftConfig((p) => ({ ...p, slack_webhook_url: e.target.value }))
              }
              placeholder="https://hooks.slack.com/services/T000/B000/XXXX"
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>

          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-semibold text-slate-200">Custom HMAC Webhook (n8n / Zapier / Make)</label>
              <button
                type="button"
                disabled={testingTarget === 'custom'}
                onClick={() => handleTest('custom')}
                className="inline-flex items-center gap-1 text-[11px] text-indigo-300 hover:text-indigo-200"
              >
                <Send className="w-3 h-3" />
                {testingTarget === 'custom' ? 'Testing...' : 'Test Ping'}
              </button>
            </div>
            <input
              type="text"
              value={draftConfig.custom_webhook_url || ''}
              onChange={(e) =>
                setDraftConfig((p) => ({ ...p, custom_webhook_url: e.target.value }))
              }
              placeholder="https://hook.eu1.make.com/..."
              className="w-full rounded-lg bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>

          <div className="bg-slate-950/70 border border-slate-800 rounded-xl p-3 space-y-2">
            <div className="flex items-center justify-between">
              <label className="font-semibold text-slate-200">
                Minimum ICP Score for Outreach ({draftConfig.min_icp_score}/100)
              </label>
            </div>
            <input
              type="range"
              min={20}
              max={85}
              value={draftConfig.min_icp_score}
              onChange={(e) =>
                setDraftConfig((p) => ({ ...p, min_icp_score: Number(e.target.value) }))
              }
              className="w-full accent-indigo-500"
            />
            <p className="text-[11px] text-slate-400">
              Leads scoring below this threshold are auto-routed past Agent 3 to save tokens.
            </p>
          </div>
        </div>
      </form>

      {/* Inbound Webhook Trigger Snippet */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 space-y-2.5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2">
            <Terminal className="w-4 h-4 text-emerald-400" />
            <h3 className="text-sm font-semibold text-slate-100">
              Inbound Webhook Trigger (Typeform, Webflow, HubSpot Forms)
            </h3>
          </div>
          <button
            type="button"
            onClick={handleCopyCurl}
            className="inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 border border-slate-700"
          >
            {copiedCurl ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
            {copiedCurl ? 'Copied' : 'Copy cURL'}
          </button>
        </div>
        <pre className="bg-slate-950 border border-slate-800 rounded-xl p-3 text-[11px] text-emerald-300 overflow-x-auto font-mono">
          {inboundCurl}
        </pre>
      </div>

      {/* Live Delivery Audit Log */}
      <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4">
        <h3 className="text-sm font-semibold text-slate-100 mb-3">
          Recent Webhook Deliveries & Payload Inspector ({deliveries.length})
        </h3>
        {deliveries.length === 0 ? (
          <p className="text-xs text-slate-400 py-4 text-center">
            No webhook deliveries yet. Run a lead or click Test Ping above.
          </p>
        ) : (
          <div className="space-y-2">
            {deliveries.map((d) => {
              const isOpen = expandedId === d.id;
              return (
                <div
                  key={d.id}
                  className="bg-slate-950/70 border border-slate-800 rounded-xl overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => setExpandedId(isOpen ? null : d.id)}
                    className="w-full px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-left text-xs hover:bg-slate-900/60 transition"
                  >
                    <div className="flex items-center gap-2">
                      <span className="uppercase font-bold text-[10px] px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 border border-indigo-500/30">
                        {d.target}
                      </span>
                      <span
                        className={`text-[10px] px-2 py-0.5 rounded font-semibold ${
                          d.status === 'delivered'
                            ? 'bg-emerald-500/15 text-emerald-300'
                            : d.status === 'simulated'
                            ? 'bg-sky-500/15 text-sky-300'
                            : 'bg-rose-500/15 text-rose-300'
                        }`}
                      >
                        {d.status}
                      </span>
                      <span className="font-mono text-slate-300">{d.event_type}</span>
                      <span className="text-slate-500 font-mono text-[11px]">{d.run_id}</span>
                    </div>
                    <div className="flex items-center gap-2 text-slate-400 text-[11px]">
                      <span>{d.latency_ms}ms</span>
                      {isOpen ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
                    </div>
                  </button>
                  {isOpen && (
                    <div className="px-3.5 pb-3 pt-1 border-t border-slate-800/80 space-y-2">
                      <p className="text-[11px] text-slate-400">{d.response_summary}</p>
                      <pre className="bg-slate-900 border border-slate-800 rounded-lg p-3 text-[11px] text-slate-200 overflow-x-auto max-h-64 font-mono">
                        {JSON.stringify(d.payload, null, 2)}
                      </pre>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

