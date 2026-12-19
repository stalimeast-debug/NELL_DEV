import type { ReactNode } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import type { Role } from "../types/api";
import { LoadingState } from "../ui/LoadingState";
import { homePathForRole, useAuth } from "./AuthContext";

export interface RequireRoleProps {
  roles: Role[];
  children: ReactNode;
}

export function RequireRole({ roles, children }: RequireRoleProps) {
  const { user, loading } = useAuth();
  const location = useLocation();

  if (loading) {
    return <LoadingState label="Checking your session..." />;
  }

  if (!user) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (!roles.includes(user.role)) {
    const homePath = homePathForRole(user.role);
    return (
      <div className="mx-auto max-w-md rounded-xl border border-amber-200 bg-amber-50 p-6 text-center">
        <h1 className="text-lg font-semibold text-amber-900">
          No access for your role
        </h1>
        <p className="mt-2 text-base text-amber-800">
          You are signed in as <strong>{user.role}</strong>, which does not have
          permission to view this page.
        </p>
        <Link
          to={homePath}
          className="mt-4 inline-flex min-h-[44px] items-center justify-center rounded-lg bg-slate-900 px-5 py-2 text-base font-medium text-white hover:bg-slate-800"
        >
          Go to your dashboard
        </Link>
      </div>
    );
  }

  return <>{children}</>;
}
