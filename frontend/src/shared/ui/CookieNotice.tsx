import { useState } from "react";
import { ShieldCheck } from "lucide-react";
import { Button } from "./Button";
import { Modal } from "./Modal";

export const STORAGE_NOTICE_ACK_KEY = "nell_v5_storage_notice_ack";

interface StorageKeyInfo {
  key: string;
  purpose: string;
  retention: string;
}

const ESSENTIAL_STORAGE_KEYS: readonly StorageKeyInfo[] = [
  {
    key: "nell_m0_token",
    purpose: "Keeps your current sign-in session authenticated with the API.",
    retention: "Until you sign out or clear browser storage.",
  },
  {
    key: "nell_v3_active_event_id",
    purpose: "Remembers which event workspace is currently selected.",
    retention: "Until you switch events or clear browser storage.",
  },
  {
    key: "nell_v3_active_event_title",
    purpose: "Displays the selected event name in the header immediately on load.",
    retention: "Until you switch events or clear browser storage.",
  },
  {
    key: "nell_v3_onboarding_dismissed",
    purpose: "Remembers if you dismissed the optional quick volunteer guide.",
    retention: "Until browser storage is cleared.",
  },
  {
    key: "nell_almanac_theme_mode",
    purpose: "Remembers your Winter Almanac vs Standard Daylight theme choice.",
    retention: "Until you toggle the theme or clear browser storage.",
  },
  {
    key: STORAGE_NOTICE_ACK_KEY,
    purpose: "Remembers that you dismissed this essential storage notice.",
    retention: "Until browser storage is cleared.",
  },
] as const;

export interface CookieNoticeProps {
  detailsOpen: boolean;
  onOpenDetails: () => void;
  onCloseDetails: () => void;
}

function readInitialDismissed(): boolean {
  if (typeof window === "undefined") return true;
  try {
    return window.localStorage.getItem(STORAGE_NOTICE_ACK_KEY) === "1";
  } catch {
    return false;
  }
}

export function CookieNotice({
  detailsOpen,
  onOpenDetails,
  onCloseDetails,
}: CookieNoticeProps) {
  const [dismissed, setDismissed] = useState<boolean>(readInitialDismissed);

  const handleAcknowledge = () => {
    try {
      window.localStorage.setItem(STORAGE_NOTICE_ACK_KEY, "1");
    } catch {
      // Ignore storage errors in restricted browsing modes.
    }
    setDismissed(true);
  };

  return (
    <>
      {!dismissed && (
        <div
          role="region"
          aria-label="Essential storage notice"
          className="no-print pointer-events-none fixed inset-x-0 bottom-20 z-[var(--z-header)] px-3 sm:px-6 lg:bottom-4"
        >
          <div
            style={{ boxShadow: "var(--shadow-float)" }}
            className="animate-ui-in pointer-events-auto mx-auto flex w-full max-w-3xl flex-col gap-3 rounded-[var(--radius-md)] bg-[var(--surface)] px-4 py-3 sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex min-w-0 items-start gap-2.5 sm:items-center">
              <ShieldCheck
                className="mt-0.5 h-4 w-4 shrink-0 text-[var(--accent)] sm:mt-0"
                strokeWidth={1.75}
                aria-hidden="true"
              />
              <p className="text-sm leading-snug text-[var(--text-secondary)]">
                Essential storage only — zero tracking or advertising cookies.
              </p>
            </div>
            <div className="flex shrink-0 items-center justify-end gap-2">
              <Button variant="secondary" size="md" onClick={onOpenDetails}>
                Details
              </Button>
              <Button variant="primary" size="md" onClick={handleAcknowledge}>
                Got it
              </Button>
            </div>
          </div>
        </div>
      )}

      <Modal
        open={detailsOpen}
        onClose={onCloseDetails}
        title="Cookies & Local Storage"
        subtitle="Essential storage only — zero tracking or advertising cookies."
        maxWidthClass="md:max-w-lg"
        footer={
          <>
            <Button variant="ghost" onClick={onCloseDetails}>
              Close
            </Button>
            {!dismissed && (
              <Button
                variant="primary"
                onClick={() => {
                  handleAcknowledge();
                  onCloseDetails();
                }}
              >
                Got it
              </Button>
            )}
          </>
        }
      >
        <div className="space-y-4">
          <p className="text-sm leading-relaxed text-[var(--text-secondary)]">
            This app sets zero third-party tracking, analytics, or advertising cookies. Only the browser{" "}
            <code className="rounded bg-[var(--surface-subtle)] px-1.5 py-0.5 font-mono text-xs text-[var(--text)]">
              localStorage
            </code>{" "}
            keys listed below are used so core features work reliably.
          </p>

          <ul className="divide-y divide-[var(--border)] rounded-[var(--radius-md)] bg-[var(--surface-subtle)] px-4">
            {ESSENTIAL_STORAGE_KEYS.map((item) => (
              <li key={item.key} className="space-y-1 py-3">
                <p className="font-mono text-xs font-semibold text-[var(--text)] break-all">
                  {item.key}
                </p>
                <p className="text-sm text-[var(--text-secondary)]">
                  {item.purpose}
                </p>
                <p className="text-xs text-[var(--text-muted)]">
                  Retention: {item.retention}
                </p>
              </li>
            ))}
          </ul>
        </div>
      </Modal>
    </>
  );
}
