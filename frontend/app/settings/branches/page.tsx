'use client';

import React, { useState } from 'react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { Branch, BranchStatus } from '@/lib/types';

export default function BranchesPage() {
  const { branches, updateBranchStatus } = useApp();
  const [editing, setEditing] = useState<Branch | null>(null);
  const [status, setStatus] = useState<BranchStatus>('open');
  const [hoursLabel, setHoursLabel] = useState('');

  const openEdit = (b: Branch) => {
    setEditing(b);
    setStatus(b.status);
    setHoursLabel(b.hoursLabel);
  };

  const handleSave = (e: React.FormEvent) => {
    e.preventDefault();
    if (!editing) return;
    updateBranchStatus(editing.id, status, hoursLabel);
    setEditing(null);
  };

  return (
    <AppShell>
      <PageHeader
        title="Branches"
        subtitle="An opening-soon branch collects enquiries but cannot accept slot bookings before its opening date"
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Branch</th>
                <th>Hours &amp; address</th>
                <th>Front desk phone</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {branches.map((b) => (
                <tr key={b.id}>
                  <td className="font-semibold">{b.name}</td>
                  <td>
                    <div className="text-[12px] font-medium">{b.hoursLabel}</div>
                    <div className="text-[11px] text-[#6A7282]">{b.address}</div>
                  </td>
                  <td className="text-[12px] tabular-nums">{b.frontDeskPhone}</td>
                  <td>
                    <StatusPill
                      tone={
                        b.status === 'open'
                          ? 'green'
                          : b.status === 'opening_soon'
                            ? 'amber'
                            : 'red'
                      }
                    >
                      {b.status.replace('_', ' ')}
                    </StatusPill>
                  </td>
                  <td>
                    <button
                      type="button"
                      onClick={() => openEdit(b)}
                      className="min-h-[36px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                    >
                      Edit
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <SideDrawer
        open={Boolean(editing)}
        onClose={() => setEditing(null)}
        title={editing ? `Edit ${editing.name}` : 'Edit branch'}
      >
        <form onSubmit={handleSave} className="flex flex-col gap-4">
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Status
            </label>
            <select
              value={status}
              onChange={(e) => setStatus(e.target.value as BranchStatus)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
            >
              <option value="open">Open</option>
              <option value="opening_soon">Opening soon</option>
              <option value="closed">Closed</option>
            </select>
          </div>
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Working hours summary
            </label>
            <input
              type="text"
              value={hoursLabel}
              onChange={(e) => setHoursLabel(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setEditing(null)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
            >
              Save branch
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
