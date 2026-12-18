'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';

export default function PlatformAdminPage() {
  const { tenants, createTenant, requestTenantAccess } = useApp();
  const [newOpen, setNewOpen] = useState(false);
  const [name, setName] = useState('');
  const [subdomain, setSubdomain] = useState('');
  const [minutes, setMinutes] = useState(1500);

  const handleCreate = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !subdomain.trim()) return;
    createTenant(name.trim(), subdomain.trim(), minutes);
    setName('');
    setSubdomain('');
    setNewOpen(false);
  };

  return (
    <AppShell>
      <PageHeader
        title="Platform admin (P29 · MarketBytes)"
        subtitle="Manage hospital tenants, usage, onboarding, and time-limited support access (patient data hidden by default)"
        actions={
          <>
            <Link
              href="/platform/onboarding"
              className="inline-flex items-center min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[13px] font-medium"
            >
              Open onboarding steps
            </Link>
            <button
              type="button"
              onClick={() => setNewOpen(true)}
              className="min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
            >
              + New hospital
            </button>
          </>
        }
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Hospital tenant</th>
                <th>Branches</th>
                <th>AI minutes</th>
                <th>Messages</th>
                <th>Status</th>
                <th>Support access</th>
              </tr>
            </thead>
            <tbody>
              {tenants.map((t) => (
                <tr key={t.id}>
                  <td>
                    <div className="font-semibold">{t.name}</div>
                    <code className="text-[11px] text-[#6A7282]">{t.subdomain}.sreerudra.app</code>
                  </td>
                  <td>{t.branchesCount}</td>
                  <td className="tabular-nums">
                    {t.aiMinutesUsed} / {t.aiMinutesLimit}
                  </td>
                  <td className="tabular-nums">{t.messagesCount}</td>
                  <td>
                    <StatusPill tone={t.status === 'active' ? 'green' : 'amber'}>
                      {t.status}
                    </StatusPill>
                  </td>
                  <td>
                    {t.supportAccessApproved ? (
                      <StatusPill tone="blue">Waiting / time-limited grant active</StatusPill>
                    ) : (
                      <button
                        type="button"
                        onClick={() => requestTenantAccess(t.id)}
                        className="min-h-[34px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                      >
                        Request access
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <SideDrawer
        open={newOpen}
        onClose={() => setNewOpen(false)}
        title="New hospital tenant"
        subtitle="Creates an isolated PostgreSQL RLS tenant"
      >
        <form onSubmit={handleCreate} className="flex flex-col gap-4 text-[13px]">
          <div>
            <label className="block text-[12px] font-medium mb-1">Hospital name *</label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC]"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium mb-1">Subdomain *</label>
            <input
              type="text"
              required
              value={subdomain}
              onChange={(e) => setSubdomain(e.target.value)}
              placeholder="e.g. ayurcare"
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC]"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium mb-1">Included AI minutes</label>
            <input
              type="number"
              value={minutes}
              onChange={(e) => setMinutes(Number(e.target.value) || 1500)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC]"
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setNewOpen(false)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-xl bg-black text-white font-medium cursor-pointer"
            >
              Create tenant
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
