import { useCallback, useEffect, useState } from "react";

export type Theme = "light" | "dark";
const KEY = "ersa-ui-theme";   // the key the other Ersa web apps use, so the choice follows you between them
const COLORS: Record<Theme, string> = { dark: "#1b2628", light: "#e6ede9" };

export function initialTheme(): Theme {
  try {
    const stored = localStorage.getItem(KEY);
    if (stored === "light" || stored === "dark") return stored;
  } catch { /* storage may be blocked */ }
  return window.matchMedia?.("(prefers-color-scheme: light)").matches ? "light" : "dark";
}

export function useTheme(): [Theme, (theme: Theme) => void] {
  const [theme, setThemeState] = useState<Theme>(initialTheme);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    document.documentElement.style.background = COLORS[theme];
    document.documentElement.style.colorScheme = theme;
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", COLORS[theme]);
  }, [theme]);
  const setTheme = useCallback((next: Theme) => {
    try { localStorage.setItem(KEY, next); } catch { /* ignore */ }
    setThemeState(next);
  }, []);
  return [theme, setTheme];
}
