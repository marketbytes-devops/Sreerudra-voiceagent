'use client';

import React, { useState } from 'react';
import Link from 'next/link';
import { usePathname } from 'next/navigation';
import {
  BarChart3,
  Calendar,
  Home,
  Menu,
  Mic,
  ShieldCheck,
  Users,
} from 'lucide-react';
import { useApp } from '@/lib/app-context';
import { getActiveModuleKey, getVisibleModules, ModuleKey } from '@/lib/rbac';

const MODULE_ICONS: Record<ModuleKey, React.ComponentType<{ className?: string }>> = {
  home: Home,
  leads: Users,
  visits: Calendar,
  reports: BarChart3,
  ai: Mic,
  admin: ShieldCheck,
};

export function Sidebar() {
  const pathname = usePathname();
  const { session } = useApp();
  const [mobilePanelOpen, setMobilePanelOpen] = useState(false);

  const visibleModules = getVisibleModules(session.role);
  const activeModKey = getActiveModuleKey(pathname);
  const currentModule =
    visibleModules.find((m) => m.key === activeModKey) ?? visibleModules[0];

  const isPageActive = (href: string) => {
    if (href === '/') return pathname === '/';
    return pathname === href || pathname.startsWith(`${href}/`);
  };

  return (
    <aside
      aria-label="Main menu"
      className="relative shrink-0 w-[80px] min-[900px]:w-[288px] min-h-screen flex flex-col bg-white border-r border-[#E5E7EB]"
    >
      {/* Hospital Brand Block (96px) */}
      <div className="h-[96px] shrink-0 bg-white border-b border-[#E5E7EB] flex flex-col items-center justify-center px-3">
        <div className="hidden min-[900px]:flex flex-col items-center text-center">
          <div className="text-[26px] font-bold text-black leading-[1.1]">
            Sreerudra
          </div>
          <div className="text-[11px] font-medium text-[#101828]">
            AI Receptionist and Leads
          </div>
        </div>
        <div
          title="Sreerudra"
          className="flex min-[900px]:hidden w-12 h-12 rounded-[14px] bg-black text-white items-center justify-center text-[18px] font-bold"
        >
          SR
        </div>
      </div>

      {/* Two-level menu body */}
      <div className="flex-1 flex items-stretch relative">
        {/* Dark Module Rail (80px) */}
        <div className="w-[80px] shrink-0 bg-[#030712] py-6 flex flex-col items-center gap-3">
          <button
            type="button"
            onClick={() => setMobilePanelOpen((prev) => !prev)}
            aria-expanded={mobilePanelOpen}
            aria-label="Toggle pages menu"
            className="flex min-[900px]:hidden w-[60px] h-[44px] items-center justify-center rounded-xl border border-[#364153] text-white hover:bg-white/10 cursor-pointer"
          >
            <Menu className="w-5 h-5" />
          </button>

          {visibleModules.map((mod) => {
            const Icon = MODULE_ICONS[mod.key];
            const active = currentModule?.key === mod.key;
            const targetHref = mod.pages[0]?.href ?? mod.defaultHref;

            return (
              <Link
                key={mod.key}
                href={targetHref}
                onClick={() => setMobilePanelOpen(false)}
                className={`relative w-[60px] min-h-[56px] rounded-2xl flex flex-col items-center justify-center gap-1 text-[11px] font-medium no-underline transition-colors ${
                  active
                    ? 'bg-[#155DFC] text-white'
                    : 'text-[#99A1AF] hover:text-white hover:bg-white/5'
                }`}
              >
                <Icon className="w-5 h-5" />
                <span>{mod.label}</span>
                {active ? (
                  <span className="absolute -left-[10px] top-3 w-1.5 h-8 rounded-r-md bg-[#155DFC]" />
                ) : null}
              </Link>
            );
          })}
        </div>

        {/* White Page List Panel */}
        <div
          className={`${
            mobilePanelOpen
              ? 'flex absolute left-[80px] top-0 bottom-0 w-[208px] z-40 shadow-xl'
              : 'hidden min-[900px]:flex flex-1 min-w-0'
          } flex-col bg-white border-r border-[#E5E7EB]`}
        >
          <div className="px-5 pt-6 pb-4">
            <div className="text-[20px] font-bold text-[#101828] leading-tight">
              {currentModule?.label ?? 'Home'}
            </div>
            <div className="text-[11px] font-bold text-[#6A7282] uppercase tracking-[0.05em]">
              Workspace
            </div>
          </div>

          <div className="flex flex-col gap-1.5 px-3 pb-6">
            {currentModule?.pages.map((page) => {
              const active = isPageActive(page.href);
              return (
                <Link
                  key={page.key}
                  href={page.href}
                  onClick={() => setMobilePanelOpen(false)}
                  className={`flex items-center justify-between gap-2 px-3 py-3 rounded-xl text-[14px] font-medium leading-[1.3] no-underline transition-colors ${
                    active
                      ? 'bg-[#EFF6FF] text-[#1447E6] shadow-[inset_3px_0_0_#155DFC]'
                      : 'text-[#364153] hover:bg-[#F9FAFB]'
                  }`}
                >
                  <span>{page.label}</span>
                  {page.stage1b ? (
                    <span className="text-[10px] px-1.5 py-0.5 rounded bg-[#F3F4F6] text-[#6A7282]">
                      1B
                    </span>
                  ) : null}
                </Link>
              );
            })}
          </div>
        </div>
      </div>
    </aside>
  );
}
