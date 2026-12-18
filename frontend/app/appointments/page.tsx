'use client';

import React, { useMemo, useState } from 'react';
import Link from 'next/link';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill, PillTone } from '@/components/ui/StatusPill';
import { BookingDrawer } from '@/components/appointments/BookingDrawer';
import { useApp } from '@/lib/app-context';
import { AppointmentSlot, SlotStatus } from '@/lib/types';

const SLOT_STYLE: Record<SlotStatus, { tone: PillTone; label: string }> = {
  free: { tone: 'gray', label: 'Free' },
  held: { tone: 'amber', label: 'Held / Awaiting payment' },
  confirmed: { tone: 'blue', label: 'Confirmed' },
  checked_in: { tone: 'green', label: 'Checked in' },
  no_show: { tone: 'red', label: 'No-show' },
  cancelled: { tone: 'gray', label: 'Cancelled' },
  on_leave: { tone: 'amber', label: 'Doctor on leave' },
};

export default function AppointmentsPage() {
  const { slots, doctors, branches, selectedBranchId, updateSlotStatus } = useApp();
  const [kindFilter, setKindFilter] = useState<'all' | 'OP' | 'Online' | 'IP review'>('all');
  const [activeSlot, setActiveSlot] = useState<AppointmentSlot | null>(null);
  const [bookingDrawerOpen, setBookingDrawerOpen] = useState(false);

  const visibleSlots = useMemo(() => {
    return slots.filter((s) => {
      if (selectedBranchId !== 'all' && s.branchId !== selectedBranchId) return false;
      if (kindFilter !== 'all' && s.kind !== kindFilter) return false;
      return true;
    });
  }, [slots, selectedBranchId, kindFilter]);

  const branchDoctors = doctors.filter(
    (d) => selectedBranchId === 'all' || d.branchId === selectedBranchId
  );

  const liveSlot = activeSlot ? slots.find((s) => s.id === activeSlot.id) ?? activeSlot : null;
  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id;

  const runSlotAction = (nextStatus: SlotStatus) => {
    if (!liveSlot) return;
    updateSlotStatus(liveSlot.id, nextStatus, liveSlot.patientName);
    setActiveSlot(null);
  };

  return (
    <AppShell>
      <PageHeader
        title="Appointment calendar"
        subtitle="Staff, AI calls, and WhatsApp all book against this same availability engine"
        actions={
          <>
            <Link
              href="/doctors"
              className="inline-flex items-center min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[13px] font-medium"
            >
              Doctor schedules and leave
            </Link>
            <button
              type="button"
              onClick={() => setBookingDrawerOpen(true)}
              className="min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
            >
              + Book slot
            </button>
          </>
        }
      />

      <div className="erp-card p-3 flex flex-wrap gap-1.5">
        {(['all', 'OP', 'Online', 'IP review'] as const).map((k) => (
          <button
            key={k}
            type="button"
            onClick={() => setKindFilter(k)}
            className={`min-h-[38px] px-3.5 rounded-xl text-[12px] font-medium cursor-pointer ${
              kindFilter === k ? 'bg-black text-white' : 'bg-[#F3F4F6] text-[#4A5565]'
            }`}
          >
            {k === 'all' ? 'All types' : k}
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {branchDoctors.map((doc) => {
          const docSlots = visibleSlots.filter((s) => s.doctorId === doc.id);
          return (
            <section key={doc.id} className="erp-card p-4 flex flex-col gap-3">
              <div>
                <h2 className="m-0 text-[16px] font-semibold">{doc.name}</h2>
                <div className="text-[12px] text-[#6A7282]">
                  {doc.specialty} · {branchName(doc.branchId)}
                </div>
              </div>

              <div className="flex flex-col gap-2">
                {docSlots.length === 0 ? (
                  <div className="text-[12px] text-[#6A7282]">No matching slots.</div>
                ) : (
                  docSlots.map((slot) => {
                    const meta = SLOT_STYLE[slot.status];
                    return (
                      <button
                        key={slot.id}
                        type="button"
                        onClick={() => setActiveSlot(slot)}
                        className="w-full text-left p-3 rounded-xl border border-[#E5E7EB] hover:border-[#155DFC] bg-[#F9FAFB] flex items-center justify-between gap-2 cursor-pointer"
                      >
                        <div>
                          <div className="text-[13px] font-semibold text-[#101828]">
                            {slot.time} · {slot.kind}
                          </div>
                          <div className="text-[12px] text-[#6A7282]">
                            {slot.patientName || (slot.status === 'on_leave' ? 'Unavailable' : 'Available')}
                          </div>
                        </div>
                        <StatusPill tone={meta.tone}>{meta.label}</StatusPill>
                      </button>
                    );
                  })
                )}
              </div>
            </section>
          );
        })}
      </div>

      <SideDrawer
        open={Boolean(liveSlot)}
        onClose={() => setActiveSlot(null)}
        title={liveSlot ? `${liveSlot.doctorName} · ${liveSlot.time}` : 'Slot actions'}
        subtitle={liveSlot ? `${liveSlot.kind} · ₹${liveSlot.feeInr}` : undefined}
      >
        {liveSlot ? (
          <div className="flex flex-col gap-4 text-[13px]">
            <div>
              Status:{' '}
              <StatusPill tone={SLOT_STYLE[liveSlot.status].tone}>
                {SLOT_STYLE[liveSlot.status].label}
              </StatusPill>
            </div>
            {liveSlot.patientName ? (
              <div>
                Patient: <strong>{liveSlot.patientName}</strong>
              </div>
            ) : null}

            {liveSlot.status === 'on_leave' ? (
              <div className="p-3 rounded-xl bg-[#FFFBEB] border border-[#FEE685] text-[#973C00]">
                Doctor is on leave for this slot — no booking action allowed.
              </div>
            ) : liveSlot.status === 'free' ? (
              <button
                type="button"
                onClick={() => {
                  setActiveSlot(null);
                  setBookingDrawerOpen(true);
                }}
                className="min-h-[44px] px-4 rounded-xl bg-black text-white font-medium cursor-pointer"
              >
                Hold for new booking
              </button>
            ) : (
              <div className="flex flex-col gap-2">
                {liveSlot.status === 'held' ? (
                  <>
                    <button
                      type="button"
                      onClick={() => runSlotAction('confirmed')}
                      className="min-h-[44px] px-4 rounded-xl bg-black text-white font-medium cursor-pointer"
                    >
                      Confirm booking
                    </button>
                    <button
                      type="button"
                      onClick={() => runSlotAction('free')}
                      className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white font-medium cursor-pointer"
                    >
                      Release hold
                    </button>
                  </>
                ) : null}

                {liveSlot.status === 'confirmed' ? (
                  <>
                    <button
                      type="button"
                      onClick={() => runSlotAction('checked_in')}
                      className="min-h-[44px] px-4 rounded-xl bg-black text-white font-medium cursor-pointer"
                    >
                      Check in (Mark Visited)
                    </button>
                    <button
                      type="button"
                      onClick={() => runSlotAction('no_show')}
                      className="min-h-[44px] px-4 rounded-xl border border-[#FFE2E2] bg-[#FEF2F2] text-[#C10007] font-medium cursor-pointer"
                    >
                      Mark no-show (Start recovery)
                    </button>
                    <button
                      type="button"
                      onClick={() => runSlotAction('free')}
                      className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white font-medium cursor-pointer"
                    >
                      Cancel &amp; release slot
                    </button>
                  </>
                ) : null}

                {liveSlot.status === 'checked_in' ? (
                  <button
                    type="button"
                    onClick={() => runSlotAction('confirmed')}
                    className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white font-medium cursor-pointer"
                  >
                    Undo check in
                  </button>
                ) : null}

                {liveSlot.status === 'no_show' ? (
                  <button
                    type="button"
                    onClick={() => runSlotAction('confirmed')}
                    className="min-h-[44px] px-4 rounded-xl bg-black text-white font-medium cursor-pointer"
                  >
                    Rebook patient
                  </button>
                ) : null}
              </div>
            )}
          </div>
        ) : null}
      </SideDrawer>

      <BookingDrawer
        open={bookingDrawerOpen}
        onClose={() => setBookingDrawerOpen(false)}
      />
    </AppShell>
  );
}
