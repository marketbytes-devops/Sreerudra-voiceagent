'use client';

import React, { useState } from 'react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { useApp } from '@/lib/app-context';

export default function NotificationsPage() {
  const { notifications, toggleNotificationChannel } = useApp();
  const [saved, setSaved] = useState(false);

  return (
    <AppShell>
      <PageHeader
        title="Notifications (P31)"
        subtitle="Quiet hours (21:00–07:00 IST) pause staff WhatsApp & email alerts except complaints and integration problems"
        actions={
          <button
            type="button"
            onClick={() => setSaved(true)}
            className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
          >
            {saved ? 'Saved (audited)' : 'Save changes'}
          </button>
        }
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Event</th>
                <th>In app</th>
                <th>WhatsApp</th>
                <th>Email</th>
              </tr>
            </thead>
            <tbody>
              {notifications.map((row) => (
                <tr key={row.id}>
                  <td className="font-medium">{row.event}</td>
                  {(['inApp', 'whatsapp', 'email'] as const).map((ch) => (
                    <td key={ch}>
                      <button
                        type="button"
                        onClick={() => {
                          toggleNotificationChannel(row.id, ch);
                          setSaved(false);
                        }}
                        className={`min-h-[34px] px-3 rounded-xl border text-[12px] font-medium cursor-pointer ${
                          row[ch]
                            ? 'bg-[#ECFDF5] border-[#A7F3D0] text-[#007A55]'
                            : 'bg-[#F3F4F6] border-[#E5E7EB] text-[#6A7282]'
                        }`}
                      >
                        {row[ch] ? 'On' : 'Off'}
                      </button>
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </AppShell>
  );
}
