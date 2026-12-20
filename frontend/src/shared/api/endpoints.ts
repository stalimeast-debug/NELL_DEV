// Typed wrappers for /api/v1 contract endpoints.

import type {
  AccountCreateRequest,
  AccountsImportReport,
  AccountsListResponse,
  AccountStatus,
  AccountUpdateRequest,
  AssignResponse,
  AutoAssignRequest,
  AutoAssignResult,
  AvailabilityStatus,
  CandidatesResponse,
  CharterDocument,
  CharterUpdateRequest,
  CheckinRequest,
  CheckinResponse,
  ComplaintCreateRequest,
  ComplaintCreateResponse,
  ComplaintItem,
  ComplaintsListResponse,
  ComplaintStatus,
  ComplaintTargetRole,
  ComplaintTargetsResponse,
  ComplaintUpdateRequest,
  CsvImportMode,
  DailyPuzzleResponse,
  DayCode,
  DeleteShiftResponse,
  DeleteVolunteerResponse,
  DemoVolunteersResponse,
  DropShiftRequest,
  DropShiftResponse,
  EmailOutboxItem,
  EmailOutboxListResponse,
  EventApproveRequest,
  EventCreateRequest,
  EventDeleteResponse,
  EventDetail,
  EventEnrollResponse,
  EventLogResponse,
  EventMapResponse,
  EventResetRequest,
  EventResetResponse,
  EventsListResponse,
  EventStaffPutRequest,
  EventStatus,
  EventUpdateRequest,
  ImportReport,
  ImportShiftsReport,
  LoginRequest,
  LoginResponse,
  MyScheduleResponse,
  NotificationCategory,
  NotificationItem,
  NotificationsResponse,
  OpenShiftsResponse,
  PlatformAccount,
  PostLocationUpdateRequest,
  PostLocationUpdateResponse,
  PromoteAccountResponse,
  PublicScheduleResponse,
  PuzzleCompleteRequest,
  PuzzleCompleteResponse,
  ReadAllNotificationsResponse,
  Role,
  ShiftConfirmRequest,
  ShiftConfirmResponse,
  SocialLinks,
  VolunteerSocialLinksResponse,
  ShiftCreateRequest,
  ShiftReminderRequest,
  ShiftReminderResponse,
  ShiftsApplyRequest,
  ShiftsApplyResponse,
  ShiftsPreviewResponse,
  ShiftsResponse,
  ShiftUpdateRequest,
  ShiftUpdateResponse,
  ShiftWithAssignments,
  SkillsCatalogResponse,
  StaffProfile,
  StaffProfileUpdateRequest,
  StatsOverviewResponse,
  SwapCandidatesResponse,
  SwapRequest,
  SwapRequestAcceptResponse,
  SwapRequestCancelResponse,
  SwapRequestCreateRequest,
  SwapRequestCreateResponse,
  SwapRequestsListResponse,
  SwapResponse,
  SystemModeResponse,
  TrainingCompleteRequest,
  TrainingCompleteResponse,
  TrainingCreateRequest,
  TrainingDetail,
  TrainingReviewRequest,
  TrainingsListResponse,
  TrainingStatus,
  TrainingUpdateRequest,
  UnassignResponse,
  UpdateAvailabilityRequest,
  UpdateAvailabilityResponse,
  User,
  VolunteerCertificate,
  VolunteerCreateRequest,
  VolunteerDetail,
  VolunteerDossier,
  VolunteerLoginRequest,
  VolunteerMergeRequest,
  VolunteerMergeResponse,
  VolunteerSkillsResponse,
  VolunteersApplyRequest,
  VolunteersApplyResponse,
  VolunteersPreviewResponse,
  VolunteersResponse,
  VolunteerSignupResponse,
  VolunteerUpdateRequest,
  WalkInApplyRequest,
  WalkInApplyResponse,
  WithdrawApplicationResponse,
} from "../types/api";
import { apiRequest, apiRequestBlob } from "./client";

export function login(payload: LoginRequest): Promise<LoginResponse> {
  return apiRequest<LoginResponse>("/auth/login", {
    method: "POST",
    json: payload,
  });
}

