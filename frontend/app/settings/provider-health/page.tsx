'use client';

import React, { useEffect, useState } from 'react';
import { AlertCircle } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';

export default function ProviderHealthPage() {
  const { healthChecks, recheckProviderHealth } = useApp();
  const [workerInfo, setWorkerInfo] = useState<{ postgres: boolean; redis: boolean; version?: string } | null>(null);
  const [sweepNote, setSweepNote] = useState('');
  const problemCount = healthChecks.filter((h) => h.status === 'Problem').length;

  useEffect(() => {
    if (USE_MOCK || !getAuthToken()) return;
    Promise.all([
      apiRequest<{ postgres_ready: boolean; redis_ready: boolean }>('/workers/status'),
      apiRequest<{ version: string }>('/version').catch(() => ({ version: 'local' })),
    ])
      .then(([wRes, vRes]) =>
        setWorkerInfo({ postgres: wRes.postgres_ready, redis: wRes.redis_ready, version: vRes.version })
      )
      .catch(() => {});
  }, []);

  const handleRunSweep = () => {
    if (USE_MOCK || !getAuthToken()) {
      setSweepNote('Simulated cadence, hold-expiry & provider sweep completed.');
      return;
    }
    apiRequest<{ hold_reaper: { released_count: number }; health: { checked: number } }>('/workers/run-sweep', {
      method: 'POST',
      body: JSON.stringify({ enqueue_redis: true }),
    })
      .then((res) =>
        setSweepNote(`Sweep complete: checked ${res.health.checked} providers, released ${res.hold_reaper.released_count} expired hold(s).`)
      )
      .catch(() => setSweepNote('Worker sweep failed.'));
  };

  return (
    <AppShell>
      <PageHeader
        title="Provider health (P32)"
        subtitle="Background checks every 5 minutes · alerts hospital admin and MarketBytes support immediately on any Problem"
        actions={
          <button
            type="button"
            onClick={handleRunSweep}
            className="min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
          >
            Run worker sweep
          </button>
        }
      />

      {workerInfo ? (
        <div className="erp-card p-4 flex flex-wrap items-center gap-3 text-[13px]">
          <span className="font-semibold">Phase 4 Infrastructure:</span>
          <StatusPill tone={workerInfo.postgres ? 'green' : 'amber'}>
            PostgreSQL 16: {workerInfo.postgres ? 'Connected' : 'Local SQLite Dev'}
          </StatusPill>
          <StatusPill tone={workerInfo.redis ? 'green' : 'amber'}>
            Redis 7 Queue: {workerInfo.redis ? 'Connected' : 'In-process Sweep'}
          </StatusPill>
          {workerInfo.version ? (
            <StatusPill tone="blue">Build: {workerInfo.version}</StatusPill>
          ) : null}
        </div>
      ) : null}

      {sweepNote ? (
        <div className="p-3.5 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] text-[#1447E6] text-[13px]">
          {sweepNote}
        </div>
      ) : null}

      {problemCount > 0 ? (
        <div className="p-4 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[13px] flex items-center gap-2 font-medium">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>{problemCount} connected service(s) need attention before patients notice.</span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4">
        {healthChecks.map((hc) => (
          <section key={hc.id} className="erp-card p-5 flex flex-col justify-between gap-4">
            <div className="flex flex-col gap-2">
              <div className="flex items-start justify-between gap-2">
                <h2 className="m-0 text-[16px] font-semibold">{hc.provider}</h2>
                <StatusPill
                  tone={hc.status === 'OK' ? 'green' : hc.status === 'Warning' ? 'amber' : 'red'}
                >
                  {hc.status}
                </StatusPill>
              </div>
              <p className="m-0 text-[13px] text-[#364153]">{hc.message}</p>
              <div className="text-[11px] text-[#6A7282]">Last checked: {hc.checkedAt}</div>
            </div>

            <button
              type="button"
              onClick={() => recheckProviderHealth(hc.id)}
              className="self-start min-h-[38px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
            >
              {hc.actionLabel}
            </button>
          </section>
        ))}
      </div>
    </AppShell>
  );
}
