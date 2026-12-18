'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { CalendarCheck, PhoneCall, PhoneMissed, UserPlus } from 'lucide-react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { useApp } from '@/lib/app-context';
import { UserRole } from '@/lib/types';

const ROLE_SWITCH_BUTTONS: { role: UserRole; label: string }[] = [
  { role: 'management', label: 'Management' },
  { role: 'branch_manager', label: 'Branch manager' },
  { role: 'front_office', label: 'Front office' },
  { role: 'doctor', label: 'Doctor' },
  { role: 'marketing', label: 'Marketing' },
];

export default function DashboardPage() {
  const { session, switchRole, leads, tasks, calls, slots } = useApp();
  const [checked1, setChecked1] = useState(false);
  const [checked2, setChecked2] = useState(false);

  const openTasks = tasks.filter((t) => !t.completed);
  const overdueCount = openTasks.filter((t) => t.dueBucket === 'overdue').length;
  const openNoNextAction = leads.filter(
    (l) => l.stage !== 'won' && l.stage !== 'lost' && !l.nextAction.trim()
  ).length;
  const missedCount = calls.filter((c) => c.status === 'missed').length;
  const aiCallShare = calls.length
    ? Math.round((calls.filter((c) => c.handledBy === 'AI' || c.handledBy === 'AI -> Staff').length / calls.length) * 100)
    : 0;
  const activeAppts = slots.filter((s) => s.status !== 'free' && s.status !== 'cancelled').length;

  const titles: Record<UserRole, string> = {
    management: 'Management dashboard',
    branch_manager: 'Branch manager dashboard',
    front_office: 'Front office dashboard',
    doctor: 'Doctor dashboard',
    marketing: 'Marketing dashboard',
    platform_admin: 'Platform overview',
  };

  return (
    <AppShell>
      <PageHeader
        title={titles[session.role]}
        subtitle={`Welcome, ${session.userName}. Here is what needs attention today.`}
        actions={
          <div
            role="group"
            aria-label="View as role"
            className="flex flex-wrap gap-1 p-1.5 bg-white border border-[#E5E7EB] rounded-[14px]"
          >
            {ROLE_SWITCH_BUTTONS.map((btn) => {
              const active = session.role === btn.role;
              return (
                <button
                  key={btn.role}
                  type="button"
                  onClick={() => switchRole(btn.role)}
                  aria-pressed={active}
                  className={`min-h-[40px] px-3 rounded-[10px] text-[12px] font-medium cursor-pointer transition-colors ${
                    active
                      ? 'bg-black text-white'
                      : 'bg-transparent text-[#6A7282] hover:bg-[#F3F4F6]'
                  }`}
                >
                  {btn.label}
                </button>
              );
            })}
          </div>
        }
      />

      {/* Management & Branch Manager View */}
      {(session.role === 'management' ||
        session.role === 'branch_manager' ||
        session.role === 'platform_admin') && (
        <>
          <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
            <Link href="/leads" className="erp-card p-5 no-underline text-[#1E2939] hover:border-[#D1D5DC]">
              <div className="flex items-start justify-between">
                <span className="w-11 h-11 rounded-xl bg-[#EEF2FF] text-[#4F39F6] flex items-center justify-center">
                  <UserPlus className="w-5 h-5" />
                </span>
                <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-black text-white">
                  View all
                </span>
              </div>
              <div className="mt-3 text-[30px] font-medium tabular-nums">{leads.length}</div>
              <div className="text-[13px] text-[#6A7282]">Tracked leads</div>
            </Link>

            <Link href="/appointments" className="erp-card p-5 no-underline text-[#1E2939] hover:border-[#D1D5DC]">
              <div className="flex items-start justify-between">
                <span className="w-11 h-11 rounded-xl bg-[#ECFDF5] text-[#009966] flex items-center justify-center">
                  <CalendarCheck className="w-5 h-5" />
                </span>
                <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-black text-white">
                  View all
                </span>
              </div>
              <div className="mt-3 text-[30px] font-medium tabular-nums">{activeAppts}</div>
              <div className="text-[13px] text-[#6A7282]">Appointments scheduled</div>
            </Link>

            <Link href="/calls" className="erp-card p-5 no-underline text-[#1E2939] hover:border-[#D1D5DC]">
              <div className="flex items-start justify-between">
                <span className="w-11 h-11 rounded-xl bg-[#FAF5FF] text-[#9810FA] flex items-center justify-center">
                  <PhoneCall className="w-5 h-5" />
                </span>
                <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-black text-white">
                  View all
                </span>
              </div>
              <div className="mt-3 text-[30px] font-medium tabular-nums">{aiCallShare}%</div>
              <div className="text-[13px] text-[#6A7282]">Calls handled by AI</div>
            </Link>

            <Link href="/calls" className="erp-card p-5 no-underline text-[#1E2939] hover:border-[#D1D5DC]">
              <div className="flex items-start justify-between">
                <span className="w-11 h-11 rounded-xl bg-[#EFF6FF] text-[#155DFC] flex items-center justify-center">
                  <PhoneMissed className="w-5 h-5" />
                </span>
                <span className="text-[11px] font-medium px-2.5 py-1 rounded-full bg-black text-white">
                  View all
                </span>
              </div>
              <div className="mt-3 text-[30px] font-medium text-[#E7000B] tabular-nums">
                {missedCount}
              </div>
              <div className="text-[13px] text-[#6A7282]">Missed calls awaiting callback</div>
            </Link>
          </div>

          <div className="erp-card px-6 py-3.5 flex flex-wrap items-center justify-between gap-4">
            <div className="flex flex-wrap gap-8">
              <Link href="/leads" className="no-underline flex items-center gap-2.5">
                <span className="text-[30px] font-semibold text-[#009966] tabular-nums">
                  {openNoNextAction}
                </span>
                <span className="text-[12px] text-[#6A7282] max-w-[140px] leading-snug">
                  Open leads with no next action
                </span>
              </Link>
              <Link href="/tasks" className="no-underline flex items-center gap-2.5">
                <span className="text-[30px] font-semibold text-[#F54900] tabular-nums">
                  {overdueCount}
                </span>
                <span className="text-[12px] text-[#6A7282]">Overdue tasks</span>
              </Link>
            </div>
            <Link
              href="/tasks"
              className="inline-flex items-center min-h-[44px] px-4 rounded-xl bg-black text-white no-underline text-[14px] font-medium"
            >
              Review overdue tasks
            </Link>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
            <div className="lg:col-span-2 flex flex-col gap-4">
              {session.role === 'branch_manager' ? (
                <section className="erp-card overflow-hidden">
                  <h2 className="m-0 px-5 py-4 text-[16px] font-semibold">
                    Alappuzha team today
                  </h2>
                  <div className="overflow-x-auto">
                    <table className="erp-table">
                      <thead>
                        <tr>
                          <th>Staff</th>
                          <th>On duty</th>
                          <th>Open leads</th>
                          <th>Overdue</th>
                          <th>Done today</th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <td className="font-medium">Front office 1 (Devika)</td>
                          <td>Yes</td>
                          <td>46</td>
                          <td className="text-[#C10007] font-semibold">4</td>
                          <td>19</td>
                        </tr>
                        <tr>
                          <td className="font-medium">Front office 2 (Arjun)</td>
                          <td>Yes</td>
                          <td>39</td>
                          <td>0</td>
                          <td>22</td>
                        </tr>
                      </tbody>
                    </table>
                  </div>
                </section>
              ) : null}

              <section className="erp-card overflow-hidden">
                <h2 className="m-0 px-5 py-4 text-[16px] font-semibold">
                  Lead funnel by branch, this month
                </h2>
                <div className="overflow-x-auto">
                  <table className="erp-table">
                    <thead>
                      <tr>
                        <th>Branch</th>
                        <th>New</th>
                        <th>Reached</th>
                        <th>Booked</th>
                        <th>Visited</th>
                        <th>Lost with reason</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td className="font-medium">Alappuzha (HQ)</td>
                        <td>412</td>
                        <td>368</td>
                        <td>142</td>
                        <td>96</td>
                        <td>88</td>
                      </tr>
                      <tr>
                        <td className="font-medium">Thiruvananthapuram</td>
                        <td>268</td>
                        <td>231</td>
                        <td>79</td>
                        <td>51</td>
                        <td>62</td>
                      </tr>
                      <tr>
                        <td className="font-medium">Kochi (opening soon)</td>
                        <td>23</td>
                        <td>21</td>
                        <td>—</td>
                        <td>—</td>
                        <td>1</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="erp-card p-5">
                <h2 className="m-0 mb-3 text-[16px] font-semibold">Why leads were lost</h2>
                <div className="flex flex-col gap-2.5 text-[13px]">
                  {[
                    { label: 'Unreachable', count: 54, width: '46%' },
                    { label: 'Cost', count: 33, width: '28%' },
                    { label: 'Postponed', count: 28, width: '24%' },
                    { label: 'Distance', count: 18, width: '15%' },
                    { label: 'Other', count: 18, width: '15%' },
                  ].map((item) => (
                    <div key={item.label} className="flex items-center gap-2.5">
                      <span className="w-[120px] shrink-0">{item.label}</span>
                      <span
                        className="h-3 bg-[#155DFC] rounded-full"
                        style={{ width: item.width }}
                      />
                      <span className="tabular-nums">{item.count}</span>
                    </div>
                  ))}
                </div>
              </section>
            </div>

            <div className="flex flex-col gap-4">
              <section className="erp-card p-4">
                <h2 className="m-0 mb-3 text-[16px] font-semibold">Quick actions</h2>
                <div className="grid grid-cols-2 gap-2">
                  {[
                    { label: 'Lead inbox', href: '/leads' },
                    { label: 'Appointments', href: '/appointments' },
                    { label: 'Call handling', href: '/ai/call-handling' },
                    { label: 'Audit log', href: '/settings/audit' },
                  ].map((item) => (
                    <Link
                      key={item.href}
                      href={item.href}
                      className="flex items-center justify-between gap-2 min-h-[52px] px-3.5 py-1.5 rounded-xl bg-black text-white no-underline text-[13px] font-medium"
                    >
                      <span>{item.label}</span>
                      <span aria-hidden="true">→</span>
                    </Link>
                  ))}
                </div>
              </section>

              <section className="erp-card p-4 flex flex-col gap-2">
                <h2 className="m-0 mb-1 text-[16px] font-semibold">Escalations</h2>
                <Link
                  href="/leads/lead-1001"
                  className="no-underline px-3 py-2.5 rounded-xl bg-[#FEF2F2] border border-[#FFE2E2] text-[#C10007] text-[13px]"
                >
                  Callback overdue · Anitha Kumari · Alappuzha
                </Link>
                <Link
                  href="/leads/lead-1002"
                  className="no-underline px-3 py-2.5 rounded-xl bg-[#FFFBEB] border border-[#FEE685] text-[#973C00] text-[13px]"
                >
                  Hot lead due in 3 min · Rahul Krishnan · TVM
                </Link>
                <Link
                  href="/calls"
                  className="no-underline px-3 py-2.5 rounded-xl bg-[#FFFBEB] border border-[#FEE685] text-[#973C00] text-[13px]"
                >
                  Missed call · Alappuzha front desk
                </Link>
              </section>

              <section className="erp-card overflow-hidden">
                <h2 className="m-0 px-4 pt-4 pb-2 text-[16px] font-semibold">
                  Leads by source, this month
                </h2>
                <table className="erp-table">
                  <tbody>
                    <tr><td>Social media</td><td className="text-right font-medium">342</td></tr>
                    <tr><td>Inbound calls</td><td className="text-right font-medium">196</td></tr>
                    <tr><td>Referral</td><td className="text-right font-medium">94</td></tr>
                    <tr><td>Website</td><td className="text-right font-medium">48</td></tr>
                    <tr><td>Walk-in and other</td><td className="text-right font-medium">23</td></tr>
                  </tbody>
                </table>
              </section>
            </div>
          </div>
        </>
      )}

      {/* Front Office View */}
      {session.role === 'front_office' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4 items-start">
          <section className="erp-card lg:col-span-2 p-5">
            <div className="flex items-center justify-between mb-3">
              <h2 className="m-0 text-[16px] font-semibold">Your next tasks</h2>
              <Link href="/tasks" className="text-[13px] font-medium">
                Open task queue →
              </Link>
            </div>
            <div className="flex flex-col gap-2.5 text-[13px]">
              {openTasks.map((t) => (
                <Link
                  key={t.id}
                  href={`/leads/${t.leadId}`}
                  className={`no-underline text-[#1E2939] p-3.5 rounded-xl border ${
                    t.dueBucket === 'overdue'
                      ? 'border-[#FFE2E2] bg-[#FEF2F2]'
                      : 'border-[#E5E7EB] bg-white'
                  }`}
                >
                  <div className="font-medium">
                    {t.leadName} · {t.reason}
                  </div>
                  <div className="text-[12px] text-[#6A7282] mt-0.5">
                    {t.delayLabel} · {t.lastNote}
                  </div>
                </Link>
              ))}
            </div>
          </section>

          <section className="erp-card p-5 flex flex-col gap-3 text-[13px]">
            <h2 className="m-0 text-[16px] font-semibold">Today&apos;s arrivals</h2>
            <div className="flex items-center justify-between gap-2">
              <span>09:40 · Fathima Beevi</span>
              <button
                type="button"
                onClick={() => setChecked1((v) => !v)}
                className={`min-h-[40px] px-3.5 rounded-xl border text-[13px] font-medium cursor-pointer ${
                  checked1
                    ? 'bg-[#ECFDF5] border-[#A7F3D0] text-[#007A55]'
                    : 'bg-white border-[#D1D5DC] text-[#101828]'
                }`}
              >
                {checked1 ? 'Checked in' : 'Check in'}
              </button>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span>10:20 · Suresh Kumar</span>
              <button
                type="button"
                onClick={() => setChecked2((v) => !v)}
                className={`min-h-[40px] px-3.5 rounded-xl border text-[13px] font-medium cursor-pointer ${
                  checked2
                    ? 'bg-[#ECFDF5] border-[#A7F3D0] text-[#007A55]'
                    : 'bg-white border-[#D1D5DC] text-[#101828]'
                }`}
              >
                {checked2 ? 'Checked in' : 'Check in'}
              </button>
            </div>
            <Link href="/inbox" className="text-[13px] font-medium mt-1">
              Open WhatsApp inbox →
            </Link>
          </section>
        </div>
      )}

      {/* Doctor View */}
      {session.role === 'doctor' && (
        <section className="erp-card overflow-hidden">
          <div className="px-5 py-4 flex items-center justify-between">
            <h2 className="m-0 text-[16px] font-semibold">
              My day · Dr. Anjali Varma
            </h2>
            <span className="text-[12px] text-[#6A7282]">
              Call recordings are hidden for doctor role
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="erp-table">
              <thead>
                <tr>
                  <th>Time</th>
                  <th>Patient</th>
                  <th>Type</th>
                  <th>Concern from call summary</th>
                  <th>Action</th>
                </tr>
              </thead>
              <tbody>
                <tr>
                  <td>09:40</td>
                  <td className="font-medium">Fathima Beevi</td>
                  <td>OP</td>
                  <td>Knee pain for six months</td>
                  <td><Link href="/appointments">Open calendar</Link></td>
                </tr>
                <tr>
                  <td>11:30</td>
                  <td className="font-medium">Mathew Thomas (Dubai)</td>
                  <td>Online</td>
                  <td>Psoriasis follow-up, reports uploaded</td>
                  <td><Link href="/leads/lead-1003">View summary</Link></td>
                </tr>
                <tr>
                  <td>12:00</td>
                  <td className="font-medium">Lakshmi Menon</td>
                  <td>IP review</td>
                  <td>21-day Arthritis IP enquiry, 2 reports</td>
                  <td><Link href="/leads/lead-1004">View reports</Link></td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>
      )}

      {/* Marketing View */}
      {session.role === 'marketing' && (
        <section className="erp-card overflow-hidden">
          <div className="px-5 py-4 flex items-center justify-between">
            <h2 className="m-0 text-[16px] font-semibold">
              Source quality, this month
            </h2>
            <span className="text-[12px] text-[#6A7282]">
              Patient phone numbers are masked for marketing
            </span>
          </div>
          <div className="overflow-x-auto">
            <table className="erp-table">
              <thead>
                <tr>
                  <th>Source</th>
                  <th>Leads</th>
                  <th>Qualified</th>
                  <th>Booked</th>
                  <th>Visited</th>
                </tr>
              </thead>
              <tbody>
                <tr><td className="font-medium">Social media</td><td>342</td><td>38%</td><td>17%</td><td>11%</td></tr>
                <tr><td className="font-medium">Inbound calls</td><td>196</td><td>71%</td><td>44%</td><td>31%</td></tr>
                <tr><td className="font-medium">Referral</td><td>94</td><td>77%</td><td>52%</td><td>41%</td></tr>
                <tr><td className="font-medium">Website and SEO</td><td>48</td><td>60%</td><td>33%</td><td>22%</td></tr>
              </tbody>
            </table>
          </div>
        </section>
      )}
    </AppShell>
  );
}
