// Typed wrappers for all 15 /api/v1 contract endpoints plus devReset().

import type {
  AssignResponse,
  AutoAssignRequest,
  AutoAssignResult,
  AvailabilityStatus,
  CandidatesResponse,
  CheckinRequest,
  CheckinResponse,
  CsvImportMode,
  DayCode,
  DeleteShiftResponse,
  DeleteVolunteerResponse,
  DemoVolunteersResponse,
  DropShiftRequest,
  DropShiftResponse,
  EventLogResponse,
  EventResetRequest,
  EventResetResponse,
  ImportReport,
  ImportShiftsReport,
  LoginRequest,
  LoginResponse,
  MyScheduleResponse,
  NotificationItem,
  NotificationsResponse,
  OpenShiftsResponse,
  PublicScheduleResponse,
  ReadAllNotificationsResponse,
  ShiftCreateRequest,
  ShiftsApplyRequest,
  ShiftsApplyResponse,
  ShiftsPreviewResponse,
  ShiftsResponse,
  ShiftUpdateRequest,
  ShiftUpdateResponse,
  ShiftWithAssignments,
  StatsOverviewResponse,
  SwapCandidatesResponse,
  SwapRequest,
  SwapResponse,
  UnassignResponse,
  UpdateAvailabilityRequest,
  UpdateAvailabilityResponse,
  User,
  VolunteerCreateRequest,
  VolunteerDetail,
  VolunteerLoginRequest,
  VolunteerMergeRequest,
  VolunteerMergeResponse,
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
  volunteerId: string
): Promise<UnassignResponse> {
  return apiRequest<UnassignResponse>(
    `/shifts/${encodeURIComponent(shiftId)}/assignments/${encodeURIComponent(volunteerId)}`,
    { method: "DELETE" }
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

export function getPublicSchedule(): Promise<PublicScheduleResponse> {
  return apiRequest<PublicScheduleResponse>("/public/schedule");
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
}): Promise<NotificationsResponse> {
  return apiRequest<NotificationsResponse>("/notifications", {
    query: params,
  });
}

export function markNotificationRead(
  notificationId: number
): Promise<NotificationItem> {
  return apiRequest<NotificationItem>(
    `/notifications/${encodeURIComponent(String(notificationId))}/read`,
    { method: "POST" }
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
