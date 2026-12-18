'use client';

import React, { useMemo, useState } from 'react';
import Link from 'next/link';
import { Flag, Pause, Play, Radio } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { formatPhoneForRole } from '@/lib/rbac';

export default function CallsPage() {
  const {
    calls,
    branches,
    selectedBranchId,
    session,
    toggleBranchAiPause,
    flagCallForKb,
  } = useApp();

  const [filter, setFilter] = useState<'all' | 'live' | 'missed' | 'transferred' | 'unanswered'>('all');
  const [selectedCallId, setSelectedCallId] = useState<string>(calls[1]?.id ?? calls[0]?.id ?? '');
  const [playing, setPlaying] = useState(false);

  const targetBranchId = selectedBranchId === 'all' ? 'br-alappuzha' : selectedBranchId;
  const activeBranch = branches.find((b) => b.id === targetBranchId) ?? branches[0];

  const filteredCalls = useMemo(() => {
    return calls.filter((c) => {
      if (selectedBranchId !== 'all' && c.branchId !== selectedBranchId) return false;
      if (filter === 'live') return c.status === 'live';
      if (filter === 'missed') return c.status === 'missed';
      if (filter === 'transferred') return c.status === 'transferred';
      if (filter === 'unanswered') return Boolean(c.unansweredQuestion);
      return true;
    });
  }, [calls, selectedBranchId, filter]);

  const selectedCall =
    filteredCalls.find((c) => c.id === selectedCallId) ?? filteredCalls[0] ?? calls[0];

  const liveCalls = calls.filter((c) => c.status === 'live');
  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id;

  return (
    <AppShell>
      <PageHeader
        title="Calls & live monitor"
        subtitle="Real-time Exotel + ElevenLabs call log, transcripts, and branch AI pause control"
        actions={
          <>
            <Link
              href="/calls/live"
              className="inline-flex items-center min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[13px] font-medium"
            >
              Live monitor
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

      {liveCalls.length > 0 ? (
        <section className="erp-card p-4 border-l-4 border-l-[#155DFC] flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3">
            <span className="w-9 h-9 rounded-xl bg-[#EFF6FF] text-[#155DFC] flex items-center justify-center">
              <Radio className="w-5 h-5" />
            </span>
            <div>
              <div className="text-[13px] font-semibold">
                {liveCalls.length} Live Call in progress · {liveCalls[0].callerName} ({branchName(liveCalls[0].branchId)})
              </div>
              <div className="text-[12px] text-[#6A7282]">{liveCalls[0].summary}</div>
            </div>
          </div>
          <StatusPill tone="blue">Handled by {liveCalls[0].handledBy}</StatusPill>
        </section>
      ) : null}

      <div className="erp-card p-3 flex flex-wrap gap-1.5">
        {(
          [
            ['all', 'All calls'],
            ['live', 'Live now'],
            ['missed', 'Missed'],
            ['transferred', 'Transferred'],
            ['unanswered', 'Question not answered'],
          ] as const
        ).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setFilter(key)}
            className={`min-h-[38px] px-3.5 rounded-xl text-[12px] font-medium cursor-pointer ${
              filter === key ? 'bg-black text-white' : 'bg-[#F3F4F6] text-[#4A5565]'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <section className="lg:col-span-7 erp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="erp-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Caller</th>
                  <th>Branch</th>
                  <th>Handled by</th>
                  <th>Outcome</th>
                </tr>
              </thead>
              <tbody>
                {filteredCalls.map((call) => {
                  const selected = selectedCall?.id === call.id;
                  return (
                    <tr
                      key={call.id}
                      onClick={() => {
                        setSelectedCallId(call.id);
                        setPlaying(false);
                      }}
                      className={`cursor-pointer ${
                        selected ? 'bg-[#EFF6FF]' : 'hover:bg-[#F9FAFB]'
                      }`}
                    >
                      <td className="text-[12px] whitespace-nowrap">{call.startedAt}</td>
                      <td>
                        <div className="font-medium text-[#101828]">{call.callerName}</div>
                        <div className="text-[11px] text-[#6A7282]">
                          {formatPhoneForRole(call.phone, session.role)} · {call.direction} ·{' '}
                          {call.language.toUpperCase()}
                        </div>
                      </td>
                      <td className="text-[12px]">{branchName(call.branchId)}</td>
                      <td>
                        <StatusPill tone={call.status === 'missed' ? 'red' : 'blue'}>
                          {call.handledBy}
                        </StatusPill>
                      </td>
                      <td className="text-[12px]">{call.outcome}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>

        {selectedCall ? (
          <section className="lg:col-span-5 erp-card p-5 flex flex-col gap-4">
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="m-0 text-[16px] font-semibold">
                  {selectedCall.callerName} · {selectedCall.direction}
                </h2>
                <div className="text-[12px] text-[#6A7282]">
                  {branchName(selectedCall.branchId)} · {selectedCall.durationSec}s ·{' '}
                  {selectedCall.startedAt}
                </div>
              </div>
              <Link href={`/leads/${selectedCall.leadId}`} className="text-[13px] font-medium">
                Open lead →
              </Link>
            </div>

            {selectedCall.durationSec > 0 ? (
              <div className="p-3 rounded-xl bg-[#F9FAFB] border border-[#E5E7EB] flex items-center justify-between gap-3">
                <button
                  type="button"
                  onClick={() => setPlaying((p) => !p)}
                  className="inline-flex items-center gap-2 min-h-[40px] px-3.5 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
                >
                  {playing ? <Pause className="w-4 h-4" /> : <Play className="w-4 h-4" />}
                  <span>{playing ? 'Pause recording' : 'Play recording'}</span>
                </button>
                <span className="text-[12px] text-[#6A7282]">
                  Retention: 90 days (S3 signed URL)
                </span>
              </div>
            ) : null}

            <div>
              <div className="text-[12px] font-semibold text-[#364153] mb-1">Summary</div>
              <p className="m-0 text-[13px] text-[#364153]">{selectedCall.summary}</p>
            </div>

            {selectedCall.aiActions.length > 0 ? (
              <div>
                <div className="text-[12px] font-semibold text-[#364153] mb-1">
                  AI Tool Actions
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {selectedCall.aiActions.map((act) => (
                    <StatusPill key={act} tone="gray">
                      {act}
                    </StatusPill>
                  ))}
                </div>
              </div>
            ) : null}

            {selectedCall.transcript.length > 0 ? (
              <div className="flex flex-col gap-2">
                <div className="text-[12px] font-semibold text-[#364153]">Transcript</div>
                {selectedCall.transcript.map((line, i) => (
                  <div key={i} className="p-2.5 rounded-xl bg-[#F9FAFB] text-[12px]">
                    <span className="font-semibold text-[#101828]">
                      {line.speaker} ({line.time}):{' '}
                    </span>
                    <span className="text-[#364153]">{line.text}</span>
                  </div>
                ))}
              </div>
            ) : null}

            {selectedCall.unansweredQuestion ? (
              <div className="p-3 rounded-xl bg-[#FFFBEB] border border-[#FEE685] flex items-center justify-between gap-2">
                <div className="text-[12px] text-[#973C00]">
                  <strong>Unanswered:</strong> {selectedCall.unansweredQuestion}
                </div>
                <button
                  type="button"
                  onClick={() => flagCallForKb(selectedCall.id)}
                  disabled={selectedCall.flaggedForKb}
                  className="inline-flex items-center gap-1 min-h-[36px] px-3 rounded-xl bg-white border border-[#D1D5DC] text-[12px] font-medium shrink-0 cursor-pointer disabled:opacity-60"
                >
                  <Flag className="w-3.5 h-3.5" />
                  <span>{selectedCall.flaggedForKb ? 'Sent to KB review' : 'Flag answer'}</span>
                </button>
              </div>
            ) : null}
          </section>
        ) : null}
      </div>
    </AppShell>
  );
}
