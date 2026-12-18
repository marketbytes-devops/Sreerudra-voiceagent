'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { Video } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';

interface DoctorPatientItem {
  id: string;
  leadId?: string;
  branchId: string;
  time: string;
  patient: string;
  kind: 'OP' | 'Online' | 'IP review';
  concern: string;
  reports: number;
  completed: boolean;
  reviewDate?: string;
  suitability?: string;
}

const INITIAL_DAY: DoctorPatientItem[] = [
  {
    id: 'md-1',
    branchId: 'br-alappuzha',
    time: '09:40',
    patient: 'Fathima Beevi',
    kind: 'OP',
    concern: 'Knee pain for six months (call summary: prefers morning review)',
    reports: 1,
    completed: false,
  },
  {
    id: 'md-2',
    branchId: 'br-alappuzha',
    time: '11:30',
    patient: 'Mathew Thomas (Dubai)',
    kind: 'Online',
    concern: 'Psoriasis follow-up · 2 uploaded blood/skin reports',
    reports: 2,
    completed: false,
  },
  {
    id: 'md-3',
    branchId: 'br-alappuzha',
    time: '12:00',
    patient: 'Lakshmi Menon',
    kind: 'IP review',
    concern: '21-day Arthritis IP admission enquiry · 2 X-ray/CBC reports',
    reports: 2,
    completed: false,
  },
];

