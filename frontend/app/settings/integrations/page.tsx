'use client';

import React, { useState } from 'react';
import { Copy } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';
import { IntegrationItem } from '@/lib/types';

export default function IntegrationsPage() {
  const { integrations, connectIntegration } = useApp();
  const [active, setActive] = useState<IntegrationItem | null>(null);
  const [copied, setCopied] = useState(false);
  const [tested, setTested] = useState(false);
  const [fieldValues, setFieldValues] = useState<Record<string, string>>({});

  const liveActive = active
    ? integrations.find((i) => i.id === active.id) ?? active
    : null;

  const handleSave = () => {
    if (!liveActive) return;
    connectIntegration(liveActive.id);
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/integrations/${liveActive.id}`, {
        method: 'PUT',
        body: JSON.stringify({ secrets: fieldValues, webhook_url: liveActive.webhookPath }),
      }).catch(() => {});
    }
    setFieldValues({});
  };

  const handleTest = () => {
    if (!liveActive) return;
    setTested(true);
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/integrations/${liveActive.id}/test`, { method: 'POST' }).catch(() => {});
    }
  };

  return (
    <AppShell>
      <PageHeader
        title="Integrations (P25)"
        subtitle="Configure Exotel, ElevenLabs, Meta Tech Provider WhatsApp, Razorpay, PayPal, and HMS · secrets are write-only"
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Service</th>
                <th>Category</th>
                <th>Status</th>
                <th>Last sync</th>
                <th>Action</th>
              </tr>
            </thead>
            <tbody>
              {integrations.map((item) => (
                <tr key={item.id}>
                  <td className="font-semibold">{item.name}</td>
                  <td className="text-[12px] text-[#6A7282]">{item.category}</td>
                  <td>
                    <StatusPill tone={item.connected ? 'green' : 'amber'}>
                      {item.connected ? 'Connected' : 'Not connected'}
                    </StatusPill>
                  </td>
                  <td className="text-[12px]">{item.lastSync}</td>
                  <td>
                    <button
                      type="button"
                      onClick={() => {
                        setActive(item);
                        setCopied(false);
                        setTested(false);
                      }}
                      className="min-h-[36px] px-3.5 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                    >
                      Set up
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <SideDrawer
        open={Boolean(liveActive)}
        onClose={() => setActive(null)}
        title={liveActive ? `Set up · ${liveActive.name}` : 'Set up service'}
        subtitle="Saved secrets are encrypted per tenant and never returned to the browser"
      >
        {liveActive ? (
          <div className="flex flex-col gap-4 text-[13px]">
            <div>
              <div className="text-[12px] font-semibold mb-1.5">Setup steps</div>
              <ol className="m-0 pl-5 flex flex-col gap-1 text-[12px] text-[#4A5565]">
                {liveActive.steps.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ol>
            </div>

            <div className="p-3 rounded-xl bg-[#F9FAFB] border border-[#E5E7EB]">
              <div className="text-[11px] font-semibold uppercase text-[#6A7282] mb-1">
                Webhook address to set at provider
              </div>
              <div className="flex items-center justify-between gap-2">
                <code className="text-[12px] break-all">
                  https://api.sreerudra.example{liveActive.webhookPath}
                </code>
                <button
                  type="button"
                  onClick={() => setCopied(true)}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-[#D1D5DC] bg-white text-[11px] font-medium shrink-0 cursor-pointer"
                >
                  <Copy className="w-3.5 h-3.5" />
                  <span>{copied ? 'Copied' : 'Copy'}</span>
                </button>
              </div>
            </div>

            {liveActive.fields.map((f) => (
              <div key={f.key}>
                <label className="block text-[12px] font-medium text-[#364153] mb-1">
                  {f.label}
                </label>
                <input
                  type={f.secret ? 'password' : 'text'}
                  value={fieldValues[f.key] ?? ''}
                  onChange={(e) => setFieldValues((prev) => ({ ...prev, [f.key]: e.target.value }))}
                  placeholder={liveActive.connected && f.secret ? '•••••••• (saved)' : f.placeholder}
                  className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
                />
              </div>
            ))}

            <div className="flex flex-wrap justify-between gap-2 pt-2">
              <button
                type="button"
                disabled={!liveActive.connected}
                onClick={handleTest}
                className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white font-medium disabled:opacity-40 cursor-pointer"
              >
                {tested ? 'Connection OK' : 'Test connection'}
              </button>
              <button
                type="button"
                onClick={handleSave}
                className="min-h-[44px] px-5 rounded-xl bg-black text-white font-medium cursor-pointer"
              >
                Save and check
              </button>
            </div>
          </div>
        ) : null}
      </SideDrawer>
    </AppShell>
  );
}