export function getMe(): Promise<User> {
  return apiRequest<User>("/auth/me");
}

export function logout(): Promise<void> {
  return apiRequest<void>("/auth/logout", { method: "POST" });
}

export function importShifts(file: File): Promise<ImportShiftsReport> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<ImportShiftsReport>("/import/shifts", {
    method: "POST",
    formData,
  });
}

export function importVolunteers(file: File): Promise<ImportReport> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<ImportReport>("/import/volunteers", {
    method: "POST",
    formData,
  });
}

export interface ListVolunteersParams {
  search?: string;
  availability_status?: AvailabilityStatus;
  day?: DayCode;
  skill?: string;
}

export function listVolunteers(
  params?: ListVolunteersParams
): Promise<VolunteersResponse> {
  return apiRequest<VolunteersResponse>("/volunteers", {
    query: params ? { ...params } : undefined,
  });
}

export function getVolunteer(volunteerId: string): Promise<VolunteerDetail> {
  return apiRequest<VolunteerDetail>(
    `/volunteers/${encodeURIComponent(volunteerId)}`
  );
}

export interface ListShiftsParams {
  day?: DayCode;
  post_key?: string;
  only_uncovered?: boolean;
}

export function listShifts(params?: ListShiftsParams): Promise<ShiftsResponse> {
  return apiRequest<ShiftsResponse>("/shifts", {
    query: params ? { ...params } : undefined,
  });
}

export function autoAssign(
  payload: AutoAssignRequest = { reset_existing: false }
): Promise<AutoAssignResult> {
  return apiRequest<AutoAssignResult>("/shifts/auto-assign", {
    method: "POST",
    json: payload,
  });
}

export function getCandidates(shiftId: string): Promise<CandidatesResponse> {
  return apiRequest<CandidatesResponse>(
    `/shifts/${encodeURIComponent(shiftId)}/candidates`
  );
}

export function assignVolunteer(
  shiftId: string,
  volunteerId: string
): Promise<AssignResponse> {
  return apiRequest<AssignResponse>(
    `/shifts/${encodeURIComponent(shiftId)}/assignments`,
    {
      method: "POST",
      json: { volunteer_id: volunteerId },
    }
  );
}

export function unassignVolunteer(
  shiftId: string,
  volunteerId: string,
  reason?: string
): Promise<UnassignResponse> {
  return apiRequest<UnassignResponse>(
    `/shifts/${encodeURIComponent(shiftId)}/assignments/${encodeURIComponent(volunteerId)}`,
    {
      method: "DELETE",
      query: reason ? { reason } : undefined,
    }
  );
}

export function checkin(
  shiftId: string,
  volunteerId: string,
  payload: CheckinRequest
): Promise<CheckinResponse> {
  return apiRequest<CheckinResponse>(
    `/shifts/${encodeURIComponent(shiftId)}/assignments/${encodeURIComponent(volunteerId)}/checkin`,
    {
      method: "PUT",
      json: payload,
    }
  );
}

export function getPublicSchedule(params?: {
  event_id?: string;
  all_events?: boolean;
}): Promise<PublicScheduleResponse> {
  return apiRequest<PublicScheduleResponse>("/public/schedule", {
    query: params ? { ...params } : undefined,
  });
}

export function getMySchedule(): Promise<MyScheduleResponse> {
  return apiRequest<MyScheduleResponse>("/volunteer/my-schedule");
}

export function devReset(): Promise<{ reset: boolean }> {
  return apiRequest<{ reset: boolean }>("/dev/reset", { method: "POST" });
}

// --- M2 Organizer Endpoints ---

export function createShift(
  payload: ShiftCreateRequest
): Promise<ShiftWithAssignments> {
  return apiRequest<ShiftWithAssignments>("/shifts", {
    method: "POST",
    json: payload,
  });
}

export function updateShift(
  shiftId: string,
  payload: ShiftUpdateRequest,
  options?: { recalculate_hours?: boolean; force_unassign_conflicting?: boolean }
): Promise<ShiftUpdateResponse> {
  return apiRequest<ShiftUpdateResponse>(
    `/shifts/${encodeURIComponent(shiftId)}`,
    {
      method: "PATCH",
      json: payload,
      query: options,
    }
  );
}

