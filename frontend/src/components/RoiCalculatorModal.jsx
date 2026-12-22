import { useState } from 'react';
import { Calculator, X } from 'lucide-react';

export default function RoiCalculatorModal({ onClose }) {
  const [leadsPerMonth, setLeadsPerMonth] = useState(250);
  const [minutesPerLead, setMinutesPerLead] = useState(22);
  const [hourlyRateEur, setHourlyRateEur] = useState(65);
  const [buildCostEur, setBuildCostEur] = useState(1500);

  const monthlyHoursSaved = Math.round((leadsPerMonth * minutesPerLead) / 60);
  const monthlySavingsEur = Math.round(monthlyHoursSaved * hourlyRateEur);
  const annualSavingsEur = monthlySavingsEur * 12;
  const paybackDays =
    monthlySavingsEur > 0 ? Math.max(1, Math.round((buildCostEur / monthlySavingsEur) * 30)) : 0;

  return (
    <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="bg-slate-900 border border-slate-700 rounded-2xl max-w-lg w-full p-6 shadow-2xl space-y-5">
        <div className="flex items-start justify-between">
          <div className="flex items-center gap-2.5">
            <div className="p-2 rounded-xl bg-emerald-500/15 border border-emerald-500/30 text-emerald-400">
              <Calculator className="w-5 h-5" />
            </div>
            <div>
              <h2 className="text-base font-bold text-white">
                Workflow Automation ROI Calculator (€)
              </h2>
              <p className="text-xs text-slate-400">
                Estimate manual SDR / RevOps hours reclaimed by LangGraph automation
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

        <div className="space-y-4 text-xs">
          <div>
            <div className="flex justify-between mb-1">
              <span className="text-slate-300">Inbound Leads / Month</span>
              <span className="font-mono font-semibold text-indigo-300">{leadsPerMonth} leads</span>
            </div>
            <input
              type="range"
              min={50}
              max={1500}
              step={25}
              value={leadsPerMonth}
              onChange={(e) => setLeadsPerMonth(Number(e.target.value))}
              className="w-full accent-indigo-500"
            />
          </div>

          <div>
            <div className="flex justify-between mb-1">
              <span className="text-slate-300">Manual Research, Scoring & Drafting / Lead</span>
              <span className="font-mono font-semibold text-indigo-300">{minutesPerLead} mins</span>
            </div>
            <input
              type="range"
              min={5}
              max={45}
              step={1}
              value={minutesPerLead}
              onChange={(e) => setMinutesPerLead(Number(e.target.value))}
              className="w-full accent-indigo-500"
            />
          </div>

          <div>
            <div className="flex justify-between mb-1">
              <span className="text-slate-300">Blended SDR / Ops Hourly Cost</span>
              <span className="font-mono font-semibold text-indigo-300">€{hourlyRateEur}/hr</span>
            </div>
            <input
              type="range"
              min={25}
              max={150}
              step={5}
              value={hourlyRateEur}
              onChange={(e) => setHourlyRateEur(Number(e.target.value))}
              className="w-full accent-indigo-500"
            />
          </div>

          <div>
            <div className="flex justify-between mb-1">
              <span className="text-slate-300">Custom LangGraph Build Investment (Premium Tier)</span>
              <span className="font-mono font-semibold text-emerald-300">€{buildCostEur.toLocaleString()}</span>
            </div>
            <input
              type="range"
              min={1250}
              max={5000}
              step={250}
              value={buildCostEur}
              onChange={(e) => setBuildCostEur(Number(e.target.value))}
              className="w-full accent-emerald-500"
            />
          </div>
        </div>

        <div className="grid grid-cols-2 gap-3 pt-2">
          <div className="bg-slate-950 border border-slate-800 rounded-xl p-3">
            <p className="text-[11px] text-slate-400">Hours Reclaimed / Month</p>
            <p className="text-xl font-bold text-white mt-0.5">{monthlyHoursSaved} hrs</p>
          </div>
          <div className="bg-slate-950 border border-slate-800 rounded-xl p-3">
            <p className="text-[11px] text-slate-400">Monthly Ops Savings</p>
            <p className="text-xl font-bold text-emerald-400 mt-0.5">
              €{monthlySavingsEur.toLocaleString()}
            </p>
          </div>
          <div className="bg-slate-950 border border-slate-800 rounded-xl p-3">
            <p className="text-[11px] text-slate-400">Annualized Value</p>
            <p className="text-xl font-bold text-indigo-300 mt-0.5">
              €{annualSavingsEur.toLocaleString()}/yr
            </p>
          </div>
          <div className="bg-emerald-950/30 border border-emerald-500/40 rounded-xl p-3">
            <p className="text-[11px] text-emerald-300">Payback Period</p>
            <p className="text-xl font-bold text-emerald-300 mt-0.5">{paybackDays} days</p>
          </div>
        </div>
      </div>
    </div>
  );
}

