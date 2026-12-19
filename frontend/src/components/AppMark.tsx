/**
 * The app icon in a palette's colours: the one in use (the header), or the two given (Settings).
 * Same drawing as scripts/make-icons.mjs; change both together.
 */
export function AppMark({ bg = 'var(--accent)', accent = 'var(--iconacc)' }: { bg?: string; accent?: string }) {
  return (
    <svg viewBox="0 0 512 512" width="34" height="34" aria-hidden="true">
      <rect width="512" height="512" fill={bg} />
      <g fill="none" stroke="#111" strokeWidth="28" strokeLinejoin="round" strokeLinecap="round">
        <path d="M116 236 256 120l140 116" />
        <rect x="150" y="212" width="212" height="180" rx="22" />
      </g>
      <g fill="#111">
        <rect x="186" y="260" width="40" height="34" rx="7" />
        <rect x="236" y="260" width="40" height="34" rx="7" />
        <rect x="286" y="260" width="40" height="34" rx="7" />
        <rect x="186" y="314" width="40" height="34" rx="7" />
        <rect x="236" y="314" width="40" height="34" rx="7" fill={accent} />
      </g>
    </svg>
  );
}
