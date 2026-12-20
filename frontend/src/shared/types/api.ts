// Shared API types mirroring docs/api-contract.md and backend/app/domain/models.py.
// Frozen after M0 — avoid editing in feature branches.

export type AppMode = "demo" | "clean";

export interface SystemModeResponse {
  mode: AppMode;
  demo_enabled: boolean;
  db_kind: "sqlite_file" | "sqlite_memory";
}

export type Role = "admin" | "organizer" | "coordinator" | "volunteer";

export type DayCode = "mon" | "tue" | "wed" | "thu" | "fri" | "sat" | "sun";

export type AvailabilityStatus = "valid" | "unknown" | "out_of_event" | "empty";

export type CheckinStatus = "pending" | "present" | "late" | "absent";

export type CoverageStatus = "uncovered" | "covered" | "full";

export interface User {
  username: string;
  role: Role;
  display_name: string;
  volunteer_id: string | null;
}

export interface LoginRequest {
  username: string;
  password: string;
  volunteer_id?: string | null;
}

export interface LoginResponse {
  token: string;
  user: User;
}

export interface ApiErrorBody {
  code: string;
  message: string;
  details: Record<string, unknown>;
}

export interface ApiErrorPayload {
  error: ApiErrorBody;
}

export interface Shift {
  id: string;
  day: DayCode;
  day_label: string;
  start_time: string;
  end_time: string;
  duration_hours: number;
  post_key: string;
  post_name: string;
  min_volunteers: number;
  max_volunteers: number;
}

export interface ShiftCoverage {
  assigned_count: number;
  coverage_status: CoverageStatus;
  is_uncovered: boolean;
  coverage_percent: number;
}

export interface Assignment {
  shift_id: string;
  volunteer_id: string;
  volunteer_name: string;
  checkin_status: CheckinStatus;
  late_minutes: number;
  worked_hours: number;
  checked_in_at: string | null;
  confirmation_status?: ConfirmationStatus;
  confirmed_at?: string | null;
}

export interface ShiftWithAssignments extends Shift, ShiftCoverage {
  event_id?: string;
  event_title?: string;
  absent_count?: number;
  active_count?: number;
  is_understaffed_live?: boolean;
  source?: string;
  assignments: Assignment[];
}

export interface ShiftsSummary {
  total_shifts: number;
  covered_shifts: number;
  uncovered_shifts: number;
}

export interface ShiftsResponse {
  summary: ShiftsSummary;
  items: ShiftWithAssignments[];
}

export interface AvailabilitySlot {
  day: DayCode;
  start_time: string;
  end_time: string;
}

export interface VolunteerPII {
  email: string | null;
  all_emails: string[];
  phone: string | null;
  age: number | null;
}

export interface Volunteer {
  id: string;
  full_name: string;
  availability_raw: string | null;
  availability_status: AvailabilityStatus;
  availability_slots: AvailabilitySlot[];
  preferred_post: string | null;
  merged_count: number;
  notes: string[];
  assigned_shift_ids: string[];
  total_worked_hours: number;
  pii?: VolunteerPII;
  is_minor?: boolean;
  source?: string;
  availability_source?: string;
  account_id?: string | null;
  account_link_status?: "linked" | "unlinked";
  skills?: string[];
}

export interface VolunteerDetail extends Volunteer {
  assignments: Assignment[];
}

export interface VolunteersResponse {
  total: number;
  items: Volunteer[];
}

export interface ImportShiftsReport {
  shifts_count: number;
  event_days: string[];
  warnings: string[];
}

export interface AvailabilityBreakdown {
  valid: number;
  unknown: number;
  out_of_event: number;
  empty: number;
}

export interface ImportReport {
  shifts_count: number;
  raw_volunteer_rows: number;
  unique_volunteers: number;
  merged_duplicate_groups: number;
  duplicate_rows_removed: number;
  availability_breakdown: AvailabilityBreakdown;
  warnings: string[];
}

