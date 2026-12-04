import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  HARNESS_MODELS,
  HARNESS_MODELS_REFRESHED_EVENT,
  normalizeHarnessModelId,
  type HarnessModelOption,
  type ProviderKind,
} from "../../../shared/types";
import { api } from "../lib/api";

interface Props {
  provider: ProviderKind;
  model?: string | null;
  disabled?: boolean;
  onChange: (modelId: string) => void;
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

export function ModelPicker({
  provider,
  model = null,
  disabled = false,
  onChange,
}: Props) {
  const fallback = HARNESS_MODELS[provider] ?? HARNESS_MODELS["claude-code"];
  const [options, setOptions] = useState<HarnessModelOption[]>(fallback);
  const [loading, setLoading] = useState(false);
  const [open, setOpen] = useState(false);
  const [reloadToken, setReloadToken] = useState(0);
  const rootRef = useRef<HTMLDivElement>(null);
  const listId = useId();

  useEffect(() => {
    function onRefreshed(event: Event) {
      const detail = (event as CustomEvent<{ provider?: ProviderKind }>).detail;
      if (detail?.provider && detail.provider !== provider) return;
      setReloadToken((value) => value + 1);
    }
    window.addEventListener(HARNESS_MODELS_REFRESHED_EVENT, onRefreshed);
    return () => {
      window.removeEventListener(HARNESS_MODELS_REFRESHED_EVENT, onRefreshed);
    };
  }, [provider]);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setOptions(HARNESS_MODELS[provider] ?? HARNESS_MODELS["claude-code"]);
    setOpen(false);
    void api
      .harnessModels(provider)
      .then((result) => {
        if (cancelled) return;
        setOptions(result.options?.length ? result.options : fallback);
      })
      .catch(() => {
        if (cancelled) return;
        setOptions(HARNESS_MODELS[provider] ?? HARNESS_MODELS["claude-code"]);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [provider, reloadToken, fallback]);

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

  const selected = normalizeHarnessModelId(model);
  const label = useMemo(() => {
    const match = options.find((o) => o.id === selected);
    if (match) return match.label;
    if (selected === "default") return "Default";
    return selected;
  }, [options, selected]);

  const menuOptions = useMemo(() => {
    if (options.some((o) => o.id === selected) || selected === "default") {
      return options;
    }
    return [{ id: selected, label: selected }, ...options];
  }, [options, selected]);

  function choose(id: string) {
    setOpen(false);
    if (id !== selected) onChange(id);
  }

  return (
    <div className="model-picker" ref={rootRef}>
      <button
        type="button"
        className="model-picker-trigger"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        aria-label={`Model: ${label}`}
        disabled={disabled || loading}
        onClick={() => setOpen((value) => !value)}
      >
        <span className="model-picker-name">{label}</span>
        <ChevronDown open={open} />
      </button>
      {open ? (
        <ul
          id={listId}
          className="model-picker-menu"
          role="listbox"
          aria-label="Models"
        >
          {menuOptions.map((opt) => {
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
