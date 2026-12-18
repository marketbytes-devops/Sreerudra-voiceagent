'use client';

import React, { useEffect, useRef, useState } from 'react';
import { Conversation, type Mode, type Status, type VoiceConversation } from '@elevenlabs/client';
import { Mic, MicOff, PhoneOff, Radio, RefreshCw, Sparkles, Volume2 } from 'lucide-react';
import { apiRequest } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';

interface SignedUrlResponse {
  signed_url: string;
  agent_id: string;
  branch_id: string;
  active_voice_name: string;
  provider_voice_id?: string;
  dynamic_variables: Record<string, string>;
}

interface SyncAgentResponse {
  agent_id: string;
  action: 'created' | 'updated';
  tool_ids?: string[];
}

interface TranscriptTurn {
  id: string;
  speaker: 'Caller' | 'Asha (AI)';
  text: string;
  time: string;
}

export function LiveVoiceTestPanel({
  branchId,
  voiceId,
  voiceName,
  compact = false,
}: {
  branchId: string;
  voiceId?: string;
  voiceName?: string;
  compact?: boolean;
}) {
  const { session } = useApp();
  const convRef = useRef<VoiceConversation | null>(null);

  const [status, setStatus] = useState<Status>('disconnected');
  const [mode, setMode] = useState<Mode>('listening');
  const [muted, setMuted] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [activeVoiceLabel, setActiveVoiceLabel] = useState<string>(voiceName || 'Asha (Malayalam / English)');
  const [transcript, setTranscript] = useState<TranscriptTurn[]>([]);

  const [showSync, setShowSync] = useState(false);
  const [tunnelUrl, setTunnelUrl] = useState('');
  const [syncing, setSyncing] = useState(false);
  const [syncMessage, setSyncMessage] = useState<string | null>(null);

  useEffect(() => {
    return () => {
      if (convRef.current) {
        convRef.current.endSession().catch(() => undefined);
        convRef.current = null;
      }
    };
  }, []);

  const startVoiceTest = async () => {
    setErrorMsg(null);
    setStatus('connecting');
    try {
      const qs = new URLSearchParams({ branch_id: branchId || 'br-alappuzha' });
      if (voiceId) qs.set('voice_id', voiceId);

      const res = await apiRequest<SignedUrlResponse>(`/ai/signed-url?${qs.toString()}`);
      setActiveVoiceLabel(res.active_voice_name || voiceName || 'Asha');

      if (typeof navigator !== 'undefined' && navigator.mediaDevices?.getUserMedia) {
        await navigator.mediaDevices.getUserMedia({ audio: true });
      }

      const conversation = (await Conversation.startSession({
        signedUrl: res.signed_url,
        dynamicVariables: res.dynamic_variables,
        onConnect: () => {
          setStatus('connected');
          setTranscript([]);
        },
        onDisconnect: () => {
          setStatus('disconnected');
          convRef.current = null;
        },
        onStatusChange: ({ status: nextStatus }) => {
          setStatus(nextStatus);
        },
        onModeChange: ({ mode: nextMode }) => {
          setMode(nextMode);
        },
        onMessage: (payload) => {
          const now = new Date().toLocaleTimeString('en-IN', {
            hour: '2-digit',
            minute: '2-digit',
            second: '2-digit',
          });
          setTranscript((prev) => [
            ...prev,
            {
              id: `${payload.event_id}-${Date.now()}`,
              speaker: payload.role === 'user' ? 'Caller' : 'Asha (AI)',
              text: payload.message,
              time: now,
            },
          ]);
        },
        onError: (msg) => {
          setErrorMsg(typeof msg === 'string' ? msg : 'ElevenLabs voice session error.');
          setStatus('disconnected');
        },
      })) as VoiceConversation;

      convRef.current = conversation;
    } catch (err) {
      setStatus('disconnected');
      setErrorMsg(
        err instanceof Error
          ? err.message
          : 'Could not start live browser voice test. Verify ELEVENLABS_API_KEY and ELEVENLABS_AGENT_ID in backend/.env.'
      );
    }
  };

  const stopVoiceTest = async () => {
    if (convRef.current) {
      await convRef.current.endSession().catch(() => undefined);
      convRef.current = null;
    }
    setStatus('disconnected');
  };

  const toggleMute = () => {
    const next = !muted;
    setMuted(next);
    if (convRef.current) {
      convRef.current.setMicMuted(next);
    }
  };

  const handleSyncAgent = async () => {
    setSyncing(true);
    setSyncMessage(null);
    setErrorMsg(null);
    try {
      const res = await apiRequest<SyncAgentResponse>('/ai/sync-agent', {
        method: 'POST',
        body: JSON.stringify({
          branch_id: branchId || 'br-alappuzha',
          public_base_url: tunnelUrl.trim() || null,
          agent_secret: tunnelUrl.trim() ? 'dev-agent-secret-alappuzha' : null,
        }),
      });
      setSyncMessage(
        `Agent ${res.action} (${res.agent_id})${
          res.tool_ids?.length ? ` with ${res.tool_ids.length} booking tools` : ''
        }. Ensure ELEVENLABS_AGENT_ID=${res.agent_id} is saved in backend/.env.`
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : 'Agent sync failed.');
    } finally {
      setSyncing(false);
    }
  };

  const isConnected = status === 'connected' || status === 'connecting';

  return (
    <div
      className={`rounded-2xl border border-[#EAECF0] bg-[#F8FAFC] ${
        compact ? 'p-3.5' : 'p-5'
      } flex flex-col gap-3`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <div className="flex items-center gap-2 text-[14px] font-semibold text-[#101828]">
            <Radio className={`w-4 h-4 ${status === 'connected' ? 'text-[#12B76A] animate-pulse' : 'text-[#155DFC]'}`} />
            <span>Live Browser Voice Test (ElevenLabs RTC)</span>
          </div>
          <p className="text-[12px] text-[#4A5565] m-0 mt-0.5">
            Speak directly to <strong>Asha (ആശ)</strong> using your laptop mic · Voice:{' '}
            <strong>{activeVoiceLabel}</strong>
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {isConnected ? (
            <>
              <button
                type="button"
                onClick={toggleMute}
                className="inline-flex items-center gap-1.5 min-h-[40px] px-3 rounded-xl border border-[#EAECF0] bg-white text-[12px] font-medium text-[#101828] cursor-pointer"
              >
                {muted ? <MicOff className="w-4 h-4 text-[#D92D20]" /> : <Mic className="w-4 h-4 text-[#12B76A]" />}
                <span>{muted ? 'Unmute mic' : 'Mute mic'}</span>
              </button>
              <button
                type="button"
                onClick={stopVoiceTest}
                className="inline-flex items-center gap-1.5 min-h-[40px] px-4 rounded-xl bg-[#D92D20] text-white text-[12px] font-medium cursor-pointer"
              >
                <PhoneOff className="w-4 h-4" />
                <span>End live test</span>
              </button>
            </>
          ) : (
            <button
              type="button"
              onClick={startVoiceTest}
              className="inline-flex items-center gap-1.5 min-h-[40px] px-4 rounded-xl bg-black text-white text-[12px] font-medium cursor-pointer"
            >
              <Mic className="w-4 h-4" />
              <span>Talk to Asha now</span>
            </button>
          )}
        </div>
      </div>

      {status === 'connected' && (
        <div className="flex items-center gap-2 px-3 py-2 rounded-xl bg-[#ECFDF3] border border-[#ABEFC6] text-[12px] text-[#067647]">
          <Volume2 className="w-4 h-4" />
          <span>
            {mode === 'speaking'
              ? 'Asha is speaking in Malayalam/English...'
              : 'Listening to your microphone — speak normally in Malayalam or English.'}
          </span>
        </div>
      )}

      {errorMsg && (
        <div className="p-3 rounded-xl bg-[#FFFAEB] border border-[#FEDF89] text-[12px] text-[#B54708]">
          <div className="font-semibold">ElevenLabs setup required for live audio</div>
          <div className="mt-1">{errorMsg}</div>
        </div>
      )}

      {syncMessage && (
        <div className="p-3 rounded-xl bg-[#ECFDF3] border border-[#ABEFC6] text-[12px] text-[#067647]">
          {syncMessage}
        </div>
      )}

      {transcript.length > 0 && (
        <div className="max-h-48 overflow-y-auto rounded-xl border border-[#EAECF0] bg-white p-3 flex flex-col gap-2">
          {transcript.map((turn) => (
            <div key={turn.id} className="text-[12px]">
              <span className="font-semibold text-[#101828]">{turn.speaker}</span>{' '}
              <span className="text-[11px] text-[#6A7282]">{turn.time}</span>
              <div className="text-[#344054] mt-0.5">{turn.text}</div>
            </div>
          ))}
        </div>
      )}

      {!compact && ['management', 'platform_admin'].includes(session.role) && (
        <div className="border-t border-[#EAECF0] pt-2.5">
          <button
            type="button"
            onClick={() => setShowSync((s) => !s)}
            className="inline-flex items-center gap-1.5 text-[12px] font-medium text-[#155DFC] bg-transparent border-0 p-0 cursor-pointer"
          >
            <Sparkles className="w-3.5 h-3.5" />
            <span>{showSync ? 'Hide ElevenLabs prompt & tool sync' : 'Push Asha prompt + booking tools to ElevenLabs'}</span>
          </button>

          {showSync && (
            <div className="mt-2.5 flex flex-col sm:flex-row gap-2">
              <input
                type="url"
                value={tunnelUrl}
                onChange={(e) => setTunnelUrl(e.target.value)}
                placeholder="Optional HTTPS tunnel URL (e.g. https://abc.trycloudflare.com)"
                className="flex-1 min-h-[40px] px-3 rounded-xl border border-[#EAECF0] bg-white text-[12px]"
              />
              <button
                type="button"
                disabled={syncing}
                onClick={handleSyncAgent}
                className="inline-flex items-center justify-center gap-1.5 min-h-[40px] px-4 rounded-xl border border-[#EAECF0] bg-white text-[12px] font-medium text-[#101828] cursor-pointer disabled:opacity-60"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${syncing ? 'animate-spin' : ''}`} />
                <span>{syncing ? 'Syncing...' : 'Sync Asha Agent'}</span>
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
