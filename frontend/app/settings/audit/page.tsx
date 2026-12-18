'use client';

import React from 'react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { ROLE_LABELS } from '@/lib/rbac';

export default function AuditPage() {
  const { auditLog } = useApp();

  return (
    <AppShell>
      <PageHeader
        title="Audit log"
        subtitle="Immutable record of access, exports, user changes, call-mode updates, and configuration edits"
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>When</th>
                <th>Actor</th>
                <th>Action</th>
                <th>Target</th>
                <th>Detail</th>
              </tr>
            </thead>
            <tbody>
              {auditLog.map((row) => (
                <tr key={row.id}>
                  <td className="text-[12px] whitespace-nowrap">{row.timestamp}</td>
                  <td>
                    <div className="font-medium text-[#101828]">{row.actorName}</div>
                    <div className="text-[11px] text-[#6A7282]">
                      {ROLE_LABELS[row.actorRole]}
                    </div>
                  </td>
                  <td>
                    <StatusPill tone="blue">{row.action}</StatusPill>
                  </td>
                  <td className="text-[12px] font-medium">{row.target}</td>
                  <td className="text-[12px] text-[#4A5565]">{row.detail}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </AppShell>
  );
}
