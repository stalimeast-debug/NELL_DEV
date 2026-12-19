import { Navigate, Route, Routes } from "react-router-dom";
import { AdminAccountsPage } from "../features/admin";
import { LoginPage } from "../features/auth";
import { CheckinDetailPage, CheckinShiftsPage } from "../features/checkin";
import { EventDetailPage, EventsCatalogPage } from "../features/events";
import { ImportPage } from "../features/import";
import { MySchedulePage, PublicSchedulePage } from "../features/schedule";
import { ShiftsPage } from "../features/shifts";
import { RequireRole } from "../shared/auth/RequireRole";
import { AppShell } from "../shared/ui/AppShell";

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<Navigate to="/schedule" replace />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/events" element={<EventsCatalogPage />} />
        <Route path="/events/:eventId" element={<EventDetailPage />} />
        <Route path="/schedule" element={<PublicSchedulePage />} />
        <Route
          path="/admin/accounts"
          element={
            <RequireRole roles={["admin"]}>
              <AdminAccountsPage />
            </RequireRole>
          }
        />
        <Route
          path="/my-schedule"
          element={
            <RequireRole roles={["volunteer"]}>
              <MySchedulePage />
            </RequireRole>
          }
        />
        <Route
          path="/import"
          element={
            <RequireRole roles={["organizer"]}>
              <ImportPage />
            </RequireRole>
          }
        />
        <Route
          path="/shifts"
          element={
            <RequireRole roles={["organizer"]}>
              <ShiftsPage />
            </RequireRole>
          }
        />
        <Route
          path="/checkin"
          element={
            <RequireRole roles={["coordinator", "organizer"]}>
              <CheckinShiftsPage />
            </RequireRole>
          }
        />
        <Route
          path="/checkin/:shiftId"
          element={
            <RequireRole roles={["coordinator", "organizer"]}>
              <CheckinDetailPage />
            </RequireRole>
          }
        />
        <Route path="*" element={<Navigate to="/schedule" replace />} />
      </Route>
    </Routes>
  );
}
