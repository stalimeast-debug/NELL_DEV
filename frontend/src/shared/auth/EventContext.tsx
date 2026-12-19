import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  DEFAULT_EVENT_ID,
  getActiveEventId,
  setActiveEventId as setClientActiveEventId,
} from "../api/client";

const ACTIVE_EVENT_TITLE_KEY = "nell_v3_active_event_title";

function readStoredTitle(): string | null {
  try {
    return localStorage.getItem(ACTIVE_EVENT_TITLE_KEY);
  } catch {
    return null;
  }
}

function writeStoredTitle(title: string | null): void {
  try {
    if (title && title.trim()) {
      localStorage.setItem(ACTIVE_EVENT_TITLE_KEY, title.trim());
    } else {
      localStorage.removeItem(ACTIVE_EVENT_TITLE_KEY);
    }
  } catch {
    // Ignore storage errors.
  }
}

export interface EventContextValue {
  activeEventId: string;
  activeEventTitle: string | null;
  isDefaultEvent: boolean;
  setActiveEvent: (eventId: string, title?: string | null) => void;
  resetActiveEvent: () => void;
}

const EventContext = createContext<EventContextValue | null>(null);

export function EventProvider({ children }: { children: ReactNode }) {
  const [activeEventId, setEventIdState] = useState<string>(() =>
    getActiveEventId()
  );
  const [activeEventTitle, setEventTitleState] = useState<string | null>(() => {
    const current = getActiveEventId();
    return current === DEFAULT_EVENT_ID ? null : readStoredTitle();
  });

  const setActiveEvent = useCallback((eventId: string, title?: string | null) => {
    const normalized = eventId.trim() || DEFAULT_EVENT_ID;
    setClientActiveEventId(normalized);
    setEventIdState(normalized);
    if (normalized === DEFAULT_EVENT_ID) {
      writeStoredTitle(null);
      setEventTitleState(null);
    } else {
      const nextTitle = title !== undefined ? (title?.trim() || null) : null;
      writeStoredTitle(nextTitle);
      setEventTitleState(nextTitle);
    }
  }, []);

  const resetActiveEvent = useCallback(() => {
    setActiveEvent(DEFAULT_EVENT_ID, null);
  }, [setActiveEvent]);

  const value = useMemo<EventContextValue>(
    () => ({
      activeEventId,
      activeEventTitle,
      isDefaultEvent: activeEventId === DEFAULT_EVENT_ID,
      setActiveEvent,
      resetActiveEvent,
    }),
    [activeEventId, activeEventTitle, setActiveEvent, resetActiveEvent]
  );

  return (
    <EventContext.Provider value={value}>{children}</EventContext.Provider>
  );
}

export function useActiveEvent(): EventContextValue {
  const ctx = useContext(EventContext);
  if (!ctx) {
    throw new Error("useActiveEvent must be used inside EventProvider");
  }
  return ctx;
}
