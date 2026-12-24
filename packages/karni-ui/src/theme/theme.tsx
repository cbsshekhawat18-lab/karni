/**
 * Light, dark or the system's choice, for the whole app.
 *
 *   <ThemeProvider>           // follows the system until the user picks
 *     <App />                 // <ThemeToggle /> anywhere lets them pick
 *   </ThemeProvider>
 *
 * The choice is kept per browser (localStorage) and applied as the `dark`
 * class on <html>, which is what @karni/ui's tokens switch on. Put
 * KARNI_THEME_SCRIPT in index.html's <head> (in a Vite app, `karniTheme()`
 * from `@karni/ui/vite` does) so the first paint already has the right
 * theme (no light flash before React starts).
 *
 * A light-only app: `<ThemeProvider only="light">` ignores any stored or
 * system choice, and `<ThemeToggle>` renders nothing, so the layout needs no
 * change. Pair it with `karniTheme({ only: "light" })`, which then adds no
 * script at all.
 */
import * as React from "react";
import { registerComponentRole } from "../lib/roles";
import { Button } from "../components/primitives/button";
import { MonitorIcon, MoonIcon, SunIcon } from "../components/primitives/icons";
import { THEME_STORAGE_KEY } from "./script";

registerComponentRole("theme-toggle", "ThemeToggle");

export type ThemePreference = "light" | "dark" | "system";
export type ResolvedTheme = "light" | "dark";

export { KARNI_THEME_SCRIPT, THEME_STORAGE_KEY } from "./script";

interface ThemeContextValue {
  /** What the user chose ("system" follows the operating system). */
  theme: ThemePreference;
  /** What is applied right now. */
  resolvedTheme: ResolvedTheme;
  setTheme: (theme: ThemePreference) => void;
  /** The one theme of a single-theme app (ThemeProvider's `only`), else undefined. */
  only?: ResolvedTheme;
}

const ThemeContext = React.createContext<ThemeContextValue | null>(null);

const DARK_QUERY = "(prefers-color-scheme: dark)";

function readStored(key: string): ThemePreference | null {
  try {
    const value = localStorage.getItem(key);
    return value === "light" || value === "dark" || value === "system" ? value : null;
  } catch {
    return null;
  }
}

function systemTheme(): ResolvedTheme {
  return typeof matchMedia === "function" && matchMedia(DARK_QUERY).matches ? "dark" : "light";
}

export interface ThemeProviderProps {
  /** Used until the user chooses, "system" by default. */
  defaultTheme?: ThemePreference;
  /** localStorage key for the user's choice. Change it to keep apps on one origin apart. */
  storageKey?: string;
  /** The element that gets the `dark` class, <html> by default. */
  target?: () => HTMLElement;
  /**
   * One theme for good ("light" for a light-only app): the stored and the
   * system's choice are ignored, and <ThemeToggle> renders nothing.
   */
  only?: ResolvedTheme;
  children?: React.ReactNode;
}

/** Rendered once around the app, it applies the user's theme choice and keeps it. */
export function ThemeProvider({
  defaultTheme = "system",
  storageKey = THEME_STORAGE_KEY,
  target,
  only,
  children,
}: ThemeProviderProps): React.ReactElement {
  const [chosen, setThemeState] = React.useState<ThemePreference>(
    () => readStored(storageKey) ?? defaultTheme,
  );
  const theme: ThemePreference = only ?? chosen;
  const [system, setSystem] = React.useState<ResolvedTheme>(systemTheme);

  React.useEffect(() => {
    if (typeof matchMedia !== "function") return undefined;
    const query = matchMedia(DARK_QUERY);
    const onChange = (): void => setSystem(query.matches ? "dark" : "light");
    query.addEventListener("change", onChange);
    return () => query.removeEventListener("change", onChange);
  }, []);

  const resolvedTheme: ResolvedTheme = theme === "system" ? system : theme;

  React.useEffect(() => {
    const element = target ? target() : document.documentElement;
    element.classList.toggle("dark", resolvedTheme === "dark");
    element.style.colorScheme = resolvedTheme;
  }, [resolvedTheme, target]);

  const setTheme = React.useCallback(
    (next: ThemePreference) => {
      if (only !== undefined) return; // one theme for good: nothing to choose or keep
      setThemeState(next);
      try {
        localStorage.setItem(storageKey, next);
      } catch {
        // Private windows and blocked storage: the choice lasts for this page.
      }
    },
    [storageKey, only],
  );

  const value = React.useMemo(
    () => ({ theme, resolvedTheme, setTheme, ...(only === undefined ? {} : { only }) }),
    [theme, resolvedTheme, setTheme, only],
  );
  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>;
}

/** Returns the theme choice and a setter, and throws a descriptive error outside ThemeProvider. */
export function useTheme(): ThemeContextValue {
  const value = React.useContext(ThemeContext);
  if (value === null) {
    throw new Error(
      "useTheme must be used within <ThemeProvider>. Wrap your app in <ThemeProvider> (from @karni/ui).",
    );
  }
  return value;
}

const NEXT: Record<ThemePreference, ThemePreference> = {
  light: "dark",
  dark: "system",
  system: "light",
};
const LABEL: Record<ThemePreference, string> = {
  light: "Light",
  dark: "Dark",
  system: "System",
};

export interface ThemeToggleProps {
  className?: string;
}

/**
 * One button that cycles Light → Dark → System. Its accessible name says the
 * current choice and the next one ("Theme: Dark. Switch to System"). Under
 * `<ThemeProvider only="light">` there is nothing to choose: it renders nothing.
 */
export function ThemeToggle({ className }: ThemeToggleProps): React.ReactElement | null {
  const { theme, setTheme, only } = useTheme();
  if (only !== undefined) return null;
  const Icon = theme === "light" ? SunIcon : theme === "dark" ? MoonIcon : MonitorIcon;
  const label = `Theme: ${LABEL[theme]}. Switch to ${LABEL[NEXT[theme]]}`;
  return (
    <Button
      variant="ghost"
      size="icon"
      className={className}
      aria-label={label}
      title={label}
      onClick={() => setTheme(NEXT[theme])}
    >
      <Icon className="h-4 w-4" />
    </Button>
  );
}
