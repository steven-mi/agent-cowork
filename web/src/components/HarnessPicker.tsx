import { useEffect, useId, useRef, useState } from "react";
import {
  PROVIDER_LABELS,
  type ProviderKind,
} from "../../../shared/types";
import { HarnessLogo } from "./HarnessLogo";

interface Props {
  providers: ProviderKind[];
  value: ProviderKind | null;
  disabled?: boolean;
  onChange: (provider: ProviderKind) => void;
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

export function HarnessPicker({
  providers,
  value,
  disabled = false,
  onChange,
}: Props) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const listId = useId();

  useEffect(() => {
    setOpen(false);
  }, [value]);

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

  if (providers.length === 0) return null;

  const selected = value && providers.includes(value) ? value : providers[0];
  const label = PROVIDER_LABELS[selected];

  function choose(provider: ProviderKind) {
    setOpen(false);
    if (provider !== selected) onChange(provider);
  }

  return (
    <div className="model-picker harness-picker" ref={rootRef}>
      <button
        type="button"
        className="model-picker-trigger"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        aria-label={`Harness: ${label}`}
        disabled={disabled}
        onClick={() => setOpen((prev) => !prev)}
      >
        <HarnessLogo
          provider={selected}
          size={12}
          className="harness-picker-logo"
        />
        <span className="model-picker-name">{label}</span>
        <ChevronDown open={open} />
      </button>
      {open ? (
        <ul
          id={listId}
          className="model-picker-menu"
          role="listbox"
          aria-label="Coding harnesses"
        >
          {providers.map((provider) => {
            const active = provider === selected;
            return (
              <li key={provider} role="presentation">
                <button
                  type="button"
                  role="option"
                  aria-selected={active}
                  className={`model-picker-option${active ? " active" : ""}`}
                  onClick={() => choose(provider)}
                >
                  <HarnessLogo
                    provider={provider}
                    size={12}
                    className="harness-picker-logo"
                  />
                  <span>{PROVIDER_LABELS[provider]}</span>
                </button>
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
