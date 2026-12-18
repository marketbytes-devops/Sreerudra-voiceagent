'use client';

import React from 'react';
import Link from 'next/link';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';

export default function FollowUpsPage() {
  const { followUps, branches, selectedBranchId } = useApp();
  const visible = followUps.filter(
    (f) => selectedBranchId === 'all' || f.branchId === selectedBranchId
  );
  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id;

  return (
    <AppShell>
      <PageHeader
        title="Treatment follow-ups (P16)"
        subtitle="Patients in a treatment course · reminded 3 days before review date and called on review date if unbooked"
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Patient</th>
                <th>Doctor &amp; branch</th>
                <th>Review date</th>
                <th>Instruction</th>
                <th>Reminder state</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {visible.map((row) => (
                <tr key={row.id} className={row.overdue ? 'bg-[#FEF2F2]/50' : ''}>
                  <td>
                    <Link href={`/leads/${row.leadId}`} className="font-semibold text-[#1447E6] no-underline hover:underline">
                      {row.patientName}
                    </Link>
                  </td>
                  <td className="text-[12px]">
                    <div>{row.doctorName}</div>
                    <div className="text-[#6A7282]">{branchName(row.branchId)}</div>
                  </td>
                  <td className="text-[12px] font-medium">{row.reviewDate}</td>
                  <td className="text-[12px] text-[#364153]">{row.instruction}</td>
                  <td>
                    <StatusPill tone={row.overdue ? 'red' : row.reminderState === 'reminded_3d' ? 'amber' : 'blue'}>
                      {row.reminderState.replace('_', ' ')}
                    </StatusPill>
                  </td>
                  <td>
                    <div className="flex gap-2">
                      <Link
                        href="/appointments"
                        className="inline-flex items-center min-h-[36px] px-3 rounded-xl bg-black text-white no-underline text-[12px] font-medium"
                      >
                        Book
                      </Link>
                      <Link
                        href="/inbox"
                        className="inline-flex items-center min-h-[36px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[12px] font-medium"
                      >
                        WhatsApp
                      </Link>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </AppShell>
  );
}
