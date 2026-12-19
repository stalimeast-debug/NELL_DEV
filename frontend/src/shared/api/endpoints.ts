// Typed wrappers for all 15 /api/v1 contract endpoints plus devReset().

import type {
  AssignResponse,
  AutoAssignRequest,
  AutoAssignResult,
  AvailabilityStatus,
  CandidatesResponse,
  CheckinRequest,
  CheckinResponse,
  DayCode,
  ImportReport,
  ImportShiftsReport,
  LoginRequest,
  LoginResponse,
  MyScheduleResponse,
  PublicScheduleResponse,
  ShiftsResponse,
  UnassignResponse,
  User,
  VolunteerDetail,
  VolunteersResponse,
} from "../types/api";
import { apiRequest } from "./client";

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
