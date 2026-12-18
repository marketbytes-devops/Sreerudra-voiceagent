'use client';

import React from 'react';
import Link from 'next/link';
import { PhoneCall, Radio } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { formatPhoneForRole } from '@/lib/rbac';

export default function LiveCallsPage() {
  const { calls, branches, selectedBranchId, session, toggleBranchAiPause } = useApp();

  const targetBranchId = selectedBranchId === 'all' ? 'br-alappuzha' : selectedBranchId;
  const activeBranch = branches.find((b) => b.id === targetBranchId) ?? branches[0];
  const liveCalls = calls.filter(
    (c) => c.status === 'live' && (selectedBranchId === 'all' || c.branchId === selectedBranchId)
  );
  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id;

  return (
    <AppShell>
      <PageHeader
        title="Live calls (P07)"
        subtitle="Real-time active calls, live transcript stream, and per-branch Pause AI control"
        actions={
          <>
            <Link
              href="/calls"
              className="inline-flex items-center min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[13px] font-medium"
            >
              All calls
            </Link>
            <button
              type="button"
              onClick={() => toggleBranchAiPause(activeBranch.id)}
              className={`min-h-[44px] px-4 rounded-xl border text-[13px] font-medium cursor-pointer ${
                activeBranch?.aiPaused
                  ? 'bg-[#FEF2F2] border-[#FFE2E2] text-[#C10007]'
                  : 'bg-black border-black text-white'
              }`}
            >
              {activeBranch?.aiPaused
                ? `AI paused (${activeBranch.name}) — Resume AI`
                : `Pause AI (${activeBranch.name})`}
            </button>
          </>
        }
      />

      {liveCalls.length === 0 ? (
        <section className="erp-card p-8 text-center flex flex-col items-center gap-3">
          <PhoneCall className="w-8 h-8 text-[#6A7282]" />
          <div className="text-[15px] font-semibold">No active calls right now</div>
          <div className="text-[13px] text-[#6A7282]">
            Inbound and outbound Exotel + ElevenLabs calls will stream here as soon as a line connects.
          </div>
          <Link href="/calls" className="text-[13px] font-medium">
            View recent call recordings →
          </Link>
        </section>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {liveCalls.map((call) => (
            <section key={call.id} className="erp-card p-5 border-l-4 border-l-[#155DFC] flex flex-col gap-3">
              <div className="flex items-start justify-between gap-2">
                <div className="flex items-center gap-2.5">
                  <span className="w-9 h-9 rounded-xl bg-[#EFF6FF] text-[#155DFC] flex items-center justify-center">
                    <Radio className="w-5 h-5" />
                  </span>
                  <div>
                    <div className="text-[15px] font-semibold">{call.callerName}</div>
                    <div className="text-[12px] text-[#6A7282]">
                      {formatPhoneForRole(call.phone, session.role)} · {branchName(call.branchId)} ·{' '}
                      {call.language.toUpperCase()}
                    </div>
                  </div>
                </div>
                <StatusPill tone="blue">Live · {call.handledBy}</StatusPill>
              </div>
              <p className="m-0 text-[13px] text-[#364153]">{call.summary}</p>
              <div className="flex items-center justify-between pt-2 border-t border-[#E5E7EB] text-[12px]">
                <span className="text-[#6A7282]">Started {call.startedAt}</span>
                <Link href={`/leads/${call.leadId}`} className="font-medium">
                  Open Lead 360 →
                </Link>
              </div>
            </section>
          ))}
        </div>
      )}
    </AppShell>
  );
}
