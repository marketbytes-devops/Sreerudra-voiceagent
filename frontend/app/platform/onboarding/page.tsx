'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { CheckCircle2 } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { StatusPill } from '@/components/ui/StatusPill';
import { USE_MOCK, apiRequest, getAuthToken } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';

const STEPS = [
  { name: 'Hospital', detail: 'Name, subdomain, timezone (Asia/Kolkata), Malayalam + English' },
  { name: 'Branches', detail: 'Alappuzha (HQ), Thiruvananthapuram, Kochi (opening soon)' },
  { name: 'Users and roles', detail: 'At least 1 Management and 1 Front Office user per branch' },
  { name: 'Connect channels', detail: 'Exotel, ElevenLabs, WhatsApp Embedded Signup, Razorpay, PayPal, Lead sources mapped' },
  { name: 'Templates and consent', detail: 'Meta-approved templates, hospital consent wording, 90-day retention' },
  { name: 'Import data', detail: 'Existing Excel leads & doctor schedules imported (no auto-messages)' },
  { name: 'Voice and agent', detail: 'Consented voice active per branch, KB published, agent published' },
  { name: 'Test call', detail: 'Test call per branch number, web enquiry, Meta test lead, ₹1 test payment' },
  { name: 'Go live', detail: 'Switch off test data and write go-live audit entry' },
];

export default function OnboardingWizardPage() {
  const { hydrateFoundation } = useApp();
  const [activeIdx, setActiveIdx] = useState(0);
  const [doneSteps, setDoneSteps] = useState<number[]>([0, 1]);
  const [live, setLive] = useState(false);
  const [error, setError] = useState('');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (USE_MOCK || !getAuthToken()) return;
    apiRequest<{ steps: Record<string, boolean>; went_live: boolean }>('/platform/onboarding')
      .then((res) => {
        const done = Object.entries(res.steps || {})
          .filter(([, v]) => Boolean(v))
          .map(([k]) => Number(k) - 1)
          .filter((n) => n >= 0 && n <= 8);
        if (done.length > 0) setDoneSteps(done);
        setLive(Boolean(res.went_live));
      })
      .catch(() => {});
  }, []);

  const earlierAllDone = [0, 1, 2, 3, 4, 5, 6, 7].every((i) => doneSteps.includes(i));
  const missingNames = STEPS.slice(0, 8)
    .filter((_, i) => !doneSteps.includes(i))
    .map((s) => s.name);

  const markDoneAndContinue = async () => {
    setError('');
    setSaving(true);
    try {
      if (activeIdx === 8) {
        if (!earlierAllDone) return;
        if (!USE_MOCK && getAuthToken()) {
          await apiRequest('/platform/onboarding/go-live', { method: 'POST' });
          await hydrateFoundation();
        }
        setDoneSteps((prev) => Array.from(new Set([...prev, 8])));
        setLive(true);
        return;
      }
      if (!USE_MOCK && getAuthToken()) {
        await apiRequest('/platform/onboarding/step', {
          method: 'POST',
          body: JSON.stringify({ step: activeIdx + 1, completed: true }),
        });
      }
      setDoneSteps((prev) => Array.from(new Set([...prev, activeIdx])));
      setActiveIdx((i) => Math.min(8, i + 1));
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save onboarding step.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <AppShell>
      <PageHeader
        title="Hospital onboarding (P33 · MarketBytes)"
        subtitle="9-step wizard from sign-up to live calls · Go live is blocked until Steps 1–8 pass"
        actions={
          <Link
            href="/platform"
            className="inline-flex items-center min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-white text-[#101828] no-underline text-[13px] font-medium"
          >
            Back to Platform admin
          </Link>
        }
      />

      {error ? (
        <div className="p-3.5 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[13px]">
          {error}
        </div>
      ) : null}

      {live ? (
        <div className="p-4 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-[#007A55] text-[13px] flex items-center gap-2 font-medium">
          <CheckCircle2 className="w-5 h-5" />
          <span>Hospital is now LIVE. Test data switched off and audit row recorded.</span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <aside className="lg:col-span-4 erp-card p-3 flex flex-col gap-1.5">
          {STEPS.map((s, idx) => {
            const isDone = doneSteps.includes(idx);
            return (
              <button
                key={s.name}
                type="button"
                onClick={() => setActiveIdx(idx)}
                className={`text-left px-3.5 py-2.5 rounded-xl flex items-center justify-between gap-2 text-[13px] font-medium cursor-pointer ${
                  activeIdx === idx
                    ? 'bg-[#EFF6FF] text-[#1447E6]'
                    : 'text-[#364153] hover:bg-[#F9FAFB]'
                }`}
              >
                <span>
                  {idx + 1}. {s.name}
                </span>
                {isDone ? <StatusPill tone="green">Done</StatusPill> : null}
              </button>
            );
          })}
        </aside>

        <section className="lg:col-span-8 erp-card p-6 flex flex-col gap-4">
          <h2 className="m-0 text-[18px] font-semibold">
            Step {activeIdx + 1}: {STEPS[activeIdx].name}
          </h2>
          <p className="m-0 text-[13px] text-[#364153]">{STEPS[activeIdx].detail}</p>

          {activeIdx === 8 && !earlierAllDone ? (
            <div className="p-3.5 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[13px]">
              <strong>Go live is blocked.</strong> Complete these steps first: {missingNames.join(', ')}.
            </div>
          ) : null}

          <div className="flex justify-between pt-2">
            <button
              type="button"
              disabled={activeIdx === 0 || saving}
              onClick={() => setActiveIdx((i) => Math.max(0, i - 1))}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] disabled:opacity-40 cursor-pointer"
            >
              Back
            </button>
            <button
              type="button"
              disabled={(activeIdx === 8 && !earlierAllDone) || saving}
              onClick={markDoneAndContinue}
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium disabled:opacity-40 cursor-pointer"
            >
              {saving ? 'Saving...' : activeIdx === 8 ? 'Go live' : 'Mark done and continue'}
            </button>
          </div>
        </section>
      </div>
    </AppShell>
  );
}
