import {
  HARNESS_MODEL_CLI,
  HARNESS_MODELS,
  normalizeHarnessModelId,
  type ProviderKind,
} from "../../../shared/types";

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
  const options = HARNESS_MODELS[provider] ?? HARNESS_MODELS["claude-code"];
  const selected = normalizeHarnessModelId(model);
  const known = options.some((o) => o.id === selected);
  const cli = HARNESS_MODEL_CLI[provider];
  const hint = cli.wired
    ? `Passed as ${cli.flag} when running`
    : "Saved for this harness · applied when the adapter runs";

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
        disabled={disabled}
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
