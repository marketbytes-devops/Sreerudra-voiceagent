'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { Clock, CheckCircle2, MessageSquare, Phone } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { formatPhoneForRole } from '@/lib/rbac';

export default function TasksPage() {
  const { tasks, session, selectedBranchId, completeTask, snoozeTask } = useApp();
  const [activeTaskId, setActiveTaskId] = useState<string | null>(null);
  const [outcome, setOutcome] = useState('');
  const [nextAction, setNextAction] = useState('');
  const [nextDue, setNextDue] = useState('Tomorrow · 10:00 AM');
  const [error, setError] = useState('');

  const visibleTasks = tasks.filter(
    (t) => !t.completed && (selectedBranchId === 'all' || t.branchId === selectedBranchId)
  );

  const buckets: { key: 'overdue' | 'today' | 'upcoming'; title: string }[] = [
    { key: 'overdue', title: 'Overdue' },
    { key: 'today', title: 'Today' },
    { key: 'upcoming', title: 'Upcoming' },
  ];

  const handleSaveDone = (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeTaskId) return;
    if (!outcome || !nextAction) {
      setError('Both Outcome and Next action are required.');
      return;
    }
    completeTask(activeTaskId, outcome, nextAction, nextDue);
    setActiveTaskId(null);
    setOutcome('');
    setNextAction('');
    setError('');
  };

  return (
    <AppShell>
      <PageHeader
        title="My tasks"
        subtitle={`${visibleTasks.length} open tasks · every completion sets an outcome and next action`}
      />

      {visibleTasks.length === 0 ? (
        <div className="erp-card p-10 text-center flex flex-col items-center gap-2">
          <CheckCircle2 className="w-10 h-10 text-[#009966]" />
          <div className="text-[16px] font-semibold">Queue cleared</div>
          <div className="text-[13px] text-[#6A7282]">
            All overdue and today tasks have been completed.
          </div>
        </div>
      ) : (
        <div className="flex flex-col gap-4">
          {buckets.map((bucket) => {
            const list = visibleTasks.filter((t) => t.dueBucket === bucket.key);
            if (list.length === 0) return null;
            return (
              <section key={bucket.key} className="erp-card p-5">
                <div className="flex items-center justify-between mb-3">
                  <h2 className="m-0 text-[16px] font-semibold">{bucket.title}</h2>
                  <StatusPill
                    tone={
                      bucket.key === 'overdue'
                        ? 'red'
                        : bucket.key === 'today'
                          ? 'amber'
                          : 'blue'
                    }
                  >
                    {list.length}
                  </StatusPill>
                </div>
                <div className="flex flex-col gap-3">
                  {list.map((task) => (
                    <div
                      key={task.id}
                      className={`p-4 rounded-xl border flex flex-wrap items-center justify-between gap-3 ${
                        bucket.key === 'overdue'
                          ? 'bg-[#FEF2F2]/60 border-[#FFE2E2]'
                          : 'bg-[#F9FAFB] border-[#E5E7EB]'
                      }`}
                    >
                      <div className="min-w-0">
                        <div className="flex flex-wrap items-center gap-2">
                          <Link
                            href={`/leads/${task.leadId}`}
                            className="text-[14px] font-semibold text-[#1447E6] no-underline hover:underline"
                          >
                            {task.leadName}
                          </Link>
                          <span className="text-[12px] text-[#6A7282]">
                            {formatPhoneForRole(task.phone, session.role)}
                          </span>
                          <StatusPill tone={bucket.key === 'overdue' ? 'red' : 'amber'}>
                            {task.delayLabel}
                          </StatusPill>
                        </div>
                        <div className="text-[13px] text-[#1E2939] mt-1">{task.reason}</div>
                        <div className="text-[12px] text-[#6A7282] mt-0.5">
                          Last note: {task.lastNote}
                        </div>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <Link
                          href={`/leads/${task.leadId}`}
                          className="inline-flex items-center gap-1.5 min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[12px] font-medium"
                        >
                          <Phone className="w-3.5 h-3.5" />
                          <span>Call</span>
                        </Link>
                        <Link
                          href="/inbox"
                          className="inline-flex items-center gap-1.5 min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[12px] font-medium"
                        >
                          <MessageSquare className="w-3.5 h-3.5" />
                          <span>WhatsApp</span>
                        </Link>
                        <button
                          type="button"
                          onClick={() => snoozeTask(task.id, 'Tomorrow · 11:00 AM')}
                          className="inline-flex items-center gap-1.5 min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] text-[12px] font-medium cursor-pointer"
                        >
                          <Clock className="w-3.5 h-3.5" />
                          <span>Snooze</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setActiveTaskId(task.id);
                            setError('');
                          }}
                          className="min-h-[40px] px-4 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
                        >
                          Done
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}

      <SideDrawer
        open={Boolean(activeTaskId)}
        onClose={() => setActiveTaskId(null)}
        title="Mark task done"
        subtitle="Record call/task outcome and set the next dated action"
      >
        <form onSubmit={handleSaveDone} className="flex flex-col gap-4">
          {error ? (
            <div className="p-3 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[12px]">
              {error}
            </div>
          ) : null}

          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Outcome *
            </label>
            <select
              value={outcome}
              onChange={(e) => setOutcome(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
            >
              <option value="">Choose outcome</option>
              <option value="Reached, interested">Reached, interested</option>
              <option value="Booked slot">Booked slot</option>
              <option value="No answer">No answer</option>
              <option value="Asked to call later">Asked to call later</option>
            </select>
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Next action *
            </label>
            <select
              value={nextAction}
              onChange={(e) => setNextAction(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
            >
              <option value="">Choose next action</option>
              <option value="Call again">Call again</option>
              <option value="Send WhatsApp">Send WhatsApp</option>
              <option value="Await visit">Await visit</option>
              <option value="Follow up after review">Follow up after review</option>
            </select>
          </div>

          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              When
            </label>
            <input
              type="text"
              value={nextDue}
              onChange={(e) => setNextDue(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setActiveTaskId(null)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
            >
              Save
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
