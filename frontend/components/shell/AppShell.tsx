'use client';

import React, { useEffect } from 'react';
import { useRouter } from 'next/navigation';
import { useApp } from '@/lib/app-context';
import { Sidebar } from './Sidebar';
import { Topbar } from './Topbar';
import { AddLeadDrawer } from '@/components/leads/AddLeadDrawer';

export function AppShell({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const { session, newLeadDrawerOpen, setNewLeadDrawerOpen } = useApp();

  useEffect(() => {
    if (!session.authenticated) {
      router.replace('/login');
    }
  }, [session.authenticated, router]);

  if (!session.authenticated) return null;

  return (
    <div className="min-h-screen flex flex-nowrap items-stretch">
      <Sidebar />
      <div className="flex-1 min-w-0 flex flex-col">
        <Topbar />
        <main className="flex-1 min-w-0 p-3 sm:p-6 flex flex-col gap-4">
          {children}
        </main>
      </div>
      <AddLeadDrawer
        open={newLeadDrawerOpen}
        onClose={() => setNewLeadDrawerOpen(false)}
      />
    </div>
  );
}