export default function DoctorMyDayPage() {
  const { slots, admissions, session, hydrateFoundation } = useApp();
  const [items, setItems] = useState<DoctorPatientItem[]>(INITIAL_DAY);
  const [reviewing, setReviewing] = useState<DoctorPatientItem | null>(null);
  const [reviewDate, setReviewDate] = useState('2026-12-22');
  const [instruction, setInstruction] = useState('Continue Ksheerabala 101 & review mobility');
  const [suitability, setSuitability] = useState('Suitable for 21-day IP Panchakarma');

  useEffect(() => {
    if (USE_MOCK) return;
    const mappedSlots: DoctorPatientItem[] = slots
      .filter((s) => s.status !== 'free' && s.status !== 'cancelled')
      .map((s) => ({
        id: s.id,
        leadId: s.leadId,
        branchId: s.branchId,
        time: `${s.date} · ${s.time}`,
        patient: s.patientName || 'OP Patient',
        kind: s.kind,
        concern: s.note || s.doctorName,
        reports: 1,
        completed: s.status === 'checked_in',
      }));
    const mappedIp: DoctorPatientItem[] = admissions
      .filter((a) => a.stage === 'doctor_review' || a.stage === 'enquiry')
      .map((a) => ({
        id: a.id,
        leadId: a.leadId,
        branchId: a.branchId,
        time: 'IP review',
        patient: a.patientName,
        kind: 'IP review',
        concern: a.condition,
        reports: a.reportsCount,
        completed: false,
      }));
    if (mappedSlots.length > 0 || mappedIp.length > 0) {
      setItems([...mappedSlots, ...mappedIp]);
    }
  }, [slots, admissions]);

  const markCompleted = async (id: string) => {
    setItems((prev) => prev.map((x) => (x.id === id ? { ...x, completed: true } : x)));
    if (!USE_MOCK && getAuthToken() && id.startsWith('apt-')) {
      await apiRequest(`/appointments/${id}/check-in`, { method: 'POST', body: JSON.stringify({}) }).catch(() => {});
      await hydrateFoundation();
    }
  };

  const saveOutcome = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!reviewing) return;
    if (!USE_MOCK && getAuthToken()) {
      if (reviewing.kind === 'IP review' && reviewing.id.startsWith('adm-')) {
        await apiRequest(`/admissions/${reviewing.id}/advance`, {
          method: 'POST',
          body: JSON.stringify({ stage: 'estimate_shared' }),
        }).catch(() => {});
      } else {
        await apiRequest('/follow-ups', {
          method: 'POST',
          body: JSON.stringify({
            branch_id: reviewing.branchId,
            lead_id: reviewing.leadId ?? null,
            patient_name: reviewing.patient,
            treatment: instruction,
            day_label: 'Doctor review',
            due_at: reviewDate,
          }),
        }).catch(() => {});
      }
      await hydrateFoundation();
    }
    setItems((prev) =>
      prev.map((x) =>
        x.id === reviewing.id
          ? {
              ...x,
              completed: true,
              reviewDate: reviewing.kind === 'IP review' ? undefined : reviewDate,
              suitability: reviewing.kind === 'IP review' ? suitability : undefined,
            }
          : x
      )
    );
    setReviewing(null);
  };

  return (
    <AppShell>
      <PageHeader
        title={`My day · ${session.userName}`}
        subtitle="Today's OP, Online, and IP review queue · call summaries & uploaded reports (audio recordings hidden)"
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Time</th>
                <th>Patient</th>
                <th>Type</th>
                <th>Concern &amp; reports</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {items.map((item) => (
                <tr key={item.id}>
                  <td className="font-medium whitespace-nowrap">{item.time}</td>
                  <td className="font-semibold text-[#101828]">{item.patient}</td>
                  <td>
                    <StatusPill tone="blue">{item.kind}</StatusPill>
                  </td>
                  <td className="text-[12px] text-[#364153]">
                    <div>{item.concern}</div>
                    <div className="text-[#6A7282] mt-0.5">{item.reports} uploaded document(s)</div>
                  </td>
                  <td>
                    {item.completed ? (
                      <StatusPill tone="green">
                        {item.reviewDate
                          ? `Review: ${item.reviewDate}`
                          : item.suitability
                            ? 'Suitability recorded'
                            : 'Completed'}
                      </StatusPill>
                    ) : (
                      <StatusPill tone="amber">Pending</StatusPill>
                    )}
                  </td>
                  <td>
                    <div className="flex flex-wrap gap-2">
                      {item.kind === 'Online' ? (
                        <Link
                          href="/online"
                          className="inline-flex items-center gap-1 min-h-[36px] px-3 rounded-xl bg-black text-white no-underline text-[12px] font-medium"
                        >
                          <Video className="w-3.5 h-3.5" />
                          <span>Join</span>
                        </Link>
                      ) : null}
                      {!item.completed ? (
                        <button
                          type="button"
                          onClick={() => markCompleted(item.id)}
                          className="min-h-[36px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                        >
                          Completed
                        </button>
                      ) : null}
                      <button
                        type="button"
                        onClick={() => setReviewing(item)}
                        className="min-h-[36px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                      >
                        {item.kind === 'IP review' ? 'Record suitability' : 'Set review date'}
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <SideDrawer
        open={Boolean(reviewing)}
        onClose={() => setReviewing(null)}
        title={
          reviewing?.kind === 'IP review'
            ? `IP suitability · ${reviewing.patient}`
            : `Set review date · ${reviewing?.patient}`
        }
      >
        <form onSubmit={saveOutcome} className="flex flex-col gap-4">
          {reviewing?.kind === 'IP review' ? (
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Suitability decision
              </label>
              <textarea
                rows={3}
                value={suitability}
                onChange={(e) => setSuitability(e.target.value)}
                className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
              />
            </div>
          ) : (
            <>
              <div>
                <label className="block text-[12px] font-medium text-[#364153] mb-1">
                  Next review date
                </label>
                <input
                  type="date"
                  value={reviewDate}
                  onChange={(e) => setReviewDate(e.target.value)}
                  className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
                />
              </div>
              <div>
                <label className="block text-[12px] font-medium text-[#364153] mb-1">
                  Treatment follow-up instruction
                </label>
                <textarea
                  rows={3}
                  value={instruction}
                  onChange={(e) => setInstruction(e.target.value)}
                  className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
                />
              </div>
            </>
          )}
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setReviewing(null)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
            >
              Save
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
