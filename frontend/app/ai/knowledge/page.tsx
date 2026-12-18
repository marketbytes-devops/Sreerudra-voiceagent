'use client';

import React, { useState } from 'react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill, PillTone } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { KbEntry } from '@/lib/types';

const KB_BADGE: Record<KbEntry['status'], { tone: PillTone; action: string }> = {
  draft: { tone: 'gray', action: 'Submit for review' },
  in_review: { tone: 'amber', action: 'Approve' },
  approved: { tone: 'blue', action: 'Publish' },
  published: { tone: 'green', action: 'Archive' },
  archived: { tone: 'gray', action: 'Restore to draft' },
};

export default function KnowledgePage() {
  const { kbEntries, unansweredQuestions, advanceKbStatus, createKbFromQuestion } = useApp();
  const [askQuery, setAskQuery] = useState('');
  const [previewAnswer, setPreviewAnswer] = useState<string | null>(null);

  const handleAsk = (e: React.FormEvent) => {
    e.preventDefault();
    if (!askQuery.trim()) return;
    const published = kbEntries.filter((k) => k.status === 'published');
    const hit = published.find(
      (k) =>
        k.title.toLowerCase().includes(askQuery.toLowerCase()) ||
        k.content.toLowerCase().includes(askQuery.toLowerCase())
    );
    setPreviewAnswer(
      hit
        ? `${hit.content} (Source: "${hit.title}")`
        : 'No published Knowledge Base entry matches that question. The AI will offer a front-office callback.'
    );
  };

  return (
    <AppShell>
      <PageHeader
        title="Knowledge base"
        subtitle="Only Published entries reach the voice & WhatsApp AI · medical entries require doctor review"
      />

      <section className="erp-card p-5 flex flex-col gap-3">
        <h2 className="m-0 text-[15px] font-semibold">Ask the AI (preview published knowledge)</h2>
        <form onSubmit={handleAsk} className="flex flex-wrap gap-2">
          <input
            type="text"
            value={askQuery}
            onChange={(e) => setAskQuery(e.target.value)}
            placeholder="Try typing: parking, Razorpay, timings..."
            className="flex-1 min-w-[220px] min-h-[44px] px-3.5 rounded-xl border border-[#D1D5DC] text-[13px]"
          />
          <button
            type="submit"
            className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
          >
            Preview answer
          </button>
        </form>
        {previewAnswer ? (
          <div className="p-3.5 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] text-[13px] text-[#101828]">
            {previewAnswer}
          </div>
        ) : null}
      </section>

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Title &amp; content</th>
                <th>Category</th>
                <th>Scope</th>
                <th>Status</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {kbEntries.map((entry) => {
                const meta = KB_BADGE[entry.status];
                return (
                  <tr key={entry.id}>
                    <td>
                      <div className="font-semibold text-[#101828]">{entry.title}</div>
                      <div className="text-[12px] text-[#6A7282] mt-0.5">{entry.content}</div>
                    </td>
                    <td>{entry.category}</td>
                    <td className="text-[12px]">{entry.branchScope}</td>
                    <td>
                      <StatusPill tone={meta.tone}>
                        {entry.status.replace('_', ' ')}
                      </StatusPill>
                    </td>
                    <td>
                      <button
                        type="button"
                        onClick={() => advanceKbStatus(entry.id)}
                        className="min-h-[36px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                      >
                        {meta.action}
                      </button>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      <section className="erp-card p-5 flex flex-col gap-3">
        <h2 className="m-0 text-[16px] font-semibold">Questions the AI could not answer</h2>
        {unansweredQuestions.map((q) => (
          <div
            key={q.id}
            className="p-3.5 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] flex flex-wrap items-center justify-between gap-3"
          >
            <div>
              <div className="text-[13px] font-medium">{q.question}</div>
              <div className="text-[11px] text-[#6A7282]">Asked {q.askedAt}</div>
            </div>
            {q.resolved ? (
              <StatusPill tone="green">Draft entry created</StatusPill>
            ) : (
              <button
                type="button"
                onClick={() => createKbFromQuestion(q.id)}
                className="min-h-[38px] px-3.5 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
              >
                Create entry
              </button>
            )}
          </div>
        ))}
      </section>
    </AppShell>
  );
}
