import { UserRole } from './types';

export type ModuleKey = 'home' | 'leads' | 'visits' | 'reports' | 'ai' | 'admin';

export interface NavPageItem {
  key: string;
  label: string;
  href: string;
  roles: UserRole[];
  stage1b?: boolean;
}

export interface NavModule {
  key: ModuleKey;
  label: string;
  defaultHref: string;
  pages: NavPageItem[];
}

export const ROLE_LABELS: Record<UserRole, string> = {
  management: 'Management',
  branch_manager: 'Branch manager',
  front_office: 'Front office',
  doctor: 'Doctor',
  marketing: 'Marketing',
  platform_admin: 'Platform admin',
};

const ALL_STAFF: UserRole[] = [
  'management',
  'branch_manager',
  'front_office',
  'doctor',
  'marketing',
];

export const NAV_MODULES: NavModule[] = [
  {
    key: 'home',
    label: 'Home',
    defaultHref: '/',
    pages: [
      { key: 'dashboard', label: 'Dashboard', href: '/', roles: [...ALL_STAFF, 'platform_admin'] },
      {
        key: 'tasks',
        label: 'My tasks',
        href: '/tasks',
        roles: ['management', 'branch_manager', 'front_office'],
      },
      {
        key: 'my-day',
        label: 'My day',
        href: '/my-day',
        roles: ['doctor'],
      },
    ],
  },
  {
    key: 'leads',
    label: 'Leads',
    defaultHref: '/leads',
    pages: [
      { key: 'leads', label: 'Leads', href: '/leads', roles: ALL_STAFF },
      {
        key: 'calls',
        label: 'Calls',
        href: '/calls',
        roles: ['management', 'branch_manager', 'front_office'],
      },
      {
        key: 'calls-live',
        label: 'Live calls',
        href: '/calls/live',
        roles: ['management', 'branch_manager', 'front_office'],
      },
      {
        key: 'inbox',
        label: 'WhatsApp inbox',
        href: '/inbox',
        roles: ['management', 'branch_manager', 'front_office'],
      },
    ],
  },
  {
    key: 'visits',
    label: 'Visits',
    defaultHref: '/appointments',
    pages: [
      {
        key: 'appointments',
        label: 'Appointments',
        href: '/appointments',
        roles: ['management', 'branch_manager', 'front_office', 'doctor'],
      },
      {
        key: 'online',
        label: 'Online and payments',
        href: '/online',
        roles: ['management', 'branch_manager', 'front_office', 'doctor'],
      },
      {
        key: 'admissions',
        label: 'IP admissions',
        href: '/admissions',
        roles: ['management', 'branch_manager', 'front_office', 'doctor'],
      },
      {
        key: 'follow-ups',
        label: 'Treatment follow-ups',
        href: '/follow-ups',
        roles: ['management', 'branch_manager', 'front_office', 'doctor'],
      },
      {
        key: 'feedback',
        label: 'Feedback',
        href: '/feedback',
        roles: ['management', 'branch_manager', 'front_office', 'doctor'],
      },
    ],
  },
  {
    key: 'reports',
    label: 'Reports',
    defaultHref: '/campaigns',
    pages: [
      {
        key: 'campaigns',
        label: 'Campaigns and sources',
        href: '/campaigns',
        roles: ['management', 'marketing'],
      },
      {
        key: 'reports-funnel',
        label: 'Funnel',
        href: '/reports/funnel',
        roles: ['management', 'branch_manager', 'front_office', 'doctor', 'marketing'],
      },
      {
        key: 'reports-response',
        label: 'Response time',
        href: '/reports/response-time',
        roles: ['management', 'branch_manager', 'front_office', 'marketing'],
      },
      {
        key: 'reports-compliance',
        label: 'Follow-up compliance',
        href: '/reports/compliance',
        roles: ['management', 'branch_manager', 'front_office'],
      },
      {
        key: 'reports-lost',
        label: 'Lost reasons',
        href: '/reports/lost-reasons',
        roles: ['management', 'branch_manager', 'marketing'],
      },
      {
        key: 'reports-doctor-load',
        label: 'Doctor load',
        href: '/reports/doctor-load',
        roles: ['management', 'branch_manager', 'doctor'],
      },
      {
        key: 'reports-calls-ai',
        label: 'Calls and AI',
        href: '/reports/calls-ai',
        roles: ['management', 'branch_manager'],
      },
      {
        key: 'reports-payments',
        label: 'Payments',
        href: '/reports/payments',
        roles: ['management', 'branch_manager'],
      },
      {
        key: 'reports-feedback',
        label: 'Feedback',
        href: '/reports/feedback',
        roles: ['management', 'branch_manager', 'doctor'],
      },
    ],
  },
  {
    key: 'ai',
    label: 'AI Desk',
    defaultHref: '/ai/agent',
    pages: [
      {
        key: 'agent',
        label: 'Receptionist settings',
        href: '/ai/agent',
        roles: ['management', 'branch_manager'],
      },
      {
        key: 'knowledge',
        label: 'Knowledge base',
        href: '/ai/knowledge',
        roles: ['management', 'branch_manager', 'front_office', 'doctor', 'marketing'],
      },
      {
        key: 'voices',
        label: 'Voice Studio',
        href: '/ai/voices',
        roles: ['management', 'branch_manager', 'doctor'],
      },
      {
        key: 'call-handling',
        label: 'Call handling',
        href: '/ai/call-handling',
        roles: ['management', 'branch_manager', 'front_office'],
      },
    ],
  },
  {
    key: 'admin',
    label: 'Admin',
    defaultHref: '/settings/users',
    pages: [
      {
        key: 'users',
        label: 'Users and roles',
        href: '/settings/users',
        roles: ['management', 'branch_manager'],
      },
      {
        key: 'branches',
        label: 'Branches',
        href: '/settings/branches',
        roles: ['management', 'branch_manager'],
      },
      {
        key: 'doctors',
        label: 'Doctor schedules',
        href: '/doctors',
        roles: ['management', 'branch_manager', 'front_office', 'doctor'],
      },
      {
        key: 'audit',
        label: 'Audit log',
        href: '/settings/audit',
        roles: ['management', 'platform_admin'],
      },
      {
        key: 'automations',
        label: 'Automations and templates',
        href: '/settings/automations',
        roles: ['management', 'marketing'],
      },
      {
        key: 'integrations',
        label: 'Integrations',
        href: '/settings/integrations',
        roles: ['management'],
      },
      {
        key: 'lead-sources',
        label: 'Lead sources',
        href: '/settings/lead-sources',
        roles: ['management'],
      },
      {
        key: 'notifications',
        label: 'Notifications',
        href: '/settings/notifications',
        roles: ['management', 'branch_manager'],
      },
      {
        key: 'health',
        label: 'Provider health',
        href: '/settings/provider-health',
        roles: ['management', 'platform_admin'],
      },
      {
        key: 'billing',
        label: 'Plan and billing',
        href: '/settings/billing',
        roles: ['management', 'platform_admin'],
      },
      {
        key: 'platform',
        label: 'Platform admin',
        href: '/platform',
        roles: ['platform_admin'],
      },
      {
        key: 'onboarding',
        label: 'Hospital onboarding',
        href: '/platform/onboarding',
        roles: ['platform_admin'],
      },
    ],
  },
];

