interface Props {
  size?: number;
  className?: string;
  title?: string;
}

/** AC stroke monogram — cool slate A + accent C. */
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
        d="M7.5 24.25 L13.75 7.75 L20 24.25"
        stroke="#64748b"
        strokeWidth="2.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M10.15 18.35 H17.35"
        stroke="#64748b"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
      <path
        d="M24.6 9.55 C20.15 7.55 15.15 9.45 15.15 16 C15.15 22.55 20.15 24.45 24.6 22.45"
        stroke="#2563eb"
        strokeWidth="2.6"
        strokeLinecap="round"
      />
    </svg>
  );
}