export function deleteShift(
  shiftId: string,
  options?: { archive_if_checked_in?: boolean }
): Promise<DeleteShiftResponse> {
  return apiRequest<DeleteShiftResponse>(
    `/shifts/${encodeURIComponent(shiftId)}`,
    {
      method: "DELETE",
      query: options,
    }
  );
}

export function createVolunteer(
  payload: VolunteerCreateRequest,
  options?: { allow_duplicate?: boolean }
): Promise<VolunteerDetail> {
  return apiRequest<VolunteerDetail>("/volunteers", {
    method: "POST",
    json: payload,
    query: options,
  });
}

export function updateVolunteer(
  volunteerId: string,
  payload: VolunteerUpdateRequest,
  options?: { force_unassign_conflicting?: boolean }
): Promise<VolunteerDetail> {
  return apiRequest<VolunteerDetail>(
    `/volunteers/${encodeURIComponent(volunteerId)}`,
    {
      method: "PATCH",
      json: payload,
      query: options,
    }
  );
}

export function deleteVolunteer(
  volunteerId: string,
  options?: { archive_if_checked_in?: boolean }
): Promise<DeleteVolunteerResponse> {
  return apiRequest<DeleteVolunteerResponse>(
    `/volunteers/${encodeURIComponent(volunteerId)}`,
    {
      method: "DELETE",
      query: options,
    }
  );
}

export function mergeVolunteers(
  payload: VolunteerMergeRequest
): Promise<VolunteerMergeResponse> {
  return apiRequest<VolunteerMergeResponse>("/volunteers/merge", {
    method: "POST",
    json: payload,
  });
}

export function resetEvent(
  payload: EventResetRequest
): Promise<EventResetResponse> {
  return apiRequest<EventResetResponse>("/event/reset", {
    method: "POST",
    json: payload,
  });
}

export function volunteerLogin(
  payload: VolunteerLoginRequest
): Promise<LoginResponse> {
  return apiRequest<LoginResponse>("/auth/volunteer-login", {
    method: "POST",
    json: payload,
  });
}

export function listDemoVolunteers(): Promise<DemoVolunteersResponse> {
  return apiRequest<DemoVolunteersResponse>("/auth/demo-volunteers");
}

export function getStatsOverview(): Promise<StatsOverviewResponse> {
  return apiRequest<StatsOverviewResponse>("/stats/overview");
}

export function downloadTimesheetCsv(): Promise<{
  blob: Blob;
  filename: string | null;
}> {
  return apiRequestBlob("/export/timesheet.csv");
}

export function previewShiftsImport(
  file: File,
  mode: CsvImportMode = "merge"
): Promise<ShiftsPreviewResponse> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("mode", mode);
  return apiRequest<ShiftsPreviewResponse>("/import/shifts/preview", {
    method: "POST",
    formData,
  });
}

export function applyShiftsImport(
  payload: ShiftsApplyRequest
): Promise<ShiftsApplyResponse> {
  return apiRequest<ShiftsApplyResponse>("/import/shifts/apply", {
    method: "POST",
    json: payload,
  });
}

export function previewVolunteersImport(
  file: File,
  mode: CsvImportMode = "merge"
): Promise<VolunteersPreviewResponse> {
  const formData = new FormData();
  formData.append("file", file);
  formData.append("mode", mode);
  return apiRequest<VolunteersPreviewResponse>("/import/volunteers/preview", {
    method: "POST",
    formData,
  });
}

export function applyVolunteersImport(
  payload: VolunteersApplyRequest
): Promise<VolunteersApplyResponse> {
  return apiRequest<VolunteersApplyResponse>("/import/volunteers/apply", {
    method: "POST",
    json: payload,
  });
}

// --- M2 Live Endpoints ---

export function getSwapCandidates(
  shiftId: string
): Promise<SwapCandidatesResponse> {
  return apiRequest<SwapCandidatesResponse>(
    `/shifts/${encodeURIComponent(shiftId)}/swap-candidates`
  );
}

