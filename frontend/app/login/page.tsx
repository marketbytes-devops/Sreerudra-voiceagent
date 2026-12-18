'use client';

import React, { useState } from 'react';
import { useRouter } from 'next/navigation';
import { Lock, ShieldCheck } from 'lucide-react';
import { USE_MOCK } from '@/lib/api-client';
import { useApp } from '@/lib/app-context';
import { ROLE_LABELS } from '@/lib/rbac';
import { UserRole } from '@/lib/types';

export default function LoginPage() {
  const router = useRouter();
  const { login, loginWithApi, verifyMfaWithApi } = useApp();
  const [identifier, setIdentifier] = useState(USE_MOCK ? 'management@sreerudra.example' : 'mgmt@sreerudra.in');
  const [password, setPassword] = useState(USE_MOCK ? '••••••••••••' : 'Sreerudra@2026');
  const [selectedRole, setSelectedRole] = useState<UserRole>('management');
  const [step, setStep] = useState<'credentials' | 'mfa' | 'reset'>('credentials');
  const [mfaToken, setMfaToken] = useState('');
  const [otp, setOtp] = useState(USE_MOCK ? '482910' : '123456');
  const [resetSent, setResetSent] = useState(false);
  const [resetCode, setResetCode] = useState('123456');
  const [newPassword, setNewPassword] = useState('');
  const [resetSuccess, setResetSuccess] = useState('');
  const [attempts, setAttempts] = useState(0);
  const [error, setError] = useState('');

  const locked = attempts >= 5;

  const handleCredentials = async (e: React.FormEvent) => {
    e.preventDefault();
    if (locked) return;
    if (!identifier.trim() || !password.trim()) {
      setAttempts((n) => n + 1);
      setError('Enter your email or mobile and password.');
      return;
    }
    setError('');
    if (!USE_MOCK) {
      try {
        const res = await loginWithApi(identifier, password);
        if (res.mfaRequired && res.mfaToken) {
          setMfaToken(res.mfaToken);
          if (res.role) setSelectedRole(res.role);
          setStep('mfa');
          return;
        }
        router.push('/');
      } catch (err) {
        const message = err instanceof Error ? err.message : 'Sign-in failed.';
        if (message.toLowerCase().includes('locked')) setAttempts(5);
        else setAttempts((n) => n + 1);
        setError(message);
      }
      return;
    }
    if (selectedRole === 'management' || selectedRole === 'branch_manager') {
      setStep('mfa');
      return;
    }
    login(identifier, selectedRole);
    router.push('/');
  };

  const handleMfa = async (e: React.FormEvent) => {
    e.preventDefault();
    if (otp.trim().length < 6) {
      setError('Enter the 6-digit verification code.');
      return;
    }
    if (!USE_MOCK && mfaToken) {
      try {
        await verifyMfaWithApi(mfaToken, otp);
        router.push('/');
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Invalid verification code.');
      }
      return;
    }
    login(identifier, selectedRole);
    router.push('/');
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <div className="erp-card w-full max-w-[440px] p-7 sm:p-8">
        <div className="flex items-center gap-3 mb-6">
          <div className="w-12 h-12 rounded-2xl bg-black text-white flex items-center justify-center font-bold text-[18px]">
            SR
          </div>
          <div>
            <h1 className="m-0 text-[22px] font-bold text-[#101828]">Sreerudra</h1>
            <p className="m-0 text-[12px] text-[#6A7282]">
              AI Receptionist and Leads · Staff Sign In
            </p>
          </div>
        </div>

        {locked ? (
          <div className="p-4 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[13px] mb-4">
            Account locked for 15 minutes after 5 failed attempts.
          </div>
        ) : null}

        {error ? (
          <div className="p-3 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[12px] mb-4">
            {error}
          </div>
        ) : null}

        {step === 'credentials' ? (
          <form onSubmit={handleCredentials} className="flex flex-col gap-4">
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Email or mobile number
              </label>
              <input
                type="text"
                value={identifier}
                onChange={(e) => setIdentifier(e.target.value)}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
                placeholder="staff@sreerudra.example or +91..."
              />
            </div>

            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Password
              </label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
              />
            </div>

            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Preview role (Stage 1 mock sign-in)
              </label>
              <select
                value={selectedRole}
                onChange={(e) => setSelectedRole(e.target.value as UserRole)}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px] bg-white"
              >
                {(Object.keys(ROLE_LABELS) as UserRole[]).map((r) => (
                  <option key={r} value={r}>
                    {ROLE_LABELS[r]}
                  </option>
                ))}
              </select>
            </div>

            <button
              type="submit"
              disabled={locked}
              className="min-h-[44px] rounded-xl bg-black text-white text-[14px] font-semibold flex items-center justify-center gap-2 cursor-pointer"
            >
              <Lock className="w-4 h-4" />
              <span>Sign in</span>
            </button>

            <button
              type="button"
              onClick={() => setStep('reset')}
              className="text-[12px] text-[#1447E6] hover:underline self-start cursor-pointer"
            >
              Forgot password? Send reset code via email or WhatsApp
            </button>
          </form>
        ) : step === 'mfa' ? (
          <form onSubmit={handleMfa} className="flex flex-col gap-4">
            <div className="p-3 rounded-xl bg-[#EFF6FF] border border-[#BFDBFE] text-[#1447E6] text-[12px] flex items-start gap-2">
              <ShieldCheck className="w-4 h-4 shrink-0 mt-0.5" />
              <span>
                Two-step verification is required for {ROLE_LABELS[selectedRole]}. Enter the 6-digit code sent to your authenticator/WhatsApp.
              </span>
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                6-digit verification code
              </label>
              <input
                type="text"
                value={otp}
                onChange={(e) => setOtp(e.target.value)}
                maxLength={6}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[15px] tracking-widest"
              />
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setStep('credentials')}
                className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] font-medium cursor-pointer"
              >
                Back
              </button>
              <button
                type="submit"
                className="flex-1 min-h-[44px] rounded-xl bg-black text-white text-[14px] font-semibold cursor-pointer"
              >
                Verify & enter dashboard
              </button>
            </div>
          </form>
        ) : (
          <div className="flex flex-col gap-4">
            {resetSuccess ? (
              <div className="p-3 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-[#007A55] text-[12px]">
                {resetSuccess}
              </div>
            ) : null}
            {!resetSent ? (
              <>
                <p className="m-0 text-[13px] text-[#4A5565]">
                  Send a 6-digit password reset code to <strong>{identifier}</strong> via verified email or WhatsApp.
                </p>
                <button
                  type="button"
                  onClick={async () => {
                    setError('');
                    if (!USE_MOCK) {
                      const apiBase = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
                      await fetch(`${apiBase}/auth/forgot-password`, {
                        method: 'POST',
                        headers: { 'Content-Type': 'application/json' },
                        body: JSON.stringify({ email_or_phone: identifier }),
                      }).catch(() => {});
                    }
                    setResetSent(true);
                  }}
                  className="min-h-[44px] rounded-xl bg-black text-white text-[13px] font-semibold cursor-pointer"
                >
                  Send reset code
                </button>
              </>
            ) : (
              <form
                onSubmit={async (e) => {
                  e.preventDefault();
                  setError('');
                  if (!USE_MOCK) {
                    const apiBase = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
                    const r = await fetch(`${apiBase}/auth/reset-password`, {
                      method: 'POST',
                      headers: { 'Content-Type': 'application/json' },
                      body: JSON.stringify({
                        email_or_phone: identifier,
                        code: resetCode,
                        new_password: newPassword,
                      }),
                    });
                    if (!r.ok) {
                      const errData = await r.json().catch(() => ({}));
                      setError(errData.message || 'Invalid reset code.');
                      return;
                    }
                  }
                  setResetSuccess('Password updated. Sign in with your new password.');
                  setResetSent(false);
                  setStep('credentials');
                }}
                className="flex flex-col gap-3"
              >
                <input
                  type="text"
                  value={resetCode}
                  onChange={(e) => setResetCode(e.target.value)}
                  placeholder="6-digit reset code"
                  className="w-full min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
                />
                <input
                  type="password"
                  required
                  minLength={8}
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="New password (min 8 chars)"
                  className="w-full min-h-[40px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
                />
                <button
                  type="submit"
                  className="min-h-[44px] rounded-xl bg-black text-white text-[13px] font-semibold cursor-pointer"
                >
                  Reset password
                </button>
              </form>
            )}
            <button
              type="button"
              onClick={() => {
                setError('');
                setResetSent(false);
                setStep('credentials');
              }}
              className="text-[12px] text-[#6A7282] hover:underline self-start cursor-pointer"
            >
              Back to sign in
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
