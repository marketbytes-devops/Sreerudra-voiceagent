'use client';

import React, { useEffect, useState } from 'react';
import Link from 'next/link';
import { useParams } from 'next/navigation';
import { CheckCircle2, FileUp } from 'lucide-react';
import { USE_MOCK, apiRequest } from '@/lib/api-client';

interface PortalState {
  patient_name: string;
  doctor_name: string;
  time_ist: string;
  time_local: string;
  meeting_link?: string | null;
  payment_status: string;
  documents: string[];
  opted_out: boolean;
}

export default function PatientPortalPage() {
  const params = useParams<{ token: string }>();
  const token = params?.token || 'demo';

  const [lang, setLang] = useState<'ml' | 'en'>('ml');
  const [uploaded, setUploaded] = useState(false);
  const [paymentSim, setPaymentSim] = useState<'pending' | 'paid'>('pending');
  const [bookingAction, setBookingAction] = useState<'confirmed' | 'reschedule' | 'cancelled'>('confirmed');
  const [stopped, setStopped] = useState(false);
  const [portal, setPortal] = useState<PortalState>({
    patient_name: 'Mathew Thomas',
    doctor_name: 'Dr. K. S. Vishnu Nampoothiry',
    time_ist: 'Tomorrow · 11:30 AM IST',
    time_local: '10:00 AM GST (Dubai)',
    meeting_link: 'https://meet.google.com/sr-mathew-demo',
    payment_status: 'upcoming',
    documents: [],
    opted_out: false,
  });

  useEffect(() => {
    if (USE_MOCK) return;
    apiRequest<PortalState>(`/public/patient/${token}`)
      .then((res) => {
        setPortal(res);
        setStopped(res.opted_out);
        if (res.payment_status === 'upcoming') setPaymentSim('paid');
      })
      .catch(() => {});
  }, [token]);

  const handleBookingAction = (action: 'confirmed' | 'reschedule' | 'cancelled') => {
    setBookingAction(action);
    if (!USE_MOCK) {
      const apiAction = action === 'confirmed' ? 'confirm' : action === 'cancelled' ? 'cancel' : 'reschedule';
      apiRequest(`/public/patient/${token}/action`, {
        method: 'POST',
        body: JSON.stringify({ action: apiAction }),
      }).catch(() => {});
    }
  };

  const handleUpload = () => {
    setUploaded(true);
    if (!USE_MOCK) {
      apiRequest(`/public/patient/${token}/documents`, {
        method: 'POST',
        body: JSON.stringify({ filename: 'lab_report.pdf' }),
      }).catch(() => {});
    }
  };

  const handleOptOut = () => {
    setStopped(true);
    if (!USE_MOCK) {
      apiRequest(`/public/patient/${token}/opt-out`, { method: 'POST' }).catch(() => {});
    }
  };

  return (
    <div className="min-h-screen p-4 sm:p-8 flex justify-center">
      <div className="w-full max-w-[680px] flex flex-col gap-4">
        <div className="erp-card p-5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="text-[11px] font-semibold uppercase text-[#6A7282]">
              Sreerudra Ayurveda · Patient Link (No Login Required)
            </div>
            <h1 className="m-0 text-[22px] font-semibold text-[#101828]">
              {lang === 'ml' ? 'നിങ്ങളുടെ അപ്പോയിന്റ്മെന്റ് & റിപ്പോർട്ടുകൾ' : 'Your Appointment & Reports'}
            </h1>
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setLang((l) => (l === 'ml' ? 'en' : 'ml'))}
              className="min-h-[40px] px-3.5 rounded-xl border border-[#D1D5DC] bg-white text-[12px] font-medium cursor-pointer"
            >
              {lang === 'ml' ? 'Switch to English' : 'മലയാളത്തിലേക്ക് മാറ്റുക'}
            </button>
            <Link
              href="/online"
              className="min-h-[40px] inline-flex items-center px-3 rounded-xl border border-[#D1D5DC] bg-white text-[12px] text-[#1447E6] no-underline"
            >
              Back to staff app
            </Link>
          </div>
        </div>

        <section className="erp-card p-5 flex flex-col gap-3 text-[13px]">
          <h2 className="m-0 text-[16px] font-semibold">
            {lang === 'ml' ? 'ഓൺലൈൻ കൺസൾട്ടേഷൻ' : 'Online Consultation'} · {portal.patient_name}
          </h2>
          <div>
            {portal.doctor_name} · {portal.time_ist} ({portal.time_local})
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => handleBookingAction('confirmed')}
              className={`min-h-[40px] px-4 rounded-xl text-[12px] font-medium cursor-pointer ${
                bookingAction === 'confirmed' ? 'bg-black text-white' : 'border border-[#D1D5DC] bg-white'
              }`}
            >
              Confirm
            </button>
            <button
              type="button"
              onClick={() => handleBookingAction('reschedule')}
              className={`min-h-[40px] px-4 rounded-xl text-[12px] font-medium cursor-pointer ${
                bookingAction === 'reschedule' ? 'bg-black text-white' : 'border border-[#D1D5DC] bg-white'
              }`}
            >
              Reschedule
            </button>
            <button
              type="button"
              onClick={() => handleBookingAction('cancelled')}
              className={`min-h-[40px] px-4 rounded-xl text-[12px] font-medium cursor-pointer ${
                bookingAction === 'cancelled' ? 'bg-[#FEF2F2] text-[#C10007] border border-[#FFE2E2]' : 'border border-[#D1D5DC] bg-white'
              }`}
            >
              Cancel
            </button>
          </div>
          <div className="pt-2">
            {paymentSim === 'paid' && portal.meeting_link ? (
              <div className="p-3 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-[#007A55] text-[12px]">
                Payment confirmed · Video link:{' '}
                <a href={portal.meeting_link} target="_blank" rel="noreferrer" className="underline font-semibold">
                  {portal.meeting_link}
                </a>
              </div>
            ) : (
              <button
                type="button"
                onClick={() => setPaymentSim('paid')}
                className="min-h-[40px] px-4 rounded-xl border border-[#D1D5DC] bg-[#F9FAFB] text-[12px] font-medium cursor-pointer"
              >
                {paymentSim === 'paid'
                  ? 'Payment confirmed · Meet link ready'
                  : 'Simulate gateway payment result'}
              </button>
            )}
          </div>
        </section>

        <section className="erp-card p-5 flex flex-col gap-3 text-[13px]">
          <h2 className="m-0 text-[16px] font-semibold">
            {lang === 'ml' ? 'റിപ്പോർട്ടുകൾ അപ്‌ലോഡ് ചെയ്യുക' : 'Upload Medical Reports'}
          </h2>
          <p className="m-0 text-[12px] text-[#6A7282]">PDF, JPG, PNG · Max 10 MB</p>
          {uploaded ? (
            <div className="p-3 rounded-xl bg-[#ECFDF5] border border-[#A7F3D0] text-[#007A55] flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4" />
              <span>{lang === 'ml' ? 'ലഭിച്ചു / Received' : 'Report uploaded securely'}</span>
            </div>
          ) : (
            <button
              type="button"
              onClick={handleUpload}
              className="inline-flex items-center justify-center gap-2 min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium self-start cursor-pointer"
            >
              <FileUp className="w-4 h-4" />
              <span>{lang === 'ml' ? 'അയക്കുക / Send sample report' : 'Upload sample report'}</span>
            </button>
          )}
        </section>

        <section className="erp-card p-5 flex flex-wrap items-center justify-between gap-3 text-[12px]">
          <span className="text-[#4A5565]">
            {stopped
              ? lang === 'ml'
                ? 'ഇനി ഓട്ടോമാറ്റിക് സന്ദേശങ്ങൾ അയക്കില്ല / You will get no more automated messages.'
                : 'You will receive no more automated messages.'
              : 'Manage automated WhatsApp & call reminders'}
          </span>
          <button
            type="button"
            onClick={handleOptOut}
            disabled={stopped}
            className="min-h-[40px] px-4 rounded-xl border border-[#D1D5DC] bg-white font-medium cursor-pointer disabled:opacity-50"
          >
            {lang === 'ml' ? 'സന്ദേശങ്ങൾ നിർത്തുക / Stop messages' : 'Stop messages'}
          </button>
        </section>
      </div>
    </div>
  );
}