export function swapShiftVolunteer(
  shiftId: string,
  payload: SwapRequest
): Promise<SwapResponse> {
  return apiRequest<SwapResponse>(
    `/shifts/${encodeURIComponent(shiftId)}/swap`,
    {
      method: "POST",
      json: payload,
    }
  );
}

export function listOpenShifts(): Promise<OpenShiftsResponse> {
  return apiRequest<OpenShiftsResponse>("/volunteer/open-shifts");
}

export function signupForShift(
  shiftId: string
): Promise<VolunteerSignupResponse> {
  return apiRequest<VolunteerSignupResponse>(
    `/volunteer/shifts/${encodeURIComponent(shiftId)}/signup`,
    { method: "POST" }
  );
}

export function dropShift(
  shiftId: string,
  payload?: DropShiftRequest
): Promise<DropShiftResponse> {
  return apiRequest<DropShiftResponse>(
    `/volunteer/shifts/${encodeURIComponent(shiftId)}/drop`,
    {
      method: "POST",
      json: payload ?? {},
    }
  );
}

export function updateMyAvailability(
  payload: UpdateAvailabilityRequest
): Promise<UpdateAvailabilityResponse> {
  return apiRequest<UpdateAvailabilityResponse>("/volunteer/me/availability", {
    method: "PUT",
    json: payload,
  });
}

export function applyWalkIn(
  payload: WalkInApplyRequest
): Promise<WalkInApplyResponse> {
  return apiRequest<WalkInApplyResponse>("/volunteers/apply", {
    method: "POST",
    json: payload,
  });
}

export function withdrawMyApplication(): Promise<WithdrawApplicationResponse> {
  return apiRequest<WithdrawApplicationResponse>("/volunteer/me/application", {
    method: "DELETE",
  });
}

export function listNotifications(params?: {
  unread_only?: boolean;
  limit?: number;
  event_id?: string;
  category?: NotificationCategory;
  all_events?: boolean;
}): Promise<NotificationsResponse> {
  return apiRequest<NotificationsResponse>("/notifications", {
    query: params,
  });
}

export function markNotificationRead(
  notificationId: number,
  eventId?: string
): Promise<NotificationItem> {
  return apiRequest<NotificationItem>(
    `/notifications/${encodeURIComponent(String(notificationId))}/read`,
    {
      method: "POST",
      query: eventId ? { event_id: eventId } : undefined,
    }
  );
}

export function markAllNotificationsRead(): Promise<ReadAllNotificationsResponse> {
  return apiRequest<ReadAllNotificationsResponse>("/notifications/read-all", {
    method: "POST",
  });
}

export function listEventLog(params?: {
  event_type?: string;
  shift_id?: string;
  limit?: number;
}): Promise<EventLogResponse> {
  return apiRequest<EventLogResponse>("/events/log", {
    query: params,
  });
}

// --- V3 Wave 1: Admin Account Management (Variant A) ---

export interface ListAccountsParams {
  role?: Role;
  status?: AccountStatus;
  search?: string;
  limit?: number;
}

export function listAccounts(
  params?: ListAccountsParams
): Promise<AccountsListResponse> {
  return apiRequest<AccountsListResponse>("/admin/accounts", {
    query: params ? { ...params } : undefined,
  });
}

export function createAccount(
  payload: AccountCreateRequest
): Promise<PlatformAccount> {
  return apiRequest<PlatformAccount>("/admin/accounts", {
    method: "POST",
    json: payload,
  });
}

export function updateAccount(
  accountId: string,
  payload: AccountUpdateRequest
): Promise<PlatformAccount> {
  return apiRequest<PlatformAccount>(
    `/admin/accounts/${encodeURIComponent(accountId)}`,
    {
      method: "PATCH",
      json: payload,
    }
  );
}

export function importAccountsCsv(file: File): Promise<AccountsImportReport> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<AccountsImportReport>("/admin/accounts/import", {
    method: "POST",
    formData,
  });
}

