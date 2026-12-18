'use client';

import React, { useState } from 'react';
import { Mic, ShieldAlert, Volume2 } from 'lucide-react';
import { LiveVoiceTestPanel } from '@/components/ai/LiveVoiceTestPanel';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill, PillTone } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { VoiceProfile } from '@/lib/types';

const STATUS_TONE: Record<VoiceProfile['status'], PillTone> = {
  cloning: 'blue',
  needs_verification: 'amber',
  ready: 'green',
  failed: 'red',
  revoked: 'gray',
};

export default function VoiceStudioPage() {
  const {
    voices,
    branches,
    uploadVoice,
    verifyVoice,
    activateVoiceForBranches,
    disableVoice,
    revokeVoiceConsent,
    updateVoiceSettings,
  } = useApp();

  const [selectedId, setSelectedId] = useState(voices[0]?.id ?? '');
  const [uploadOpen, setUploadOpen] = useState(false);
  const [talking, setTalking] = useState(false);
  const [played, setPlayed] = useState(false);
  const [testCalled, setTestCalled] = useState(false);
  const [activateBranches, setActivateBranches] = useState<string[]>(['br-alappuzha']);
  const [confirmActiveTick, setConfirmActiveTick] = useState(false);

  // Upload drawer fields
  const [vName, setVName] = useState('');
  const [vOwner, setVOwner] = useState('');
  const [vContact, setVContact] = useState('');
  const [hasSample, setHasSample] = useState(false);
  const [sampleFile, setSampleFile] = useState<File | undefined>(undefined);
  const [hasProof, setHasProof] = useState(false);
  const [agreed, setAgreed] = useState(false);

  const selected = voices.find((v) => v.id === selectedId) ?? voices[0];

  const handleUpload = (e: React.FormEvent) => {
    e.preventDefault();
    if (!vName.trim() || !vOwner.trim() || !hasSample || !hasProof || !agreed) return;
    uploadVoice(vName.trim(), vOwner.trim(), vContact.trim(), 'signed_consent_form.pdf', sampleFile);
    setVName('');
    setVOwner('');
    setSampleFile(undefined);
    setVContact('');
    setHasSample(false);
    setHasProof(false);
    setAgreed(false);
    setUploadOpen(false);
  };

  return (
    <AppShell>
      <PageHeader
        title="Voice Studio (P21)"
        subtitle="Consent-backed ElevenLabs Instant Voice Cloning · each branch uses one active voice (default library fallback)"
        actions={
          <button
            type="button"
            onClick={() => setUploadOpen(true)}
            className="min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
          >
            + Upload voice
          </button>
        }
      />

      {/* Active Voice Per Branch Cards */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {branches.map((b) => {
          const activeVoice =
            voices.find((v) => v.activeBranchIds.includes(b.id) && v.status === 'ready') ??
            voices.find((v) => v.isDefaultFallback);
          return (
            <div key={b.id} className="erp-card p-4">
              <div className="text-[11px] font-semibold uppercase text-[#6A7282]">{b.name}</div>
              <div className="mt-1 text-[14px] font-semibold text-[#101828]">
                {activeVoice?.name ?? 'Default library voice'}
              </div>
              <div className="mt-1 text-[11px] text-[#6A7282]">
                Applies to Malayalam &amp; English, inbound &amp; outbound
              </div>
            </div>
          );
        })}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
        <section className="lg:col-span-5 erp-card p-3 flex flex-col gap-2">
          {voices.map((v) => (
            <button
              key={v.id}
              type="button"
              onClick={() => {
                setSelectedId(v.id);
                setTalking(false);
                setPlayed(false);
                setTestCalled(false);
              }}
              className={`text-left p-3.5 rounded-xl border cursor-pointer ${
                selected?.id === v.id
                  ? 'bg-[#EFF6FF] border-[#BFDBFE]'
                  : 'bg-white border-[#E5E7EB] hover:bg-[#F9FAFB]'
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-[14px] font-semibold text-[#101828]">{v.name}</span>
                <StatusPill tone={STATUS_TONE[v.status]}>
                  {v.activeBranchIds.length > 0 && v.status === 'ready'
                    ? 'Active'
                    : v.status.replace('_', ' ')}
                </StatusPill>
              </div>
              <div className="text-[12px] text-[#6A7282] mt-1">
                Owner: {v.ownerName} · Type: {v.type} · Consent: {v.consentDate}
              </div>
            </button>
          ))}
        </section>

        {selected ? (
          <section className="lg:col-span-7 erp-card p-5 flex flex-col gap-4">
            <div className="flex flex-wrap items-start justify-between gap-2 pb-3 border-b border-[#E5E7EB]">
              <div>
                <h2 className="m-0 text-[18px] font-semibold">{selected.name}</h2>
                <div className="text-[12px] text-[#6A7282]">
                  {selected.ownerName} ({selected.ownerContact}) · Proof: {selected.consentProof}
                </div>
              </div>
              <StatusPill tone={STATUS_TONE[selected.status]}>
                {selected.status.replace('_', ' ')}
              </StatusPill>
            </div>

            {selected.status === 'revoked' ? (
              <div className="p-4 rounded-xl bg-[#F3F4F6] text-[13px] text-[#4A5565] flex items-center gap-2">
                <ShieldAlert className="w-4 h-4" />
                <span>Consent revoked — disabled immediately and deleted at provider (audit history kept).</span>
              </div>
            ) : (
              <>
                {selected.status === 'needs_verification' ? (
                  <div className="p-3.5 rounded-xl bg-[#FFFBEB] border border-[#FEE685] flex flex-wrap items-center justify-between gap-2 text-[12px] text-[#973C00]">
                    <span>Provider verification requested before activation.</span>
                    <button
                      type="button"
                      onClick={() => verifyVoice(selected.id)}
                      className="min-h-[36px] px-3 rounded-xl bg-black text-white font-medium cursor-pointer"
                    >
                      Mark verification done
                    </button>
                  </div>
                ) : null}

                <div className="flex flex-wrap gap-2">
                  <button
                    type="button"
                    onClick={() => setTalking((t) => !t)}
                    className="inline-flex items-center gap-1.5 min-h-[40px] px-3.5 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
                  >
                    <Mic className="w-4 h-4" />
                    <span>{talking ? 'End test conversation' : 'Talk to this voice'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setPlayed((p) => !p)}
                    className="inline-flex items-center gap-1.5 min-h-[40px] px-3.5 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                  >
                    <Volume2 className="w-4 h-4" />
                    <span>{played ? 'Playing preview (simulated)' : 'Play preview'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setTestCalled(true)}
                    className="min-h-[40px] px-3.5 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
                  >
                    {testCalled ? 'Test call placed (simulated)' : 'Place test phone call'}
                  </button>
                </div>

                {talking && (
                  <LiveVoiceTestPanel
                    branchId={activateBranches[0] || 'br-alappuzha'}
                    voiceId={selected.id}
                    voiceName={selected.name}
                    compact
                  />
                )}

                <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-[12px]">
                  <label className="flex flex-col gap-1">
                    <span>Stability ({selected.stability.toFixed(2)})</span>
                    <input
                      type="range"
                      min={0.5}
                      max={1}
                      step={0.01}
                      value={selected.stability}
                      onChange={(e) =>
                        updateVoiceSettings(
                          selected.id,
                          Number(e.target.value),
                          selected.similarity,
                          selected.speed
                        )
                      }
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span>Similarity ({selected.similarity.toFixed(2)})</span>
                    <input
                      type="range"
                      min={0.5}
                      max={1}
                      step={0.01}
                      value={selected.similarity}
                      onChange={(e) =>
                        updateVoiceSettings(
                          selected.id,
                          selected.stability,
                          Number(e.target.value),
                          selected.speed
                        )
                      }
                    />
                  </label>
                  <label className="flex flex-col gap-1">
                    <span>Speed ({selected.speed.toFixed(2)})</span>
                    <input
                      type="range"
                      min={0.8}
                      max={1.2}
                      step={0.02}
                      value={selected.speed}
                      onChange={(e) =>
                        updateVoiceSettings(
                          selected.id,
                          selected.stability,
                          selected.similarity,
                          Number(e.target.value)
                        )
                      }
                    />
                  </label>
                </div>

                {selected.status === 'ready' ? (
                  <div className="p-4 rounded-xl bg-[#F9FAFB] border border-[#E5E7EB] flex flex-col gap-3 text-[12px]">
                    <div className="font-semibold">Activate for branches (takes effect from next call)</div>
                    <div className="flex flex-wrap gap-3">
                      {branches.map((b) => (
                        <label key={b.id} className="flex items-center gap-1.5 cursor-pointer">
                          <input
                            type="checkbox"
                            checked={activateBranches.includes(b.id)}
                            onChange={(e) =>
                              setActivateBranches((prev) =>
                                e.target.checked ? [...prev, b.id] : prev.filter((x) => x !== b.id)
                              )
                            }
                          />
                          <span>{b.name}</span>
                        </label>
                      ))}
                    </div>
                    <label className="flex items-center gap-2 cursor-pointer">
                      <input
                        type="checkbox"
                        checked={confirmActiveTick}
                        onChange={(e) => setConfirmActiveTick(e.target.checked)}
                      />
                      <span>Confirm switching active branch voice from next call</span>
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        disabled={!confirmActiveTick || activateBranches.length === 0}
                        onClick={() => {
                          activateVoiceForBranches(selected.id, activateBranches);
                          setConfirmActiveTick(false);
                        }}
                        className="min-h-[40px] px-4 rounded-xl bg-black text-white font-medium disabled:opacity-40 cursor-pointer"
                      >
                        Set active
                      </button>
                      {!selected.isDefaultFallback ? (
                        <>
                          <button
                            type="button"
                            onClick={() => disableVoice(selected.id)}
                            className="min-h-[40px] px-4 rounded-xl border border-[#D1D5DC] bg-white font-medium cursor-pointer"
                          >
                            Disable (fallback to library)
                          </button>
                          <button
                            type="button"
                            onClick={() => revokeVoiceConsent(selected.id)}
                            className="min-h-[40px] px-4 rounded-xl border border-[#FFE2E2] bg-[#FEF2F2] text-[#C10007] font-medium cursor-pointer"
                          >
                            Revoke consent &amp; delete
                          </button>
                        </>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </>
            )}
          </section>
        ) : null}
      </div>

      <SideDrawer
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        title="Upload & clone voice"
        subtitle="Requires 1–2 min clear audio sample and owner's written or recorded consent"
      >
        <form onSubmit={handleUpload} className="flex flex-col gap-4 text-[13px]">
          <div>
            <label className="block text-[12px] font-medium mb-1">Voice name *</label>
            <input
              type="text"
              required
              value={vName}
              onChange={(e) => setVName(e.target.value)}
              placeholder="E.g. Receptionist Warm Voice"
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC]"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium mb-1">Voice owner name *</label>
            <input
              type="text"
              required
              value={vOwner}
              onChange={(e) => setVOwner(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC]"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium mb-1">Owner role &amp; contact</label>
            <input
              type="text"
              value={vContact}
              onChange={(e) => setVContact(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC]"
            />
          </div>

          <label className="min-h-[44px] px-4 py-2 rounded-xl border border-[#D1D5DC] bg-[#F9FAFB] flex flex-col gap-1 cursor-pointer">
            <span>{sampleFile ? `✓ ${sampleFile.name}` : hasSample ? '✓ Sample ready' : 'Choose audio sample (MP3/WAV, 1–2 min)'}</span>
            <input
              type="file"
              accept="audio/*"
              onChange={(e) => {
                const file = e.target.files?.[0];
                setSampleFile(file);
                setHasSample(Boolean(file));
              }}
              className="text-[12px]"
            />
          </label>

          <button
            type="button"
            onClick={() => setHasProof((p) => !p)}
            className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] bg-[#F9FAFB] text-left cursor-pointer"
          >
            {hasProof ? '✓ signed-consent-form.pdf attached (click to remove)' : 'Attach signed consent form or recorded statement'}
          </button>

          <label className="flex items-start gap-2 text-[12px] cursor-pointer">
            <input
              type="checkbox"
              checked={agreed}
              onChange={(e) => setAgreed(e.target.checked)}
              className="mt-0.5"
            />
            <span>I confirm the voice owner has signed consent for cloning on Sreerudra AI Receptionist.</span>
          </label>

          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setUploadOpen(false)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={!hasSample || !hasProof || !agreed}
              className="min-h-[44px] px-5 rounded-xl bg-black text-white font-medium disabled:opacity-40 cursor-pointer"
            >
              Clone voice
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
