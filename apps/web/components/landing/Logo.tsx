// Algovect mark: an up-right vector (arrowhead) with speed trails behind it.
// Vector redraw of the brand logo so it stays sharp at every size.
export function Logo({ size = 20 }: { size?: number }) {
  const id = `av-${size}`;
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true">
      <defs>
        <linearGradient id={`${id}-head`} x1="16" y1="15" x2="27" y2="5" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#1B7FA8" />
          <stop offset="1" stopColor="#3FE0B0" />
        </linearGradient>
        <linearGradient id={`${id}-trail`} x1="9" y1="22" x2="20" y2="12" gradientUnits="userSpaceOnUse">
          <stop offset="0" stopColor="#0A2A5C" stopOpacity="0" />
          <stop offset="1" stopColor="#1F7BC0" />
        </linearGradient>
      </defs>
      {/* trails */}
      <path d="M19 13 L10.5 21.5" stroke={`url(#${id}-trail)`} strokeWidth="2" strokeLinecap="round" />
      <path d="M16.5 11 L10 15.5" stroke={`url(#${id}-trail)`} strokeWidth="1.6" strokeLinecap="round" />
      <path d="M21 15.5 L16.5 22" stroke={`url(#${id}-trail)`} strokeWidth="1.6" strokeLinecap="round" />
      <circle cx="8" cy="18.5" r="0.9" fill="#1F7BC0" opacity="0.6" />
      <circle cx="8.5" cy="23.5" r="0.9" fill="#1F7BC0" opacity="0.5" />
      <circle cx="13" cy="25" r="0.9" fill="#1F7BC0" opacity="0.5" />
      {/* arrowhead */}
      <path d="M27 5 L15 8.6 L20.6 11.4 L23.4 17 Z" fill={`url(#${id}-head)`} />
    </svg>
  );
}
