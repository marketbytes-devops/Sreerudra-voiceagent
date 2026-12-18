'use client';

import React, { useState } from 'react';
import { Download } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';

export default function BillingPage() {
  const { invoices } = useApp();
  const [planRequested, setPlanRequested] = useState(false);

  const handlePlanChange = () => {
    setPlanRequested(true);
    if (!USE_MOCK && getAuthToken()) {
      apiRequest('/billing/plan-change', {
        method: 'POST',
        body: JSON.stringify({ requested_plan: 'Enterprise Hospital Plan' }),
      }).catch(() => {});
    }
  };

  const handleDownloadPdf = async (invoiceId: string, invoiceNo: string) => {
    if (USE_MOCK || !getAuthToken()) return;
    const apiBase = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
    const res = await fetch(`${apiBase}/billing/invoices/${invoiceId}/pdf`, {
      headers: { Authorization: `Bearer ${getAuthToken()}` },
    });
    if (!res.ok) return;
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${invoiceNo}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const meters = [
    { label: 'AI call minutes', used: 1180, limit: 1500, unit: 'min' },
    { label: 'WhatsApp messages (pass-through)', used: 4820, limit: 10000, unit: 'msgs' },
    { label: 'Staff users', used: 6, limit: 15, unit: 'users' },
    { label: 'Branches', used: 3, limit: 5, unit: 'branches' },
  ];

  return (
    <AppShell>
      <PageHeader
        title="Plan and billing (P34)"
        subtitle="Usage metering against plan limits · sequential GST (18%) invoices in SR-YYYY-NNN format"
        actions={
          <button
            type="button"
            onClick={handlePlanChange}
            className="min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
          >
            {planRequested ? 'Plan change requested' : 'Request plan change'}
          </button>
        }
      />

      <section className="erp-card p-5 flex flex-col gap-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="m-0 text-[18px] font-semibold">Growth Hospital Plan</h2>
            <div className="text-[12px] text-[#6A7282]">
              ₹45,000 / month + 18% GST · Renews 1 Jan 2027 · Meta bills WhatsApp directly to hospital
            </div>
          </div>
          <StatusPill tone="amber">79% of AI minutes used (alert fires at 80%)</StatusPill>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {meters.map((m) => {
            const pct = Math.min(100, Math.round((m.used / m.limit) * 100));
            return (
              <div key={m.label} className="p-3.5 rounded-xl bg-[#F9FAFB] border border-[#E5E7EB]">
                <div className="text-[12px] text-[#6A7282]">{m.label}</div>
                <div className="mt-1 text-[16px] font-semibold tabular-nums">
                  {m.used.toLocaleString('en-IN')} / {m.limit.toLocaleString('en-IN')} {m.unit}
                </div>
                <div className="mt-2 h-2 rounded-full bg-[#E5E7EB] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#155DFC]"
                    style={{ width: `${pct}%` }}
                  />
                </div>
              </div>
            );
          })}
        </div>

        <div className="text-[12px] text-[#4A5565]">
          Payment failure policy: auto-retries 3 times over 5 days before suspension; suspended accounts keep all recordings and data.
        </div>
      </section>

      <section className="erp-card overflow-hidden">
        <h2 className="m-0 px-5 py-4 text-[16px] font-semibold">Invoices</h2>
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Invoice #</th>
                <th>Period</th>
                <th>Taxable</th>
                <th>GST (18%)</th>
                <th>Total</th>
                <th>Status</th>
                <th>PDF</th>
              </tr>
            </thead>
            <tbody>
              {invoices.map((inv) => (
                <tr key={inv.id}>
                  <td className="font-semibold">{inv.invoiceNo}</td>
                  <td>{inv.period}</td>
                  <td>₹{inv.taxableInr.toLocaleString('en-IN')}</td>
                  <td>₹{inv.gstInr.toLocaleString('en-IN')}</td>
                  <td className="font-semibold">₹{inv.totalInr.toLocaleString('en-IN')}</td>
                  <td>
                    <StatusPill tone={inv.status === 'paid' ? 'green' : 'amber'}>
                      {inv.status}
                    </StatusPill>
                  </td>
                  <td>
                    <button
                      type="button"
                      onClick={() => handleDownloadPdf(inv.id, inv.invoiceNo)}
                      className="inline-flex items-center gap-1 min-h-[34px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] cursor-pointer"
                    >
                      <Download className="w-3.5 h-3.5" />
                      <span>PDF</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </AppShell>
  );
}
