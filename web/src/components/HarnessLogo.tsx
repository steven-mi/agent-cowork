import type { ProviderKind } from "../../../shared/types";

interface Props {
  provider: ProviderKind;
  size?: number;
  className?: string;
}

/**
 * Simple monochrome marks for harnesses. Trademark-respecting abstractions —
 * not official lockups — sized for Apple-minimal UI chrome.
 */
export function HarnessLogo({ provider, size = 18, className }: Props) {
  const common = {
    width: size,
    height: size,
    viewBox: "0 0 24 24",
    fill: "none",
    xmlns: "http://www.w3.org/2000/svg",
    className,
    "aria-hidden": true as const,
  };

  switch (provider) {
    case "claude-code":
      // Anthropic-style sparkle / asterisk
      return (
        <svg {...common}>
          <path
            d="M12 3.2L13.15 9.4L18.8 8.2L14.2 12L18.8 15.8L13.15 14.6L12 20.8L10.85 14.6L5.2 15.8L9.8 12L5.2 8.2L10.85 9.4L12 3.2Z"
            fill="currentColor"
          />
        </svg>
      );
    case "codex":
      // OpenAI-style hexagonal blossom (simplified)
      return (
        <svg {...common}>
          <path
            d="M12 3.5L16.2 5.9L18.5 10.2V13.8L16.2 18.1L12 20.5L7.8 18.1L5.5 13.8V10.2L7.8 5.9L12 3.5Z"
            stroke="currentColor"
            strokeWidth="1.6"
            strokeLinejoin="round"
          />
          <circle cx="12" cy="12" r="2.2" fill="currentColor" />
        </svg>
      );
    case "cursor":
      // Cursor wedge mark
      return (
        <svg {...common}>
          <path
            d="M6.2 4.5L17.8 12L10.6 13.7L8.2 19.8L6.2 4.5Z"
            fill="currentColor"
          />
        </svg>
      );
    case "antigravity":
      // Orbit / gravity ring
      return (
        <svg {...common}>
          <circle
            cx="12"
            cy="12"
            r="7.2"
            stroke="currentColor"
            strokeWidth="1.6"
          />
          <circle cx="12" cy="12" r="2.1" fill="currentColor" />
          <path
            d="M12 4.8V7.2M12 16.8V19.2M4.8 12H7.2M16.8 12H19.2"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
        </svg>
      );
    case "pi":
      // Greek pi — Pi coding agent
      return (
        <svg {...common}>
          <path
            d="M5.2 7.2H18.8M8.2 7.2V17.2C8.2 18.4 7.6 19.2 6.4 19.2M15.8 7.2V17.2C15.8 18.4 16.4 19.2 17.6 19.2"
            stroke="currentColor"
            strokeWidth="1.85"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
          <path
            d="M5.2 7.2C5.2 5.8 6.2 4.8 7.6 4.8H16.4"
            stroke="currentColor"
            strokeWidth="1.85"
            strokeLinecap="round"
          />
        </svg>
      );
    default:
      return (
        <svg {...common}>
          <circle
            cx="12"
            cy="12"
            r="7"
            stroke="currentColor"
            strokeWidth="1.6"
          />
        </svg>
      );
  }
}
