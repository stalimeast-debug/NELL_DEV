// Shared API types mirroring docs/api-contract.md and backend/app/domain/models.py.
// Frozen after M0 — avoid editing in feature branches.

export type Role = "organizer" | "coordinator" | "volunteer";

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
}

export interface ShiftWithAssignments extends Shift, ShiftCoverage {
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
  summary: PublicScheduleSummary;
  shifts: ShiftWithAssignments[];
}

export interface MyScheduleShift extends Shift {
  checkin_status: CheckinStatus;
  late_minutes: number;
  worked_hours: number;
  checked_in_at: string | null;
}

export interface MyScheduleResponse {
  volunteer_id: string;
  full_name: string;
  total_planned_hours: number;
  total_worked_hours: number;
  shifts: MyScheduleShift[];
}
