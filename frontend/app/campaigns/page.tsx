'use client';

import React, { useState } from 'react';
import { Download } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { useApp } from '@/lib/app-context';
import { canExportPatients } from '@/lib/rbac';

export default function CampaignsPage() {
  const { campaigns, session } = useApp();
  const [period, setPeriod] = useState('This month');
  const [exported, setExported] = useState(false);

  return (
    <AppShell>
      <PageHeader
        title="Campaigns and sources (P18)"
        subtitle="Track which source produces booked and visited patients, not just raw leads"
        actions={
          <>
            <select
              aria-label="Period"
              value={period}
              onChange={(e) => setPeriod(e.target.value)}
              className="min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
            >
              <option>This month</option>
              <option>Last month</option>
              <option>Last 90 days</option>
            </select>
            {canExportPatients(session.role) || session.role === 'marketing' ? (
              <button
                type="button"
                onClick={() => {
                  const csv = [
                    'campaign,source,leads,qualified,booked,visited',
                    ...campaigns.map((c) => `"${c.name}",${c.source},${c.leads},${c.qualified},${c.booked},${c.visited}`),
                  ].join('\n');
                  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8' });
                  const url = URL.createObjectURL(blob);
                  const a = document.createElement('a');
                  a.href = url;
                  a.download = 'sreerudra_campaigns.csv';
                  a.click();
                  URL.revokeObjectURL(url);
                  setExported(true);
                }}
                className="inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
              >
                <Download className="w-4 h-4" />
                <span>{exported ? 'CSV downloaded (audited)' : 'Export CSV'}</span>
              </button>
            ) : null}
          </>
        }
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Campaign</th>
                <th>Source &amp; tracking</th>
                <th>Spend</th>
                <th>Leads</th>
                <th>Qualified</th>
                <th>Booked</th>
                <th>Visited</th>
                <th>Cost / visit</th>
              </tr>
            </thead>
            <tbody>
              {campaigns.map((c) => {
                const cpv =
                  c.spendInr && c.visited > 0
                    ? `₹${Math.round(c.spendInr / c.visited).toLocaleString('en-IN')}`
                    : '—';
                return (
                  <tr key={c.id}>
                    <td className="font-semibold">{c.name}</td>
                    <td className="text-[12px]">
                      <div>{c.source}</div>
                      <code className="text-[11px] text-[#6A7282]">{c.trackingValue}</code>
                    </td>
                    <td>{c.spendInr ? `₹${c.spendInr.toLocaleString('en-IN')}` : '—'}</td>
                    <td>{c.leads}</td>
                    <td>{c.qualified}</td>
                    <td>{c.booked}</td>
                    <td className="font-semibold text-[#007A55]">{c.visited}</td>
                    <td className="font-medium">{cpv}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    </AppShell>
  );
}
