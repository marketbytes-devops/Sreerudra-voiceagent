'use client';

import React from 'react';
import { Star } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';

export default function FeedbackPage() {
  const { feedback, branches, selectedBranchId, cycleFeedbackComplaint } = useApp();
  const visible = feedback.filter(
    (f) => selectedBranchId === 'all' || f.branchId === selectedBranchId
  );
  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id;

  return (
    <AppShell>
      <PageHeader
        title="Feedback & complaints (P17)"
        subtitle="Collected via WhatsApp next morning (or AI call if no reply) · rating 1–2 opens a complaint task and pauses promos"
      />

      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {visible.map((item) => (
          <section
            key={item.id}
            className={`erp-card p-5 flex flex-col gap-3 ${
              item.rating <= 2 ? 'border-[#FFE2E2]' : ''
            }`}
          >
            <div className="flex items-start justify-between gap-2">
              <div>
                <h2 className="m-0 text-[16px] font-semibold">{item.patientName}</h2>
                <div className="text-[12px] text-[#6A7282]">
                  {branchName(item.branchId)} · {item.doctorName} · via {item.channel} ({item.createdAt})
                </div>
              </div>
              <div className="flex items-center gap-1 px-2.5 py-1 rounded-full bg-[#F9FAFB] border border-[#E5E7EB] text-[13px] font-semibold">
                <Star className="w-4 h-4 text-[#F59E0B] fill-[#F59E0B]" />
                <span>{item.rating}/5</span>
              </div>
            </div>

            <p className="m-0 text-[13px] text-[#364153]">{item.comment}</p>

            {item.complaintStep !== 'none' ? (
              <div className="pt-2 border-t border-[#E5E7EB] flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <StatusPill tone={item.complaintStep === 'resolved' ? 'green' : 'red'}>
                    Complaint: {item.complaintStep.replace('_', ' ')}
                  </StatusPill>
                  {item.promosPaused ? (
                    <StatusPill tone="amber">Promotional messages paused</StatusPill>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => cycleFeedbackComplaint(item.id)}
                  className="min-h-[36px] px-3 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
                >
                  Advance complaint step
                </button>
              </div>
            ) : null}
          </section>
        ))}
      </div>
    </AppShell>
  );
}