export interface AutoAssignRequest {
  reset_existing?: boolean;
}

export interface AutoAssignResult {
  assigned_total: number;
  uncovered_shifts_count: number;
  uncovered_shift_ids: string[];
  unassigned_volunteers_count: number;
}

export interface CandidateVolunteer extends Volunteer {
  matches_preferred_post: boolean;
  current_shifts_count: number;
}

export interface CandidatesResponse {
  shift_id: string;
  items: CandidateVolunteer[];
}

export interface AssignRequest {
  volunteer_id: string;
}

export interface AssignResponse {
  assignment: Assignment;
  shift_coverage: ShiftCoverage;
}

export interface UnassignResponse {
  shift_id: string;
  volunteer_id: string;
  shift_coverage: ShiftCoverage;
  reason?: string | null;
}

export interface CheckinRequest {
  checkin_status: CheckinStatus;
  late_minutes?: number | null;
}

export interface CheckinResponse {
  assignment: Assignment;
  volunteer_total_worked_hours: number;
  event_total_worked_hours: number;
}

export interface PublicScheduleSummary {
  total_shifts: number;
  covered_shifts: number;
  uncovered_shifts: number;
  unique_assigned_volunteers: number;
  total_planned_hours: number;
  total_worked_hours: number;
}

export interface PublicScheduleResponse {
  generated_at: string;
  roster_redacted?: boolean;
  summary: PublicScheduleSummary;
  shifts: ShiftWithAssignments[];
}

export interface MyScheduleShift extends Shift {
  checkin_status: CheckinStatus;
  late_minutes: number;
  worked_hours: number;
  checked_in_at: string | null;
  confirmation_status?: ConfirmationStatus;
  confirmed_at?: string | null;
}

export interface MyScheduleResponse {
  volunteer_id: string;
  full_name: string;
  total_planned_hours: number;
  total_worked_hours: number;
  shifts: MyScheduleShift[];
}

// --- M2 Organizer Types ---

export interface ShiftCreateRequest {
  id: string;
  day: DayCode;
  start_time: string;
  end_time: string;
  post_key?: string | null;
  post_name: string;
  min_volunteers: number;
  max_volunteers: number;
}

export interface ShiftUpdateRequest {
  day?: DayCode;
  start_time?: string;
  end_time?: string;
  post_key?: string | null;
  post_name?: string;
  min_volunteers?: number;
  max_volunteers?: number;
  recalculate_hours?: boolean;
  force_unassign_conflicting?: boolean;
}

export interface ShiftUpdateResponse extends ShiftWithAssignments {
  unassigned_volunteer_ids?: string[];
}

export interface DeleteShiftResponse {
  shift_id: string;
  deleted: boolean;
  archived: boolean;
  preserved_checkins: number;
}

export interface VolunteerPIIInput {
  email?: string | null;
  all_emails?: string[] | null;
  phone?: string | null;
  age?: number | null;
}

export interface VolunteerCreateRequest {
  full_name: string;
  preferred_post?: string | null;
  notes?: string[];
  availability_slots?: AvailabilitySlot[];
  availability_raw?: string | null;
  pii?: VolunteerPIIInput | null;
  allow_duplicate?: boolean;
}

export interface VolunteerUpdateRequest {
  full_name?: string;
  preferred_post?: string | null;
  notes?: string[];
  availability_raw?: string | null;
  availability_slots?: AvailabilitySlot[];
  pii?: VolunteerPIIInput | null;
  force_unassign_conflicting?: boolean;
}

export interface DeleteVolunteerResponse {
  volunteer_id: string;
  deleted: boolean;
  archived: boolean;
  preserved_checkins: number;
}

export interface VolunteerMergeRequest {
  primary_id: string;
  secondary_id: string;
}

export interface VolunteerMergeResponse {
  primary: VolunteerDetail;
  merged_secondary_id: string;
  transferred_assignments: number;
}

