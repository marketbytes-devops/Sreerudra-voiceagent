export type UserRole =
  | 'management'
  | 'branch_manager'
  | 'front_office'
  | 'doctor'
  | 'marketing'
  | 'platform_admin';

export type BranchStatus = 'open' | 'opening_soon' | 'closed';

export interface Branch {
  id: string;
  name: string;
  address: string;
  timezone: string;
  status: BranchStatus;
  opensOn?: string;
  hoursLabel: string;
  frontDeskPhone: string;
  emergencyPhone: string;
  aiPaused: boolean;
  currentCallMode: CallMode;
}

export type CallMode =
  | 'AI first'
  | 'Staff first, AI backup'
  | 'After hours only'
  | 'Staff only';

export type LeadStage =
  | 'new'
  | 'contacting'
  | 'qualified'
  | 'booked'
  | 'visited'
  | 'follow_up'
  | 'nurture'
  | 'won'
  | 'lost';

export type LeadPriority = 'hot' | 'warm' | 'cold';

export type LeadSourceType =
  | 'meta'
  | 'website'
  | 'whatsapp'
  | 'call'
  | 'walk_in'
  | 'referral'
  | 'import'
  | 'other';

export type CloseReasonCode =
  | 'UNREACHABLE'
  | 'NOT_INTERESTED'
  | 'COST'
  | 'DISTANCE'
  | 'OTHER_PROVIDER'
  | 'POSTPONED'
  | 'TIMING'
  | 'DOCTOR_UNAVAILABLE'
  | 'NOT_SUITABLE'
  | 'NO_RESPONSE_AFTER_NO_SHOW'
  | 'WRONG_OR_SPAM'
  | 'OTHER';

export interface TimelineEvent {
  id: string;
  kind: 'call' | 'whatsapp' | 'appointment' | 'payment' | 'note' | 'system';
  title: string;
  detail: string;
  timestamp: string;
  actor: string;
  callId?: string;
}

export interface PatientProfile {
  id: string;
  name: string;
  relation: string;
  dob?: string;
}

export interface Lead {
  id: string;
  leadNo: number;
  name: string;
  phone: string;
  email?: string;
  language: 'ml' | 'en';
  country: string;
  localTimeLabel: string;
  branchId: string;
  source: LeadSourceType;
  sourceDetail: string;
  concern: string;
  stage: LeadStage;
  priority: LeadPriority;
  ownerId: string;
  ownerName: string;
  nextAction: string;
  nextActionDue: string;
  responseDelayLabel?: string;
  isOverdue?: boolean;
  optedOut: boolean;
  consentWhatsApp: boolean;
  closeReason?: CloseReasonCode;
  closeNote?: string;
  aiSummary: string;
  patients: PatientProfile[];
  timeline: TimelineEvent[];
  createdAt: string;
}

export type TaskType =
  | 'first_contact'
  | 'follow_up'
  | 'callback'
  | 'no_show'
  | 'complaint'
  | 'payment_pending'
  | 'report_review'
  | 'reschedule';

export interface StaffTask {
  id: string;
  leadId: string;
  leadName: string;
  phone: string;
  branchId: string;
  type: TaskType;
  reason: string;
  dueAt: string;
  dueBucket: 'overdue' | 'today' | 'upcoming';
  delayLabel: string;
  lastNote: string;
  ownerId: string;
  completed: boolean;
  outcome?: string;
}

export interface CallRecord {
  id: string;
  leadId: string;
  callerName: string;
  phone: string;
  direction: 'inbound' | 'outbound';
  branchId: string;
  dialledNumber: string;
  handledBy: 'AI' | 'Staff' | 'AI -> Staff';
  status: 'answered' | 'missed' | 'transferred' | 'failed' | 'live';
  durationSec: number;
  language: 'ml' | 'en';
  outcome: string;
  summary: string;
  transcript: { speaker: 'AI' | 'Caller' | 'Staff'; text: string; time: string }[];
  aiActions: string[];
  unansweredQuestion?: string;
  flaggedForKb?: boolean;
  startedAt: string;
}

