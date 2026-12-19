import type { ReactNode } from "react";
import { BrowserRouter } from "react-router-dom";
import { AuthProvider } from "../shared/auth/AuthContext";
import { EventProvider } from "../shared/auth/EventContext";
import { ToastProvider } from "../shared/ui/ToastProvider";

export function AppProviders({ children }: { children: ReactNode }) {
  return (
    <BrowserRouter>
      <AuthProvider>
        <EventProvider>
          <ToastProvider>{children}</ToastProvider>
        </EventProvider>
      </AuthProvider>
    </BrowserRouter>
  );
}