export function getVisibleModules(role: UserRole): NavModule[] {
  return NAV_MODULES.map((mod) => ({
    ...mod,
    pages: mod.pages.filter((page) => page.roles.includes(role)),
  })).filter((mod) => mod.pages.length > 0);
}

export function getActiveModuleKey(pathname: string): ModuleKey {
  if (pathname === '/' || pathname.startsWith('/tasks') || pathname.startsWith('/my-day')) {
    return 'home';
  }
  if (
    pathname.startsWith('/leads') ||
    pathname.startsWith('/calls') ||
    pathname.startsWith('/inbox')
  ) {
    return 'leads';
  }
  if (
    pathname.startsWith('/appointments') ||
    pathname.startsWith('/online') ||
    pathname.startsWith('/admissions') ||
    pathname.startsWith('/follow-ups') ||
    pathname.startsWith('/feedback')
  ) {
    return 'visits';
  }
  if (pathname.startsWith('/campaigns') || pathname.startsWith('/reports')) {
    return 'reports';
  }
  if (pathname.startsWith('/ai')) {
    return 'ai';
  }
  return 'admin';
}

export function formatPhoneForRole(phone: string, role: UserRole): string {
  if (role !== 'marketing') return phone;
  if (phone.length <= 6) return '••••••';
  return `${phone.slice(0, 4)} •••• ${phone.slice(-3)}`;
}

export function canExportPatients(role: UserRole): boolean {
  return role === 'management' || role === 'branch_manager';
}