export interface ChatMessage {
  id: string;
  sender: 'patient' | 'ai' | 'staff';
  text: string;
  timestamp: string;
  status?: 'sent' | 'delivered' | 'read' | 'failed';
  failReason?: string;
}

export interface ConversationThread {
  id: string;
  leadId: string;
  patientName: string;
  phone: string;
  branchId: string;
  language: 'ml' | 'en';
  handler: 'ai' | 'human';
  needsReply: boolean;
  assignedToMe: boolean;
  windowHoursLeft: number;
  optedOut: boolean;
  lastMessagePreview: string;
  updatedAt: string;
  messages: ChatMessage[];
}

export interface DoctorSchedule {
  id: string;
  doctorId: string;
  branchId: string;
  days: string;
  startTime: string;
  endTime: string;
  slotMinutes: number;
  capacity: number;
  kind: 'OP' | 'Online' | 'OP & Online';
}

export interface DoctorLeave {
  id: string;
  doctorId: string;
  doctorName: string;
  branchId: string;
  date: string;
  reason: string;
  status: 'pending' | 'approved';
  affectedPatients: string[];
}

export interface Doctor {
  id: string;
  name: string;
  specialty: string;
  branchId: string;
  opFeeInr: number;
  onlineFeeInr: number;
  onlineFeeUsd: number;
  active: boolean;
  schedules: DoctorSchedule[];
}

export type SlotStatus =
  | 'free'
  | 'held'
  | 'confirmed'
  | 'checked_in'
  | 'no_show'
  | 'cancelled'
  | 'on_leave';

export interface AppointmentSlot {
  id: string;
  branchId: string;
  doctorId: string;
  doctorName: string;
  date: string;
  time: string;
  kind: 'OP' | 'Online' | 'IP review';
  status: SlotStatus;
  patientName?: string;
  leadId?: string;
  holdExpiresAt?: string;
  feeInr: number;
  note?: string;
}

export interface KbEntry {
  id: string;
  title: string;
  category: 'Branch' | 'Treatment' | 'Fees' | 'Doctors' | 'Online';
  branchScope: string;
  language: 'ml' | 'en' | 'both';
  content: string;
  status: 'draft' | 'in_review' | 'approved' | 'published' | 'archived';
  updatedAt: string;
}

export interface UnansweredQuestion {
  id: string;
  question: string;
  callId: string;
  branchId: string;
  askedAt: string;
  resolved: boolean;
}

export interface AgentConfig {
  branchId: string;
  assistantName: string;
  greetingMl: string;
  greetingEn: string;
  tone: 'Calm & Empathetic' | 'Warm & Formal';
  languages: ('ml' | 'en')[];
  emergencyWording: string;
  maxCallMinutes: number;
  transferTarget: string;
  status: 'draft' | 'published';
  lastPublishedAt: string;
}

export interface CallRoutingRule {
  branchId: string;
  windows: { label: string; mode: CallMode }[];
  ringSeconds: number;
  outboundFirstContact: 'AI' | 'Staff' | 'AI, then staff';
  outboundFollowUp: 'AI' | 'Staff' | 'AI, then staff';
  outboundReminder: 'AI' | 'Staff';
  outboundFeedback: 'AI' | 'Staff';
  callingWindow: string;
  maxAttemptsPerDay: number;
}

export interface StaffUser {
  id: string;
  name: string;
  email: string;
  phone: string;
  role: UserRole;
  branchIds: string[];
  mfaEnabled: boolean;
  onDuty: boolean;
  active: boolean;
}

export interface AuditLogEntry {
  id: string;
  timestamp: string;
  actorName: string;
  actorRole: UserRole;
  action: string;
  target: string;
  detail: string;
}

export interface OnlineConsultation {
  id: string;
  leadId: string;
  patientName: string;
  country: string;
  timeIst: string;
  timeLocal: string;
  doctorName: string;
  amount: string;
  currency: 'INR' | 'USD';
  gateway: 'Razorpay' | 'PayPal' | 'Offline';
  status: 'awaiting_payment' | 'upcoming' | 'completed' | 'refund_requested' | 'refunded';
  linkExpiry: string;
  meetingLink?: string;
  documentsCount: number;
}

