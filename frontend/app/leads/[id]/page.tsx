'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { ArrowLeft, CalendarPlus, MessageSquare, PhoneCall, ShieldAlert } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { BookingDrawer } from '@/components/appointments/BookingDrawer';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';
import { CLOSE_REASONS } from '@/lib/mock-data';
import { formatPhoneForRole } from '@/lib/rbac';
import { CloseReasonCode } from '@/lib/types';

export default function Lead360Page() {
  const params = useParams<{ id: string }>();
  const { leads, branches, session, updateLeadStage, mergeLead, toggleOptOut, hydrateFoundation } = useApp();
  const lead = leads.find((l) => l.id === params.id) ?? leads[0];

  const [timelineTab, setTimelineTab] = useState<'all' | 'call' | 'whatsapp' | 'appointment'>('all');
  const [calling, setCalling] = useState(false);
  const [callNote, setCallNote] = useState('');
  const [bookingOpen, setBookingOpen] = useState(false);
  const [closeOpen, setCloseOpen] = useState(false);
  const [mergeOpen, setMergeOpen] = useState(false);
  const [mergeTargetId, setMergeTargetId] = useState('');
  const [closeReason, setCloseReason] = useState<CloseReasonCode | ''>('');
  const [closeNote, setCloseNote] = useState('');

  if (!lead) {
    return (
      <AppShell>
        <div className="erp-card p-8 text-center">Lead not found.</div>
      </AppShell>
    );
  }

  const branchName = branches.find((b) => b.id === lead.branchId)?.name ?? lead.branchId;
  const visibleTimeline = lead.timeline.filter(
    (item) => timelineTab === 'all' || item.kind === timelineTab
  );

  const handleCloseLead = (e: React.FormEvent) => {
    e.preventDefault();
    if (!closeReason) return;
    updateLeadStage(lead.id, 'lost', closeReason, closeNote.trim());
    setCloseOpen(false);
  };

  return (
    <AppShell>
      <div className="flex items-center gap-2">
        <Link
          href="/leads"
          className="inline-flex items-center gap-1.5 text-[13px] font-medium text-[#1447E6] no-underline hover:underline"
        >
          <ArrowLeft className="w-4 h-4" />
          <span>Back to leads</span>
        </Link>
      </div>

      <PageHeader
        title={`${lead.name} (#${lead.leadNo})`}
        subtitle={`${formatPhoneForRole(lead.phone, session.role)} · ${branchName} · ${lead.country} (${lead.localTimeLabel}) · Language: ${lead.language === 'ml' ? 'Malayalam' : 'English'}`}
        actions={
          <>
            {session.role !== 'marketing' && session.role !== 'doctor' ? (
              <>
                <button
                  type="button"
                  onClick={async () => {
                    if (calling) {
                      setCalling(false);
                      setCallNote('');
                      return;
                    }
                    setCalling(true);
                    if (!USE_MOCK && getAuthToken()) {
                      try {
                        await apiRequest('/calls/click-to-call', {
                          method: 'POST',
                          body: JSON.stringify({ lead_id: lead.id }),
                        });
                        setCallNote('Outbound click-to-call bridged & logged.');
                        await hydrateFoundation();
                      } catch (err) {
                        setCalling(false);
                        setCallNote(err instanceof Error ? err.message : 'Click-to-call failed.');
                      }
                    }
                  }}
                  className={`inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl border text-[13px] font-medium cursor-pointer ${
                    calling
                      ? 'bg-[#FEF2F2] border-[#FFE2E2] text-[#C10007]'
                      : 'bg-white border-[#D1D5DC] text-[#101828]'
                  }`}
                >
                  <PhoneCall className="w-4 h-4" />
                  <span>{calling ? 'Calling your phone… End' : 'Call'}</span>
                </button>
                <Link
                  href="/inbox"
                  className="inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[13px] font-medium"
                >
                  <MessageSquare className="w-4 h-4" />
                  <span>WhatsApp</span>
                </Link>
                <button
                  type="button"
                  onClick={() => setBookingOpen(true)}
                  className="inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
                >
                  <CalendarPlus className="w-4 h-4" />
                  <span>Book appointment</span>
                </button>
                <button
                  type="button"
                  onClick={() => setCloseOpen(true)}
                  className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] text-[13px] font-medium cursor-pointer"
                >
                  Close lead
                </button>
                {session.role === 'management' || session.role === 'branch_manager' ? (
                  <button
                    type="button"
                    onClick={() => setMergeOpen(true)}
                    className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] text-[13px] font-medium cursor-pointer"
                  >
                    Merge duplicate
                  </button>
                ) : null}
              </>
            ) : null}
          </>
        }
      />

      {lead.optedOut ? (
        <div className="p-4 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[13px] flex items-center gap-2 font-medium">
          <ShieldAlert className="w-4 h-4 shrink-0" />
          <span>
            Opted out — automated calls and WhatsApp messages are blocked for this contact.
          </span>
        </div>
      ) : null}

      {callNote ? (
        <div className="p-3 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] text-[#1447E6] text-[13px]">
          {callNote}
        </div>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left column: Contact, patients, sources, consent */}
        <div className="lg:col-span-3 flex flex-col gap-4">
          <section className="erp-card p-4 flex flex-col gap-2.5 text-[13px]">
            <h2 className="m-0 text-[15px] font-semibold">Contact &amp; patients</h2>
            <div>
              <div className="text-[11px] text-[#6A7282] uppercase">Stage / Priority</div>
              <div className="mt-1 flex gap-1.5">
                <StatusPill tone={lead.stage === 'lost' ? 'red' : lead.stage === 'booked' ? 'green' : 'blue'}>
                  {lead.stage}
                </StatusPill>
                <StatusPill tone={lead.priority === 'hot' ? 'red' : 'amber'}>
                  {lead.priority}
                </StatusPill>
              </div>
            </div>
            <div>
              <div className="text-[11px] text-[#6A7282] uppercase">Concern</div>
              <div className="mt-0.5 text-[#101828]">{lead.concern}</div>
            </div>
            <div>
              <div className="text-[11px] text-[#6A7282] uppercase">Patients on this number</div>
              <ul className="mt-1 pl-4 m-0 flex flex-col gap-1">
                {lead.patients.map((p) => (
                  <li key={p.id}>
                    {p.name} <span className="text-[#6A7282]">({p.relation})</span>
                  </li>
                ))}
              </ul>
            </div>
          </section>

          <section className="erp-card p-4 flex flex-col gap-2 text-[13px]">
            <h2 className="m-0 text-[15px] font-semibold">Sources</h2>
            <div className="text-[#4A5565]">{lead.sourceDetail}</div>
            <div className="text-[11px] text-[#6A7282]">Created: {lead.createdAt}</div>
          </section>

          <section className="erp-card p-4 flex flex-col gap-2.5 text-[13px]">
            <h2 className="m-0 text-[15px] font-semibold">Consent</h2>
            <div>
              WhatsApp opt-in:{' '}
              <strong>{lead.consentWhatsApp ? 'Recorded' : 'Not recorded'}</strong>
            </div>
            <button
              type="button"
              onClick={() => toggleOptOut(lead.id)}
              className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
            >
              {lead.optedOut ? 'Automated contact blocked (Restore)' : 'Record opt out (STOP)'}
            </button>
          </section>
        </div>

        {/* Centre column: Unified timeline */}
        <div className="lg:col-span-6 erp-card p-5 flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="m-0 text-[16px] font-semibold">Unified timeline</h2>
            <div className="flex gap-1 p-1 bg-[#F3F4F6] rounded-xl text-[12px]">
              {(['all', 'call', 'whatsapp', 'appointment'] as const).map((tab) => (
                <button
                  key={tab}
                  type="button"
                  onClick={() => setTimelineTab(tab)}
                  className={`px-3 py-1.5 rounded-lg font-medium capitalize cursor-pointer ${
                    timelineTab === tab ? 'bg-black text-white' : 'text-[#4A5565]'
                  }`}
                >
                  {tab}
                </button>
              ))}
            </div>
          </div>

          <div className="flex flex-col gap-3">
            {visibleTimeline.map((item) => (
              <div
                key={item.id}
                className="p-3.5 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB]"
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-semibold text-[#101828]">
                    {item.title}
                  </span>
                  <span className="text-[11px] text-[#6A7282]">{item.timestamp}</span>
                </div>
                <p className="mt-1 mb-1 text-[13px] text-[#364153]">{item.detail}</p>
                <div className="flex items-center justify-between text-[11px] text-[#6A7282]">
                  <span>Actor: {item.actor}</span>
                  {item.callId ? (
                    <Link href="/calls" className="text-[#1447E6]">
                      Open call recording &amp; transcript
                    </Link>
                  ) : null}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* Right column: Next action, AI summary */}
        <div className="lg:col-span-3 flex flex-col gap-4">
          <section className="erp-card p-4 flex flex-col gap-2 text-[13px]">
            <h2 className="m-0 text-[15px] font-semibold">Next action</h2>
            <div className="font-medium text-[#101828]">{lead.nextAction}</div>
            <div className="text-[12px] text-[#6A7282]">Due: {lead.nextActionDue}</div>
            <div className="text-[12px] text-[#6A7282]">Owner: {lead.ownerName}</div>
            {lead.closeReason ? (
              <div className="mt-1">
                <StatusPill tone="red">Closed: {lead.closeReason}</StatusPill>
              </div>
            ) : null}
          </section>

          <section className="erp-card p-4 flex flex-col gap-2 text-[13px]">
            <div className="flex items-center justify-between">
              <h2 className="m-0 text-[15px] font-semibold">AI summary</h2>
              <StatusPill tone="blue">AI-written</StatusPill>
            </div>
            <p className="m-0 text-[13px] text-[#364153] leading-relaxed">
              {lead.aiSummary}
            </p>
          </section>
        </div>
      </div>

      <BookingDrawer
        open={bookingOpen}
        onClose={() => setBookingOpen(false)}
        leadId={lead.id}
        defaultPatientName={lead.name}
        defaultBranchId={lead.branchId}
      />

      <SideDrawer
        open={closeOpen}
        onClose={() => setCloseOpen(false)}
        title="Close lead"
        subtitle="Select a reason code to close this lead as Lost"
      >
        <form onSubmit={handleCloseLead} className="flex flex-col gap-4">
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Reason (required) *
            </label>
            <select
              required
              value={closeReason}
              onChange={(e) => setCloseReason(e.target.value as CloseReasonCode)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
            >
              <option value="">Choose a reason</option>
              {CLOSE_REASONS.map((r) => (
                <option key={r.code} value={r.code}>
                  {r.label}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Note
            </label>
            <textarea
              rows={3}
              required={closeReason === 'OTHER'}
              value={closeNote}
              onChange={(e) => setCloseNote(e.target.value)}
              className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setCloseOpen(false)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!closeReason}
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium disabled:opacity-40 cursor-pointer"
            >
              Mark as lost
            </button>
          </div>
        </form>
      </SideDrawer>
      <SideDrawer
        open={mergeOpen}
        onClose={() => setMergeOpen(false)}
        title="Merge duplicate lead"
        subtitle="Combine a duplicate enquiry into this Lead 360 record (Branch Manager+ only)"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (!mergeTargetId) return;
            mergeLead(lead.id, mergeTargetId);
            setMergeTargetId('');
            setMergeOpen(false);
          }}
          className="flex flex-col gap-4"
        >
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Duplicate lead to fold into #{lead.leadNo} *
            </label>
            <select
              required
              value={mergeTargetId}
              onChange={(e) => setMergeTargetId(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
            >
              <option value="">Choose duplicate lead</option>
              {leads
                .filter((other) => other.id !== lead.id)
                .map((other) => (
                  <option key={other.id} value={other.id}>
                    #{other.leadNo} · {other.name} ({formatPhoneForRole(other.phone, session.role)})
                  </option>
                ))}
            </select>
          </div>
          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setMergeOpen(false)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!mergeTargetId}
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium disabled:opacity-40 cursor-pointer"
            >
              Merge into #{lead.leadNo}
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
