import { useEffect, useRef, useState } from 'react';
import { PALETTES } from '../theme/palettes';
import { useTheme, type ThemeMode } from '../theme/ThemeContext';

const MODES: { id: ThemeMode; label: string }[] = [
  { id: 'light', label: 'Light' },
  { id: 'dark', label: 'Dark' },
  { id: 'system', label: 'System' },
];

export function ThemeMenu() {
  const { theme, setTheme, palette, setPalette } = useTheme();
  const [open, setOpen] = useState(false);
  const wrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    function onKey(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false);
    }
    function onClick(e: MouseEvent) {
      if (wrapRef.current && !wrapRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    }
    window.addEventListener('keydown', onKey);
    window.addEventListener('mousedown', onClick);
    return () => {
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('mousedown', onClick);
    };
  }, [open]);

  const activePalette = PALETTES.find((p) => p.id === palette) || PALETTES[0];

  return (
    <div className="theme-menu-wrap" ref={wrapRef}>
      <button
        type="button"
        className="btn btn-secondary"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-label="Theme and palette"
        onClick={() => setOpen((o) => !o)}
        style={{ padding: '0.4rem 0.7rem', fontSize: '0.88rem' }}
      >
        <span
          className="swatch-dot"
          style={{ backgroundColor: activePalette.swatch }}
          aria-hidden="true"
        />
        <span>Theme</span>
      </button>

      {open && (
        <div
          className="theme-popover"
          role="dialog"
          aria-label="Appearance settings"
        >
          <div className="label" style={{ marginBottom: '0.35rem' }}>
            Mode
          </div>
          <div className="mode-pills" role="group" aria-label="Theme mode">
            {MODES.map((m) => (
              <button
                key={m.id}
                type="button"
                className="mode-pill"
                aria-pressed={theme === m.id}
                onClick={() => setTheme(m.id)}
              >
                {m.label}
              </button>
            ))}
          </div>

          <div className="label" style={{ marginBottom: '0.35rem' }}>
            Palette
          </div>
          <div className="swatch-grid" role="group" aria-label="Colour palette">
            {PALETTES.map((p) => (
              <button
                key={p.id}
                type="button"
                className="swatch-btn"
                aria-pressed={palette === p.id}
                onClick={() => setPalette(p.id)}
              >
                <span
                  className="swatch-dot"
                  style={{ backgroundColor: p.swatch }}
                  aria-hidden="true"
                />
                <span>{p.label}</span>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
