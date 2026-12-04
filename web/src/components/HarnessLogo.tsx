import type { ProviderKind } from "../../../shared/types";
import antigravityMark from "../assets/harness/antigravity.svg";
import claudeMark from "../assets/harness/claude-code.svg";
import codexMark from "../assets/harness/codex.svg";
import cursorMark from "../assets/harness/cursor.svg";
import piMark from "../assets/harness/pi.svg";

interface Props {
  provider: ProviderKind;
  size?: number;
  className?: string;
}

const MARKS: Record<ProviderKind, string> = {
  "claude-code": claudeMark,
  codex: codexMark,
  cursor: cursorMark,
  antigravity: antigravityMark,
  pi: piMark,
};

/**
 * Official brand marks from each vendor's public press / brand kit.
 * See `assets/harness/NOTICES.txt`. Trademarks belong to their owners.
 */
export function HarnessLogo({ provider, size = 18, className }: Props) {
  const src = MARKS[provider];
  if (!src) {
    return (
      <span
        className={className}
        style={{
          width: size,
          height: size,
          display: "inline-block",
          borderRadius: 4,
          background: "currentColor",
          opacity: 0.25,
        }}
        aria-hidden
      />
    );
  }
  return (
    <img
      src={src}
      width={size}
      height={size}
      alt=""
      className={className}
      draggable={false}
      style={{ width: size, height: size, objectFit: "contain" }}
      aria-hidden
    />
  );
}