export function promoteGuestVolunteer(
  eventId: string,
  volunteerId: string
): Promise<PromoteAccountResponse> {
  return apiRequest<PromoteAccountResponse>(
    `/admin/events/${encodeURIComponent(eventId)}/volunteers/${encodeURIComponent(volunteerId)}/promote-account`,
    { method: "POST" }
  );
}

// --- V3 Wave 1: Events Catalog, Editing, Approval & Enrollment ---

export interface ListEventsParams {
  search?: string;
  location?: string;
  day?: DayCode;
  category?: string;
  post?: string;
  beginner_friendly?: boolean;
  status?: EventStatus;
}

export function listEvents(
  params?: ListEventsParams
): Promise<EventsListResponse> {
  return apiRequest<EventsListResponse>("/events", {
    query: params ? { ...params } : undefined,
  });
}

export function getEvent(eventId: string): Promise<EventDetail> {
  return apiRequest<EventDetail>(`/events/${encodeURIComponent(eventId)}`);
}

export function createEvent(payload: EventCreateRequest): Promise<EventDetail> {
  return apiRequest<EventDetail>("/events", {
    method: "POST",
    json: payload,
  });
}

export function updateEvent(
  eventId: string,
  payload: EventUpdateRequest
): Promise<EventDetail> {
  return apiRequest<EventDetail>(`/events/${encodeURIComponent(eventId)}`, {
    method: "PATCH",
    json: payload,
  });
}

export function deleteEvent(eventId: string): Promise<EventDeleteResponse> {
  return apiRequest<EventDeleteResponse>(
    `/events/${encodeURIComponent(eventId)}`,
    { method: "DELETE" }
  );
}

export function approveEvent(
  eventId: string,
  payload: EventApproveRequest
): Promise<EventDetail> {
  return apiRequest<EventDetail>(
    `/admin/events/${encodeURIComponent(eventId)}/approve`,
    {
      method: "POST",
      json: payload,
    }
  );
}

export function setEventStaff(
  eventId: string,
  payload: EventStaffPutRequest
): Promise<EventDetail> {
  return apiRequest<EventDetail>(
    `/events/${encodeURIComponent(eventId)}/staff`,
    {
      method: "PUT",
      json: payload,
    }
  );
}

export function enrollInEvent(eventId: string): Promise<EventEnrollResponse> {
  return apiRequest<EventEnrollResponse>(
    `/events/${encodeURIComponent(eventId)}/enroll`,
    { method: "POST" }
  );
}

export function unenrollFromEvent(
  eventId: string
): Promise<EventEnrollResponse> {
  return apiRequest<EventEnrollResponse>(
    `/events/${encodeURIComponent(eventId)}/enroll`,
    { method: "DELETE" }
  );
}

// --- V3 Wave 2: Governance, Charter, Anonymous Complaints, Dossier & Certificate ---

export function getCharter(): Promise<CharterDocument> {
  return apiRequest<CharterDocument>("/charter");
}

export function updateCharter(
  payload: CharterUpdateRequest
): Promise<CharterDocument> {
  return apiRequest<CharterDocument>("/admin/charter", {
    method: "PUT",
    json: payload,
  });
}

export function listComplaintTargets(params?: {
  event_id?: string;
}): Promise<ComplaintTargetsResponse> {
  return apiRequest<ComplaintTargetsResponse>("/complaints/targets", {
    query: params ? { ...params } : undefined,
  });
}

export function submitComplaint(
  payload: ComplaintCreateRequest
): Promise<ComplaintCreateResponse> {
  return apiRequest<ComplaintCreateResponse>("/complaints", {
    method: "POST",
    json: payload,
  });
}

export interface ListAdminComplaintsParams {
  status?: ComplaintStatus;
  target_role?: ComplaintTargetRole;
  event_id?: string;
  limit?: number;
}

export function listAdminComplaints(
  params?: ListAdminComplaintsParams
): Promise<ComplaintsListResponse> {
  return apiRequest<ComplaintsListResponse>("/admin/complaints", {
    query: params ? { ...params } : undefined,
  });
}

