interface Props {
  size?: number;
  className?: string;
  title?: string;
}

/** Clipped-frame cowork mark — quiet cool blue, sharp radii. */
export function LogoMark({ size = 18, className, title = "Agent Cowork" }: Props) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      viewBox="0 0 32 32"
      width={size}
      height={size}
      fill="none"
      className={className}
      role="img"
      aria-label={title}
    >
      <path
        fill="#64748b"
        fillRule="evenodd"
        d="M7.5 4.5h12.2L27.5 12.3V24.5a3 3 0 0 1-3 3h-14a3 3 0 0 1-3-3v-17a3 3 0 0 1 3-3zm1.6 2.1c-.61 0-1.1.49-1.1 1.1v16.8c0 .61.49 1.1 1.1 1.1h14.2c.61 0 1.1-.49 1.1-1.1V13.05L18.85 6.6H9.1z"
      />
      <rect x="9.25" y="17.75" width="5.5" height="5.5" rx="1.15" fill="#64748b" />
      <rect x="17.25" y="8.75" width="5.5" height="5.5" rx="1.15" fill="#2563eb" />
    </svg>
  );
}
