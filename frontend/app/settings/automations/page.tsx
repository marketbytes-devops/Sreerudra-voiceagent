'use client';

import React, { useState } from 'react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';

export default function AutomationsPage() {
  const { cadences, templates, updateCadenceTemplate } = useApp();
  const [previewId, setPreviewId] = useState<string | null>(templates[0]?.id ?? null);
  const activeTemplate = templates.find((t) => t.id === previewId);
  const approvedTemplates = templates.filter((t) => t.metaStatus === 'approved');
  const unapprovedCount = templates.length - approvedTemplates.length;

  return (
    <AppShell>
      <PageHeader
        title="Automations and templates (P24)"
        subtitle="Follow-up cadences (max 2 call attempts/day, no automated calls 8 pm – 9 am) and Meta-approved templates"
      />

      <section className="erp-card overflow-hidden">
        <div className="px-5 py-4 flex flex-wrap items-center justify-between gap-2">
          <h2 className="m-0 text-[16px] font-semibold">Follow-up cadence rules</h2>
          {unapprovedCount > 0 ? (
            <span className="text-[12px] text-[#973C00]">
              {unapprovedCount} unapproved template(s) are blocked from cadence selection.
            </span>
          ) : null}
        </div>
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Source / Scope</th>
                <th>Stage</th>
                <th>Timing</th>
                <th>Channel</th>
                <th>Template</th>
              </tr>
            </thead>
            <tbody>
              {cadences.map((c) => (
                <tr key={c.id}>
                  <td className="font-medium">{c.source}</td>
                  <td>{c.stage}</td>
                  <td>{c.dayLabel}</td>
                  <td>
                    <StatusPill tone="blue">{c.channel}</StatusPill>
                  </td>
                  <td>
                    {c.channel.toLowerCase().includes('whatsapp') ? (
                      <select
                        aria-label={`Template for ${c.source}`}
                        value={c.templateName}
                        onChange={(e) => updateCadenceTemplate(c.id, e.target.value)}
                        className="min-h-[36px] px-2.5 rounded-lg border border-[#D1D5DC] bg-white text-[12px]"
                      >
                        {templates.map((t) => (
                          <option
                            key={t.id}
                            value={t.name}
                            disabled={t.metaStatus !== 'approved'}
                          >
                            {t.name}
                            {t.metaStatus !== 'approved' ? ` (${t.metaStatus} — blocked)` : ''}
                          </option>
                        ))}
                      </select>
                    ) : (
                      <code>{c.templateName}</code>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="erp-card overflow-hidden">
        <h2 className="m-0 px-5 py-4 text-[16px] font-semibold">
          WhatsApp templates (Malayalam &amp; English)
        </h2>
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Template name</th>
                <th>Category</th>
                <th>Meta approval</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {templates.map((t) => (
                <tr key={t.id}>
                  <td className="font-medium">
                    <code>{t.name}</code>
                  </td>
                  <td>{t.category}</td>
                  <td>
                    <StatusPill
                      tone={
                        t.metaStatus === 'approved'
                          ? 'green'
                          : t.metaStatus === 'pending'
                            ? 'amber'
                            : 'red'
                      }
                    >
                      {t.metaStatus}
                    </StatusPill>
                  </td>
                  <td>
                    <button
                      type="button"
                      onClick={() => setPreviewId(t.id)}
                      className="min-h-[34px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                    >
                      {previewId === t.id ? 'Preview shown' : 'Preview'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {activeTemplate ? (
          <div className="p-5 border-t border-[#E5E7EB] bg-[#F9FAFB] grid grid-cols-1 md:grid-cols-2 gap-4 text-[13px]">
            <div>
              <div className="text-[11px] font-semibold uppercase text-[#6A7282] mb-1">
                English
              </div>
              <div className="p-3 rounded-xl bg-white border border-[#E5E7EB]">
                {activeTemplate.bodyEn}
              </div>
            </div>
            <div>
              <div className="text-[11px] font-semibold uppercase text-[#6A7282] mb-1">
                Malayalam
              </div>
              <div className="p-3 rounded-xl bg-white border border-[#E5E7EB]">
                {activeTemplate.bodyMl}
              </div>
            </div>
          </div>
        ) : null}
      </section>
    </AppShell>
  );
}
