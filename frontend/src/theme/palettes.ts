export type PaletteId =
  | 'ocean'
  | 'forest'
  | 'sunset'
  | 'violet'
  | 'rose'
  | 'slate'
  | 'high-contrast';

export interface PaletteTokens {
  bg: string;
  surface: string;
  surfaceAlt: string;
  text: string;
  textMuted: string;
  border: string;
  primary: string;
  primaryHover: string;
  primaryContrast: string;
  success: string;
  successBg: string;
  warn: string;
  warnBg: string;
  danger: string;
  dangerBg: string;
  focus: string;
}

export interface PaletteDefinition {
  id: PaletteId;
  label: string;
  swatch: string;
  light: PaletteTokens;
  dark: PaletteTokens;
}

export const PALETTES: PaletteDefinition[] = [
  {
    id: 'ocean',
    label: 'Ocean',
    swatch: '#1d4ed8',
    light: {
      bg: '#f8fafc',
      surface: '#ffffff',
      surfaceAlt: '#eff6ff',
      text: '#0f172a',
      textMuted: '#475569',
      border: '#cbd5e1',
      primary: '#1d4ed8',
      primaryHover: '#1e40af',
      primaryContrast: '#ffffff',
      success: '#15803d',
      successBg: '#dcfce7',
      warn: '#92400e',
      warnBg: '#fef3c7',
      danger: '#b91c1c',
      dangerBg: '#fee2e2',
      focus: '#2563eb',
    },
    dark: {
      bg: '#0b1120',
      surface: '#111827',
      surfaceAlt: '#1e293b',
      text: '#f8fafc',
      textMuted: '#cbd5e1',
      border: '#334155',
      primary: '#60a5fa',
      primaryHover: '#93c5fd',
      primaryContrast: '#0b1120',
      success: '#4ade80',
      successBg: '#052e16',
      warn: '#fbbf24',
      warnBg: '#451a03',
      danger: '#f87171',
      dangerBg: '#450a0a',
      focus: '#60a5fa',
    },
  },
  {
    id: 'forest',
    label: 'Forest',
    swatch: '#156a3e',
    light: {
      bg: '#f4f9f5',
      surface: '#ffffff',
      surfaceAlt: '#e6f4ea',
      text: '#0f2417',
      textMuted: '#3b5545',
      border: '#b8d4c1',
      primary: '#156a3e',
      primaryHover: '#105230',
      primaryContrast: '#ffffff',
      success: '#14532d',
      successBg: '#dcfce7',
      warn: '#92400e',
      warnBg: '#fef3c7',
      danger: '#b91c1c',
      dangerBg: '#fee2e2',
      focus: '#156a3e',
    },
    dark: {
      bg: '#091610',
      surface: '#0f2119',
      surfaceAlt: '#193326',
      text: '#f0fdf4',
      textMuted: '#bbf7d0',
      border: '#2f5642',
      primary: '#4ade80',
      primaryHover: '#86efac',
      primaryContrast: '#052e16',
      success: '#4ade80',
      successBg: '#052e16',
      warn: '#fbbf24',
      warnBg: '#451a03',
      danger: '#f87171',
      dangerBg: '#450a0a',
      focus: '#4ade80',
    },
  },
  {
    id: 'sunset',
    label: 'Sunset',
    swatch: '#b54106',
    light: {
      bg: '#fffaf5',
      surface: '#ffffff',
      surfaceAlt: '#ffedd5',
      text: '#271408',
      textMuted: '#5c3b23',
      border: '#e5c5a3',
      primary: '#b54106',
      primaryHover: '#923405',
      primaryContrast: '#ffffff',
      success: '#15803d',
      successBg: '#dcfce7',
      warn: '#92400e',
      warnBg: '#fef3c7',
      danger: '#b91c1c',
      dangerBg: '#fee2e2',
      focus: '#b54106',
    },
    dark: {
      bg: '#160d07',
      surface: '#21140c',
      surfaceAlt: '#332013',
      text: '#fff7ed',
      textMuted: '#fed7aa',
      border: '#5c3b23',
      primary: '#fb923c',
      primaryHover: '#fdba74',
      primaryContrast: '#1c0e05',
      success: '#4ade80',
      successBg: '#052e16',
      warn: '#fbbf24',
      warnBg: '#451a03',
      danger: '#f87171',
      dangerBg: '#450a0a',
      focus: '#fb923c',
    },
  },
  {
    id: 'violet',
    label: 'Violet',
    swatch: '#6d28d9',
    light: {
      bg: '#faf7ff',
      surface: '#ffffff',
      surfaceAlt: '#f3e8ff',
      text: '#1e1133',
      textMuted: '#4f3d69',
      border: '#d3c2eb',
      primary: '#6d28d9',
      primaryHover: '#5b21b6',
      primaryContrast: '#ffffff',
      success: '#15803d',
      successBg: '#dcfce7',
      warn: '#92400e',
      warnBg: '#fef3c7',
      danger: '#b91c1c',
      dangerBg: '#fee2e2',
      focus: '#6d28d9',
    },
    dark: {
      bg: '#120b1f',
      surface: '#1b122d',
      surfaceAlt: '#291d42',
      text: '#faf5ff',
      textMuted: '#e9d5ff',
      border: '#473569',
      primary: '#c084fc',
      primaryHover: '#d8b4fe',
      primaryContrast: '#160726',
      success: '#4ade80',
      successBg: '#052e16',
      warn: '#fbbf24',
      warnBg: '#451a03',
      danger: '#f87171',
      dangerBg: '#450a0a',
      focus: '#c084fc',
    },
  },
  {
    id: 'rose',
    label: 'Rose',
    swatch: '#be123c',
    light: {
      bg: '#fff7f9',
      surface: '#ffffff',
      surfaceAlt: '#ffe4ec',
      text: '#2a0e18',
      textMuted: '#623344',
      border: '#e5bcc9',
      primary: '#be123c',
      primaryHover: '#9f1239',
      primaryContrast: '#ffffff',
      success: '#15803d',
      successBg: '#dcfce7',
      warn: '#92400e',
      warnBg: '#fef3c7',
      danger: '#9f1239',
      dangerBg: '#ffe4e6',
      focus: '#be123c',
    },
    dark: {
      bg: '#190910',
      surface: '#241019',
      surfaceAlt: '#381927',
      text: '#fff1f2',
      textMuted: '#fecdd3',
      border: '#633046',
      primary: '#fb7185',
      primaryHover: '#fda4af',
      primaryContrast: '#240610',
      success: '#4ade80',
      successBg: '#052e16',
      warn: '#fbbf24',
      warnBg: '#451a03',
      danger: '#fca5a5',
      dangerBg: '#450a0a',
      focus: '#fb7185',
    },
  },
  {
    id: 'slate',
    label: 'Slate',
    swatch: '#334155',
    light: {
      bg: '#f8fafc',
      surface: '#ffffff',
      surfaceAlt: '#e2e8f0',
      text: '#0f172a',
      textMuted: '#475569',
      border: '#cbd5e1',
      primary: '#334155',
      primaryHover: '#1e293b',
      primaryContrast: '#ffffff',
      success: '#15803d',
      successBg: '#dcfce7',
      warn: '#92400e',
      warnBg: '#fef3c7',
      danger: '#b91c1c',
      dangerBg: '#fee2e2',
      focus: '#334155',
    },
    dark: {
      bg: '#09090b',
      surface: '#18181b',
      surfaceAlt: '#27272a',
      text: '#fafafa',
      textMuted: '#d4d4d8',
      border: '#3f3f46',
      primary: '#e4e4e7',
      primaryHover: '#f4f4f5',
      primaryContrast: '#09090b',
      success: '#4ade80',
      successBg: '#052e16',
      warn: '#fbbf24',
      warnBg: '#451a03',
      danger: '#f87171',
      dangerBg: '#450a0a',
      focus: '#e4e4e7',
    },
  },
  {
    id: 'high-contrast',
    label: 'High contrast',
    swatch: '#000000',
    light: {
      bg: '#ffffff',
      surface: '#ffffff',
      surfaceAlt: '#f2f2f2',
      text: '#000000',
      textMuted: '#1a1a1a',
      border: '#000000',
      primary: '#000000',
      primaryHover: '#1a1a1a',
      primaryContrast: '#ffffff',
      success: '#004d1a',
      successBg: '#e6ffe6',
      warn: '#5c2d00',
      warnBg: '#fff5cc',
      danger: '#8a0000',
      dangerBg: '#ffe6e6',
      focus: '#000000',
    },
    dark: {
      bg: '#000000',
      surface: '#000000',
      surfaceAlt: '#1a1a1a',
      text: '#ffffff',
      textMuted: '#f2f2f2',
      border: '#ffffff',
      primary: '#ffffff',
      primaryHover: '#e5e5e5',
      primaryContrast: '#000000',
      success: '#80ff9f',
      successBg: '#00260d',
      warn: '#ffe066',
      warnBg: '#2e2200',
      danger: '#ff8a8a',
      dangerBg: '#2e0000',
      focus: '#ffffff',
    },
  },
];

function linearize(channel: number): number {
  const s = channel / 255;
  return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
}

export function relativeLuminance(hex: string): number {
  const clean = hex.replace('#', '');
  const r = parseInt(clean.slice(0, 2), 16);
  const g = parseInt(clean.slice(2, 4), 16);
  const b = parseInt(clean.slice(4, 6), 16);
  return 0.2126 * linearize(r) + 0.7152 * linearize(g) + 0.0722 * linearize(b);
}

export function contrastRatio(hexA: string, hexB: string): number {
  const lumA = relativeLuminance(hexA);
  const lumB = relativeLuminance(hexB);
  const lighter = Math.max(lumA, lumB);
  const darker = Math.min(lumA, lumB);
  return (lighter + 0.05) / (darker + 0.05);
}
