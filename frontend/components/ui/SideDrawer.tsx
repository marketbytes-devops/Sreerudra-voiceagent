'use client';

import React, { useEffect } from 'react';
import { X } from 'lucide-react';

export function SideDrawer({
  open,
  title,
  subtitle,
  onClose,
  children,
}: {
  open: boolean;
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/30 backdrop-blur-[1px]">
      <div className="flex-1" onClick={onClose} aria-hidden="true" />
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        className="w-full sm:w-[440px] max-w-full h-full bg-white shadow-2xl border-l border-[#E5E7EB] flex flex-col"
      >
        <div className="flex items-start justify-between gap-3 px-6 py-5 border-b border-[#E5E7EB]">
          <div>
            <h2 className="m-0 text-[18px] font-semibold text-[#101828]">{title}</h2>
            {subtitle ? (
              <p className="mt-1 mb-0 text-[12px] text-[#6A7282]">{subtitle}</p>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close panel"
            className="w-10 h-10 rounded-xl border border-[#E5E7EB] flex items-center justify-center text-[#4A5565] hover:bg-[#F3F4F6] cursor-pointer"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-6">{children}</div>
      </aside>
    </div>
  );
}