export interface EventResetRequest {
  confirm: boolean;
  mode?: "empty" | "fixtures";
}

export interface EventResetResponse {
  reset: boolean;
  mode: "empty" | "fixtures";
  shifts_count: number;
  volunteers_count: number;
}

export interface VolunteerLoginRequest {
  identifier: string;
}

export interface DemoVolunteerOption {
  id: string;
  full_name: string;
}

export interface DemoVolunteersResponse {
  items: DemoVolunteerOption[];
}

export interface AttendanceBreakdown {
  pending: number;
  present: number;
  late: number;
  absent: number;
}

export interface PostCoverageStat {
  post_key: string;
  post_name: string;
  total_shifts: number;
  covered_shifts: number;
  uncovered_shifts: number;
  understaffed_live_shifts: number;
  assigned_count: number;
  active_count: number;
  min_required: number;
  max_capacity: number;
  worked_hours: number;
}

export interface StatsOverviewResponse {
  total_shifts: number;
  covered_shifts: number;
  uncovered_shifts: number;
  understaffed_live_shifts: number;
  total_volunteers: number;
  action_required_volunteers: number;
  unassigned_volunteers: number;
  overloaded_volunteers: number;
  attendance_breakdown: AttendanceBreakdown;
  total_planned_hours: number;
  total_worked_hours: number;
  coverage_by_post: PostCoverageStat[];
}

export type CsvImportMode = "replace" | "merge";

export type ShiftResolutionAction = "skip" | "overwrite";

export type VolunteerResolutionAction =
  | "skip"
  | "overwrite"
  | "merge_fields"
  | "create_new";

export interface ShiftsPreviewSummary {
  incoming_total: number;
  additions_count: number;
  conflicts_count: number;
  unchanged_count: number;
  removals_count: number;
}

export interface ShiftConflictItem {
  conflict_id: string;
  shift_id: string;
  changed_fields: string[];
  has_checkins: boolean;
  existing_source: string;
  existing_archived: boolean;
  existing: Shift;
  incoming: Shift;
  default_resolution: ShiftResolutionAction;
}

export interface ShiftsPreviewResponse {
  preview_id: string;
  mode: CsvImportMode;
  expires_at: string;
  summary: ShiftsPreviewSummary;
  additions: Shift[];
  conflicts: ShiftConflictItem[];
  conflicts_total: number;
  conflicts_truncated: boolean;
  warnings: string[];
}

export interface ShiftsApplyRequest {
  preview_id: string;
  resolutions?: Record<string, ShiftResolutionAction>;
}

export interface ShiftsApplyResponse {
  shifts_count: number;
  applied: number;
  skipped: number;
  warnings: string[];
}

export interface VolunteersPreviewSummary {
  incoming_groups: number;
  additions_count: number;
  conflicts_count: number;
  unchanged_count: number;
}

export interface VolunteerAdditionItem {
  group_id: string;
  full_name: string;
  availability_raw: string | null;
  availability_status: AvailabilityStatus;
  preferred_post: string | null;
  merged_count: number;
}

export interface VolunteerConflictItem {
  conflict_id: string;
  group_id: string;
  existing_volunteer_id: string;
  matched_volunteer_ids: string[];
  match_reasons: string[];
  changed_fields: string[];
  existing_availability_source: string;
  has_checkins: boolean;
  existing: {
    id: string;
    full_name: string;
    availability_raw: string | null;
    availability_status: AvailabilityStatus;
    preferred_post: string | null;
  };
  incoming: {
    full_name: string;
    availability_raw: string | null;
    availability_status: AvailabilityStatus;
    preferred_post: string | null;
    merged_count: number;
  };
  default_resolution: VolunteerResolutionAction;
}

export interface MergedGroupRow {
  row_number: number;
  full_name: string;
  email: string | null;
  phone: string | null;
  availability_raw: string | null;
}

