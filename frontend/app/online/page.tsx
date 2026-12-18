'use client';

import React, { useMemo, useState } from 'react';
import Link from 'next/link';
import { ExternalLink, Plus } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill, PillTone } from '@/components/ui/StatusPill';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';
import { OnlineConsultation } from '@/lib/types';

type Tab = 'all' | 'awaiting_payment' | 'upcoming' | 'completed' | 'refunds';

const STATUS_META: Record<OnlineConsultation['status'], { tone: PillTone; label: string }> = {
  awaiting_payment: { tone: 'amber', label: 'Awaiting payment' },
  upcoming: { tone: 'blue', label: 'Confirmed (Paid)' },
  completed: { tone: 'green', label: 'Completed' },
  refund_requested: { tone: 'amber', label: 'Refund pending approval' },
  refunded: { tone: 'gray', label: 'Refunded' },
};

export default function OnlineConsultsPage() {
  const { onlineConsults, doctors, leads, session, updateOnlineConsultStatus, hydrateFoundation } = useApp();
  const [tab, setTab] = useState<Tab>('all');
  const [toast, setToast] = useState('');
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [patientName, setPatientName] = useState('');
  const [country, setCountry] = useState('India');
  const [doctorId, setDoctorId] = useState(doctors[0]?.id ?? 'doc-vishnu');
  const [date, setDate] = useState('2026-12-19');
  const [timeLabel, setTimeLabel] = useState('11:00');
  const [localTimeLabel, setLocalTimeLabel] = useState('11:00 AM IST');
  const [creating, setCreating] = useState(false);
  const [createdPortal, setCreatedPortal] = useState<{ payUrl: string; portalPath: string; code: string } | null>(null);

  const handleCreateLink = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!patientName.trim()) return;
    setCreating(true);
    try {
      if (!USE_MOCK && getAuthToken()) {
        const res = await apiRequest<{
          payment: { payment_link: string };
          confirmation_id: string;
          patient_portal_path: string;
        }>('/payments/links', {
          method: 'POST',
          body: JSON.stringify({
            branch_id: 'br-alappuzha',
            doctor_id: doctorId,
            lead_id: leads[0]?.id ?? null,
            patient_name: patientName.trim(),
            country: country.trim() || 'India',
            date,
            time_label: timeLabel,
            time_local: localTimeLabel.trim() || `${date} · ${timeLabel} IST`,
          }),
        });
        setCreatedPortal({
          payUrl: res.payment.payment_link,
          portalPath: res.patient_portal_path,
          code: res.confirmation_id,
        });
        notify(`Payment link created (${res.confirmation_id}) — held for 30 minutes pending webhook.`);
        await hydrateFoundation();
      } else {
        notify(`Simulated payment link created for ${patientName.trim()}.`);
      }
      setDrawerOpen(false);
      setPatientName('');
    } catch (err) {
      notify(err instanceof Error ? err.message : 'Failed to create payment link.');
    } finally {
      setCreating(false);
    }
  };

  const rows = useMemo(() => {
    return onlineConsults.filter((c) => {
      if (tab === 'all') return true;
      if (tab === 'refunds') return c.status === 'refund_requested' || c.status === 'refunded';
      return c.status === tab;
    });
  }, [onlineConsults, tab]);

  const notify = (msg: string) => setToast(msg);

  return (
    <AppShell>
      <PageHeader
        title="Online consultations and payments"
        subtitle="Bookings confirm only on verified Razorpay/PayPal webhooks · patient local time + IST shown"
        actions={
          <div className="flex flex-wrap gap-2">
            {['management', 'branch_manager', 'front_office'].includes(session.role) ? (
              <button
                type="button"
                onClick={() => setDrawerOpen(true)}
                className="inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
              >
                <Plus className="w-4 h-4" />
                <span>Create payment link</span>
              </button>
            ) : null}
            <Link
              href="/p/demo"
              className="inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[13px] font-medium"
            >
              <ExternalLink className="w-4 h-4" />
              <span>Preview patient link</span>
            </Link>
          </div>
        }
      />

      {createdPortal ? (
        <div className="p-3.5 rounded-xl bg-[#ECFDF3] border border-[#ABEFC6] text-[#067647] text-[13px] flex flex-wrap items-center justify-between gap-2">
          <div>
            <strong>{createdPortal.code}</strong> held (30 min) · Payment URL:{' '}
            <code className="bg-white px-1.5 py-0.5 rounded">{createdPortal.payUrl}</code>
          </div>
          <Link href={createdPortal.portalPath} className="font-semibold text-[#067647] underline">
            Open patient portal ({createdPortal.portalPath})
          </Link>
        </div>
      ) : null}

      {toast ? (
        <div className="p-3.5 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] text-[#1447E6] text-[13px]">
          {toast}
        </div>
      ) : null}

      <div className="erp-card p-3 flex flex-wrap gap-1.5">
        {(
          [
            ['all', 'All'],
            ['awaiting_payment', 'Awaiting payment'],
            ['upcoming', 'Upcoming'],
            ['completed', 'Completed'],
            ['refunds', 'Refunds'],
          ] as [Tab, string][]
        ).map(([k, label]) => (
          <button
            key={k}
            type="button"
            onClick={() => setTab(k)}
            className={`min-h-[38px] px-3.5 rounded-xl text-[12px] font-medium cursor-pointer ${
              tab === k ? 'bg-black text-white' : 'bg-[#F3F4F6] text-[#4A5565]'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Patient</th>
                <th>Time (IST &amp; Local)</th>
                <th>Doctor</th>
                <th>Amount / Gateway</th>
                <th>Status</th>
                <th>Actions</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((c) => {
                const meta = STATUS_META[c.status];
                return (
                  <tr key={c.id}>
                    <td>
                      <Link href={`/leads/${c.leadId}`} className="font-semibold text-[#1447E6] no-underline hover:underline">
                        {c.patientName}
                      </Link>
                      <div className="text-[11px] text-[#6A7282]">
                        {c.country} · {c.documentsCount} doc(s)
                      </div>
                    </td>
                    <td className="text-[12px]">
                      <div className="font-medium">{c.timeIst}</div>
                      <div className="text-[#6A7282]">{c.timeLocal}</div>
                    </td>
                    <td className="text-[12px]">{c.doctorName}</td>
                    <td className="text-[12px]">
                      <div className="font-semibold">{c.amount}</div>
                      <div className="text-[#6A7282]">{c.gateway} · {c.linkExpiry}</div>
                    </td>
                    <td>
                      <StatusPill tone={meta.tone}>{meta.label}</StatusPill>
                    </td>
                    <td>
                      <div className="flex flex-wrap gap-1.5">
                        {c.status === 'awaiting_payment' ? (
                          <>
                            <button
                              type="button"
                              onClick={() => notify(`Resent ${c.gateway} payment link to ${c.patientName}.`)}
                              className="min-h-[34px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                            >
                              Resend link
                            </button>
                            {session.role === 'branch_manager' ? (
                              <button
                                type="button"
                                onClick={() => updateOnlineConsultStatus(c.id, 'upcoming')}
                                className="min-h-[34px] px-3 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
                              >
                                Record offline payment
                              </button>
                            ) : null}
                          </>
                        ) : null}

                        {c.status === 'upcoming' ? (
                          <>
                            <button
                              type="button"
                              onClick={() => notify(`Sent document upload link to ${c.patientName}.`)}
                              className="min-h-[34px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                            >
                              Send upload link
                            </button>
                            <button
                              type="button"
                              onClick={() => updateOnlineConsultStatus(c.id, 'refund_requested')}
                              className="min-h-[34px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                            >
                              Request refund
                            </button>
                          </>
                        ) : null}

                        {c.status === 'refund_requested' && session.role === 'management' ? (
                          <button
                            type="button"
                            onClick={() => updateOnlineConsultStatus(c.id, 'refunded')}
                            className="min-h-[34px] px-3 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
                          >
                            Approve refund
                          </button>
                        ) : null}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <SideDrawer
        open={drawerOpen}
        title="Create online consultation link"
        subtitle="India routes via Razorpay (INR) · International routes via PayPal (USD) · Fee read strictly from doctor record"
        onClose={() => setDrawerOpen(false)}
      >
        <form onSubmit={handleCreateLink} className="flex flex-col gap-3 text-[13px]">
          <label className="flex flex-col gap-1">
            <span className="font-medium">Patient name</span>
            <input
              required
              value={patientName}
              onChange={(e) => setPatientName(e.target.value)}
              placeholder="e.g. Ananya Pillai"
              className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC]"
            />
          </label>
          <div className="grid grid-cols-2 gap-3">
            <label className="flex flex-col gap-1">
              <span className="font-medium">Country</span>
              <select
                value={country}
                onChange={(e) => {
                  const next = e.target.value;
                  setCountry(next);
                  setLocalTimeLabel(next === 'India' ? `${timeLabel} IST` : `09:30 AM (${next})`);
                }}
                className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] bg-white"
              >
                <option value="India">India (Razorpay INR)</option>
                <option value="UAE">UAE (PayPal USD)</option>
                <option value="UK">UK (PayPal USD)</option>
                <option value="USA">USA (PayPal USD)</option>
              </select>
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-medium">Doctor</span>
              <select
                value={doctorId}
                onChange={(e) => setDoctorId(e.target.value)}
                className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] bg-white"
              >
                {doctors.filter((d) => d.opFeeInr > 0).map((d) => (
                  <option key={d.id} value={d.id}>
                    {d.name} (₹{d.onlineFeeInr} / ${d.onlineFeeUsd})
                  </option>
                ))}
              </select>
            </label>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <label className="flex flex-col gap-1">
              <span className="font-medium">Date</span>
              <input
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
                className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC]"
              />
            </label>
            <label className="flex flex-col gap-1">
              <span className="font-medium">IST Slot</span>
              <input
                value={timeLabel}
                onChange={(e) => setTimeLabel(e.target.value)}
                placeholder="11:00"
                className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC]"
              />
            </label>
          </div>
          <label className="flex flex-col gap-1">
            <span className="font-medium">Patient local time label</span>
            <input
              value={localTimeLabel}
              onChange={(e) => setLocalTimeLabel(e.target.value)}
              className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC]"
            />
          </label>
          <button
            type="submit"
            disabled={creating}
            className="mt-2 min-h-[44px] px-4 rounded-xl bg-black text-white font-medium cursor-pointer disabled:opacity-60"
          >
            {creating ? 'Creating hold & link...' : 'Hold slot (30m) & generate link'}
          </button>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
