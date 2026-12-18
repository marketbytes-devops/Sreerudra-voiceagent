'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { useRouter } from 'next/navigation';
import { Bell, LogOut, Plus, Search } from 'lucide-react';
import { useApp } from '@/lib/app-context';
import { ROLE_LABELS } from '@/lib/rbac';

export function Topbar() {
  const router = useRouter();
  const {
    session,
    branches,
    selectedBranchId,
    setSelectedBranchId,
    setNewLeadDrawerOpen,
    calls,
    tasks,
    leads,
    logout,
  } = useApp();
  const [searchQuery, setSearchQuery] = useState('');

  const scopedBranches =
    session.role === 'management' ||
    session.role === 'marketing' ||
    session.role === 'platform_admin'
      ? branches
      : branches.filter((b) => b.id === 'br-alappuzha');

  const activeBranch =
    branches.find((b) => b.id === selectedBranchId) ?? branches[0];

  const openTaskCount = tasks.filter((t) => !t.completed).length;
  const missedCount = calls.filter((c) => c.status === 'missed').length;

  const initials = session.userName
    .replace(/\(.*?\)/g, '')
    .trim()
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0])
    .join('')
    .toUpperCase();

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchQuery.trim().toLowerCase();
    if (!q) return;
    const hit = leads.find(
      (l) =>
        l.name.toLowerCase().includes(q) ||
        l.phone.replace(/\s+/g, '').includes(q.replace(/\s+/g, '')) ||
        String(l.leadNo) === q
    );
    if (hit) {
      router.push(`/leads/${hit.id}`);
    } else {
      router.push(`/leads?q=${encodeURIComponent(searchQuery.trim())}`);
    }
  };

  return (
    <header className="mx-3 sm:mx-6 px-4 sm:px-5 py-2.5 min-h-[75px] bg-white rounded-b-xl shadow-[0_10px_15px_-3px_rgba(0,0,0,0.08),0_4px_6px_-4px_rgba(0,0,0,0.08)] flex flex-wrap items-center justify-between gap-3 text-[#101828]">
      <div className="flex flex-wrap items-center gap-2.5">
        {session.role !== 'doctor' ? (
          <button
            type="button"
            onClick={() => setNewLeadDrawerOpen(true)}
            className="inline-flex items-center gap-1.5 min-h-[44px] px-4 rounded-xl bg-black text-white text-[14px] font-semibold hover:bg-[#1E2939] cursor-pointer"
          >
            <Plus className="w-4 h-4" />
            <span>New lead</span>
          </button>
        ) : null}

        <select
          aria-label="Branch"
          value={selectedBranchId}
          onChange={(e) => setSelectedBranchId(e.target.value)}
          className="min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px] text-[#101828]"
        >
          {session.role === 'management' ||
          session.role === 'marketing' ||
          session.role === 'platform_admin' ? (
            <option value="all">All branches</option>
          ) : null}
          {scopedBranches.map((b) => (
            <option key={b.id} value={b.id}>
              {b.name}
            </option>
          ))}
        </select>

        <form onSubmit={handleSearchSubmit} className="relative hidden md:block">
          <Search className="w-4 h-4 text-[#6A7282] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
          <input
            type="search"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search name, phone, lead #"
            className="min-h-[44px] w-[210px] pl-9 pr-3 rounded-xl border border-[#D1D5DC] text-[13px] text-[#101828] placeholder:text-[#6A7282]"
          />
        </form>

        <div className="hidden lg:block px-3 py-1.5 border border-[#E5E7EB] bg-[#F9FAFB] rounded-[10px] text-[11px] text-[#4A5565] leading-relaxed tabular-nums">
          <div>
            Calls today: <strong className="text-[#101828]">112</strong>
          </div>
          <div>
            Missed to call back:{' '}
            <strong className="text-[#E7000B]">{missedCount}</strong>
          </div>
        </div>

        <Link
          href="/ai/call-handling"
          className={`no-underline px-3.5 py-1.5 rounded-xl border-2 leading-tight ${
            activeBranch?.aiPaused
              ? 'border-[#E7000B] bg-[#FEF2F2] text-[#C10007]'
              : 'border-[#FDC700] bg-[#FEFCE8] text-[#894B00]'
          }`}
        >
          <div className="text-[10px] font-semibold uppercase tracking-[0.04em]">
            Call mode now
          </div>
          <div className="text-[13px] font-semibold">
            {activeBranch?.aiPaused
              ? 'AI Paused (Staff only)'
              : activeBranch?.currentCallMode ?? 'Staff first, AI backup'}
          </div>
        </Link>
      </div>

      <div className="flex items-center gap-3 ml-auto">
        <Link
          href="/tasks"
          aria-label={`Notifications: ${openTaskCount} open tasks`}
          className="relative w-11 h-11 flex items-center justify-center rounded-xl text-[#4A5565] hover:bg-[#F3F4F6]"
        >
          <Bell className="w-5 h-5" />
          {openTaskCount > 0 ? (
            <span className="absolute top-1 right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-[#E7000B] text-white text-[10px] font-bold flex items-center justify-center">
              {openTaskCount}
            </span>
          ) : null}
        </Link>

        <div className="text-right leading-snug hidden sm:block">
          <div className="text-[13px] font-medium text-[#101828]">
            {session.userName}
          </div>
          <div className="text-[11px] text-[#6A7282]">
            {ROLE_LABELS[session.role]} · {session.designation}
          </div>
        </div>

        <div className="relative w-11 h-11 rounded-full bg-[#E0E7FF] text-[#432DD7] flex items-center justify-center text-[14px] font-semibold ring-2 ring-[#E5E7EB]">
          {initials}
          <span className="absolute -left-0.5 -bottom-0.5 w-3 h-3 rounded-full bg-[#00BC7D] border-2 border-white" />
        </div>

        <button
          type="button"
          onClick={() => {
            logout();
            router.push('/login');
          }}
          title="Sign out"
          aria-label="Sign out"
          className="w-10 h-10 rounded-xl border border-[#E5E7EB] flex items-center justify-center text-[#4A5565] hover:bg-[#F3F4F6] cursor-pointer"
        >
          <LogOut className="w-4 h-4" />
        </button>
      </div>
    </header>
  );
}
