import { FlaskConical, Play, Sparkles, Zap } from 'lucide-react';

export const DEMO_PRESETS = [
  {
    id: 'hot-saas',
    label: 'Hot B2B SaaS Lead',
    badge: 'ICP 85+',
    badgeClass: 'bg-emerald-500/15 text-emerald-300 border-emerald-500/30',
    data: {
      contact_name: 'Elena Vance',
      contact_email: 'elena@vantageops.io',
      contact_role: 'VP of Operations',
      company_name: 'VantageOps',
      company_url: 'https://vantageops.io',
      inbound_source: 'Pricing Page Demo Request',
      inbound_message:
        'Our SDR team spends 20+ hours/week manually researching inbound SaaS leads and copy-pasting notes into HubSpot and Slack. Looking to automate this end-to-end.',
      simulate_error: 'none',
    },
  },
  {
    id: 'fault-scrape',
    label: 'Scrape Fault -> Auto-Recover',
    badge: 'Self-Correct',
    badgeClass: 'bg-amber-500/15 text-amber-300 border-amber-500/30',
    data: {
      contact_name: 'Marcus Chen',
      contact_email: 'marcus@finscale.io',
      contact_role: 'Co-Founder & COO',
      company_name: 'FinScale Payments',
      company_url: 'https://finscale.io',
      inbound_source: 'Typeform Inbound Webhook',
      inbound_message:
        'Series A B2B fintech scaling outbound. Need an autonomous multi-agent workflow to enrich companies via web search and draft HubSpot emails.',
      simulate_error: 'scrape_timeout',
    },
  },
  {
    id: 'cyclic-research',
    label: 'Low Confidence -> Re-Search',
    badge: 'Cyclic Loop',
    badgeClass: 'bg-indigo-500/15 text-indigo-300 border-indigo-500/30',
    data: {
      contact_name: 'Claire Dupont',
      contact_email: 'claire@logiflow.eu',
      contact_role: 'Head of RevOps',
      company_name: 'LogiFlow Europe',
      company_url: 'https://logiflow.eu',
      inbound_source: 'LinkedIn Inbound Form',
      inbound_message:
        'Managing 400+ monthly inbound freight & logistics inquiries. Slow speed-to-lead and manual ICP scoring are costing us enterprise deals.',
      simulate_error: 'low_research_confidence',
    },
  },
  {
    id: 'quality-rewrite',
    label: 'Quality Gate -> Rewrite',
    badge: 'Critic Loop',
    badgeClass: 'bg-violet-500/15 text-violet-300 border-violet-500/30',
    data: {
      contact_name: 'Jonas Weber',
      contact_email: 'jonas@cloudgrid.de',
      contact_role: 'Founder & CEO',
      company_name: 'CloudGrid Systems',
      company_url: 'https://cloudgrid.de',
      inbound_source: 'Website Contact Form',
      inbound_message:
        'Our cold and warm follow-ups feel too generic. Want AI-researched outreach drafts pushed directly to Slack for 1-click founder approval.',
      simulate_error: 'generic_outreach_draft',
    },
  },
  {
    id: 'disqualified',
    label: 'Low-Fit Lead -> Auto-Skip',
    badge: 'Routing',
    badgeClass: 'bg-slate-700/60 text-slate-300 border-slate-600',
    data: {
      contact_name: 'Sam Taylor',
      contact_email: 'sam.student@gmail.com',
      contact_role: 'Student',
      company_name: 'Personal Blog',
      company_url: '',
      inbound_source: 'Blog Newsletter',
      inbound_message:
        'Just browsing for a free template for my university homework assignment, no budget.',
      simulate_error: 'none',
    },
  },
];

