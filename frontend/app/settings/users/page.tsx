'use client';

import React, { useState } from 'react';
import { AppShell } from '@/components/shell/AppShell';
import { PageHeader } from '@/components/ui/PageHeader';
import { SideDrawer } from '@/components/ui/SideDrawer';
import { StatusPill } from '@/components/ui/StatusPill';
import { useApp } from '@/lib/app-context';
import { ROLE_LABELS } from '@/lib/rbac';
import { UserRole } from '@/lib/types';

export default function UsersPage() {
  const { users, branches, toggleUserDuty, inviteUser } = useApp();
  const [inviteOpen, setInviteOpen] = useState(false);
  const [name, setName] = useState('');
  const [email, setEmail] = useState('');
  const [phone, setPhone] = useState('+91 ');
  const [role, setRole] = useState<UserRole>('front_office');
  const [branchId, setBranchId] = useState(branches[0]?.id ?? 'br-alappuzha');

  const branchLabels = (ids: string[]) =>
    ids.map((id) => branches.find((b) => b.id === id)?.name ?? id).join(', ');

  const handleInvite = (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || (!email.trim() && !phone.trim())) return;
    inviteUser(name.trim(), email.trim(), phone.trim(), role, branchId);
    setName('');
    setEmail('');
    setPhone('+91 ');
    setInviteOpen(false);
  };

  return (
    <AppShell>
      <PageHeader
        title="Users and roles"
        subtitle="Role-based access per branch · on-duty front office staff drive round-robin assignment"
        actions={
          <button
            type="button"
            onClick={() => setInviteOpen(true)}
            className="min-h-[44px] px-4 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
          >
            + Invite user
          </button>
        }
      />

      <section className="erp-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="erp-table">
            <thead>
              <tr>
                <th>Staff member</th>
                <th>Role</th>
                <th>Branches</th>
                <th>2FA</th>
                <th>On duty</th>
              </tr>
            </thead>
            <tbody>
              {users.map((u) => (
                <tr key={u.id}>
                  <td>
                    <div className="font-semibold text-[#101828]">{u.name}</div>
                    <div className="text-[11px] text-[#6A7282]">
                      {u.email} · {u.phone}
                    </div>
                  </td>
                  <td>
                    <StatusPill tone="blue">{ROLE_LABELS[u.role]}</StatusPill>
                  </td>
                  <td className="text-[12px]">{branchLabels(u.branchIds)}</td>
                  <td>
                    <StatusPill tone={u.mfaEnabled ? 'green' : 'gray'}>
                      {u.mfaEnabled ? 'Enabled' : 'Optional'}
                    </StatusPill>
                  </td>
                  <td>
                    <button
                      type="button"
                      onClick={() => toggleUserDuty(u.id)}
                      className={`min-h-[34px] px-3 rounded-xl border text-[12px] font-medium cursor-pointer ${
                        u.onDuty
                          ? 'bg-[#ECFDF5] border-[#A7F3D0] text-[#007A55]'
                          : 'bg-[#F3F4F6] border-[#E5E7EB] text-[#4A5565]'
                      }`}
                    >
                      {u.onDuty ? 'On duty' : 'Off duty'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <SideDrawer
        open={inviteOpen}
        onClose={() => setInviteOpen(false)}
        title="Invite staff user"
        subtitle="Assign role and branch scope · written to audit log"
      >
        <form onSubmit={handleInvite} className="flex flex-col gap-4">
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Full name *
            </label>
            <input
              type="text"
              required
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Email *
            </label>
            <input
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>
          <div>
            <label className="block text-[12px] font-medium text-[#364153] mb-1">
              Mobile
            </label>
            <input
              type="tel"
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] text-[13px]"
            />
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Role
              </label>
              <select
                value={role}
                onChange={(e) => setRole(e.target.value as UserRole)}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
              >
                <option value="front_office">Front office</option>
                <option value="branch_manager">Branch manager</option>
                <option value="management">Management</option>
                <option value="doctor">Doctor</option>
                <option value="marketing">Marketing</option>
              </select>
            </div>
            <div>
              <label className="block text-[12px] font-medium text-[#364153] mb-1">
                Branch
              </label>
              <select
                value={branchId}
                onChange={(e) => setBranchId(e.target.value)}
                className="w-full min-h-[44px] px-3 rounded-xl border border-[#D1D5DC] bg-white text-[13px]"
              >
                {branches.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </select>
            </div>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <button
              type="button"
              onClick={() => setInviteOpen(false)}
              className="min-h-[44px] px-4 rounded-xl border border-[#D1D5DC] text-[13px] cursor-pointer"
            >
              Cancel
            </button>
            <button
              type="submit"
              className="min-h-[44px] px-5 rounded-xl bg-black text-white text-[13px] font-medium cursor-pointer"
            >
              Send invite
            </button>
          </div>
        </form>
      </SideDrawer>
    </AppShell>
  );
}