export type AdmissionStage =
  | 'enquiry'
  | 'doctor_review'
  | 'estimate_shared'
  | 'date_fixed'
  | 'admitted'
  | 'dropped';

export interface AdmissionEnquiry {
  id: string;
  leadId: string;
  patientName: string;
  condition: string;
  branchId: string;
  reportsCount: number;
  estimateInr?: string;
  plannedDate?: string;
  suitability?: string;
  stage: AdmissionStage;
  dropReason?: string;
}

export interface TreatmentFollowUp {
  id: string;
  leadId: string;
  patientName: string;
  doctorName: string;
  branchId: string;
  reviewDate: string;
  instruction: string;
  reminderState: 'scheduled' | 'reminded_3d' | 'overdue' | 'booked';
  overdue: boolean;
}

export type ComplaintStep = 'none' | 'open' | 'acknowledged' | 'patient_contacted' | 'resolved';

export interface FeedbackRecord {
  id: string;
  patientName: string;
  branchId: string;
  doctorName: string;
  channel: 'WhatsApp' | 'AI call';
  rating: number;
  comment: string;
  complaintStep: ComplaintStep;
  promosPaused: boolean;
  createdAt: string;
}

export type VoiceStatus = 'cloning' | 'needs_verification' | 'ready' | 'failed' | 'revoked';

export interface VoiceProfile {
  id: string;
  name: string;
  ownerName: string;
  ownerContact: string;
  type: 'cloned' | 'library';
  isDefaultFallback?: boolean;
  status: VoiceStatus;
  consentDate: string;
  consentProof: string;
  activeBranchIds: string[];
  stability: number;
  similarity: number;
  speed: number;
}

export interface CampaignRow {
  id: string;
  name: string;
  source: string;
  trackingMethod: string;
  trackingValue: string;
  spendInr?: number;
  leads: number;
  qualified: number;
  booked: number;
  visited: number;
}

export interface MessageTemplate {
  id: string;
  name: string;
  category: 'Utility' | 'Marketing' | 'Authentication';
  metaStatus: 'approved' | 'pending' | 'rejected';
  bodyEn: string;
  bodyMl: string;
}

export interface CadenceStep {
  id: string;
  source: string;
  stage: string;
  dayLabel: string;
  channel: 'WhatsApp' | 'AI call' | 'WhatsApp + AI call';
  templateName: string;
}

export interface IntegrationItem {
  id: string;
  name: string;
  category: string;
  connected: boolean;
  lastSync: string;
  webhookPath: string;
  fields: { key: string; label: string; secret?: boolean; placeholder: string }[];
  steps: string[];
}

export interface LeadSourceMapping {
  id: string;
  kind: 'Meta lead form' | 'Website form' | 'WhatsApp number' | 'Tracking number';
  displayName: string;
  externalKey: string;
  branchId: string | null;
  defaultLanguage: 'ml' | 'en' | 'match';
  ownerQueue: string;
  firstTemplate: string;
  leadsThisMonth: number;
}

export interface NotificationRule {
  id: string;
  event: string;
  inApp: boolean;
  whatsapp: boolean;
  email: boolean;
}

export interface ProviderHealthCheck {
  id: string;
  provider: string;
  status: 'OK' | 'Warning' | 'Problem';
  message: string;
  checkedAt: string;
  actionLabel: 'Re-check' | 'Open templates' | 'Reconnect' | 'Run now';
}

export interface HospitalTenant {
  id: string;
  name: string;
  subdomain: string;
  branchesCount: number;
  aiMinutesUsed: number;
  aiMinutesLimit: number;
  messagesCount: number;
  status: 'active' | 'pilot' | 'suspended';
  supportAccessApproved: boolean;
}

export interface InvoiceRow {
  id: string;
  invoiceNo: string;
  period: string;
  taxableInr: number;
  gstInr: number;
  totalInr: number;
  status: 'paid' | 'pending' | 'retrying';
}

