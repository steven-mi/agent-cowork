interface Props {
  size?: number;
  className?: string;
  title?: string;
}

/** Paired bars — cool-blue Apple-minimal (concept A). */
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
        d="M16.30 6.08L9.37 16.12L13.27 23.89"
        stroke="#7aa8e8"
        strokeWidth="5.89"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M22.63 6.08L16.11 16.04L22.57 25.92"
        stroke="#3b82f6"
        strokeWidth="5.89"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}
