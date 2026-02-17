import { useEffect, useState } from "react";
import { getSettings, patchSettings } from "../api";

export default function SettingsPage() {
  const [settings, setSettings] = useState(null);
  const [message, setMessage] = useState("");

  useEffect(() => {
    getSettings()
      .then(setSettings)
      .catch((err) => setMessage(err.response?.data?.detail || err.message));
  }, []);

  if (!settings) {
    return <div className="panel">Loading settings...</div>;
  }

  async function save() {
    try {
      const data = await patchSettings(settings);
      setSettings(data);
      setMessage("Settings saved");
    } catch (err) {
      setMessage(err.response?.data?.detail || err.message);
    }
  }

  return (
    <section className="panel stack">
      <h2>Runtime Settings</h2>
      {message && <p>{message}</p>}

      <label className="inline-toggle">
        <input
          type="checkbox"
          checked={settings.trace_enabled}
          onChange={(e) => setSettings({ ...settings, trace_enabled: e.target.checked })}
        />
        Trace enabled
      </label>

      <label className="inline-toggle">
        <input
          type="checkbox"
          checked={settings.raw_artifacts_enabled}
          onChange={(e) => setSettings({ ...settings, raw_artifacts_enabled: e.target.checked })}
        />
        Store raw artifacts
      </label>

      <label>
        Trace level
        <input
          value={settings.trace_level}
          onChange={(e) => setSettings({ ...settings, trace_level: e.target.value })}
        />
      </label>

      <label>
        Low confidence threshold
        <input
          type="number"
          step="0.01"
          min="0"
          max="1"
          value={settings.low_conf_threshold}
          onChange={(e) =>
            setSettings({ ...settings, low_conf_threshold: Number(e.target.value) })
          }
        />
      </label>

      <label>
        Fuzzy match threshold
        <input
          type="number"
          step="0.01"
          min="0"
          max="1"
          value={settings.fuzzy_match_threshold}
          onChange={(e) =>
            setSettings({ ...settings, fuzzy_match_threshold: Number(e.target.value) })
          }
        />
      </label>

      <button onClick={save}>Save Settings</button>
    </section>
  );
}