export interface MergedGroupItem {
  group_id: string;
  merged_full_name: string;
  row_count: number;
  match_reasons: string[];
  rows: MergedGroupRow[];
}

export interface VolunteersPreviewResponse {
  preview_id: string;
  mode: CsvImportMode;
  expires_at: string;
  summary: VolunteersPreviewSummary;
  additions: VolunteerAdditionItem[];
  conflicts: VolunteerConflictItem[];
  conflicts_total: number;
  conflicts_truncated: boolean;
  merged_groups: MergedGroupItem[];
  warnings: string[];
}

export interface VolunteersApplyRequest {
  preview_id: string;
  resolutions?: Record<string, VolunteerResolutionAction>;
  split_group_ids?: string[];
}

export interface VolunteersApplyResponse {
  volunteers_count: number;
  applied: number;
  skipped: number;
  created: number;
  updated: number;
  warnings: string[];
}

// --- M2 Live Types ---

export interface SwapCandidate {
  id: string;
  full_name: string;
  preferred_post: string | null;
  matches_preferred_post: boolean;
  current_shifts_count: number;
}

export interface SwapCandidatesResponse {
  shift_id: string;
  items: SwapCandidate[];
}

export interface SwapRequest {
  out_volunteer_id: string;
  in_volunteer_id: string;
  reason?: string | null;
}

export interface SwapResponse {
  shift_id: string;
  removed_volunteer_id: string;
  assigned_volunteer_id: string;
  assigned_volunteer_name: string;
  shift_coverage: ShiftCoverage;
  event_log_id: number;
}

export interface OpenShiftItem extends Shift, ShiftCoverage {}

export interface OpenShiftsResponse {
  volunteer_id: string;
  items: OpenShiftItem[];
}

export interface VolunteerSignupResponse {
  assignment: Assignment;
  shift_coverage: ShiftCoverage;
  event_log_id: number;
}

export interface DropShiftRequest {
  reason?: string | null;
}

export interface DropShiftResponse {
  shift_id: string;
  volunteer_id: string;
  shift_coverage: ShiftCoverage;
  event_log_id: number;
}

export interface UpdateAvailabilityRequest {
  availability_slots: AvailabilitySlot[];
}

export interface UpdateAvailabilityResponse {
  volunteer_id: string;
  availability_status: AvailabilityStatus;
  availability_slots: AvailabilitySlot[];
  event_log_id: number;
}

export interface WalkInApplyRequest {
  full_name: string;
  email?: string | null;
  phone?: string | null;
  age?: number | null;
  preferred_post?: string | null;
  availability_slots?: AvailabilitySlot[] | null;
  availability_raw?: string | null;
  notes?: string | string[] | null;
}

export interface WalkInApplyResponse {
  token: string;
  user: User;
  volunteer_id: string;
  claimed_existing: boolean;
}

export interface WithdrawApplicationResponse {
  volunteer_id: string;
  withdrawn: boolean;
  archived: boolean;
  event_log_id: number;
}

export interface NotificationItem {
  id: number;
  event_id?: string;
  category?: NotificationCategory;
  shift_id?: string | null;
  recipient_role: Role;
  recipient_volunteer_id: string | null;
  event_log_id: number | null;
  title: string;
  message: string;
  is_read: boolean;
  created_at: string;
}

export interface NotificationsResponse {
  unread_count: number;
  items: NotificationItem[];
}

export interface ReadAllNotificationsResponse {
  updated_count: number;
}

