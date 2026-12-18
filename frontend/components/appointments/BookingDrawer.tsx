'use client';

import React, { useMemo, useState } from 'react';
import { useApp } from '@/lib/app-context';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';

export function BookingDrawer({
  open,
  onClose,
  leadId,
  defaultPatientName,
  defaultBranchId,
}: {
  open: boolean;
  onClose: () => void;
  leadId?: string;
  defaultPatientName?: string;
  defaultBranchId?: string;
}) {
  const { branches, doctors, slots, updateSlotStatus } = useApp();
  const [kind, setKind] = useState<'OP' | 'Online' | 'IP review'>('OP');
  const [branchId, setBranchId] = useState(defaultBranchId || 'br-alappuzha');
  const [doctorId, setDoctorId] = useState(doctors[0]?.id ?? 'doc-anjali');
  const [selectedSlotId, setSelectedSlotId] = useState<string>('');
  const [patientName, setPatientName] = useState(defaultPatientName || '');

  const branchDoctors = useMemo(
    () => doctors.filter((d) => d.branchId === branchId),
    [doctors, branchId]
  );

  const selectedDoctor =
    doctors.find((d) => d.id === doctorId) ?? branchDoctors[0] ?? doctors[0];

  const availableSlots = useMemo(
    () =>
      slots.filter(
        (s) =>
          s.branchId === branchId &&
          s.doctorId === (selectedDoctor?.id ?? doctorId) &&
          s.status === 'free'
      ),
    [slots, branchId, selectedDoctor, doctorId]
  );

  const selectedBranch = branches.find((b) => b.id === branchId);
  const kochiBlocked = selectedBranch?.status === 'opening_soon';
  const feeDisplay =
    kind === 'Online'
      ? `₹${selectedDoctor?.onlineFeeInr ?? 600} / $${selectedDoctor?.onlineFeeUsd ?? 35}`
      : `₹${selectedDoctor?.opFeeInr ?? 400}`;

  const handleConfirm = (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedSlotId || !patientName.trim() || kochiBlocked) return;
    updateSlotStatus(
      selectedSlotId,
      kind === 'Online' ? 'held' : 'confirmed',
      patientName.trim(),
      leadId
    );
    setSelectedSlotId('');
    onClose();
  };

  return (
    <SideDrawer
      open={open}
      onClose={onClose}
      title="Book appointment"
      subtitle="Hold slot live · prevents double booking across staff, AI, and WhatsApp"
    >
      <form onSubmit={handleConfirm} className="flex flex-col gap-4">
        <div>
          <label className="block text-[12px] font-medium text-[#364153] mb-1">
            Patient name *
          </label>
          <input
            type="text"
            required
            value={patientName}
            onChange={(e) => setPatientName(e.target.value)}
            placeholder="Patient or family member"
            className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
          />
        </div>

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Consultation type
            </label>
            <select
              value={kind}
              onChange={(e) => setKind(e.target.value as 'OP' | 'Online' | 'IP review')}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px] bg-white"
            >
              <option value="OP">OP visit</option>
              <option value="Online">Online consultation</option>
              <option value="IP review">IP review</option>
            </select>
          </div>
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Branch
            </label>
            <select
              value={branchId}
              onChange={(e) => {
                setBranchId(e.target.value);
                const firstDoc = doctors.find((d) => d.branchId === e.target.value);
                if (firstDoc) setDoctorId(firstDoc.id);
                setSelectedSlotId('');
              }}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px] bg-white"
            >
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>
        </div>

        {kochiBlocked ? (
          <div className="p-3 rounded-xl bg-[#FFFBEB] border border-[#FEE685] text-[12px] text-[#973C00]">
            Kochi is marked <strong>Opening soon ({selectedBranch?.opensOn})</strong>. Enquiries are saved, and slot booking opens on the opening date.
          </div>
        ) : null}

        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Doctor
            </label>
            <select
              value={selectedDoctor?.id ?? ''}
              onChange={(e) => {
                setDoctorId(e.target.value);
                setSelectedSlotId('');
              }}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px] bg-white"
            >
              {branchDoctors.map((d) => (
                <option key={d.id} value={d.id}>
                  {d.name}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Fee (from fee table)
            </label>
            <input
              type="text"
              readOnly
              value={feeDisplay}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] text-[13px] text-[#4A5565]"
            />
          </div>
        </div>

        <div>
          <div className="flex items-center justify-between mb-2">
            <span className="text-[12px] font-medium text-[#364153]">
              Free slots (Today)
            </span>
            {selectedSlotId ? (
              <StatusPill tone="amber">Slot held · 30:00 timer</StatusPill>
            ) : null}
          </div>
          {availableSlots.length === 0 ? (
            <div className="p-3 rounded-xl bg-[#F9FAFB] border border-[#E5E7EB] text-[12px] text-[#6A7282]">
              No free slots left for this doctor today.
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              {availableSlots.map((slot) => {
                const active = selectedSlotId === slot.id;
                return (
                  <button
                    key={slot.id}
                    type="button"
                    onClick={() => setSelectedSlotId(slot.id)}
                    className={`min-h-[40px] px-3.5 rounded-xl border text-[13px] font-medium cursor-pointer ${
                      active
                        ? 'bg-black text-white border-black'
                        : 'bg-white text-[#101828] border-[#D1D5DC] hover:bg-[#F9FAFB]'
                    }`}
                  >
                    {slot.time}
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="pt-2 flex items-center justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[13px] font-medium cursor-pointer"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={!selectedSlotId || kochiBlocked}
            className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium disabled:opacity-40 cursor-pointer"
          >
            {kind === 'Online'
              ? 'Hold slot & send payment link'
              : 'Confirm & send WhatsApp'}
          </button>
        </div>
      </form>
    </SideDrawer>
  );
}
