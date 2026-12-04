import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  HARNESS_MODE_CLI,
  HARNESS_MODES,
  harnessModeLabel,
  normalizeHarnessModeId,
  type ProviderKind,
} from "../../../shared/types";

interface Props {
  provider: ProviderKind;
  mode?: string | null;
  disabled?: boolean;
  onChange: (modeId: string) => void;
}

function ChevronDown({ open }: { open: boolean }) {
  return (
    <svg
      className={`model-picker-chevron${open ? " open" : ""}`}
      width="12"
      height="12"
      viewBox="0 0 12 12"
      aria-hidden
    >
      <path
        d="M2.5 4.25L6 7.75L9.5 4.25"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

export function ModePicker({
  provider,
  mode = null,
  disabled = false,
  onChange,
}: Props) {
  const meta = HARNESS_MODE_CLI[provider];
  const options = HARNESS_MODES[provider] ?? [];
  const wired = Boolean(meta?.wired) && options.length > 0;
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const listId = useId();

  useEffect(() => {
    setOpen(false);
  }, [provider]);

  useEffect(() => {
    if (!open) return;
    function onPointerDown(event: MouseEvent) {
      if (!rootRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    }
    function onKeyDown(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    document.addEventListener("mousedown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  const selected = normalizeHarnessModeId(provider, mode);
  const label = useMemo(
    () => harnessModeLabel(provider, mode),
    [provider, mode],
  );
  const title = !wired
    ? meta?.reason || "This harness has no agent mode CLI flag."
    : `Mode: ${label}`;

  function choose(id: string) {
    setOpen(false);
    if (id !== selected) onChange(id);
  }

  return (
    <div className="model-picker mode-picker" ref={rootRef}>
      <button
        type="button"
        className="model-picker-trigger"
        aria-haspopup={wired ? "listbox" : undefined}
        aria-expanded={wired ? open : undefined}
        aria-controls={wired ? listId : undefined}
        aria-label={title}
        title={title}
        disabled={disabled || !wired}
        onClick={() => {
          if (wired) setOpen((value) => !value);
        }}
      >
        <span className="model-picker-name">{label}</span>
        {wired ? <ChevronDown open={open} /> : null}
      </button>
      {open && wired ? (
        <ul
          id={listId}
          className="model-picker-menu"
          role="listbox"
          aria-label="Agent modes"
        >
          {options.map((opt) => {
            const active = opt.id === selected;
            return (
              <li key={opt.id} role="presentation">
                <button
                  type="button"
                  role="option"
                  aria-selected={active}
                  className={`model-picker-option${active ? " active" : ""}`}
                  onClick={() => choose(opt.id)}
                >
                  {opt.label}
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
