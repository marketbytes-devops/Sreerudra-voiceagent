'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { AdmissionStage } from '@/lib/types';

const STAGES: { key: AdmissionStage; label: string; next?: AdmissionStage; actionLabel?: string }[] = [
  { key: 'enquiry', label: 'Enquiry', next: 'doctor_review', actionLabel: 'Send to doctor review' },
  { key: 'doctor_review', label: 'Doctor review', next: 'estimate_shared', actionLabel: 'Share estimate' },
  { key: 'estimate_shared', label: 'Estimate shared', next: 'date_fixed', actionLabel: 'Fix admission date' },
  { key: 'date_fixed', label: 'Date fixed', next: 'admitted', actionLabel: 'Mark admitted' },
  { key: 'admitted', label: 'Admitted' },
];

export default function AdmissionsPage() {
  const { admissions, branches, selectedBranchId, advanceAdmissionStage } = useApp();
  const [dropId, setDropId] = useState<string | null>(null);
  const [dropReason, setDropReason] = useState('');

  const visible = admissions.filter(
    (a) =>
      a.stage !== 'dropped' &&
      (selectedBranchId === 'all' || a.branchId === selectedBranchId)
  );
  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id;

  const confirmDrop = (e: React.FormEvent) => {
    e.preventDefault();
    if (!dropId || !dropReason.trim()) return;
    advanceAdmissionStage(dropId, 'dropped', dropReason.trim());
    setDropId(null);
    setDropReason('');
  };

  return (
    <AppShell>
      <PageHeader
        title="IP admissions (P15)"
        subtitle="Pipeline: Enquiry → Doctor review → Estimate shared → Date fixed → Admitted (room/bed management stays in HMS)"
      />

      <div className="flex gap-3 overflow-x-auto pb-2">
        {STAGES.map((col) => {
          const cards = visible.filter((c) => c.stage === col.key);
          return (
            <div
              key={col.key}
              className="erp-card min-w-[250px] w-[250px] shrink-0 p-3 flex flex-col gap-2.5"
            >
              <div className="flex items-center justify-between px-1">
                <span className="text-[13px] font-semibold">{col.label}</span>
                <StatusPill>{cards.length}</StatusPill>
              </div>
              {cards.map((card) => (
                <div
                  key={card.id}
                  className="p-3 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] flex flex-col gap-2 text-[12px]"
                >
                  <Link href={`/leads/${card.leadId}`} className="text-[13px] font-semibold text-[#1447E6] no-underline hover:underline">
                    {card.patientName}
                  </Link>
                  <div className="text-[#364153]">{card.condition}</div>
                  <div className="text-[#6A7282]">
                    {branchName(card.branchId)} · {card.reportsCount} report(s)
                    {card.estimateInr ? ` · ${card.estimateInr}` : ''}
                  </div>
                  {card.plannedDate ? (
                    <StatusPill tone="green">Date: {card.plannedDate}</StatusPill>
                  ) : null}
                  {col.next && col.actionLabel ? (
                    <button
                      type="button"
                      onClick={() => advanceAdmissionStage(card.id, col.next!)}
                      className="min-h-[36px] px-3 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
                    >
                      {col.actionLabel}
                    </button>
                  ) : null}
                  {col.key !== 'admitted' ? (
                    <button
                      type="button"
                      onClick={() => setDropId(card.id)}
                      className="min-h-[32px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[11px] font-medium cursor-pointer"
                    >
                      Drop with reason
                    </button>
                  ) : null}
                </div>
              ))}
            </div>
          );
        })}
      </div>

      <SideDrawer
        open={Boolean(dropId)}
        onClose={() => setDropId(null)}
        title="Drop IP admission enquiry"
        subtitle="Record why the admission did not proceed"
      >
        <form onSubmit={confirmDrop} className="flex flex-col gap-4">
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Reason *
            </label>
            <textarea
              rows={3}
              required
              value={dropReason}
              onChange={(e) => setDropReason(e.target.value)}
              placeholder="E.g. Doctor advised OP management instead / Cost / Postponed"
              className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setDropId(null)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
            >
              Drop enquiry
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
