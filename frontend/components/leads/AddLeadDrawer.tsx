'use client';

import React, { useMemo, useState } from 'react';
import Link from 'next/link';
import { AlertTriangle } from 'lucide-react';
import { useApp } from '@/lib/app-context';
import { LeadSourceType } from '@/lib/types';
import { SideDrawer } from '@/components/ui/SideDrawer';

export function AddLeadDrawer({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const { branches, leads, addLead } = useApp();
  const [phone, setPhone] = useState('+91 ');
  const [name, setName] = useState('');
  const [branchId, setBranchId] = useState(branches[0]?.id ?? 'br-alappuzha');
  const [source, setSource] = useState<LeadSourceType>('walk_in');
  const [concern, setConcern] = useState('');
  const [language, setLanguage] = useState<'ml' | 'en'>('ml');
  const [consent, setConsent] = useState(true);

  const duplicateLead = useMemo(() => {
    const clean = phone.replace(/\s+/g, '');
    if (clean.length < 8) return null;
    return leads.find(
      (l) =>
        l.phone.replace(/\s+/g, '') === clean &&
        l.stage !== 'won' &&
        l.stage !== 'lost'
    );
  }, [phone, leads]);

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || phone.replace(/\s+/g, '').length < 8 || duplicateLead) return;
    addLead({
      name: name.trim(),
      phone: phone.trim(),
      branchId,
      source,
      concern: concern.trim(),
      language,
      consentWhatsApp: consent,
    });
    setName('');
    setPhone('+91 ');
    setConcern('');
    onClose();
  };

  return (
    <SideDrawer
      open={open}
      onClose={onClose}
      title="Add lead"
      subtitle="Quick capture under 30 seconds · checks duplicates automatically"
    >
      <form onSubmit={handleSubmit} className="flex flex-col gap-4">
        <div>
          <label className="block text-[12px] font-medium text-[#364153] mb-1">
            Phone with country code *
          </label>
          <input
            type="tel"
            required
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            placeholder="+91 98471 22310"
            className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
          />
          {duplicateLead ? (
            <div className="mt-2 p-3 rounded-xl bg-[#FFFBEB] border border-[#FEE685] text-[#973C00] text-[12px] flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
              <div>
                An open lead already exists for this number:{' '}
                <strong>{duplicateLead.name}</strong> ({duplicateLead.stage}).{' '}
                <Link
                  href={`/leads/${duplicateLead.id}`}
                  onClick={onClose}
                  className="underline font-semibold text-[#1447E6]"
                >
                  Open it
                </Link>
              </div>
            </div>
          ) : null}
        </div>

        <div>
          <label className="block text-[12px] font-medium text-[#364153] mb-1">
            Patient / Caller name *
          </label>
          <input
            type="text"
            required
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="Full name"
            className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Branch *
            </label>
            <select
              value={branchId}
              onChange={(e) => setBranchId(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px] bg-white"
            >
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Source
            </label>
            <select
              value={source}
              onChange={(e) => setSource(e.target.value as LeadSourceType)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px] bg-white"
            >
              <option value="walk_in">Walk-in</option>
              <option value="referral">Referral</option>
              <option value="call">Phone</option>
              <option value="whatsapp">WhatsApp</option>
              <option value="website">Website</option>
            </select>
          </div>
        </div>

        <div>
          <label className="block text-[12px] font-medium text-[#364153] mb-1">
            Health concern
          </label>
          <textarea
            rows={3}
            value={concern}
            onChange={(e) => setConcern(e.target.value)}
            placeholder="E.g. Knee pain, Panchakarma enquiry..."
            className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
          />
        </div>

        <div>
          <label className="block text-[12px] font-medium text-[#364153] mb-1">
            Preferred language
          </label>
          <select
            value={language}
            onChange={(e) => setLanguage(e.target.value as 'ml' | 'en')}
            className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px] bg-white"
          >
            <option value="ml">Malayalam</option>
            <option value="en">English</option>
          </select>
        </div>

        <label className="flex items-start gap-2.5 text-[12px] text-[#364153] cursor-pointer">
          <input
            type="checkbox"
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
            className="mt-0.5 w-4 h-4"
          />
          <span>Caller gave consent for WhatsApp appointment updates and follow-up.</span>
        </label>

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
            disabled={Boolean(duplicateLead)}
            className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium disabled:opacity-40 cursor-pointer"
          >
            Save lead
          </button>
        </div>
      </form>
    </SideDrawer>
  );
}
