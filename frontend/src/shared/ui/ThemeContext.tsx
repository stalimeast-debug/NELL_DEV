import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export type ThemeMode = "newyear" | "standard";

const STORAGE_KEY = "nell_almanac_theme_mode";

interface ThemeContextValue {
  themeMode: ThemeMode;
  setThemeMode: (mode: ThemeMode) => void;
  toggleThemeMode: () => void;
}

const ThemeContext = createContext<ThemeContextValue | null>(null);

function readInitialMode(): ThemeMode {
  if (typeof window === "undefined") return "newyear";
  try {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved === "newyear" || saved === "standard") return saved;
  } catch {
    // Ignore storage errors (private browsing / restricted storage).
  }
  return "newyear";
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [themeMode, setThemeModeState] = useState<ThemeMode>(readInitialMode);

  useEffect(() => {
    document.documentElement.dataset.mode = themeMode;
    try {
      window.localStorage.setItem(STORAGE_KEY, themeMode);
    } catch {
      // Ignore storage errors.
    }
  }, [themeMode]);

  const setThemeMode = useCallback((mode: ThemeMode) => {
    if (typeof document !== "undefined") {
      document.documentElement.dataset.mode = mode;
    }
    setThemeModeState(mode);
  }, []);

  const toggleThemeMode = useCallback(() => {
    setThemeModeState((prev) => {
      const next: ThemeMode = prev === "newyear" ? "standard" : "newyear";
      if (typeof document !== "undefined") {
        document.documentElement.dataset.mode = next;
      }
      return next;
    });
  }, []);

  const value = useMemo<ThemeContextValue>(
    () => ({
      themeMode,
      setThemeMode,
      toggleThemeMode,
    }),
    [themeMode, setThemeMode, toggleThemeMode]
  );

  return (
    <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
  );
}

export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error("useTheme must be used inside ThemeProvider");
  }
  return ctx;
}
