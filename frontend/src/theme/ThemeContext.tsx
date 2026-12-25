import { createContext, useContext, useEffect, useState, type ReactNode } from 'react';
import { PALETTES, type PaletteId } from './palettes';

export type ThemeMode = 'light' | 'dark' | 'system';

const MODE_KEY = 'haggleguard-theme';
const PALETTE_KEY = 'haggleguard-palette';
const VALID_PALETTES = new Set<string>(PALETTES.map((p) => p.id));

interface ThemeContextValue {
  theme: ThemeMode;
  setTheme: (next: ThemeMode) => void;
  palette: PaletteId;
  setPalette: (next: PaletteId) => void;
}

const ThemeContext = createContext<ThemeContextValue | undefined>(undefined);

function getInitialMode(): ThemeMode {
  try {
    const saved = window.localStorage.getItem(MODE_KEY);
    if (saved === 'light' || saved === 'dark' || saved === 'system') {
      return saved;
    }
  } catch {
    // ignore storage errors
  }
  return 'system';
}

function getInitialPalette(): PaletteId {
  try {
    const saved = window.localStorage.getItem(PALETTE_KEY);
    if (saved && VALID_PALETTES.has(saved)) {
      return saved as PaletteId;
    }
  } catch {
    // ignore storage errors
  }
  return 'ocean';
}

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [theme, setThemeState] = useState<ThemeMode>(getInitialMode);
  const [palette, setPaletteState] = useState<PaletteId>(getInitialPalette);

  useEffect(() => {
    const root = document.documentElement;
    if (theme === 'system') {
      root.removeAttribute('data-theme');
    } else {
      root.setAttribute('data-theme', theme);
    }
    try {
      window.localStorage.setItem(MODE_KEY, theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  useEffect(() => {
    document.documentElement.setAttribute('data-palette', palette);
    try {
      window.localStorage.setItem(PALETTE_KEY, palette);
    } catch {
      // ignore storage errors
    }
  }, [palette]);

  return (
    <ThemeContext.Provider
      value={{
        theme,
        setTheme: setThemeState,
        palette,
        setPalette: setPaletteState,
      }}
    >
      {children}
    </ThemeContext.Provider>
  );
}

// eslint-disable-next-line react-refresh/only-export-components
export function useTheme(): ThemeContextValue {
  const ctx = useContext(ThemeContext);
  if (!ctx) {
    throw new Error('useTheme must be used inside ThemeProvider');
  }
  return ctx;
}
