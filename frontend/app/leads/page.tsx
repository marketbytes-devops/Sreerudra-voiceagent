'use client';

import React, { useMemo, useState } from 'react';
import Link from 'next/link';
import { Columns3, List, Upload } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill, PillTone } from '@/components/ui/StatusPill';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { useApp } from '@/lib/app-context';
import { CLOSE_REASONS, LEAD_STAGES } from '@/lib/mock-data';
import { formatPhoneForRole } from '@/lib/rbac';
import { CloseReasonCode, LeadStage } from '@/lib/types';

type SavedView = 'all' | 'mine' | 'new' | 'overdue' | 'hot';

const STAGE_TONE: Record<LeadStage, PillTone> = {
  new: 'blue',
  contacting: 'amber',
  qualified: 'blue',
  booked: 'green',
  visited: 'green',
  follow_up: 'amber',
  nurture: 'gray',
  won: 'green',
  lost: 'red',
};

export default function LeadsPage() {
  const {
    leads,
    branches,
    selectedBranchId,
    session,
    setNewLeadDrawerOpen,
    updateLeadStage,
  } = useApp();

  const [savedView, setSavedView] = useState<SavedView>('all');
  const [viewMode, setViewMode] = useState<'list' | 'board'>('list');
  const [stageFilter, setStageFilter] = useState<string>('all');
  const [sourceFilter, setSourceFilter] = useState<string>('all');
  const [closingLeadId, setClosingLeadId] = useState<string | null>(null);
  const [closeReason, setCloseReason] = useState<CloseReasonCode | ''>('');
  const [closeNote, setCloseNote] = useState('');

  const filteredLeads = useMemo(() => {
    return leads.filter((lead) => {
      if (selectedBranchId !== 'all' && lead.branchId !== selectedBranchId) return false;
      if (savedView === 'mine' && lead.ownerId !== session.userId) return false;
      if (savedView === 'new' && lead.stage !== 'new') return false;
      if (savedView === 'overdue' && !lead.isOverdue) return false;
      if (savedView === 'hot' && lead.priority !== 'hot') return false;
      if (stageFilter !== 'all' && lead.stage !== stageFilter) return false;
      if (sourceFilter !== 'all' && lead.source !== sourceFilter) return false;
      return true;
    });
  }, [leads, selectedBranchId, savedView, session.userId, stageFilter, sourceFilter]);

  const branchName = (id: string) =>
    branches.find((b) => b.id === id)?.name ?? id;

  const handleStageSelect = (leadId: string, nextStage: LeadStage) => {
    if (nextStage === 'lost') {
      setClosingLeadId(leadId);
      setCloseReason('');
      setCloseNote('');
      return;
    }
    updateLeadStage(leadId, nextStage);
  };

  const confirmCloseLead = (e: React.FormEvent) => {
    e.preventDefault();
    if (!closingLeadId || !closeReason) return;
    updateLeadStage(closingLeadId, 'lost', closeReason, closeNote.trim());
    setClosingLeadId(null);
  };

  return (
    <AppShell>
      <PageHeader
        title="Lead inbox"
        subtitle="One deduplicated pipeline across branches · every open lead has an owner and dated next action"
        actions={
          <>
            <Link
              href="/leads/import"
              className="inline-flex items-center gap-2 min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[13px] font-medium"
            >
              <Upload className="w-4 h-4" />
              <span>Import CSV/Excel</span>
            </Link>
            <button
              type="button"
              onClick={() => setViewMode((m) => (m === 'list' ? 'board' : 'list'))}
              className="inline-flex items-center gap-2 min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] text-[13px] font-medium cursor-pointer"
            >
              {viewMode === 'list' ? <Columns3 className="w-4 h-4" /> : <List className="w-4 h-4" />}
              <span>{viewMode === 'list' ? 'Board view' : 'List view'}</span>
            </button>
            {session.role !== 'doctor' ? (
              <button
                type="button"
                onClick={() => setNewLeadDrawerOpen(true)}
                className="min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
              >
                + Add lead
              </button>
            ) : null}
          </>
        }
      />

      {/* Saved View Tabs + Filters */}
      <div className="erp-card p-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1 p-1 bg-[#F3F4F6] rounded-xl">
          {(
            [
              ['all', 'All'],
              ['mine', 'Mine'],
              ['new', 'New'],
              ['overdue', 'Overdue'],
              ['hot', 'Hot'],
            ] as [SavedView, string][]
          ).map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setSavedView(key)}
              className={`min-h-[36px] px-3.5 rounded-lg text-[12px] font-medium cursor-pointer ${
                savedView === key
                  ? 'bg-black text-white'
                  : 'text-[#4A5565] hover:text-[#101828]'
              }`}
            >
              {label}
            </button>
          ))}
        </div>

        <div className="flex flex-wrap gap-2">
          <select
            aria-label="Filter stage"
            value={stageFilter}
            onChange={(e) => setStageFilter(e.target.value)}
            className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
          >
            <option value="all">All stages</option>
            {LEAD_STAGES.map((s) => (
              <option key={s.key} value={s.key}>
                {s.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Filter source"
            value={sourceFilter}
            onChange={(e) => setSourceFilter(e.target.value)}
            className="min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
          >
            <option value="all">All sources</option>
            <option value="meta">Meta</option>
            <option value="call">Inbound call</option>
            <option value="whatsapp">WhatsApp</option>
            <option value="website">Website</option>
            <option value="referral">Referral</option>
            <option value="walk_in">Walk-in</option>
          </select>
        </div>
      </div>

      {filteredLeads.length === 0 ? (
        <div className="erp-card p-10 text-center">
          <p className="text-[14px] text-[#6A7282] mb-3">
            No leads match the selected filters.
          </p>
          <button
            type="button"
            onClick={() => {
              setSavedView('all');
              setStageFilter('all');
              setSourceFilter('all');
            }}
            className="min-h-[40px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[13px] font-medium cursor-pointer"
          >
            Clear filters
          </button>
        </div>
      ) : viewMode === 'list' ? (
        <section className="erp-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="erp-table">
              <thead>
                <tr>
                  <th>Name</th>
                  <th>Phone</th>
                  <th>Source</th>
                  <th>Branch</th>
                  <th>Stage</th>
                  <th>Priority</th>
                  <th>Owner</th>
                  <th>Next action &amp; due</th>
                  <th>Timer</th>
                </tr>
              </thead>
              <tbody>
                {filteredLeads.map((lead) => (
                  <tr
                    key={lead.id}
                    className={lead.isOverdue ? 'bg-[#FEF2F2]/40' : ''}
                  >
                    <td>
                      <Link
                        href={`/leads/${lead.id}`}
                        className="font-semibold text-[#1447E6] no-underline hover:underline"
                      >
                        {lead.name}
                      </Link>
                      <div className="text-[11px] text-[#6A7282]">
                        #{lead.leadNo} · {lead.concern}
                      </div>
                    </td>
                    <td className="tabular-nums whitespace-nowrap">
                      {formatPhoneForRole(lead.phone, session.role)}
                    </td>
                    <td className="capitalize">{lead.source.replace('_', ' ')}</td>
                    <td>{branchName(lead.branchId)}</td>
                    <td>
                      <StatusPill tone={STAGE_TONE[lead.stage]}>
                        {lead.stage.replace('_', ' ')}
                      </StatusPill>
                    </td>
                    <td>
                      <StatusPill
                        tone={
                          lead.priority === 'hot'
                            ? 'red'
                            : lead.priority === 'warm'
                              ? 'amber'
                              : 'gray'
                        }
                      >
                        {lead.priority}
                      </StatusPill>
                    </td>
                    <td className="text-[12px]">{lead.ownerName}</td>
                    <td>
                      <div className="text-[12px] font-medium">{lead.nextAction}</div>
                      <div className="text-[11px] text-[#6A7282]">{lead.nextActionDue}</div>
                    </td>
                    <td>
                      {lead.responseDelayLabel ? (
                        <StatusPill tone={lead.isOverdue ? 'red' : 'amber'}>
                          {lead.responseDelayLabel}
                        </StatusPill>
                      ) : (
                        <span className="text-[12px] text-[#6A7282]">On track</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : (
        <div className="flex gap-3 overflow-x-auto pb-2">
          {LEAD_STAGES.map((col) => {
            const colLeads = filteredLeads.filter((l) => l.stage === col.key);
            return (
              <div
                key={col.key}
                className="erp-card min-w-[240px] w-[240px] shrink-0 p-3 flex flex-col gap-2.5"
              >
                <div className="flex items-center justify-between px-1">
                  <span className="text-[13px] font-semibold text-[#101828]">
                    {col.label}
                  </span>
                  <StatusPill>{colLeads.length}</StatusPill>
                </div>
                {colLeads.map((lead) => (
                  <div
                    key={lead.id}
                    className="p-3 rounded-xl border border-[#E5E7EB] bg-[#F9FAFB] flex flex-col gap-2"
                  >
                    <Link
                      href={`/leads/${lead.id}`}
                      className="text-[13px] font-semibold text-[#1447E6] no-underline hover:underline"
                    >
                      {lead.name}
                    </Link>
                    <div className="text-[11px] text-[#6A7282]">
                      {branchName(lead.branchId)} · {lead.source}
                    </div>
                    <select
                      aria-label={`Move ${lead.name} stage`}
                      value={lead.stage}
                      onChange={(e) =>
                        handleStageSelect(lead.id, e.target.value as LeadStage)
                      }
                      className="min-h-[34px] px-2 rounded-lg border border-[#D1D5DC] bg-white text-[11px]"
                    >
                      {LEAD_STAGES.map((s) => (
                        <option key={s.key} value={s.key}>
                          Move to: {s.label}
                        </option>
                      ))}
                    </select>
                  </div>
                ))}
              </div>
            );
          })}
        </div>
      )}

      {/* Mandatory Close Reason Drawer */}
      <SideDrawer
        open={Boolean(closingLeadId)}
        onClose={() => setClosingLeadId(null)}
        title="Close lead as Lost"
        subtitle="A reason code is mandatory before closing"
      >
        <form onSubmit={confirmCloseLead} className="flex flex-col gap-4">
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Reason code *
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
              Note {closeReason === 'OTHER' ? '*' : '(optional)'}
            </label>
            <textarea
              rows={3}
              required={closeReason === 'OTHER'}
              value={closeNote}
              onChange={(e) => setCloseNote(e.target.value)}
              className="w-full p-3 rounded-xl border border-[#D1D5DC] text-[13px]"
              placeholder="Short context..."
            />
          </div>

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setClosingLeadId(null)}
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
    </AppShell>
  );
}
