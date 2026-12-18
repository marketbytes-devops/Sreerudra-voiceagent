'use client';

import React, { useState } from 'react';
import { AlertTriangle } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { LeadSourceMapping } from '@/lib/types';

export default function LeadSourcesPage() {
  const { leadSources, branches, mapLeadSource } = useApp();
  const [mapping, setMapping] = useState<LeadSourceMapping | null>(null);
  const [branchId, setBranchId] = useState('');
  const [defaultLang, setDefaultLang] = useState<'ml' | 'en' | 'match'>('ml');
  const [ownerQueue, setOwnerQueue] = useState('Branch front office queue');
  const [error, setError] = useState('');

  const unmappedCount = leadSources.filter((s) => !s.branchId).length;
  const branchName = (id: string | null) =>
    id ? branches.find((b) => b.id === id)?.name ?? id : null;

  const openMap = (src: LeadSourceMapping) => {
    setMapping(src);
    setBranchId(src.branchId ?? '');
    setDefaultLang(src.defaultLanguage);
    setOwnerQueue(src.ownerQueue);
    setError('');
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!mapping) return;
    if (!branchId) {
      setError('Choose a branch first.');
      return;
    }
    mapLeadSource(mapping.id, branchId, defaultLang, ownerQueue);
    setMapping(null);
  };

  const selectedBranch = branches.find((b) => b.id === branchId);

  return (
    <AppShell>
      <PageHeader
        title="Lead sources (P30)"
        subtitle="Decide which branch, default language, and owner queue each Meta form, website form, or tracking number feeds"
      />

      {unmappedCount > 0 ? (
        <div className="p-4 rounded-xl bg-[#FFFBEB] border border-[#FEE685] text-[#973C00] text-[13px] flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span>
            <strong>{unmappedCount} unmapped lead source(s):</strong> new leads from unmapped sources go to the Head office queue so none are lost.
          </span>
        </div>
      ) : null}

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Source</th>
                <th>Type</th>
                <th>Mapped branch</th>
                <th>Leads this month</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {leadSources.map((src) => {
                const bName = branchName(src.branchId);
                return (
                  <tr key={src.id}>
                    <td>
                      <div className="font-semibold">{src.displayName}</div>
                      <code className="text-[11px] text-[#6A7282]">{src.externalKey}</code>
                    </td>
                    <td className="text-[12px]">{src.kind}</td>
                    <td>
                      {bName ? (
                        <StatusPill tone="green">{bName}</StatusPill>
                      ) : (
                        <StatusPill tone="amber">Not mapped</StatusPill>
                      )}
                    </td>
                    <td className="font-medium tabular-nums">{src.leadsThisMonth}</td>
                    <td>
                      <button
                        type="button"
                        onClick={() => openMap(src)}
                        className="min-h-[36px] px-3.5 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                      >
                        Map
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <SideDrawer
        open={Boolean(mapping)}
        onClose={() => setMapping(null)}
        title="Map source to branch"
        subtitle={mapping?.displayName}
      >
        <form onSubmit={handleSave} className="flex flex-col gap-4 text-[13px]">
          {error ? (
            <div className="p-3 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[12px]">
              {error}
            </div>
          ) : null}

          <div>
            <label className="block text-[12px] font-medium mb-1">
              Branch for leads from this source *
            </label>
            <select
              value={branchId}
              onChange={(e) => {
                setBranchId(e.target.value);
                setError('');
              }}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white"
            >
              <option value="">Choose a branch</option>
              {branches.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </select>
            {selectedBranch?.status === 'opening_soon' ? (
              <div className="mt-2 p-3 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] text-[12px] text-[#1447E6]">
                Opening soon: enquiries will be collected now, and slot bookings open on {selectedBranch.opensOn}.
              </div>
            ) : null}
          </div>

          <div>
            <label className="block text-[12px] font-medium mb-1">
              Default language of first message
            </label>
            <select
              value={defaultLang}
              onChange={(e) => setDefaultLang(e.target.value as 'ml' | 'en' | 'match')}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white"
            >
              <option value="ml">Malayalam</option>
              <option value="en">English</option>
              <option value="match">Match the patient</option>
            </select>
          </div>

          <div>
            <label className="block text-[12px] font-medium mb-1">Owner queue</label>
            <select
              value={ownerQueue}
              onChange={(e) => setOwnerQueue(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white"
            >
              <option>Branch front office queue</option>
              <option>Branch manager</option>
              <option>Head office queue</option>
            </select>
          </div>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setMapping(null)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-xl bg-black text-white font-medium cursor-pointer"
            >
              Save mapping
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
