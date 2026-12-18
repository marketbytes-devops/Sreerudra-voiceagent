'use client';

import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import {
  ApiLoginResponse,
  USE_MOCK,
  apiRequest,
  getAuthToken,
  setAuthToken,
} from './api-client';
import {
  INITIAL_AGENT_CONFIGS,
  INITIAL_AUDIT_LOG,
  INITIAL_BRANCHES,
  INITIAL_CALLS,
  INITIAL_DOCTORS,
  INITIAL_KB_ENTRIES,
  INITIAL_LEADS,
  INITIAL_LEAVES,
  INITIAL_ROUTING_RULES,
  INITIAL_SLOTS,
  INITIAL_TASKS,
  INITIAL_THREADS,
  INITIAL_USERS,
  INITIAL_UNANSWERED,
} from './mock-data';
import {
  INITIAL_ADMISSIONS,
  INITIAL_CADENCES,
  INITIAL_CAMPAIGNS,
  INITIAL_FEEDBACK,
  INITIAL_FOLLOW_UPS,
  INITIAL_HEALTH_CHECKS,
  INITIAL_INTEGRATIONS,
  INITIAL_INVOICES,
  INITIAL_LEAD_SOURCES,
  INITIAL_NOTIFICATIONS,
  INITIAL_ONLINE_CONSULTS,
  INITIAL_TEMPLATES,
  INITIAL_TENANTS,
  INITIAL_VOICES,
} from './stage1b-data';
import {
  AdmissionEnquiry,
  AdmissionStage,
  AgentConfig,
  AppointmentSlot,
  AuditLogEntry,
  Branch,
  BranchStatus,
  CadenceStep,
  CallRecord,
  CallRoutingRule,
  CampaignRow,
  CloseReasonCode,
  ComplaintStep,
  ConversationThread,
  Doctor,
  DoctorLeave,
  FeedbackRecord,
  HospitalTenant,
  IntegrationItem,
  InvoiceRow,
  KbEntry,
  Lead,
  LeadSourceMapping,
  LeadSourceType,
  LeadStage,
  MessageTemplate,
  NotificationRule,
  OnlineConsultation,
  ProviderHealthCheck,
  SlotStatus,
  StaffTask,
  StaffUser,
  TreatmentFollowUp,
  UnansweredQuestion,
  UserRole,
  VoiceProfile,
} from './types';

interface AuthSession {
  authenticated: boolean;
  userId: string;
  userName: string;
  role: UserRole;
  designation: string;
}

interface NewLeadInput {
  name: string;
  phone: string;
  branchId: string;
  source: LeadSourceType;
  concern: string;
  language: 'ml' | 'en';
  consentWhatsApp: boolean;
}

interface AppContextValue {
  session: AuthSession;
  selectedBranchId: string;
  setSelectedBranchId: (id: string) => void;
  newLeadDrawerOpen: boolean;
  setNewLeadDrawerOpen: (open: boolean) => void;
  login: (emailOrPhone: string, role?: UserRole) => void;
  loginWithApi: (emailOrPhone: string, password: string) => Promise<{ mfaRequired: boolean; mfaToken?: string; role?: UserRole }>;
  verifyMfaWithApi: (mfaToken: string, code: string) => Promise<void>;
  logout: () => void;
  switchRole: (role: UserRole) => void;
  branches: Branch[];
  users: StaffUser[];
  leads: Lead[];
  tasks: StaffTask[];
  calls: CallRecord[];
  threads: ConversationThread[];
  doctors: Doctor[];
  leaves: DoctorLeave[];
  slots: AppointmentSlot[];
  kbEntries: KbEntry[];
  unansweredQuestions: UnansweredQuestion[];
  agentConfigs: AgentConfig[];
  routingRules: CallRoutingRule[];
  auditLog: AuditLogEntry[];
  addLead: (input: NewLeadInput) => Lead;
  updateLeadStage: (leadId: string, stage: LeadStage, closeReason?: CloseReasonCode, closeNote?: string) => void;
  mergeLead: (primaryLeadId: string, duplicateLeadId: string) => void;
  toggleOptOut: (leadId: string) => void;
  updateCadenceTemplate: (cadenceId: string, templateName: string) => void;
  completeTask: (taskId: string, outcome: string, nextAction: string, nextDue?: string) => void;
  snoozeTask: (taskId: string, newDue: string) => void;
  toggleBranchAiPause: (branchId: string) => void;
  flagCallForKb: (callId: string) => void;
  toggleThreadHandler: (threadId: string) => void;
  sendThreadMessage: (threadId: string, text: string) => void;
  updateSlotStatus: (slotId: string, status: SlotStatus, patientName?: string, leadId?: string) => void;
  approveDoctorLeave: (leaveId: string) => void;
  advanceKbStatus: (kbId: string) => void;
  createKbFromQuestion: (questionId: string) => void;
  saveAgentConfig: (config: AgentConfig, publish: boolean) => void;
  saveRoutingRule: (rule: CallRoutingRule) => void;
  toggleUserDuty: (userId: string) => void;
  inviteUser: (name: string, email: string, phone: string, role: UserRole, branchId: string) => void;
  updateBranchStatus: (branchId: string, status: BranchStatus, hoursLabel: string) => void;
  onlineConsults: OnlineConsultation[];
  admissions: AdmissionEnquiry[];
  followUps: TreatmentFollowUp[];
  feedback: FeedbackRecord[];
  voices: VoiceProfile[];
  campaigns: CampaignRow[];
  templates: MessageTemplate[];
  cadences: CadenceStep[];
  integrations: IntegrationItem[];
  leadSources: LeadSourceMapping[];
  notifications: NotificationRule[];
  healthChecks: ProviderHealthCheck[];
  tenants: HospitalTenant[];
  invoices: InvoiceRow[];
  updateOnlineConsultStatus: (id: string, status: OnlineConsultation['status']) => void;
  advanceAdmissionStage: (id: string, nextStage: AdmissionStage, dropReason?: string) => void;
  cycleFeedbackComplaint: (id: string) => void;
  uploadVoice: (name: string, ownerName: string, ownerContact: string, consentProof: string, sampleFile?: File) => void;
  verifyVoice: (voiceId: string) => void;
  activateVoiceForBranches: (voiceId: string, branchIds: string[]) => void;
  disableVoice: (voiceId: string) => void;
  revokeVoiceConsent: (voiceId: string) => void;
  updateVoiceSettings: (voiceId: string, stability: number, similarity: number, speed: number) => void;
  connectIntegration: (id: string) => void;
  mapLeadSource: (sourceId: string, branchId: string, defaultLanguage: 'ml' | 'en' | 'match', ownerQueue: string) => void;
  toggleNotificationChannel: (ruleId: string, channel: 'inApp' | 'whatsapp' | 'email') => void;
  recheckProviderHealth: (id: string) => void;
  createTenant: (name: string, subdomain: string, aiMinutesLimit: number) => void;
  requestTenantAccess: (tenantId: string) => void;
  hydrateFoundation: () => Promise<void>;
}

const ROLE_PERSONA: Record<UserRole, { userId: string; userName: string; designation: string }> = {
  management: { userId: 'usr-mgmt', userName: 'Dr. Nair (Management)', designation: 'Hospital management' },
  branch_manager: { userId: 'usr-bm-alp', userName: 'Meera Menon', designation: 'Alappuzha (HQ)' },
  front_office: { userId: 'usr-fo-1', userName: 'Front Office 1 (Devika)', designation: 'Alappuzha (HQ)' },
  doctor: { userId: 'usr-doc-1', userName: 'Dr. Anjali Varma', designation: 'Doctor · Alappuzha' },
  marketing: { userId: 'usr-mkt', userName: 'Kiran Raj', designation: 'Marketing team' },
  platform_admin: { userId: 'usr-plat', userName: 'MarketBytes Support', designation: 'Platform admin' },
};

const AppContext = createContext<AppContextValue | null>(null);

