import { useEffect, useState } from "react";
import {
  HARNESS_MODEL_CLI,
  HARNESS_MODELS,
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

export function ModelPicker({
  provider,
  model = null,
  disabled = false,
  onChange,
}: Props) {
  const fallback = HARNESS_MODELS[provider] ?? HARNESS_MODELS["claude-code"];
  const [options, setOptions] = useState<HarnessModelOption[]>(fallback);
  const [loading, setLoading] = useState(false);
  const [live, setLive] = useState(false);
  const [query, setQuery] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setOptions(HARNESS_MODELS[provider] ?? HARNESS_MODELS["claude-code"]);
    setLive(false);
    setQuery(null);
    void api
      .harnessModels(provider)
      .then((result) => {
        if (cancelled) return;
        const next = result.options?.length ? result.options : fallback;
        setOptions(next);
        setLive(Boolean(result.live));
        setQuery(result.query ?? null);
      })
      .catch(() => {
        if (cancelled) return;
        setOptions(HARNESS_MODELS[provider] ?? HARNESS_MODELS["claude-code"]);
        setLive(false);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [provider]);

  const selected = normalizeHarnessModelId(model);
  const known = options.some((o) => o.id === selected);
  const cli = HARNESS_MODEL_CLI[provider];
  const hint = live
    ? `Live catalog${query ? ` · ${query}` : ""}`
    : loading
      ? "Refreshing models…"
      : cli.wired
        ? `Fallback list · passed as ${cli.flag}`
        : "Fallback list · saved for this harness";

  return (
    <div className="model-picker">
      <label className="model-picker-label" htmlFor="composer-model">
        Model
      </label>
      <select
        id="composer-model"
        className="model-picker-select"
        aria-label="Model for this harness"
        title={hint}
        disabled={disabled || loading}
        value={selected}
        onChange={(e) => onChange(e.target.value)}
      >
        {!known && selected !== "default" ? (
          <option value={selected}>{selected}</option>
        ) : null}
        {options.map((opt) => (
          <option key={opt.id} value={opt.id}>
            {opt.label}
          </option>
        ))}
      </select>
      <p className="model-picker-hint">{hint}</p>
    </div>
  );
}
