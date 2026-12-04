import { PROVIDER_LABELS, type AgentConfiguration, type HostIdentity } from "../../../shared/types";

interface Props {
  configs: AgentConfiguration[];
  dataDir: string;
  identity: HostIdentity | null;
  onEditConfig: (id: string) => void;
  onClose: () => void;
}

export function SettingsPage({
  configs,
  dataDir,
  identity,
  onEditConfig,
  onClose,
}: Props) {
  return (
    <main className="settings-page">
      <header className="settings-top">
        <div>
          <h2>Settings</h2>
          <p className="support">App preferences and configuration entry points.</p>
        </div>
        <button type="button" className="btn ghost" onClick={onClose}>
          Done
        </button>
      </header>

      <div className="settings-body">
        <section className="settings-section">
          <h3>This computer</h3>
          <p className="settings-lede">
            Local identity for Agent Cowork on this machine. Nothing is synced remotely.
          </p>
          <div className="settings-group">
            <div className="settings-identity">
              <div className="user-avatar lg" aria-hidden>
                {identity?.avatarDataUrl ? (
                  <img src={identity.avatarDataUrl} alt="" />
                ) : (
                  <span>{identity?.initials ?? "—"}</span>
                )}
              </div>
              <div>
                <div className="settings-identity-name">
                  {identity?.displayName ?? "…"}
                </div>
                <div className="settings-identity-meta">
                  {identity
                    ? `${identity.username}@${identity.hostname} · ${identity.os}`
                    : "Loading host identity…"}
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="settings-section">
          <h3>Data</h3>
          <p className="settings-lede">
            Profiles and secrets stay under the local data directory.
          </p>
          <div className="settings-group">
            <code className="settings-path">{dataDir || "—"}</code>
          </div>
        </section>

        <section className="settings-section">
          <h3>Configurations</h3>
          <p className="settings-lede">
            Open a harness profile to edit auth, binary path, workspace, and usage
            preferences.
          </p>
          <div className="settings-group">
            {configs.length === 0 ? (
              <p className="muted" style={{ padding: "14px 16px", margin: 0 }}>
                No configurations yet. Use New in the sidebar.
              </p>
            ) : (
              <ul className="settings-config-list">
                {configs.map((c) => (
                  <li key={c.id}>
                    <button
                      type="button"
                      className="settings-config-row"
                      onClick={() => onEditConfig(c.id)}
                    >
                      <span className="name">{c.name}</span>
                      <span className="meta">{PROVIDER_LABELS[c.provider]}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </section>

        <section className="settings-section">
          <h3>Preferences</h3>
          <p className="settings-lede">
            Harness selection lives next to the composer. Budgets stay quiet until
            Admin APIs or session adapters report live figures.
          </p>
          <div className="settings-group">
            <div className="settings-pref-row">
              <span>Theme</span>
              <span className="muted">System light (fixed)</span>
            </div>
            <div className="settings-pref-row">
              <span>First-run reuse</span>
              <span className="muted">Completed — re-detect from CLI later</span>
            </div>
          </div>
        </section>
      </div>
    </main>
  );
}
