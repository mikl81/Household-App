/**
 * The app icon in the header. Inline so its background follows the primary colour (--accent) at once.
 * Same drawing as scripts/make-icons.mjs; change both together.
 */
export function AppMark() {
  return (
    <svg viewBox="0 0 512 512" width="34" height="34" aria-hidden="true">
      <rect width="512" height="512" fill="var(--accent)" />
      <g fill="none" stroke="#111" strokeWidth="28" strokeLinejoin="round" strokeLinecap="round">
        <path d="M116 236 256 120l140 116" />
        <rect x="150" y="212" width="212" height="180" rx="22" />
      </g>
      <g fill="#111">
        <rect x="186" y="260" width="40" height="34" rx="7" />
        <rect x="236" y="260" width="40" height="34" rx="7" />
        <rect x="286" y="260" width="40" height="34" rx="7" />
        <rect x="186" y="314" width="40" height="34" rx="7" />
        <rect x="236" y="314" width="40" height="34" rx="7" fill="#ec4647" />
      </g>
    </svg>
  );
}
