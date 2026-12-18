'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { Download } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';

export type ReportSlug =
  | 'funnel'
  | 'response-time'
  | 'compliance'
  | 'lost-reasons'
  | 'doctor-load'
  | 'calls-ai'
  | 'payments'
  | 'feedback';

export const REPORTS: {
  slug: ReportSlug;
  label: string;
  summary: string;
  bars: { name: string; value: number; unit: string }[];
}[] = [
  {
    slug: 'funnel',
    label: 'Funnel',
    summary: 'Where leads drop across Alappuzha, Thiruvananthapuram, and Kochi.',
    bars: [
      { name: 'New enquiries', value: 703, unit: '703' },
      { name: 'Reached', value: 620, unit: '620 (88%)' },
      { name: 'Qualified', value: 390, unit: '390 (55%)' },
      { name: 'Booked', value: 221, unit: '221 (31%)' },
      { name: 'Visited', value: 147, unit: '147 (21%)' },
    ],
  },
  {
    slug: 'response-time',
    label: 'Response time',
    summary: 'Share of digital leads contacted within SLA (<1m WhatsApp, <5m call).',
    bars: [
      { name: 'Under 1 minute (WhatsApp)', value: 94, unit: '94%' },
      { name: 'Under 5 minutes (Call)', value: 82, unit: '82%' },
      { name: '5 to 30 minutes', value: 14, unit: '14%' },
      { name: 'Over 30 minutes', value: 4, unit: '4%' },
    ],
  },
  {
    slug: 'compliance',
    label: 'Follow-up compliance',
    summary: 'Open leads with a dated next action and overdue task share.',
    bars: [
      { name: 'Open leads with owner + next action', value: 100, unit: '100%' },
      { name: 'Tasks completed on time', value: 89, unit: '89%' },
      { name: 'Overdue tasks', value: 11, unit: '11%' },
    ],
  },
  {
    slug: 'lost-reasons',
    label: 'Lost reasons',
    summary: 'Recorded reason codes for closed-lost leads and no-shows.',
    bars: [
      { name: 'UNREACHABLE', value: 54, unit: '54' },
      { name: 'COST', value: 33, unit: '33' },
      { name: 'POSTPONED', value: 28, unit: '28' },
      { name: 'DISTANCE', value: 18, unit: '18' },
    ],
  },
  {
    slug: 'doctor-load',
    label: 'Doctor load',
    summary: 'Booked share of each doctor’s available slots.',
    bars: [
      { name: 'Dr. Anjali Varma (Alappuzha)', value: 84, unit: '84%' },
      { name: 'Dr. Sreejith Nair (Alappuzha)', value: 71, unit: '71%' },
      { name: 'Dr. Revathi Menon (TVM)', value: 78, unit: '78%' },
    ],
  },
  {
    slug: 'calls-ai',
    label: 'Calls and AI',
    summary: 'AI call outcomes, transfers, bookings, and unanswered questions.',
    bars: [
      { name: 'Answered by AI', value: 61, unit: '61%' },
      { name: 'Booked on call', value: 34, unit: '34%' },
      { name: 'Transferred to staff', value: 19, unit: '19%' },
      { name: 'Unanswered KB questions', value: 6, unit: '6%' },
    ],
  },
  {
    slug: 'payments',
    label: 'Payments',
    summary: 'Online consultation links sent, paid, expired, and refunded.',
    bars: [
      { name: 'Links sent', value: 64, unit: '64' },
      { name: 'Paid & confirmed', value: 49, unit: '49 (77%)' },
      { name: 'Expired holds', value: 12, unit: '12' },
      { name: 'Refunded', value: 3, unit: '3' },
    ],
  },
  {
    slug: 'feedback',
    label: 'Feedback',
    summary: 'Average patient rating and complaint resolution SLA.',
    bars: [
      { name: '5-star ratings', value: 72, unit: '72%' },
      { name: '4-star ratings', value: 19, unit: '19%' },
      { name: '1–2 star complaints (resolved <4h)', value: 9, unit: '9%' },
    ],
  },
];

export function ReportView({ slug = 'funnel' }: { slug?: string }) {
  const { session } = useApp();
  const [period, setPeriod] = useState('This month');
  const [exported, setExported] = useState(false);
  const [liveBars, setLiveBars] = useState<{ name: string; value: number; unit: string }[] | null>(null);

  const current = REPORTS.find((r) => r.slug === slug) ?? REPORTS[0];

  useEffect(() => {
    setLiveBars(null);
    if (USE_MOCK || !getAuthToken()) return;
    apiRequest<{ slug: string; bars: { name: string; value: number; unit: string }[] }>(`/reports/${current.slug}`)
      .then((res) => {
        if (Array.isArray(res.bars) && res.bars.length > 0) setLiveBars(res.bars);
      })
      .catch(() => {});
  }, [current.slug]);

  const bars = liveBars ?? current.bars;
  const maxVal = Math.max(...bars.map((b) => b.value), 1);

  const handleExport = async () => {
    setExported(true);
    if (!USE_MOCK && getAuthToken()) {
      const res = await apiRequest<{ csv: string }>(`/reports/${current.slug}/export`).catch(() => null);
      if (res?.csv) {
        const blob = new Blob([res.csv], { type: 'text/csv;charset=utf-8' });
        const url = URL.createObjectURL(blob);
        const a = document.createElement('a');
        a.href = url;
        a.download = `sreerudra_${current.slug}.csv`;
        a.click();
        URL.revokeObjectURL(url);
      }
    }
  };

  return (
    <AppShell>
      <PageHeader
        title={`Reports · ${current.label}`}
        subtitle={current.summary}
        actions={
          <>
            <select
              aria-label="Report period"
              value={period}
              onChange={(e) => {
                setPeriod(e.target.value);
                setExported(false);
              }}
              className="min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
            >
              <option>This month</option>
              <option>Last month</option>
              <option>Last 90 days</option>
            </select>
            {session.role !== 'marketing' ? (
              <button
                type="button"
                onClick={handleExport}
                className="inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
              >
                <Download className="w-4 h-4" />
                <span>{exported ? 'CSV downloaded (audited)' : 'Export CSV'}</span>
              </button>
            ) : null}
          </>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <aside className="lg:col-span-3 erp-card p-3 flex flex-col gap-1">
          {REPORTS.map((r) => (
            <Link
              key={r.slug}
              href={`/reports/${r.slug}`}
              className={`px-3.5 py-2.5 rounded-xl text-[13px] font-medium no-underline ${
                current.slug === r.slug
                  ? 'bg-[#EFF6FF] text-[#1447E6]'
                  : 'text-[#364153] hover:bg-[#F9FAFB]'
              }`}
            >
              {r.label}
            </Link>
          ))}
        </aside>

        <section className="lg:col-span-9 erp-card p-6 flex flex-col gap-4">
          <h2 className="m-0 text-[16px] font-semibold">
            {current.label} ({period})
          </h2>
          <div className="flex flex-col gap-3">
            {bars.map((bar) => (
              <div key={bar.name} className="flex flex-col gap-1 text-[13px]">
                <div className="flex justify-between">
                  <span className="font-medium text-[#101828]">{bar.name}</span>
                  <span className="font-semibold tabular-nums">{bar.unit}</span>
                </div>
                <div className="h-3 rounded-full bg-[#F3F4F6] overflow-hidden">
                  <div
                    className="h-full rounded-full bg-[#155DFC]"
                    style={{ width: `${Math.max(6, Math.round((bar.value / maxVal) * 100))}%` }}
                  />
                </div>
              </div>
            ))}
          </div>
        </section>
      </div>
    </AppShell>
  );
}
