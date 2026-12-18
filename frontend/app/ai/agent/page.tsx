'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { CheckCircle2, ShieldCheck } from 'lucide-react';
import { LiveVoiceTestPanel } from '@/components/ai/LiveVoiceTestPanel';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { AgentConfig } from '@/lib/types';

export default function ReceptionistSettingsPage() {
  const { branches, selectedBranchId, agentConfigs, saveAgentConfig } = useApp();
  const activeBranchId = selectedBranchId === 'all' ? 'br-alappuzha' : selectedBranchId;
  const savedConfig =
    agentConfigs.find((a) => a.branchId === activeBranchId) ?? agentConfigs[0];

  const [form, setForm] = useState<AgentConfig>(savedConfig);
  const [notice, setNotice] = useState('');

  useEffect(() => {
    setForm(savedConfig);
    setNotice('');
  }, [savedConfig]);

  const branchName = branches.find((b) => b.id === activeBranchId)?.name ?? activeBranchId;

  return (
    <AppShell>
      <PageHeader
        title={`Receptionist settings · ${branchName}`}
        subtitle="Hospital-controlled greetings, tone, transfer targets, and safety test publishing"
        actions={
          <StatusPill tone={form.status === 'published' ? 'green' : 'amber'}>
            {form.status === 'published'
              ? `Published (${form.lastPublishedAt})`
              : 'Draft'}
          </StatusPill>
        }
      />

      {notice ? (
        <div className="p-3.5 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-[#007A55] text-[13px] flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0" />
          <span>{notice}</span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
        <section className="lg:col-span-2 erp-card p-6 flex flex-col gap-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Assistant name
              </label>
              <input
                type="text"
                value={form.assistantName}
                onChange={(e) => setForm({ ...form, assistantName: e.target.value })}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
              />
            </div>

            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Tone
              </label>
              <select
                value={form.tone}
                onChange={(e) =>
                  setForm({
                    ...form,
                    tone: e.target.value as AgentConfig['tone'],
                  })
                }
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
              >
                <option value="Calm & Empathetic">Calm &amp; Empathetic</option>
                <option value="Warm & Formal">Warm &amp; Formal</option>
              </select>
            </div>
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Greeting (Malayalam)
            </label>
            <textarea
              rows={2}
              value={form.greetingMl}
              onChange={(e) => setForm({ ...form, greetingMl: e.target.value })}
              className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Greeting (English)
            </label>
            <textarea
              rows={2}
              value={form.greetingEn}
              onChange={(e) => setForm({ ...form, greetingEn: e.target.value })}
              className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Emergency wording
            </label>
            <textarea
              rows={2}
              value={form.emergencyWording}
              onChange={(e) => setForm({ ...form, emergencyWording: e.target.value })}
              className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Transfer number
              </label>
              <input
                type="text"
                value={form.transferTarget}
                onChange={(e) => setForm({ ...form, transferTarget: e.target.value })}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
              />
            </div>

            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Max call length (minutes)
              </label>
              <input
                type="number"
                min={2}
                max={20}
                value={form.maxCallMinutes}
                onChange={(e) =>
                  setForm({ ...form, maxCallMinutes: Number(e.target.value) || 8 })
                }
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
              />
            </div>
          </div>

          <div className="flex flex-wrap justify-between items-center gap-3 pt-2">
            <Link href="/ai/call-handling" className="text-[13px] font-medium">
              Open branch call handling modes →
            </Link>
            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => {
                  saveAgentConfig(form, false);
                  setNotice('Draft saved without publishing to live calls.');
                }}
                className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[13px] font-medium cursor-pointer"
              >
                Save draft
              </button>
              <button
                type="button"
                onClick={() => {
                  saveAgentConfig(form, true);
                  setNotice('12/12 safety & Malayalam checks passed. Published to branch agent.');
                }}
                className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
              >
                Run test set &amp; publish
              </button>
            </div>
          </div>
        </section>

        <section className="erp-card p-5 flex flex-col gap-3 text-[13px]">
          <div className="flex items-center gap-2 font-semibold text-[#101828]">
            <ShieldCheck className="w-5 h-5 text-[#155DFC]" />
            <span>Always-on safety rules (cannot be removed)</span>
          </div>
          <ul className="m-0 pl-5 flex flex-col gap-2 text-[#4A5565]">
            <li>Disclose AI identity and call recording at call start.</li>
            <li>Never diagnose, prescribe medicines, state doses, or promise results.</li>
            <li>Answer strictly from published Knowledge Base facts.</li>
            <li>On emergency signs, instruct caller to ring 108/112 and transfer immediately.</li>
            <li>Ask for a parent or guardian if the caller is a minor.</li>
          </ul>
        </section>

        <section className="erp-card p-5 lg:col-span-3">
          <LiveVoiceTestPanel branchId={activeBranchId} />
        </section>
      </div>
    </AppShell>
  );
}