export interface EventLogItem {
  id: number;
  event_type: string;
  shift_id: string | null;
  actor_role: Role | null;
  actor_id: string | null;
  subject_volunteer_id: string | null;
  related_volunteer_id: string | null;
  summary: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface EventLogResponse {
  total: number;
  items: EventLogItem[];
}

// --- V3 Wave 1 Types: Multi-Event & Admin Accounts ---

export type EventStatus = "draft" | "published" | "archived";

export type EventStaffRole = "organizer" | "coordinator";

export interface EventStaffMember {
  account_id: string;
  staff_role: EventStaffRole;
  post_key?: string | null;
  display_name?: string | null;
  username?: string | null;
  avatar_url?: string | null;
}

export interface EventStaffPutRequest {
  staff: Array<{
    account_id: string;
    staff_role: EventStaffRole;
    post_key?: string | null;
  }>;
}

export interface EventVenueMapSummary {
  lat?: number | null;
  lng?: number | null;
  maps_query?: string | null;
  assembly_point?: string | null;
  embed_url?: string | null;
  open_url?: string | null;
}

export interface EventSummary {
  id: string;
  slug?: string;
  title: string;
  description?: string | null;
  category?: string | null;
  location_name?: string | null;
  address?: string | null;
  lat?: number | null;
  lng?: number | null;
  maps_query?: string | null;
  assembly_point?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  cover_image_url?: string;
  social_links?: SocialLinks;
  beginner_friendly: boolean;
  status: EventStatus;
  completeness_percent: number;
  missing_fields: string[];
  is_enrolled?: boolean;
  created_by_account_id?: string | null;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface EventDetail extends EventSummary {
  staff?: EventStaffMember[];
  venue_map?: EventVenueMapSummary | null;
}

export interface EventsListResponse {
  total: number;
  items: EventSummary[];
}

export interface EventCreateRequest {
  title: string;
  description?: string | null;
  category?: string | null;
  location_name?: string | null;
  address?: string | null;
  lat?: number | null;
  lng?: number | null;
  maps_query?: string | null;
  assembly_point?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  cover_image_url?: string;
  social_links?: SocialLinks;
  beginner_friendly?: boolean;
  status?: EventStatus;
}

export interface EventUpdateRequest {
  title?: string;
  description?: string | null;
  category?: string | null;
  location_name?: string | null;
  address?: string | null;
  lat?: number | null;
  lng?: number | null;
  maps_query?: string | null;
  assembly_point?: string | null;
  start_date?: string | null;
  end_date?: string | null;
  cover_image_url?: string;
  social_links?: SocialLinks;
  beginner_friendly?: boolean;
}

export interface EventApproveRequest {
  status: EventStatus;
}

export interface EventDeleteResponse {
  event_id?: string;
  id?: string;
  deleted?: boolean;
  archived?: boolean;
  status?: EventStatus;
}

export interface EventEnrollResponse {
  event_id: string;
  volunteer_id?: string;
  enrolled?: boolean;
  unenrolled?: boolean;
}

export type AccountStatus = "active" | "suspended";

export type ExperienceTier = "newcomer" | "active" | "mentor";

export interface PlatformAccount {
  id: string;
  username: string;
  role: Role;
  is_super_admin?: boolean;
  status: AccountStatus;
  display_name: string;
  email?: string | null;
  email_norm?: string | null;
  phone?: string | null;
  phone_norm?: string | null;
  avatar_url?: string | null;
  bio?: string | null;
  experience_tier?: ExperienceTier;
  social_links?: SocialLinks;
  created_at?: string | null;
  updated_at?: string | null;
}

export interface AccountsListResponse {
  total?: number;
  items: PlatformAccount[];
}

export interface AccountCreateRequest {
  username: string;
  password: string;
  role: Role;
  display_name: string;
  email?: string | null;
  phone?: string | null;
  bio?: string | null;
  avatar_url?: string | null;
  is_super_admin?: boolean;
  social_links?: SocialLinks;
}

export interface AccountUpdateRequest {
  role?: Role;
  status?: AccountStatus;
  display_name?: string;
  email?: string | null;
  phone?: string | null;
  bio?: string | null;
  avatar_url?: string | null;
  social_links?: SocialLinks;
}

export interface AccountsImportConflict {
  row?: number;
  row_number?: number;
  username?: string;
  email?: string;
  reason?: string;
  message?: string;
}

export interface AccountsImportReport {
  created: number;
  skipped: number;
  conflicts: Array<string | AccountsImportConflict>;
  warnings: string[];
}

export interface PromoteAccountResponse {
  account?: PlatformAccount;
  account_id?: string;
  volunteer_id?: string;
  event_id?: string;
  account_link_status?: "linked" | "unlinked";
  temp_password?: string;
}

// --- V3 Wave 2 Types ---

export interface CharterDocument {
  id: string;
  version: number;
  title: string;
  content_md: string;
  updated_by_account_id: string | null;
  updated_at: string;
}

export interface CharterUpdateRequest {
  title: string;
  content_md: string;
}

export type ComplaintCategory =
  | "conduct"
  | "fairness"
  | "safety"
  | "abuse_of_power"
  | "other";

export type ComplaintStatus = "open" | "reviewing" | "resolved";

export type ComplaintTargetRole = "organizer" | "coordinator" | "admin";

export interface ComplaintTarget {
  account_id: string;
  display_name: string;
  role: ComplaintTargetRole;
  event_id: string | null;
}

export interface ComplaintTargetsResponse {
  items: ComplaintTarget[];
}

export interface ComplaintItem {
  id: number;
  event_id: string | null;
  target_role: ComplaintTargetRole;
  target_account_id: string;
  target_display_name: string | null;
  category: ComplaintCategory;
  body: string;
  is_append_only: boolean;
  status: ComplaintStatus;
  resolution_note: string | null;
  reviewed_by_account_id: string | null;
  created_at: string;
  updated_at: string;
}

export interface ComplaintsListResponse {
  total: number;
  items: ComplaintItem[];
}

export interface ComplaintCreateRequest {
  target_role: ComplaintTargetRole;
  target_account_id: string;
  event_id?: string | null;
  category: ComplaintCategory;
  body: string;
}

export interface ComplaintCreateResponse {
  id: number;
  complaint_id: number;
  status: "open";
  is_append_only: boolean;
  created_at: string;
}

export interface ComplaintUpdateRequest {
  status: ComplaintStatus;
  resolution_note?: string | null;
}

export interface OptedInTrainingBadge {
  training_id: string;
  title: string;
  category: string;
  completed_at: string;
}

export interface DossierEventShift {
  shift_id: string;
  day: string;
  start_time: string;
  end_time: string;
  post_name: string;
  checkin_status: CheckinStatus | string;
  worked_hours: number;
}

export interface PeerDossier {
  volunteer_id: string;
  account_id: string | null;
  display_name: string;
  avatar_url: string | null;
  experience_tier: ExperienceTier;
  total_verified_hours: number;
  events_count: number;
  completed_shifts_count: number;
  opted_in_trainings: OptedInTrainingBadge[];
  skills?: string[];
  scope: "peer" | "organizer";
}

export interface OrganizerEventContext {
  event_id: string;
  notes: string[];
  preferred_post: string | null;
  shifts_in_event: DossierEventShift[];
  pii?: VolunteerPII | null;
}

export interface VolunteerDossier extends PeerDossier {
  organizer_event_context?: OrganizerEventContext;
  social_links?: SocialLinks;
}

export interface CertificateEventBreakdown {
  event_id: string;
  event_title: string;
  start_date: string | null;
  end_date: string | null;
  verified_hours: number;
  shifts_completed: number;
}

export interface CertificateTrainingBadge {
  training_id: string;
  title: string;
  completed_at: string;
}

export interface VolunteerCertificate {
  certificate_id: string;
  generated_at: string;
  account_id: string | null;
  volunteer_name: string;
  experience_tier: ExperienceTier;
  total_verified_hours: number;
  events_count: number;
  completed_shifts_count: number;
  events: CertificateEventBreakdown[];
  opted_in_trainings: CertificateTrainingBadge[];
}

export type TrainingStatus =
  | "draft"
  | "pending_approval"
  | "published"
  | "rejected";

export interface TrainingCard {
  id: string;
  title: string;
  body_md: string;
  tip?: string | null;
}

export interface TrainingQuizQuestion {
  id: string;
  question: string;
  options: string[];
  correct_index: number;
  explanation?: string | null;
}

export interface TrainingContent {
  schema_version: 1;
  summary: string;
  cards: TrainingCard[];
  quiz?: TrainingQuizQuestion[];
}

export interface TrainingSummary {
  id: string;
  title: string;
  description: string | null;
  category: string;
  duration_minutes: number;
  status: TrainingStatus;
  author_account_id: string;
  author_role: string;
  review_note: string | null;
  completion_count: number;
  caller_completed: boolean;
  caller_show_badge: boolean;
  created_at: string;
  updated_at: string;
}

export interface TrainingDetail extends TrainingSummary {
  content: TrainingContent;
}

export interface TrainingsListResponse {
  total: number;
  items: TrainingSummary[];
}

export interface TrainingCreateRequest {
  title: string;
  description?: string | null;
  category: string;
  duration_minutes: number;
  content: TrainingContent;
  submit_for_review?: boolean;
}

export interface TrainingUpdateRequest {
  title?: string;
  description?: string | null;
  category?: string;
  duration_minutes?: number;
  content?: TrainingContent;
  submit_for_review?: boolean;
}

export interface TrainingReviewRequest {
  decision: "published" | "rejected";
  review_note?: string | null;
}

export interface TrainingCompleteRequest {
  quiz_answers?: Record<string, number>;
  show_badge?: boolean;
}

export interface TrainingCompleteResponse {
  training_id: string;
  completed: true;
  show_badge: boolean;
  quiz_score: number | null;
  quiz_total: number;
  completion_count: number;
}

export type ConfirmationStatus =
  | "invited"
  | "unconfirmed"
  | "confirmed"
  | "declined";

export type ReminderKind = "confirmation_72h" | "reminder_24h";

export interface ShiftReminderRequest {
  kind: ReminderKind;
}

export interface ShiftReminderDigest {
  subject: string;
  body: string;
  recipients_count: number;
}

export interface ShiftReminderResponse {
  shift_id: string;
  kind: ReminderKind;
  sent_count: number;
  mailto_digest: ShiftReminderDigest;
}

export interface ShiftConfirmRequest {
  status: "confirmed" | "declined";
  reason?: string;
  release_slot?: boolean;
}

export interface ShiftConfirmResponse {
  shift_id: string;
  volunteer_id: string;
  confirmation_status: "confirmed" | "declined";
  confirmed_at: string;
  alert_emitted: boolean;
}

export type NotificationCategory =
  | "shift"
  | "shift_invitation"
  | "shift_removed"
  | "confirmation"
  | "staffing_alert"
  | "swap"
  | "training"
  | "governance"
  | "system";

// --- V3 Wave 3 Types ---

export interface MapPointSummary {
  location_name: string | null;
  address: string | null;
  assembly_point: string | null;
  lat: number | null;
  lng: number | null;
  maps_query: string | null;
  embed_url: string | null;
  open_url: string | null;
}

export interface EventPostMapItem {
  post_key: string;
  post_name: string;
  description: string | null;
  assembly_point: string | null;
  lat: number | null;
  lng: number | null;
  maps_query: string | null;
  embed_url: string | null;
  open_url: string | null;
  coordinator_account_id: string | null;
  coordinator_display_name: string | null;
}

export interface EventMapResponse {
  event_id: string;
  venue: MapPointSummary;
  posts: EventPostMapItem[];
}

export interface PostLocationUpdateRequest {
  post_name?: string | null;
  description?: string | null;
  assembly_point?: string | null;
  lat?: number | null;
  lng?: number | null;
  maps_query?: string | null;
  coordinator_account_id?: string | null;
}

export interface PostLocationUpdateResponse {
  event_id: string;
  post_key: string;
  post_name: string;
  description: string | null;
  assembly_point: string | null;
  lat: number | null;
  lng: number | null;
  maps_query: string | null;
  embed_url: string | null;
  open_url: string | null;
  coordinator_account_id: string | null;
}

export interface StaffCuratedEvent {
  event_id: string;
  title: string;
  status: string;
  staff_role: "organizer" | "coordinator";
  post_key: string | null;
}

export interface StaffProfile {
  account_id: string;
  display_name: string;
  role: "admin" | "organizer" | "coordinator";
  avatar_url: string | null;
  bio: string | null;
  social_links?: SocialLinks;
  curated_events: StaffCuratedEvent[];
  curated_posts: string[];
}

export interface StaffProfileUpdateRequest {
  display_name?: string;
  avatar_url?: string | null;
  bio?: string | null;
  social_links?: SocialLinks;
}

export interface SwapRequestItem {
  id: number;
  event_id: string;
  shift_id: string;
  shift_day: string;
  start_time: string;
  end_time: string;
  post_name: string;
  out_volunteer_id: string;
  out_volunteer_name: string;
  reason: string | null;
  status: "open";
  is_mine: boolean;
  created_at: string;
}

export interface SwapRequestsListResponse {
  total: number;
  items: SwapRequestItem[];
}

export interface SwapRequestCreateRequest {
  reason?: string | null;
}

export interface SwapRequestCreateResponse {
  id: number;
  event_id: string;
  shift_id: string;
  out_volunteer_id: string;
  reason: string | null;
  status: "open";
  created_at: string;
}

export interface SwapRequestCancelResponse {
  id: number;
  status: "cancelled";
  resolved_at: string;
}

export interface SwapRequestAcceptResponse {
  request_id: number;
  status: "accepted";
  shift_id: string;
  removed_volunteer_id: string;
  assigned_volunteer_id: string;
  assigned_volunteer_name: string;
  shift_coverage: ShiftCoverage;
  event_log_id: number;
}

export interface PuzzleWaypoint {
  order: number;
  row: number;
  col: number;
  label: string;
}

export interface DailyPuzzleResponse {
  puzzle_date: string;
  size: number;
  waypoints: PuzzleWaypoint[];
  completed: boolean;
  best_moves: number | null;
  best_duration_sec: number | null;
}

export interface PuzzleCompleteRequest {
  puzzle_date: string;
  moves_count: number;
  duration_sec: number;
}

export interface PuzzleCompleteResponse {
  puzzle_date: string;
  completed: true;
  moves_count: number;
  duration_sec: number;
  completed_at: string;
}

// --- V4 Types: Email Outbox ---

export type EmailOutboxStatus = "outbox" | "queued" | "sent" | "failed";

export interface EmailOutboxItem {
  id: number;
  event_id: string | null;
  recipient_email: string;
  recipient_name: string;
  category: string;
  subject: string;
  body: string;
  status: EmailOutboxStatus;
  error_message: string | null;
  created_at: string;
  sent_at: string | null;
}

export interface EmailOutboxListResponse {
  total: number;
  items: EmailOutboxItem[];
}

// --- V5 Stretch Types: Social Links ---

export type SocialLinkKey =
  | "website"
  | "instagram"
  | "facebook"
  | "linkedin"
  | "telegram";

export type SocialLinks = Partial<Record<SocialLinkKey, string>>;

export interface VolunteerSocialLinksResponse {
  volunteer_id: string;
  social_links: SocialLinks;
}

// --- V5 Stretch: Volunteer Skills ---

export interface SkillCatalogItem {
  key: string;
  label: string;
  group: string;
}

export interface SkillsCatalogResponse {
  items: SkillCatalogItem[];
}

export interface VolunteerSkillsResponse {
  volunteer_id: string;
  skills: string[];
}