export function updateAdminComplaint(
  complaintId: number,
  payload: ComplaintUpdateRequest
): Promise<ComplaintItem> {
  return apiRequest<ComplaintItem>(
    `/admin/complaints/${encodeURIComponent(String(complaintId))}`,
    {
      method: "PATCH",
      json: payload,
    }
  );
}

export function getVolunteerDossier(
  volunteerId: string,
  params?: { event_id?: string }
): Promise<VolunteerDossier> {
  return apiRequest<VolunteerDossier>(
    `/volunteers/${encodeURIComponent(volunteerId)}/dossier`,
    {
      query: params ? { ...params } : undefined,
    }
  );
}

export function getMyCertificate(): Promise<VolunteerCertificate> {
  return apiRequest<VolunteerCertificate>("/volunteer/me/certificate");
}

// --- V3 Wave 2: Voluntary Anonymous Trainings ---

export interface ListTrainingsParams {
  status?: TrainingStatus;
  category?: string;
  search?: string;
}

export function listTrainings(
  params?: ListTrainingsParams
): Promise<TrainingsListResponse> {
  return apiRequest<TrainingsListResponse>("/trainings", {
    query: params ? { ...params } : undefined,
  });
}

export function getTraining(trainingId: string): Promise<TrainingDetail> {
  return apiRequest<TrainingDetail>(
    `/trainings/${encodeURIComponent(trainingId)}`
  );
}

export function createTraining(
  payload: TrainingCreateRequest
): Promise<TrainingDetail> {
  return apiRequest<TrainingDetail>("/trainings", {
    method: "POST",
    json: payload,
  });
}

export function updateTraining(
  trainingId: string,
  payload: TrainingUpdateRequest
): Promise<TrainingDetail> {
  return apiRequest<TrainingDetail>(
    `/trainings/${encodeURIComponent(trainingId)}`,
    {
      method: "PATCH",
      json: payload,
    }
  );
}

export function reviewTraining(
  trainingId: string,
  payload: TrainingReviewRequest
): Promise<TrainingDetail> {
  return apiRequest<TrainingDetail>(
    `/admin/trainings/${encodeURIComponent(trainingId)}/review`,
    {
      method: "POST",
      json: payload,
    }
  );
}

export function completeTraining(
  trainingId: string,
  payload: TrainingCompleteRequest
): Promise<TrainingCompleteResponse> {
  return apiRequest<TrainingCompleteResponse>(
    `/trainings/${encodeURIComponent(trainingId)}/complete`,
    {
      method: "POST",
      json: payload,
    }
  );
}

// --- V3 Wave 2: 72h Confirmation & 24h Reminders ---

export function sendShiftReminders(
  shiftId: string,
  payload: ShiftReminderRequest
): Promise<ShiftReminderResponse> {
  return apiRequest<ShiftReminderResponse>(
    `/shifts/${encodeURIComponent(shiftId)}/reminders`,
    {
      method: "POST",
      json: payload,
    }
  );
}

export function confirmVolunteerShift(
  shiftId: string,
  payload: ShiftConfirmRequest
): Promise<ShiftConfirmResponse> {
  return apiRequest<ShiftConfirmResponse>(
    `/volunteer/shifts/${encodeURIComponent(shiftId)}/confirm`,
    {
      method: "POST",
      json: payload,
    }
  );
}

// --- V3 Wave 3: Venue & Post Maps and Staff Profiles ---

export function getEventMap(eventId: string): Promise<EventMapResponse> {
  return apiRequest<EventMapResponse>(
    `/events/${encodeURIComponent(eventId)}/map`
  );
}

export function updatePostLocation(
  eventId: string,
  postKey: string,
  payload: PostLocationUpdateRequest
): Promise<PostLocationUpdateResponse> {
  return apiRequest<PostLocationUpdateResponse>(
    `/events/${encodeURIComponent(eventId)}/posts/${encodeURIComponent(postKey)}/location`,
    {
      method: "PUT",
      json: payload,
    }
  );
}

export function getStaffProfile(accountId: string): Promise<StaffProfile> {
  return apiRequest<StaffProfile>(
    `/staff/${encodeURIComponent(accountId)}/profile`
  );
}

