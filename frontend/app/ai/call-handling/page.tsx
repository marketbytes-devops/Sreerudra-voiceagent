'use client';

import React, { useEffect, useState } from 'react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { CallMode, CallRoutingRule } from '@/lib/types';

const MODES: CallMode[] = [
  'AI first',
  'Staff first, AI backup',
  'After hours only',
  'Staff only',
];

export default function CallHandlingPage() {
  const {
    branches,
    selectedBranchId,
    routingRules,
    toggleBranchAiPause,
    saveRoutingRule,
  } = useApp();

  const activeBranchId = selectedBranchId === 'all' ? 'br-alappuzha' : selectedBranchId;
  const branch = branches.find((b) => b.id === activeBranchId) ?? branches[0];
  const savedRule =
    routingRules.find((r) => r.branchId === activeBranchId) ?? routingRules[0];

  const [rule, setRule] = useState<CallRoutingRule>(savedRule);
  const [frontDeskPhone, setFrontDeskPhone] = useState(branch.frontDeskPhone);
  const [emergencyPhone, setEmergencyPhone] = useState(branch.emergencyPhone);
  const [error, setError] = useState('');
  const [savedMsg, setSavedMsg] = useState('');

  useEffect(() => {
    setRule(savedRule);
    setFrontDeskPhone(branch.frontDeskPhone);
    setEmergencyPhone(branch.emergencyPhone);
    setError('');
    setSavedMsg('');
  }, [savedRule, branch]);

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    const hasStaffOnly = rule.windows.some((w) => w.mode === 'Staff only');
    if (hasStaffOnly && !frontDeskPhone.trim()) {
      setError('A front desk number is required when any window uses Staff only mode.');
      return;
    }
    setError('');
    saveRoutingRule(rule);
    setSavedMsg('Saved. Applies from the next call and logged to audit log.');
  };

  return (
    <AppShell>
      <PageHeader
        title={`Call handling · ${branch.name}`}
        subtitle="Inbound call modes by time window, outbound automation rules, and instant Pause AI"
        actions={
          <button
            type="button"
            onClick={() => toggleBranchAiPause(branch.id)}
            className={`min-h-[44px] px-4 rounded-xl text-[13px] font-medium cursor-pointer ${
              branch.aiPaused
                ? 'bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007]'
                : 'bg-black text-white'
            }`}
          >
            {branch.aiPaused ? 'AI is paused — Resume AI' : 'Pause AI for this branch'}
          </button>
        }
      />

      {error ? (
        <div className="p-3.5 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[13px]">
          {error}
        </div>
      ) : null}

      {savedMsg ? (
        <div className="p-3.5 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-[#007A55] text-[13px]">
          {savedMsg}
        </div>
      ) : null}

      <form onSubmit={handleSave} className="grid grid-cols-1 lg:grid-cols-2 gap-4 items-start">
        <section className="erp-card p-5 flex flex-col gap-4">
          <div className="flex items-center justify-between">
            <h2 className="m-0 text-[16px] font-semibold">Inbound modes by time window</h2>
            <StatusPill tone={branch.aiPaused ? 'red' : 'amber'}>
              Now: {branch.aiPaused ? 'Staff only (Paused)' : branch.currentCallMode}
            </StatusPill>
          </div>

          {rule.windows.map((win, idx) => (
            <div key={win.label} className="flex flex-col gap-1">
              <label className="text-[12px] font-medium text-[#364153]">{win.label}</label>
              <select
                value={win.mode}
                onChange={(e) => {
                  const next = [...rule.windows];
                  next[idx] = { ...win, mode: e.target.value as CallMode };
                  setRule({ ...rule, windows: next });
                }}
                className="min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
              >
                {MODES.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </div>
          ))}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Front desk numbers
              </label>
              <input
                type="text"
                value={frontDeskPhone}
                onChange={(e) => setFrontDeskPhone(e.target.value)}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
              />
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Emergency escalation contact
              </label>
              <input
                type="text"
                value={emergencyPhone}
                onChange={(e) => setEmergencyPhone(e.target.value)}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
              />
            </div>
          </div>
        </section>

        <section className="erp-card p-5 flex flex-col gap-4">
          <h2 className="m-0 text-[16px] font-semibold">Outbound call rules</h2>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                First contact
              </label>
              <select
                value={rule.outboundFirstContact}
                onChange={(e) =>
                  setRule({
                    ...rule,
                    outboundFirstContact: e.target.value as CallRoutingRule['outboundFirstContact'],
                  })
                }
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
              >
                <option value="AI">AI</option>
                <option value="Staff">Staff</option>
                <option value="AI, then staff">AI, then staff</option>
              </select>
            </div>

            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Follow-up cadence calls
              </label>
              <select
                value={rule.outboundFollowUp}
                onChange={(e) =>
                  setRule({
                    ...rule,
                    outboundFollowUp: e.target.value as CallRoutingRule['outboundFollowUp'],
                  })
                }
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
              >
                <option value="AI">AI</option>
                <option value="Staff">Staff</option>
                <option value="AI, then staff">AI, then staff</option>
              </select>
            </div>
          </div>

          <div className="p-3.5 rounded-xl bg-[#F9FAFB] border border-[#E5E7EB] text-[12px] text-[#4A5565]">
            Enforced limits: max <strong>{rule.maxAttemptsPerDay}</strong> automated call attempts/day; no automated calls during <strong>8 pm – 9 am</strong> patient local time.
          </div>

          <div className="flex justify-end pt-2">
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
            >
              Save changes
            </button>
          </div>
        </section>
      </form>
    </AppShell>
  );
}
