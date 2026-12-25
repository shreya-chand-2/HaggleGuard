export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 64 64"
      aria-hidden="true"
      focusable="false"
    >
      <rect width="64" height="64" rx="14" fill="var(--primary)" />
      <path
        d="M32 12 L50 20 V34 C50 44 42 51 32 55 C22 51 14 44 14 34 V20 Z"
        fill="none"
        stroke="var(--primary-contrast)"
        strokeWidth="4.5"
        strokeLinejoin="round"
      />
      <path
        d="M24 33 L30 39 L41 26"
        fill="none"
        stroke="var(--primary-contrast)"
        strokeWidth="4.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
