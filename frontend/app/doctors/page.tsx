'use client';

import React from 'react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';

export default function DoctorsPage() {
  const { doctors, leaves, branches, approveDoctorLeave } = useApp();
  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id;

  return (
    <AppShell>
      <PageHeader
        title="Doctor schedules and leave"
        subtitle="Weekly templates per doctor and branch · leave approval triggers reschedule outreach"
      />

      <section className="erp-card overflow-hidden">
        <h2 className="m-0 px-5 py-4 text-[16px] font-semibold">Doctors &amp; weekly schedules</h2>
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Doctor</th>
                <th>Branch</th>
                <th>Weekly schedule</th>
                <th>OP / Online fee</th>
                <th>Status</th>
              </tr>
            </thead>
            <tbody>
              {doctors.map((doc) => (
                <tr key={doc.id}>
                  <td>
                    <div className="font-semibold">{doc.name}</div>
                    <div className="text-[11px] text-[#6A7282]">{doc.specialty}</div>
                  </td>
                  <td>{branchName(doc.branchId)}</td>
                  <td className="text-[12px]">
                    {doc.schedules.map((s) => (
                      <div key={s.id}>
                        {s.days} · {s.startTime}–{s.endTime} ({s.slotMinutes}m, {s.kind})
                      </div>
                    ))}
                  </td>
                  <td className="text-[12px]">
                    ₹{doc.opFeeInr} OP · ₹{doc.onlineFeeInr} / ${doc.onlineFeeUsd} Online
                  </td>
                  <td>
                    <StatusPill tone={doc.active ? 'green' : 'gray'}>
                      {doc.active ? 'Active' : 'Inactive'}
                    </StatusPill>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="erp-card p-5 flex flex-col gap-3">
        <h2 className="m-0 text-[16px] font-semibold">Leave requests</h2>
        {leaves.map((lv) => (
          <div
            key={lv.id}
            className="p-4 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] flex flex-wrap items-center justify-between gap-3"
          >
            <div>
              <div className="text-[14px] font-semibold">
                {lv.doctorName} · {lv.date} ({branchName(lv.branchId)})
              </div>
              <div className="text-[12px] text-[#4A5565] mt-0.5">
                Reason: {lv.reason} · Affected bookings: {lv.affectedPatients.join(', ')}
              </div>
            </div>
            {lv.status === 'approved' ? (
              <StatusPill tone="green">Approved · Reschedule outreach started</StatusPill>
            ) : (
              <button
                type="button"
                onClick={() => approveDoctorLeave(lv.id)}
                className="min-h-[40px] px-4 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
              >
                Approve leave &amp; start reschedule outreach
              </button>
            )}
          </div>
        ))}
      </section>
    </AppShell>
  );
}