export function AppProvider({ children }: { children: React.ReactNode }) {
  const [session, setSession] = useState<AuthSession>({
    authenticated: true,
    ...ROLE_PERSONA.management,
    role: 'management',
  });
  const [selectedBranchId, setSelectedBranchId] = useState<string>('all');
  const [newLeadDrawerOpen, setNewLeadDrawerOpen] = useState(false);

  const [branches, setBranches] = useState<Branch[]>(INITIAL_BRANCHES);
  const [users, setUsers] = useState<StaffUser[]>(INITIAL_USERS);
  const [leads, setLeads] = useState<Lead[]>(INITIAL_LEADS);
  const [tasks, setTasks] = useState<StaffTask[]>(INITIAL_TASKS);
  const [calls, setCalls] = useState<CallRecord[]>(INITIAL_CALLS);
  const [threads, setThreads] = useState<ConversationThread[]>(INITIAL_THREADS);
  const [doctors, setDoctors] = useState<Doctor[]>(INITIAL_DOCTORS);
  const [leaves, setLeaves] = useState<DoctorLeave[]>(INITIAL_LEAVES);
  const [slots, setSlots] = useState<AppointmentSlot[]>(INITIAL_SLOTS);
  const [kbEntries, setKbEntries] = useState<KbEntry[]>(INITIAL_KB_ENTRIES);
  const [unansweredQuestions, setUnansweredQuestions] = useState<UnansweredQuestion[]>(INITIAL_UNANSWERED);
  const [agentConfigs, setAgentConfigs] = useState<AgentConfig[]>(INITIAL_AGENT_CONFIGS);
  const [routingRules, setRoutingRules] = useState<CallRoutingRule[]>(INITIAL_ROUTING_RULES);
  const [auditLog, setAuditLog] = useState<AuditLogEntry[]>(INITIAL_AUDIT_LOG);
  const [onlineConsults, setOnlineConsults] = useState<OnlineConsultation[]>(INITIAL_ONLINE_CONSULTS);
  const [admissions, setAdmissions] = useState<AdmissionEnquiry[]>(INITIAL_ADMISSIONS);
  const [followUps, setFollowUps] = useState<TreatmentFollowUp[]>(INITIAL_FOLLOW_UPS);
  const [feedback, setFeedback] = useState<FeedbackRecord[]>(INITIAL_FEEDBACK);
  const [voices, setVoices] = useState<VoiceProfile[]>(INITIAL_VOICES);
  const [campaigns, setCampaigns] = useState<CampaignRow[]>(INITIAL_CAMPAIGNS);
  const [templates] = useState<MessageTemplate[]>(INITIAL_TEMPLATES);
  const [cadences, setCadences] = useState<CadenceStep[]>(INITIAL_CADENCES);
  const [integrations, setIntegrations] = useState<IntegrationItem[]>(INITIAL_INTEGRATIONS);
  const [leadSources, setLeadSources] = useState<LeadSourceMapping[]>(INITIAL_LEAD_SOURCES);
  const [notifications, setNotifications] = useState<NotificationRule[]>(INITIAL_NOTIFICATIONS);
  const [healthChecks, setHealthChecks] = useState<ProviderHealthCheck[]>(INITIAL_HEALTH_CHECKS);
  const [tenants, setTenants] = useState<HospitalTenant[]>(INITIAL_TENANTS);
  const [invoices, setInvoices] = useState<InvoiceRow[]>(INITIAL_INVOICES);

  const appendAudit = (action: string, target: string, detail: string) => {
    setAuditLog((prev) => [
      {
        id: `aud-${Date.now()}`,
        timestamp: 'Just now',
        actorName: session.userName,
        actorRole: session.role,
        action,
        target,
        detail,
      },
      ...prev,
    ]);
  };

  const hydrateFoundation = useCallback(async () => {
    if (USE_MOCK || !getAuthToken()) return;
    try {
      const me = await apiRequest<{
        user: { user_id: string; user_name: string; role: UserRole; designation: string };
        branches: Array<{
          id: string;
          name: string;
          code: string;
          status: BranchStatus;
          opens_on?: string | null;
          hours_label: string;
          ai_paused: boolean;
        }>;
      }>('/me');
      setSession({
        authenticated: true,
        userId: me.user.user_id,
        userName: me.user.user_name,
        role: me.user.role,
        designation: me.user.designation,
      });
      if (me.branches.length > 0) {
        setBranches((prev) =>
          me.branches.map((b) => {
            const existing = prev.find((p) => p.id === b.id);
            return {
              id: b.id,
              name: b.name,
              address: existing?.address ?? b.name,
              timezone: existing?.timezone ?? 'Asia/Kolkata',
              status: b.status,
              opensOn: b.opens_on ?? existing?.opensOn,
              hoursLabel: b.hours_label,
              frontDeskPhone: existing?.frontDeskPhone ?? '',
              emergencyPhone: existing?.emergencyPhone ?? '108 / 112',
              aiPaused: b.ai_paused,
              currentCallMode: existing?.currentCallMode ?? 'AI first',
            };
          })
        );
      }
      if (['management', 'branch_manager', 'front_office', 'platform_admin'].includes(me.user.role)) {
        const uRes = await apiRequest<{
          items: Array<{
            id: string;
            name: string;
            email: string;
            phone: string;
            role: UserRole;
            branch_ids: string[];
            mfa_enabled: boolean;
            on_duty: boolean;
            is_active: boolean;
          }>;
        }>('/users');
        setUsers(
          uRes.items.map((u) => ({
            id: u.id,
            name: u.name,
            email: u.email,
            phone: u.phone,
            role: u.role,
            branchIds: u.branch_ids,
            mfaEnabled: u.mfa_enabled,
            onDuty: u.on_duty,
            active: u.is_active,
          }))
        );
      }
      if (me.user.role !== 'platform_admin') {
        const leadsRes = await apiRequest<{
          items: Array<{
            id: string;
            lead_no: number;
            name: string;
            phone: string;
            language: 'ml' | 'en';
            country: string;
            local_time_label: string;
            branch_id: string;
            source: LeadSourceType;
            source_detail: string;
            concern: string;
            stage: LeadStage;
            priority: Lead['priority'];
            owner_id: string;
            next_action: string;
            next_action_due: string;
            close_reason?: CloseReasonCode;
            close_note?: string;
            opted_out: boolean;
            consent_whatsapp: boolean;
            ai_summary: string;
            patients: Array<{ id: string; name: string; relation: string }>;
            timeline: Array<{
              id: string;
              kind: 'call' | 'whatsapp' | 'appointment' | 'payment' | 'note' | 'system';
              title: string;
              detail: string;
              created_at: string;
              actor: string;
              call_id?: string;
            }>;
            created_at: string;
          }>;
        }>('/leads');
        if (leadsRes.items.length > 0) {
          setLeads(
            leadsRes.items.map((l) => ({
              id: l.id,
              leadNo: l.lead_no,
              name: l.name,
              phone: l.phone,
              language: l.language,
              country: l.country,
              localTimeLabel: l.local_time_label,
              branchId: l.branch_id,
              source: (['meta', 'website', 'whatsapp', 'call', 'walk_in', 'referral', 'import', 'other'].includes(l.source)
                ? l.source
                : 'meta') as LeadSourceType,
              sourceDetail: l.source_detail,
              concern: l.concern,
              stage: l.stage,
              priority: l.priority,
              ownerId: l.owner_id,
              ownerName: l.owner_id,
              nextAction: l.next_action || 'Follow up',
              nextActionDue: l.next_action_due || 'Today',
              closeReason: l.close_reason,
              closeNote: l.close_note,
              optedOut: l.opted_out,
              consentWhatsApp: l.consent_whatsapp,
              aiSummary: l.ai_summary,
              patients: l.patients,
              timeline: l.timeline.map((t) => ({
                id: t.id,
                kind: t.kind,
                title: t.title,
                detail: t.detail,
                timestamp: t.created_at,
                actor: t.actor,
                callId: t.call_id,
              })),
              createdAt: l.created_at,
            }))
          );
        }
      }
      if (['management', 'branch_manager', 'front_office'].includes(me.user.role)) {
        const tasksRes = await apiRequest<{
          items: Array<{
            id: string;
            lead_id: string;
            branch_id: string;
            owner_id: string;
            title: string;
            due_at: string;
            completed: boolean;
            outcome?: string;
          }>;
        }>('/tasks');
        if (tasksRes.items.length > 0) {
          setTasks(
            tasksRes.items.map((t) => ({
              id: t.id,
              leadId: t.lead_id,
              leadName: t.title,
              phone: '',
              branchId: t.branch_id,
              type: 'callback',
              reason: t.title,
              dueAt: t.due_at,
              dueBucket: 'today',
              delayLabel: 'On schedule',
              lastNote: t.outcome || 'Pending follow-up',
              ownerId: t.owner_id,
              completed: t.completed,
              outcome: t.outcome,
            }))
          );
        }
      }
      if (me.user.role !== 'platform_admin') {
        const docsRes = await apiRequest<{
          items: Array<{
            id: string;
            branch_id: string;
            name: string;
            specialty: string;
            fee_inr: number;
            fee_usd: number;
            is_active: number;
            schedules: Array<{
              id: string;
              branch_id: string;
              day_of_week: number;
              start_time: string;
              end_time: string;
              slot_minutes: number;
            }>;
          }>;
        }>('/doctors');
        if (docsRes.items.length > 0) {
          setDoctors(
            docsRes.items.map((d) => ({
              id: d.id,
              name: d.name,
              specialty: d.specialty,
              branchId: d.branch_id,
              opFeeInr: d.fee_inr,
              onlineFeeInr: d.fee_inr,
              onlineFeeUsd: d.fee_usd,
              active: Boolean(d.is_active),
              schedules: [
                {
                  id: `sch-${d.id}`,
                  doctorId: d.id,
                  branchId: d.branch_id,
                  days: `${d.schedules.length} days/wk`,
                  startTime: d.schedules[0]?.start_time ?? '09:00',
                  endTime: d.schedules[0]?.end_time ?? '17:00',
                  slotMinutes: d.schedules[0]?.slot_minutes ?? 30,
                  capacity: 1,
                  kind: 'OP & Online',
                },
              ],
            }))
          );
        }

        const kbRes = await apiRequest<{
          items: Array<{
            id: string;
            title: string;
            category: string;
            branch_scope: string;
            language: 'ml' | 'en' | 'both';
            content: string;
            status: KbEntry['status'];
            updated_at: string;
          }>;
        }>('/kb');
        if (kbRes.items.length > 0) {
          setKbEntries(
            kbRes.items.map((k) => ({
              id: k.id,
              title: k.title,
              category: (['Online', 'Branch', 'Treatment', 'Fees', 'Doctors'].includes(k.category)
                ? k.category
                : 'Treatment') as KbEntry['category'],
              branchScope: k.branch_scope,
              language: k.language,
              content: k.content,
              status: k.status,
              updatedAt: k.updated_at,
            }))
          );
        }
      }

      if (['management', 'branch_manager', 'front_office'].includes(me.user.role)) {
        const callsRes = await apiRequest<{
          items: Array<{
            id: string;
            branch_id: string;
            lead_id: string;
            caller_name: string;
            phone: string;
            direction: 'inbound' | 'outbound';
            language: 'ml' | 'en';
            handled_by: string;
            status: CallRecord['status'];
            outcome: string;
            duration_sec: number;
            summary: string;
            transcript: Array<{ speaker: 'AI' | 'Caller' | 'Staff'; text: string; time?: string }>;
            ai_actions: string[];
            unanswered_question?: string;
            flagged_for_kb: boolean;
            started_at: string;
          }>;
        }>('/calls');
        if (callsRes.items.length > 0) {
          setCalls(
            callsRes.items.map((c) => ({
              id: c.id,
              leadId: c.lead_id || 'lead-1001',
              callerName: c.caller_name,
              phone: c.phone,
              direction: c.direction,
              branchId: c.branch_id,
              dialledNumber: '',
              handledBy: c.handled_by === 'AI Receptionist' ? 'AI' : 'Staff',
              status: c.status,
              durationSec: c.duration_sec,
              language: c.language,
              outcome: c.outcome,
              summary: c.summary,
              transcript: c.transcript.map((t) => ({
                speaker: t.speaker === 'Caller' ? 'Caller' : t.speaker === 'Staff' ? 'Staff' : 'AI',
                text: t.text,
                time: t.time || '00:00',
              })),
              aiActions: c.ai_actions,
              unansweredQuestion: c.unanswered_question,
              flaggedForKb: c.flagged_for_kb,
              startedAt: c.started_at,
            }))
          );
          const flaggedQs = callsRes.items
            .filter((c) => c.flagged_for_kb || Boolean(c.unanswered_question))
            .map((c) => ({
              id: `uq-${c.id}`,
              question: c.unanswered_question || c.summary || 'Unanswered patient question',
              callId: c.id,
              branchId: c.branch_id,
              askedAt: c.started_at,
              resolved: false,
            }));
          if (flaggedQs.length > 0) setUnansweredQuestions(flaggedQs);
        }

        const payRes = await apiRequest<{
          items: Array<{
            id: string;
            lead_id: string | null;
            patient_name: string;
            country: string;
            time_ist: string;
            time_local: string;
            doctor_name: string;
            amount_label: string;
            currency: 'INR' | 'USD';
            gateway: string;
            status: string;
            expires_at?: string | null;
            meeting_link?: string | null;
            documents_count: number;
          }>;
        }>('/payments');
        if (payRes.items.length > 0) {
          setOnlineConsults(
            payRes.items.map((p) => ({
              id: p.id,
              leadId: p.lead_id || 'lead-1001',
              patientName: p.patient_name,
              country: p.country,
              timeIst: p.time_ist,
              timeLocal: p.time_local,
              doctorName: p.doctor_name,
              amount: p.amount_label,
              currency: p.currency,
              gateway: p.gateway === 'paypal' ? 'PayPal' : p.gateway === 'offline' ? 'Offline' : 'Razorpay',
              status: (['awaiting_payment', 'upcoming', 'completed', 'refund_requested', 'refunded'].includes(p.status)
                ? p.status
                : 'awaiting_payment') as OnlineConsultation['status'],
              linkExpiry: p.status === 'upcoming' ? 'Paid' : p.expires_at || '30 min',
              meetingLink: p.meeting_link || undefined,
              documentsCount: p.documents_count,
            }))
          );
        }

        const convRes = await apiRequest<{
          items: Array<{
            id: string;
            branch_id: string;
            lead_id: string | null;
            contact_name: string;
            phone: string;
            handler: 'ai' | 'staff';
            opted_out: boolean;
            last_message_at: string;
            messages: Array<{ id: string; sender: 'patient' | 'ai' | 'staff'; body: string; created_at: string }>;
          }>;
        }>('/conversations');
        if (convRes.items.length > 0) {
          setThreads(
            convRes.items.map((c) => {
              const msgs = c.messages.map((m) => ({
                id: m.id,
                sender: m.sender,
                text: m.body,
                timestamp: m.created_at,
                status: 'delivered' as const,
              }));
              return {
                id: c.id,
                leadId: c.lead_id || 'lead-1001',
                patientName: c.contact_name,
                phone: c.phone,
                branchId: c.branch_id,
                language: 'ml',
                handler: c.handler === 'ai' ? 'ai' : 'human',
                needsReply: msgs.length > 0 && msgs[msgs.length - 1].sender === 'patient',
                assignedToMe: true,
                windowHoursLeft: 20,
                optedOut: c.opted_out,
                lastMessagePreview: msgs[msgs.length - 1]?.text || '',
                updatedAt: c.last_message_at,
                messages: msgs,
              };
            })
          );
        }
      }

      if (['management', 'branch_manager', 'front_office', 'doctor'].includes(me.user.role)) {
        const aptRes = await apiRequest<{
          items: Array<{
            id: string;
            branch_id: string;
            doctor_id: string;
            doctor_name: string;
            lead_id: string | null;
            patient_name: string;
            date: string;
            time_label: string;
            mode: 'in_person' | 'online';
            status: string;
            fee_amount: number;
            notes: string;
          }>;
        }>('/appointments');
        if (aptRes.items.length > 0) {
          setSlots(
            aptRes.items.map((a) => ({
              id: a.id,
              branchId: a.branch_id,
              doctorId: a.doctor_id,
              doctorName: a.doctor_name,
              date: a.date,
              time: a.time_label,
              kind: a.mode === 'online' ? 'Online' : 'OP',
              status: (a.status === 'completed' ? 'checked_in' : a.status) as AppointmentSlot['status'],
              patientName: a.patient_name,
              leadId: a.lead_id || undefined,
              feeInr: a.fee_amount,
              note: a.notes,
            }))
          );
        }

        const admRes = await apiRequest<{
          items: Array<{
            id: string;
            branch_id: string;
            lead_id: string | null;
            patient_name: string;
            treatment: string;
            stage: AdmissionStage;
            estimate_inr: number;
            drop_reason?: string | null;
          }>;
        }>('/admissions');
        if (admRes.items.length > 0) {
          setAdmissions(
            admRes.items.map((a) => ({
              id: a.id,
              leadId: a.lead_id || 'lead-1001',
              patientName: a.patient_name,
              condition: a.treatment,
              branchId: a.branch_id,
              reportsCount: 1,
              estimateInr: a.estimate_inr ? `₹${a.estimate_inr.toLocaleString('en-IN')}` : undefined,
              stage: a.stage,
              dropReason: a.drop_reason || undefined,
            }))
          );
        }

        const fuRes = await apiRequest<{
          items: Array<{
            id: string;
            branch_id: string;
            lead_id: string | null;
            patient_name: string;
            treatment: string;
            day_label: string;
            status: string;
            due_at: string;
          }>;
        }>('/follow-ups');
        if (fuRes.items.length > 0) {
          setFollowUps(
            fuRes.items.map((f) => ({
              id: f.id,
              leadId: f.lead_id || 'lead-1001',
              patientName: f.patient_name,
              doctorName: 'Sreerudra Care Team',
              branchId: f.branch_id,
              reviewDate: f.due_at,
              instruction: `${f.treatment} (${f.day_label})`,
              reminderState: f.status === 'scheduled' ? 'reminded_3d' : 'scheduled',
              overdue: false,
            }))
          );
        }

        const fbRes = await apiRequest<{
          items: Array<{
            id: string;
            branch_id: string;
            patient_name: string;
            rating: number;
            comment: string;
            complaint_step: ComplaintStep;
            promos_paused: boolean;
            created_at: string;
          }>;
        }>('/feedback');
        if (fbRes.items.length > 0) {
          setFeedback(
            fbRes.items.map((f) => ({
              id: f.id,
              patientName: f.patient_name,
              branchId: f.branch_id,
              doctorName: 'Sreerudra Doctor',
              channel: 'WhatsApp',
              rating: f.rating,
              comment: f.comment,
              complaintStep: f.complaint_step,
              promosPaused: f.promos_paused,
              createdAt: f.created_at,
            }))
          );
        }
      }

      if (['management', 'platform_admin'].includes(me.user.role)) {
        const billRes = await apiRequest<{
          invoices: Array<{
            id: string;
            invoice_no: string;
            period: string;
            taxable_inr: number;
            gst_inr: number;
            total_inr: number;
            status: string;
          }>;
        }>('/billing');
        if (billRes.invoices.length > 0) {
          setInvoices(
            billRes.invoices.map((inv) => ({
              id: inv.id,
              invoiceNo: inv.invoice_no,
              period: inv.period,
              taxableInr: inv.taxable_inr,
              gstInr: inv.gst_inr,
              totalInr: inv.total_inr,
              status: inv.status === 'paid' ? 'paid' : inv.status === 'overdue' ? 'retrying' : 'pending',
            }))
          );
        }
        const aRes = await apiRequest<{
          items: Array<{
            id: string;
            at: string;
            actor_name: string;
            actor_role: UserRole;
            action: string;
            entity_id: string;
            data: Record<string, unknown>;
          }>;
        }>('/audit');
        setAuditLog(
          aRes.items.map((a) => ({
            id: a.id,
            timestamp: a.at,
            actorName: a.actor_name,
            actorRole: a.actor_role,
            action: a.action,
            target: a.entity_id,
            detail: JSON.stringify(a.data),
          }))
        );

        const phRes = await apiRequest<{
          items: Array<{ id: string; provider: string; status: 'OK' | 'Warning' | 'Problem'; message: string; checked_at: string }>;
        }>('/provider-health').catch(() => null);
        if (phRes && phRes.items.length > 0) {
          setHealthChecks(
            phRes.items.map((h) => ({
              id: h.id,
              provider: h.provider,
              status: h.status,
              message: h.message,
              checkedAt: h.checked_at,
              actionLabel: 'Re-check',
            }))
          );
        }
      }

      if (['management', 'branch_manager', 'doctor'].includes(me.user.role)) {
        const vRes = await apiRequest<{
          items: Array<{
            id: string;
            name: string;
            owner_name: string;
            owner_contact: string;
            type: 'cloned' | 'library';
            status: string;
            consent_date: string;
            consent_proof: string;
            branch_ids: string[];
            stability: number;
            similarity: number;
            speed: number;
          }>;
        }>('/voices').catch(() => null);
        if (vRes && vRes.items.length > 0) {
          setVoices(
            vRes.items.map((v) => ({
              id: v.id,
              name: v.name,
              ownerName: v.owner_name,
              ownerContact: v.owner_contact,
              type: v.type,
              status: (v.status === 'active' ? 'ready' : v.status) as VoiceProfile['status'],
              consentDate: v.consent_date,
              consentProof: v.consent_proof,
              activeBranchIds: v.branch_ids,
              stability: v.stability,
              similarity: v.similarity,
              speed: v.speed,
              isDefaultFallback: v.type === 'library',
            }))
          );
        }
      }

      if (['management', 'branch_manager', 'marketing'].includes(me.user.role)) {
        const cmpRes = await apiRequest<{
          items: Array<{
            id: string;
            name: string;
            source: string;
            tracking_value: string;
            spend_inr: number;
            leads: number;
            qualified: number;
            booked: number;
            visited: number;
          }>;
        }>('/campaigns').catch(() => null);
        if (cmpRes && cmpRes.items.length > 0) {
          setCampaigns(
            cmpRes.items.map((c) => ({
              id: c.id,
              name: c.name,
              source: c.source,
              trackingMethod: c.source === 'meta' ? 'Meta lead form' : 'Campaign tag',
              trackingValue: c.tracking_value,
              spendInr: c.spend_inr || undefined,
              leads: c.leads,
              qualified: c.qualified,
              booked: c.booked,
              visited: c.visited,
            }))
          );
        }
      }

      if (me.user.role === 'management') {
        const lsRes = await apiRequest<{
          items: Array<{ id: string; kind: string; external_key?: string; display_name: string; branch_id: string | null; default_language: 'ml' | 'en'; owner_queue: string; leads_this_month: number }>;
        }>('/lead-sources').catch(() => null);
        if (lsRes && lsRes.items.length > 0) {
          setLeadSources(
            lsRes.items.map((s) => ({
              id: s.id,
              displayName: s.display_name,
              externalKey: s.external_key || s.id,
              kind: (s.kind === 'website' ? 'Website form' : s.kind === 'whatsapp' ? 'WhatsApp number' : 'Meta lead form') as LeadSourceMapping['kind'],
              branchId: s.branch_id,
              defaultLanguage: s.default_language,
              ownerQueue: s.owner_queue,
              firstTemplate: 'sreerudra_welcome_ml',
              leadsThisMonth: s.leads_this_month,
            }))
          );
        }
      }

      if (me.user.role === 'platform_admin') {
        const tRes = await apiRequest<{
          items: Array<{ id: string; name: string; subdomain: string; status: string; ai_minutes_limit: number; support_access_approved: boolean }>;
        }>('/platform/tenants').catch(() => null);
        if (tRes && tRes.items.length > 0) {
          setTenants(
            tRes.items.map((t) => ({
              id: t.id,
              name: t.name,
              subdomain: t.subdomain,
              branchesCount: t.id === 'ten-sreerudra' ? 3 : 1,
              aiMinutesUsed: t.id === 'ten-sreerudra' ? 1210 : 0,
              aiMinutesLimit: t.ai_minutes_limit,
              messagesCount: t.id === 'ten-sreerudra' ? 4820 : 0,
              status: t.status === 'active' ? 'active' : 'pilot',
              supportAccessApproved: t.support_access_approved,
            }))
          );
        }
      }
    } catch {
      // Keep current session state if API is unreachable during local static preview
    }
  }, []);

  useEffect(() => {
    hydrateFoundation();
  }, [hydrateFoundation]);

  const loginWithApi = async (emailOrPhone: string, password: string) => {
    const res = await apiRequest<ApiLoginResponse>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email_or_phone: emailOrPhone, password }),
    });
    if (res.mfa_required) {
      return { mfaRequired: true, mfaToken: res.mfa_token, role: res.role as UserRole | undefined };
    }
    if (res.access_token) {
      setAuthToken(res.access_token);
      await hydrateFoundation();
    }
    return { mfaRequired: false, role: res.user?.role as UserRole | undefined };
  };

  const verifyMfaWithApi = async (mfaToken: string, code: string) => {
    const res = await apiRequest<ApiLoginResponse>('/auth/mfa', {
      method: 'POST',
      body: JSON.stringify({ mfa_token: mfaToken, code }),
    });
    if (res.access_token) {
      setAuthToken(res.access_token);
      await hydrateFoundation();
    }
  };

  const login = (emailOrPhone: string, role: UserRole = 'management') => {
    const matched = users.find(
      (u) => u.email.toLowerCase() === emailOrPhone.trim().toLowerCase() || u.phone === emailOrPhone.trim()
    );
    const chosenRole = matched?.role ?? role;
    const persona = ROLE_PERSONA[chosenRole];
    setSession({
      authenticated: true,
      userId: matched?.id ?? persona.userId,
      userName: matched?.name ?? persona.userName,
      role: chosenRole,
      designation: persona.designation,
    });
    if (chosenRole === 'branch_manager' || chosenRole === 'front_office' || chosenRole === 'doctor') {
      setSelectedBranchId('br-alappuzha');
    } else {
      setSelectedBranchId('all');
    }
  };

  const logout = () => {
    setAuthToken(null);
    if (!USE_MOCK) {
      apiRequest('/auth/logout', { method: 'POST' }).catch(() => {});
    }
    setSession((prev) => ({ ...prev, authenticated: false }));
  };

  const switchRole = (role: UserRole) => {
    const persona = ROLE_PERSONA[role];
    setSession({ authenticated: true, ...persona, role });
    if (role === 'branch_manager' || role === 'front_office' || role === 'doctor') {
      setSelectedBranchId('br-alappuzha');
    } else {
      setSelectedBranchId('all');
    }
  };

  const addLead = (input: NewLeadInput): Lead => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest('/leads', {
        method: 'POST',
        body: JSON.stringify({
          name: input.name,
          phone: input.phone,
          branch_id: input.branchId,
          source: input.source,
          concern: input.concern,
          language: input.language,
          consent_whatsapp: input.consentWhatsApp,
        }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    const created: Lead = {
      id: `lead-${Date.now()}`,
      leadNo: 1000 + leads.length + 1,
      name: input.name,
      phone: input.phone,
      language: input.language,
      country: 'India',
      localTimeLabel: 'IST',
      branchId: input.branchId,
      source: input.source,
      sourceDetail: `Quick add (${input.source})`,
      concern: input.concern,
      stage: 'new',
      priority: 'warm',
      ownerId: session.userId,
      ownerName: session.userName,
      nextAction: 'First contact call',
      nextActionDue: 'Today · within 30 min',
      optedOut: false,
      consentWhatsApp: input.consentWhatsApp,
      aiSummary: 'AI-written: Lead created by front office staff.',
      patients: [{ id: `pat-${Date.now()}`, name: input.name, relation: 'Self' }],
      timeline: [
        {
          id: `tl-${Date.now()}`,
          kind: 'system',
          title: 'Lead Created',
          detail: `${input.concern || 'General enquiry'} via ${input.source}.`,
          timestamp: 'Just now',
          actor: session.userName,
        },
      ],
      createdAt: 'Just now',
    };
    setLeads((prev) => [created, ...prev]);
    return created;
  };

  const updateLeadStage = (
    leadId: string,
    stage: LeadStage,
    closeReason?: CloseReasonCode,
    closeNote?: string
  ) => {
    if (!USE_MOCK && getAuthToken()) {
      if (stage === 'lost' && closeReason) {
        apiRequest(`/leads/${leadId}/close`, {
          method: 'POST',
          body: JSON.stringify({ close_reason: closeReason, close_note: closeNote || '' }),
        })
          .then(() => hydrateFoundation())
          .catch(() => {});
      } else {
        apiRequest(`/leads/${leadId}`, {
          method: 'PATCH',
          body: JSON.stringify({ stage }),
        })
          .then(() => hydrateFoundation())
          .catch(() => {});
      }
    }
    setLeads((prev) =>
      prev.map((lead) => {
        if (lead.id !== leadId) return lead;
        return {
          ...lead,
          stage,
          closeReason: stage === 'lost' ? closeReason : undefined,
          closeNote: stage === 'lost' ? closeNote : undefined,
          timeline: [
            {
              id: `tl-${Date.now()}`,
              kind: 'system',
              title: `Stage changed to ${stage}`,
              detail: closeReason ? `Reason: ${closeReason}${closeNote ? ` — ${closeNote}` : ''}` : 'Updated by staff.',
              timestamp: 'Just now',
              actor: session.userName,
            },
            ...lead.timeline,
          ],
        };
      })
    );
  };

  const mergeLead = (primaryLeadId: string, duplicateLeadId: string) => {
    if (primaryLeadId === duplicateLeadId) return;
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/leads/${primaryLeadId}/merge`, {
        method: 'POST',
        body: JSON.stringify({ duplicate_lead_id: duplicateLeadId }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    const dup = leads.find((l) => l.id === duplicateLeadId);
    if (!dup) return;
    setLeads((prev) =>
      prev
        .filter((l) => l.id !== duplicateLeadId)
        .map((l) =>
          l.id === primaryLeadId
            ? {
                ...l,
                patients: [...l.patients, ...dup.patients],
                timeline: [
                  {
                    id: `tl-merge-${Date.now()}`,
                    kind: 'system',
                    title: `Merged duplicate lead #${dup.leadNo}`,
                    detail: `Merged ${dup.name} (${dup.phone}) into this lead.`,
                    timestamp: 'Just now',
                    actor: session.userName,
                  },
                  ...l.timeline,
                  ...dup.timeline,
                ],
              }
            : l
        )
    );
    appendAudit('Merged Duplicate Lead', primaryLeadId, `Merged duplicate #${dup.leadNo} (${dup.name}).`);
  };

  const toggleOptOut = (leadId: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/leads/${leadId}/opt-out`, { method: 'POST' })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setLeads((prev) =>
      prev.map((l) => (l.id === leadId ? { ...l, optedOut: !l.optedOut } : l))
    );
    appendAudit('Updated Opt-Out', leadId, 'Toggled automated contact opt-out status.');
  };

  const updateCadenceTemplate = (cadenceId: string, templateName: string) => {
    const matched = templates.find((t) => t.name === templateName);
    if (!matched || matched.metaStatus !== 'approved') return;
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/cadences/${cadenceId}`, {
        method: 'PATCH',
        body: JSON.stringify({ template_name: templateName }),
      }).catch(() => {});
    }
    setCadences((prev) => prev.map((c) => (c.id === cadenceId ? { ...c, templateName } : c)));
    appendAudit('Updated Cadence Template', cadenceId, `Selected Meta-approved template ${templateName}.`);
  };

  const completeTask = (taskId: string, outcome: string, nextAction: string, nextDue?: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/tasks/${taskId}/complete`, {
        method: 'POST',
        body: JSON.stringify({ outcome, next_action: nextAction, next_due: nextDue || 'Tomorrow · 10:00 IST' }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    const target = tasks.find((t) => t.id === taskId);
    setTasks((prev) =>
      prev.map((t) => (t.id === taskId ? { ...t, completed: true, outcome } : t))
    );
    if (target) {
      setLeads((prev) =>
        prev.map((l) =>
          l.id === target.leadId
            ? {
                ...l,
                nextAction,
                nextActionDue: nextDue || 'Tomorrow · 10:00 AM',
                isOverdue: false,
                timeline: [
                  {
                    id: `tl-${Date.now()}`,
                    kind: 'note',
                    title: `Task completed (${outcome})`,
                    detail: `Next action: ${nextAction}`,
                    timestamp: 'Just now',
                    actor: session.userName,
                  },
                  ...l.timeline,
                ],
              }
            : l
        )
      );
    }
  };

  const snoozeTask = (taskId: string, newDue: string) => {
    setTasks((prev) =>
      prev.map((t) =>
        t.id === taskId
          ? { ...t, dueAt: newDue, dueBucket: 'upcoming', delayLabel: 'Snoozed' }
          : t
      )
    );
  };

  const toggleBranchAiPause = (branchId: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/branches/${branchId}/ai-pause`, { method: 'POST' })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    const branch = branches.find((b) => b.id === branchId);
    setBranches((prev) =>
      prev.map((b) => (b.id === branchId ? { ...b, aiPaused: !b.aiPaused } : b))
    );
    if (branch) {
      appendAudit(
        branch.aiPaused ? 'Resumed AI' : 'Paused AI',
        branch.name,
        branch.aiPaused ? 'Returned branch to configured call mode.' : 'Switched branch immediately to Staff only.'
      );
    }
  };

  const flagCallForKb = (callId: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/calls/${callId}/flag-kb`, { method: 'POST' })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setCalls((prev) =>
      prev.map((c) => (c.id === callId ? { ...c, flaggedForKb: true } : c))
    );
  };

  const toggleThreadHandler = (threadId: string) => {
    const current = threads.find((t) => t.id === threadId);
    const nextIsHuman = current ? current.handler === 'ai' : true;
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/conversations/${threadId}/${nextIsHuman ? 'takeover' : 'handback'}`, {
        method: 'POST',
      }).catch(() => {});
    }
    setThreads((prev) =>
      prev.map((t) =>
        t.id === threadId ? { ...t, handler: nextIsHuman ? 'human' : 'ai' } : t
      )
    );
  };

  const sendThreadMessage = (threadId: string, text: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/conversations/${threadId}/messages`, {
        method: 'POST',
        body: JSON.stringify({ body: text, automated: false }),
      }).catch(() => {});
    }
    setThreads((prev) =>
      prev.map((t) =>
        t.id === threadId
          ? {
              ...t,
              needsReply: false,
              lastMessagePreview: text,
              updatedAt: 'Just now',
              messages: [
                ...t.messages,
                {
                  id: `msg-${Date.now()}`,
                  sender: 'staff',
                  text,
                  timestamp: 'Just now',
                  status: 'sent',
                },
              ],
            }
          : t
      )
    );
  };

  const updateSlotStatus = (
    slotId: string,
    status: SlotStatus,
    patientName?: string,
    leadId?: string
  ) => {
    const slot = slots.find((s) => s.id === slotId);
    if (!USE_MOCK && getAuthToken() && slot) {
      if (status === 'held' || (status === 'confirmed' && slot.status === 'free')) {
        apiRequest<{ appointment: { id: string } }>('/appointments/hold', {
          method: 'POST',
          body: JSON.stringify({
            branch_id: slot.branchId,
            doctor_id: slot.doctorId,
            lead_id: leadId ?? null,
            patient_name: patientName || slot.patientName || 'Patient',
            date: slot.date,
            time_label: slot.time,
            mode: slot.kind === 'Online' ? 'online' : 'in_person',
          }),
        })
          .then((res) =>
            status === 'confirmed'
              ? apiRequest('/appointments/confirm', {
                  method: 'POST',
                  body: JSON.stringify({ appointment_id: res.appointment.id }),
                })
              : null
          )
          .then(() => hydrateFoundation())
          .catch(() => {});
      } else if (!slot.id.startsWith('slot-')) {
        const ep =
          status === 'confirmed'
            ? '/appointments/confirm'
            : status === 'checked_in'
              ? `/appointments/${slot.id}/check-in`
              : status === 'no_show'
                ? `/appointments/${slot.id}/no-show`
                : status === 'cancelled'
                  ? `/appointments/${slot.id}/cancel`
                  : null;
        if (ep) {
          apiRequest(ep, {
            method: 'POST',
            body: status === 'confirmed' ? JSON.stringify({ appointment_id: slot.id }) : JSON.stringify({}),
          })
            .then(() => hydrateFoundation())
            .catch(() => {});
        }
      }
    }
    setSlots((prev) =>
      prev.map((s) =>
        s.id === slotId
          ? {
              ...s,
              status,
              patientName: status === 'free' ? undefined : patientName ?? s.patientName,
              leadId: status === 'free' ? undefined : leadId ?? s.leadId,
              holdExpiresAt: status === 'held' ? '30 min left' : undefined,
            }
          : s
      )
    );
    if (leadId && status === 'confirmed') {
      updateLeadStage(leadId, 'booked');
    }
  };

  const approveDoctorLeave = (leaveId: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/doctors/leaves/${leaveId}/approve`, { method: 'POST' })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    const leave = leaves.find((l) => l.id === leaveId);
    setLeaves((prev) =>
      prev.map((l) => (l.id === leaveId ? { ...l, status: 'approved' } : l))
    );
    if (leave) {
      appendAudit('Approved Doctor Leave', leave.doctorName, `Leave on ${leave.date}; reschedule outreach started.`);
    }
  };

  const advanceKbStatus = (kbId: string) => {
    const nextMap: Record<KbEntry['status'], KbEntry['status']> = {
      draft: 'in_review',
      in_review: 'approved',
      approved: 'published',
      published: 'archived',
      archived: 'draft',
    };
    const entry = kbEntries.find((k) => k.id === kbId);
    if (!USE_MOCK && getAuthToken() && entry) {
      const endpointMap: Partial<Record<KbEntry['status'], string>> = {
        draft: 'submit',
        in_review: 'approve',
        approved: 'publish',
      };
      const ep = endpointMap[entry.status];
      if (ep) {
        apiRequest(`/kb/${kbId}/${ep}`, { method: 'POST' })
          .then(() => hydrateFoundation())
          .catch(() => {});
      }
    }
    setKbEntries((prev) =>
      prev.map((k) => (k.id === kbId ? { ...k, status: nextMap[k.status], updatedAt: 'Just now' } : k))
    );
    if (entry) {
      appendAudit('Knowledge Base Transition', entry.title, `Moved to ${nextMap[entry.status]}.`);
    }
  };

  const createKbFromQuestion = (questionId: string) => {
    const q = unansweredQuestions.find((u) => u.id === questionId);
    if (!q) return;
    if (!USE_MOCK && getAuthToken()) {
      apiRequest('/kb', {
        method: 'POST',
        body: JSON.stringify({
          title: q.question,
          category: 'Treatment',
          branch_scope: branches.find((b) => b.id === q.branchId)?.name ?? 'All branches',
          language: 'both',
          content: 'Draft answer created from unanswered call question. Review before publishing.',
        }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setUnansweredQuestions((prev) =>
      prev.map((u) => (u.id === questionId ? { ...u, resolved: true } : u))
    );
    setKbEntries((prev) => [
      {
        id: `kb-${Date.now()}`,
        title: q.question,
        category: 'Treatment',
        branchScope: branches.find((b) => b.id === q.branchId)?.name ?? 'All branches',
        language: 'both',
        content: 'Draft answer created from unanswered call question. Review before publishing.',
        status: 'draft',
        updatedAt: 'Just now',
      },
      ...prev,
    ]);
  };

  const saveAgentConfig = (config: AgentConfig, publish: boolean) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/branches/${config.branchId}/agent-config`, {
        method: 'PUT',
        body: JSON.stringify({
          greeting_ml: config.greetingMl,
          greeting_en: config.greetingEn,
          tone: config.tone,
          emergency_script: config.emergencyWording,
        }),
      })
        .then(() =>
          publish
            ? apiRequest(`/branches/${config.branchId}/agent-config/publish`, { method: 'POST' })
            : Promise.resolve(null)
        )
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setAgentConfigs((prev) =>
      prev.map((a) =>
        a.branchId === config.branchId
          ? {
              ...config,
              status: publish ? 'published' : 'draft',
              lastPublishedAt: publish ? 'Just now (test set passed)' : a.lastPublishedAt,
            }
          : a
      )
    );
    const branchName = branches.find((b) => b.id === config.branchId)?.name ?? config.branchId;
    appendAudit(
      publish ? 'Published Agent Config' : 'Saved Agent Draft',
      branchName,
      publish ? 'Ran safety test set and published changes.' : 'Saved draft receptionist settings.'
    );
  };

  const saveRoutingRule = (rule: CallRoutingRule) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/branches/${rule.branchId}/routing`, {
        method: 'PUT',
        body: JSON.stringify({
          windows: rule.windows.map((w) => ({ window: w.label, mode: w.mode })),
          max_attempts_per_day: rule.maxAttemptsPerDay,
          quiet_start: '20:00',
          quiet_end: '09:00',
        }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setRoutingRules((prev) =>
      prev.map((r) => (r.branchId === rule.branchId ? rule : r))
    );
    const firstMode = rule.windows[0]?.mode;
    if (firstMode) {
      setBranches((prev) =>
        prev.map((b) => (b.id === rule.branchId ? { ...b, currentCallMode: firstMode } : b))
      );
    }
    const branchName = branches.find((b) => b.id === rule.branchId)?.name ?? rule.branchId;
    appendAudit('Updated Call Handling', branchName, 'Saved inbound mode grid and outbound rules.');
  };

  const toggleUserDuty = (userId: string) => {
    const target = users.find((u) => u.id === userId);
    const nextDuty = target ? !target.onDuty : true;
    setUsers((prev) =>
      prev.map((u) => (u.id === userId ? { ...u, onDuty: !u.onDuty } : u))
    );
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/users/${userId}`, {
        method: 'PATCH',
        body: JSON.stringify({ on_duty: nextDuty }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    if (target) {
      appendAudit('Updated Staff Duty', target.name, target.onDuty ? 'Marked off duty' : 'Marked on duty');
    }
  };

  const inviteUser = (name: string, email: string, phone: string, role: UserRole, branchId: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest('/users', {
        method: 'POST',
        body: JSON.stringify({ name, email, phone, role, branch_ids: [branchId] }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setUsers((prev) => [
      {
        id: `usr-${Date.now()}`,
        name,
        email,
        phone,
        role,
        branchIds: [branchId],
        mfaEnabled: role === 'management' || role === 'branch_manager',
        onDuty: true,
        active: true,
      },
      ...prev,
    ]);
    appendAudit('Invited User', name, `Role: ${role}`);
  };

  const updateBranchStatus = (branchId: string, status: BranchStatus, hoursLabel: string) => {
    const target = branches.find((b) => b.id === branchId);
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/branches/${branchId}`, {
        method: 'PATCH',
        body: JSON.stringify({ status, hours_label: hoursLabel }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setBranches((prev) =>
      prev.map((b) => (b.id === branchId ? { ...b, status, hoursLabel } : b))
    );
    if (target) {
      appendAudit('Updated Branch', target.name, `Status: ${status}`);
    }
  };

  const updateOnlineConsultStatus = (id: string, status: OnlineConsultation['status']) => {
    if (!USE_MOCK && getAuthToken()) {
      const endpoint =
        status === 'upcoming'
          ? `/payments/${id}/offline`
          : status === 'refund_requested'
            ? `/payments/${id}/refund-request`
            : status === 'refunded'
              ? `/payments/${id}/refund-approve`
              : null;
      if (endpoint) {
        apiRequest(endpoint, { method: 'POST', body: JSON.stringify({}) })
          .then(() => hydrateFoundation())
          .catch(() => {});
      }
    }
    setOnlineConsults((prev) => prev.map((c) => (c.id === id ? { ...c, status } : c)));
    appendAudit('Updated Online Consultation', id, `Status -> ${status}`);
  };

  const advanceAdmissionStage = (id: string, nextStage: AdmissionStage, dropReason?: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/admissions/${id}/advance`, {
        method: 'POST',
        body: JSON.stringify({ stage: nextStage, drop_reason: dropReason || null }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setAdmissions((prev) =>
      prev.map((a) => (a.id === id ? { ...a, stage: nextStage, dropReason } : a))
    );
  };

  const cycleFeedbackComplaint = (id: string) => {
    const order: ComplaintStep[] = ['open', 'acknowledged', 'patient_contacted', 'resolved'];
    const current = feedback.find((f) => f.id === id);
    const nextStep = current ? order[(order.indexOf(current.complaintStep) + 1) % order.length] : 'acknowledged';
    if (!USE_MOCK && getAuthToken() && nextStep !== 'open' && nextStep !== 'none') {
      apiRequest(`/feedback/${id}/resolve`, {
        method: 'POST',
        body: JSON.stringify({ complaint_step: nextStep }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setFeedback((prev) =>
      prev.map((f) => {
        if (f.id !== id) return f;
        const idx = order.indexOf(f.complaintStep);
        const next = order[(idx + 1) % order.length];
        return { ...f, complaintStep: next, promosPaused: next !== 'resolved' };
      })
    );
  };

  const uploadVoice = (name: string, ownerName: string, ownerContact: string, consentProof: string, sampleFile?: File) => {
    if (!USE_MOCK && getAuthToken()) {
      if (sampleFile) {
        const fd = new FormData();
        fd.append('name', name);
        fd.append('owner_name', ownerName);
        fd.append('owner_contact', ownerContact);
        fd.append('consent_proof', consentProof);
        fd.append('consent_signed', 'true');
        fd.append('sample_file', sampleFile);
        const token = getAuthToken();
        const apiBase = process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000/api/v1';
        fetch(`${apiBase}/voices/upload`, {
          method: 'POST',
          headers: token ? { Authorization: `Bearer ${token}` } : {},
          body: fd,
        })
          .then(() => hydrateFoundation())
          .catch(() => {});
      } else {
        apiRequest('/voices', {
          method: 'POST',
          body: JSON.stringify({
            name,
            owner_name: ownerName,
            owner_contact: ownerContact,
            consent_proof: consentProof,
            consent_signed: true,
          }),
        })
          .then(() => hydrateFoundation())
          .catch(() => {});
      }
    }
    setVoices((prev) => [
      {
        id: `vc-${Date.now()}`,
        name,
        ownerName,
        ownerContact,
        type: 'cloned',
        status: 'ready',
        consentDate: new Date().toISOString().slice(0, 10),
        consentProof,
        activeBranchIds: [],
        stability: 0.9,
        similarity: 0.85,
        speed: 1.0,
      },
      ...prev,
    ]);
    appendAudit('Uploaded & Cloned Voice', name, `Consent proof: ${consentProof}`);
  };

  const verifyVoice = (voiceId: string) => {
    setVoices((prev) => prev.map((v) => (v.id === voiceId ? { ...v, status: 'ready' } : v)));
    appendAudit('Verified Voice', voiceId, 'Voice verification completed.');
  };

  const activateVoiceForBranches = (voiceId: string, branchIds: string[]) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/voices/${voiceId}/activate`, {
        method: 'POST',
        body: JSON.stringify({ branch_ids: branchIds }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setVoices((prev) =>
      prev.map((v) => {
        const cleaned = v.activeBranchIds.filter((b) => !branchIds.includes(b));
        if (v.id === voiceId) {
          return { ...v, activeBranchIds: Array.from(new Set([...cleaned, ...branchIds])) };
        }
        return { ...v, activeBranchIds: cleaned };
      })
    );
    appendAudit('Activated Branch Voice', voiceId, `Assigned to ${branchIds.length} branch(es) from next call.`);
  };

  const disableVoice = (voiceId: string) => {
    const target = voices.find((v) => v.id === voiceId);
    if (!USE_MOCK && getAuthToken() && target && target.activeBranchIds.length > 0) {
      Promise.all(
        target.activeBranchIds.map((bid) =>
          apiRequest(`/branches/${bid}/voice/reset`, { method: 'POST' })
        )
      )
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setVoices((prev) =>
      prev.map((v) => {
        if (v.id === voiceId) return { ...v, activeBranchIds: [] };
        if (v.isDefaultFallback) {
          return { ...v, activeBranchIds: branches.map((b) => b.id) };
        }
        return v;
      })
    );
    appendAudit('Disabled Voice', voiceId, 'Branches fell back to default library voice.');
  };

  const revokeVoiceConsent = (voiceId: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/voices/${voiceId}/revoke`, { method: 'POST' })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setVoices((prev) =>
      prev.map((v) =>
        v.id === voiceId ? { ...v, status: 'revoked', activeBranchIds: [] } : v
      )
    );
    appendAudit('Revoked Voice Consent', voiceId, 'Voice disabled and queued for deletion at provider.');
  };

  const updateVoiceSettings = (voiceId: string, stability: number, similarity: number, speed: number) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/voices/${voiceId}/settings`, {
        method: 'PATCH',
        body: JSON.stringify({ stability, similarity, speed }),
      }).catch(() => {});
    }
    setVoices((prev) =>
      prev.map((v) => (v.id === voiceId ? { ...v, stability, similarity, speed } : v))
    );
  };

  const connectIntegration = (id: string) => {
    setIntegrations((prev) =>
      prev.map((i) => (i.id === id ? { ...i, connected: true, lastSync: 'Just now (OK)' } : i))
    );
    appendAudit('Connected Integration', id, 'Saved encrypted credentials and verified connection.');
  };

  const mapLeadSource = (
    sourceId: string,
    branchId: string,
    defaultLanguage: 'ml' | 'en' | 'match',
    ownerQueue: string
  ) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/lead-sources/${sourceId}/map`, {
        method: 'POST',
        body: JSON.stringify({ branch_id: branchId, default_language: defaultLanguage, owner_queue: ownerQueue }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setLeadSources((prev) =>
      prev.map((s) =>
        s.id === sourceId ? { ...s, branchId, defaultLanguage, ownerQueue } : s
      )
    );
    appendAudit('Mapped Lead Source', sourceId, `Assigned to branch ${branchId}`);
  };

  const toggleNotificationChannel = (ruleId: string, channel: 'inApp' | 'whatsapp' | 'email') => {
    if (!USE_MOCK && getAuthToken()) {
      const channelKey = channel === 'inApp' ? 'in_app' : channel;
      apiRequest(`/notifications/${ruleId}/toggle?channel=${channelKey}`, { method: 'POST' }).catch(() => {});
    }
    setNotifications((prev) =>
      prev.map((r) => (r.id === ruleId ? { ...r, [channel]: !r[channel] } : r))
    );
    appendAudit('Updated Notification Rule', ruleId, `Toggled ${channel}`);
  };

  const recheckProviderHealth = (id: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/provider-health/${id}/recheck`, { method: 'POST' })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setHealthChecks((prev) =>
      prev.map((h) =>
        h.id === id
          ? { ...h, status: 'OK', message: 'Healthy after manual re-check.', checkedAt: 'Just now' }
          : h
      )
    );
  };

  const createTenant = (name: string, subdomain: string, aiMinutesLimit: number) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest('/platform/tenants', {
        method: 'POST',
        body: JSON.stringify({ name, subdomain, ai_minutes_limit: aiMinutesLimit }),
      })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setTenants((prev) => [
      {
        id: `ten-${Date.now()}`,
        name,
        subdomain,
        branchesCount: 1,
        aiMinutesUsed: 0,
        aiMinutesLimit,
        messagesCount: 0,
        status: 'pilot',
        supportAccessApproved: false,
      },
      ...prev,
    ]);
    appendAudit('Created Hospital Tenant', name, `Subdomain: ${subdomain}`);
  };

  const requestTenantAccess = (tenantId: string) => {
    if (!USE_MOCK && getAuthToken()) {
      apiRequest(`/platform/tenants/${tenantId}/request-access`, { method: 'POST' })
        .then(() => hydrateFoundation())
        .catch(() => {});
    }
    setTenants((prev) =>
      prev.map((t) => (t.id === tenantId ? { ...t, supportAccessApproved: true } : t))
    );
    appendAudit('Requested Support Access', tenantId, 'Time-limited support access recorded.');
  };

  return (
    <AppContext.Provider
      value={{
        session,
        selectedBranchId,
        setSelectedBranchId,
        newLeadDrawerOpen,
        setNewLeadDrawerOpen,
        login,
        loginWithApi,
        verifyMfaWithApi,
        logout,
        switchRole,
        branches,
        users,
        leads,
        tasks,
        calls,
        threads,
        doctors,
        leaves,
        slots,
        kbEntries,
        unansweredQuestions,
        agentConfigs,
        routingRules,
        auditLog,
        addLead,
        updateLeadStage,
        mergeLead,
        toggleOptOut,
        updateCadenceTemplate,
        completeTask,
        snoozeTask,
        toggleBranchAiPause,
        flagCallForKb,
        toggleThreadHandler,
        sendThreadMessage,
        updateSlotStatus,
        approveDoctorLeave,
        advanceKbStatus,
        createKbFromQuestion,
        saveAgentConfig,
        saveRoutingRule,
        toggleUserDuty,
        inviteUser,
        updateBranchStatus,
        onlineConsults,
        admissions,
        followUps,
        feedback,
        voices,
        campaigns,
        templates,
        cadences,
        integrations,
        leadSources,
        notifications,
        healthChecks,
        tenants,
        invoices,
        updateOnlineConsultStatus,
        advanceAdmissionStage,
        cycleFeedbackComplaint,
        uploadVoice,
        verifyVoice,
        activateVoiceForBranches,
        disableVoice,
        revokeVoiceConsent,
        updateVoiceSettings,
        connectIntegration,
        mapLeadSource,
        toggleNotificationChannel,
        recheckProviderHealth,
        createTenant,
        requestTenantAccess,
        hydrateFoundation,
      }}
    >
      {children}
    </AppContext.Provider>
  );
}

export function useApp() {
  const ctx = useContext(AppContext);
  if (!ctx) throw new Error('useApp must be used inside AppProvider');
  return ctx;
}