export function updateMyStaffProfile(
  payload: StaffProfileUpdateRequest
): Promise<StaffProfile> {
  return apiRequest<StaffProfile>("/staff/me/profile", {
    method: "PATCH",
    json: payload,
  });
}

// --- V3 Wave 3: P2P Swap Board & Daily Route Puzzle ---

export function listSwapRequests(params?: {
  event_id?: string;
}): Promise<SwapRequestsListResponse> {
  return apiRequest<SwapRequestsListResponse>("/volunteer/swap-requests", {
    query: params ? { ...params } : undefined,
  });
}

export function createSwapRequest(
  shiftId: string,
  payload?: SwapRequestCreateRequest
): Promise<SwapRequestCreateResponse> {
  return apiRequest<SwapRequestCreateResponse>(
    `/volunteer/shifts/${encodeURIComponent(shiftId)}/swap-request`,
    {
      method: "POST",
      json: payload ?? {},
    }
  );
}

export function cancelSwapRequest(
  requestId: number
): Promise<SwapRequestCancelResponse> {
  return apiRequest<SwapRequestCancelResponse>(
    `/volunteer/swap-requests/${encodeURIComponent(String(requestId))}`,
    { method: "DELETE" }
  );
}

export function acceptSwapRequest(
  requestId: number
): Promise<SwapRequestAcceptResponse> {
  return apiRequest<SwapRequestAcceptResponse>(
    `/volunteer/swap-requests/${encodeURIComponent(String(requestId))}/accept`,
    { method: "POST" }
  );
}

export function getSystemMode(): Promise<SystemModeResponse> {
  return apiRequest<SystemModeResponse>("/system/mode");
}

export function getDailyPuzzle(): Promise<DailyPuzzleResponse> {
  return apiRequest<DailyPuzzleResponse>("/community/daily-puzzle");
}

export function completeDailyPuzzle(
  payload: PuzzleCompleteRequest
): Promise<PuzzleCompleteResponse> {
  return apiRequest<PuzzleCompleteResponse>(
    "/community/daily-puzzle/complete",
    {
      method: "POST",
      json: payload,
    }
  );
}

// --- V4: Event Covers & Admin Email Outbox ---

export function uploadEventCover(
  eventId: string,
  file: File
): Promise<EventDetail> {
  const formData = new FormData();
  formData.append("file", file);
  return apiRequest<EventDetail>(
    `/events/${encodeURIComponent(eventId)}/cover`,
    {
      method: "POST",
      formData,
    }
  );
}

export function deleteEventCover(eventId: string): Promise<EventDetail> {
  return apiRequest<EventDetail>(
    `/events/${encodeURIComponent(eventId)}/cover`,
    { method: "DELETE" }
  );
}

export function listEmailOutbox(params?: {
  status?: string;
  category?: string;
  event_id?: string;
  limit?: number;
}): Promise<EmailOutboxListResponse> {
  return apiRequest<EmailOutboxListResponse>("/admin/email-outbox", {
    query: params ? { ...params } : undefined,
  });
}

export function resendEmailOutbox(emailId: number): Promise<EmailOutboxItem> {
  return apiRequest<EmailOutboxItem>(
    `/admin/email-outbox/${encodeURIComponent(String(emailId))}/resend`,
    { method: "POST" }
  );
}

// --- V5 Stretch: Private Volunteer Social Links ---

export function updateMySocialLinks(
  social_links: SocialLinks
): Promise<VolunteerSocialLinksResponse> {
  return apiRequest<VolunteerSocialLinksResponse>(
    "/volunteer/me/social-links",
    {
      method: "PUT",
      json: { social_links },
    }
  );
}

// --- V5 Stretch: Volunteer Skills ---

export function getSkillsCatalog(): Promise<SkillsCatalogResponse> {
  return apiRequest<SkillsCatalogResponse>("/skills/catalog");
}

export function updateMySkills(
  skills: string[]
): Promise<VolunteerSkillsResponse> {
  return apiRequest<VolunteerSkillsResponse>("/volunteer/me/skills", {
    method: "PUT",
    json: { skills },
  });
}
