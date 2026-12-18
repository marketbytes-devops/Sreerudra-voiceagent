import React from 'react';

export type PillTone = 'red' | 'amber' | 'green' | 'blue' | 'gray';

const TONE_CLASSES: Record<PillTone, string> = {
  red: 'bg-[#FEF2F2] text-[#C10007] border-[#FFE2E2]',
  amber: 'bg-[#FFFBEB] text-[#973C00] border-[#FEE685]',
  green: 'bg-[#ECFDF5] text-[#007A55] border-[#A7F3D0]',
  blue: 'bg-[#EFF6FF] text-[#1447E6] border-[#BFDBFE]',
  gray: 'bg-[#F3F4F6] text-[#4A5565] border-[#E5E7EB]',
};

export function StatusPill({
  tone = 'gray',
  children,
}: {
  tone?: PillTone;
  children: React.ReactNode;
}) {
  return (
    <span
      className={`inline-flex items-center px-2.5 py-0.5 rounded-full text-[11px] font-medium border whitespace-nowrap ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}
