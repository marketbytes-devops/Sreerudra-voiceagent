'use client';

import React, { useMemo, useState } from 'react';
import Link from 'next/link';
import { Send } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { formatPhoneForRole } from '@/lib/rbac';

export default function InboxPage() {
  const {
    threads,
    branches,
    selectedBranchId,
    session,
    toggleThreadHandler,
    sendThreadMessage,
  } = useApp();

  const [tab, setTab] = useState<'all' | 'needs_reply' | 'ai' | 'mine'>('all');
  const [selectedId, setSelectedId] = useState(threads[0]?.id ?? '');
  const [draft, setDraft] = useState('');

  const filtered = useMemo(() => {
    return threads.filter((t) => {
      if (selectedBranchId !== 'all' && t.branchId !== selectedBranchId) return false;
      if (tab === 'needs_reply') return t.needsReply;
      if (tab === 'ai') return t.handler === 'ai';
      if (tab === 'mine') return t.assignedToMe;
      return true;
    });
  }, [threads, selectedBranchId, tab]);

  const active = filtered.find((t) => t.id === selectedId) ?? filtered[0] ?? threads[0];
  const branchName = (id: string) => branches.find((b) => b.id === id)?.name ?? id;

  const handleSend = (e: React.FormEvent) => {
    e.preventDefault();
    if (!active || !draft.trim() || active.optedOut) return;
    sendThreadMessage(active.id, draft.trim());
    setDraft('');
  };

  return (
    <AppShell>
      <PageHeader
        title="WhatsApp inbox"
        subtitle="Shared Meta Cloud API inbox · AI replies automatically until a staff member takes over"
      />

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        {/* Left: Chat list */}
        <section className="lg:col-span-4 erp-card p-3 flex flex-col gap-3">
          <div className="flex flex-wrap gap-1 p-1 bg-[#F3F4F6] rounded-xl text-[11px]">
            {(
              [
                ['all', 'All'],
                ['needs_reply', 'Needs reply'],
                ['ai', 'AI handling'],
                ['mine', 'Mine'],
              ] as const
            ).map(([k, label]) => (
              <button
                key={k}
                type="button"
                onClick={() => setTab(k)}
                className={`flex-1 py-1.5 px-2 rounded-lg font-medium cursor-pointer ${
                  tab === k ? 'bg-black text-white' : 'text-[#4A5565]'
                }`}
              >
                {label}
              </button>
            ))}
          </div>

          <div className="flex flex-col gap-2">
            {filtered.map((thread) => (
              <button
                key={thread.id}
                type="button"
                onClick={() => setSelectedId(thread.id)}
                className={`text-left p-3 rounded-xl border cursor-pointer ${
                  active?.id === thread.id
                    ? 'bg-[#EFF6FF] border-[#BFDBFE]'
                    : 'bg-white border-[#E5E7EB] hover:bg-[#F9FAFB]'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="text-[13px] font-semibold text-[#101828]">
                    {thread.patientName}
                  </span>
                  <StatusPill tone={thread.handler === 'ai' ? 'blue' : 'amber'}>
                    {thread.handler === 'ai' ? 'AI' : 'Human'}
                  </StatusPill>
                </div>
                <div className="text-[12px] text-[#4A5565] truncate mt-1">
                  {thread.lastMessagePreview}
                </div>
                <div className="text-[11px] text-[#6A7282] mt-1">
                  {branchName(thread.branchId)} · {thread.windowHoursLeft}h window left
                </div>
              </button>
            ))}
          </div>
        </section>

        {/* Right: Active conversation */}
        {active ? (
          <section className="lg:col-span-8 erp-card p-5 flex flex-col gap-4">
            <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-[#E5E7EB]">
              <div>
                <h2 className="m-0 text-[16px] font-semibold">
                  {active.patientName} · {formatPhoneForRole(active.phone, session.role)}
                </h2>
                <div className="text-[12px] text-[#6A7282]">
                  {branchName(active.branchId)} · 24h customer window: {active.windowHoursLeft}h remaining ·{' '}
                  <Link href={`/leads/${active.leadId}`}>Open Lead 360</Link>
                </div>
              </div>
              <button
                type="button"
                onClick={() => toggleThreadHandler(active.id)}
                className={`min-h-[40px] px-4 rounded-xl text-[12px] font-medium cursor-pointer ${
                  active.handler === 'ai'
                    ? 'bg-black text-white'
                    : 'bg-white border border-[#D1D5DC] text-[#101828]'
                }`}
              >
                {active.handler === 'ai' ? 'Take over from AI' : 'Hand back to AI'}
              </button>
            </div>

            <div className="flex flex-col gap-2.5 max-h-[340px] overflow-y-auto pr-1">
              {active.messages.map((msg) => {
                const inbound = msg.sender === 'patient';
                return (
                  <div
                    key={msg.id}
                    className={`max-w-[82%] p-3 rounded-2xl text-[13px] ${
                      inbound
                        ? 'self-start bg-[#F3F4F6] text-[#101828]'
                        : 'self-end bg-[#EFF6FF] border border-[#BFDBFE] text-[#101828]'
                    }`}
                  >
                    <div className="text-[10px] font-semibold uppercase text-[#6A7282] mb-0.5">
                      {msg.sender} · {msg.timestamp}
                    </div>
                    <div>{msg.text}</div>
                  </div>
                );
              })}
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() =>
                  sendThreadMessage(
                    active.id,
                    'Free times: Friday 10:00, 11:20, 12:00. Reply with your choice.'
                  )
                }
                className="min-h-[38px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
              >
                Send free slots
              </button>
              <button
                type="button"
                onClick={() =>
                  sendThreadMessage(
                    active.id,
                    'Our branch location: NH 66 Kalavoor, Alappuzha (map link).'
                  )
                }
                className="min-h-[38px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
              >
                Send location
              </button>
              <button
                type="button"
                onClick={() =>
                  sendThreadMessage(
                    active.id,
                    'Pay securely to confirm your online consultation: [Razorpay/PayPal link]'
                  )
                }
                className="min-h-[38px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
              >
                Send payment link
              </button>
            </div>

            <form onSubmit={handleSend} className="flex gap-2">
              <input
                type="text"
                value={draft}
                onChange={(e) => setDraft(e.target.value)}
                placeholder={
                  active.optedOut
                    ? 'Contact sent STOP — automated & marketing sends blocked'
                    : 'Type WhatsApp reply (free-form inside 24h window)...'
                }
                disabled={active.optedOut}
                className="flex-1 min-h-[44px] px-3.5 rounded-xl border border-[#D1D5DC] text-[13px]"
              />
              <button
                type="submit"
                disabled={!draft.trim() || active.optedOut}
                className="inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium disabled:opacity-40 cursor-pointer"
              >
                <Send className="w-4 h-4" />
                <span>Send</span>
              </button>
            </form>
          </section>
        ) : null}
      </div>
    </AppShell>
  );
}