export default function LeadInputPanel({ form, setForm, onRun, isRunning }) {
  const updateField = (key, value) => {
    setForm((prev) => ({ ...prev, [key]: value }));
  };

  const applyPreset = (preset) => {
    setForm({ ...preset.data });
  };

  const handleSubmit = (e) => {
    e.preventDefault();
    onRun(form);
  };

  return (
    <div className="bg-slate-900/80 border border-slate-800 rounded-2xl p-4 shadow-xl flex flex-col gap-4">
      <div>
        <div className="flex items-center justify-between mb-2">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400 flex items-center gap-1.5">
            <Sparkles className="w-3.5 h-3.5 text-indigo-400" />
            1-Click Demo Scenarios
          </h3>
        </div>
        <div className="grid grid-cols-1 gap-1.5">
          {DEMO_PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              onClick={() => applyPreset(preset)}
              className="flex items-center justify-between px-3 py-2 rounded-xl bg-slate-950/70 hover:bg-slate-800/80 border border-slate-800 hover:border-indigo-500/40 text-left transition-all group"
            >
              <span className="text-xs font-medium text-slate-200 group-hover:text-white truncate">
                {preset.label}
              </span>
              <span
                className={`text-[10px] px-2 py-0.5 rounded-full border font-medium shrink-0 ml-2 ${preset.badgeClass}`}
              >
                {preset.badge}
              </span>
            </button>
          ))}
        </div>
      </div>

      <form onSubmit={handleSubmit} className="space-y-3 border-t border-slate-800 pt-4">
        <div className="flex items-center justify-between">
          <h3 className="text-xs font-semibold uppercase tracking-wider text-slate-400">
            Inbound Lead Payload
          </h3>
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Contact Name</label>
            <input
              type="text"
              value={form.contact_name}
              onChange={(e) => updateField('contact_name', e.target.value)}
              placeholder="Elena Vance"
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Role / Title</label>
            <input
              type="text"
              value={form.contact_role}
              onChange={(e) => updateField('contact_role', e.target.value)}
              placeholder="VP of Operations"
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-2.5">
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Company Name</label>
            <input
              type="text"
              value={form.company_name}
              onChange={(e) => updateField('company_name', e.target.value)}
              placeholder="VantageOps"
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
          <div>
            <label className="block text-[11px] text-slate-400 mb-1">Work Email</label>
            <input
              type="email"
              value={form.contact_email}
              onChange={(e) => updateField('contact_email', e.target.value)}
              placeholder="elena@vantageops.io"
              className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
            />
          </div>
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Company Website URL</label>
          <input
            type="text"
            value={form.company_url}
            onChange={(e) => updateField('company_url', e.target.value)}
            placeholder="https://company.com"
            className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500"
          />
        </div>

        <div>
          <label className="block text-[11px] text-slate-400 mb-1">Inbound Message / Context</label>
          <textarea
            rows={3}
            value={form.inbound_message}
            onChange={(e) => updateField('inbound_message', e.target.value)}
            placeholder="Describe the lead's workflow pain points..."
            className="w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-xs text-slate-100 focus:outline-none focus:border-indigo-500 resize-none"
          />
        </div>

        <div className="rounded-xl bg-slate-950/80 border border-slate-800 p-2.5">
          <label className="flex items-center gap-1.5 text-[11px] font-medium text-amber-300 mb-1.5">
            <FlaskConical className="w-3.5 h-3.5" />
            Fault Injection (Test Self-Correction Loops)
          </label>
          <select
            value={form.simulate_error}
            onChange={(e) => updateField('simulate_error', e.target.value)}
            className="w-full rounded-lg bg-slate-900 border border-slate-700 px-2.5 py-1.5 text-xs text-slate-200 focus:outline-none focus:border-amber-500"
          >
            <option value="none">None — Normal Production Execution</option>
            <option value="scrape_timeout">
              Agent 1 HTTP 504 Timeout → Error Handler Auto-Recovery
            </option>
            <option value="low_research_confidence">
              Agent 2 Low Confidence (&lt;65%) → Cyclic Re-Search
            </option>
            <option value="generic_outreach_draft">
              Agent 3 Cliché Draft → Quality Gate Rewrite Loop
            </option>
          </select>
        </div>

        <button
          type="submit"
          disabled={isRunning}
          className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-xl bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-xs font-semibold shadow-lg shadow-indigo-600/25 transition-all"
        >
          {isRunning ? (
            <>
              <Zap className="w-4 h-4 animate-spin" />
              Running Multi-Agent Graph...
            </>
          ) : (
            <>
              <Play className="w-4 h-4" />
              Run Autonomous LangGraph Pipeline
            </>
          )}
        </button>
      </form>
    </div>
  );
}

