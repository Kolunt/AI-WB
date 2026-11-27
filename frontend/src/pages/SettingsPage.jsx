import { useCallback, useEffect, useState } from "react";
import { deleteJson, getJson, patchJson, postJson } from "../api";
import AgentsScenariosPanel from "./AgentsScenariosPanel";

const ROUTE_NAMES = ["review", "launch", "embed", "draft_copy"];

const ROUTE_LABELS = {
  review: "Разбор инцидентов",
  launch: "Запуск кампаний",
  embed: "Эмбеддинги (память)",
  draft_copy: "Тексты черновиков",
};

const MODE_OPTIONS = [
  { value: "free", label: "Бесплатный роутер (openrouter/free)" },
  { value: "model", label: "Конкретная модель" },
  { value: "auto", label: "OpenRouter Auto" },
];

const MODEL_PRESET_CUSTOM = "__custom__";
const GIGACHAT_MODEL_CUSTOM = "__gigachat_custom__";

const GIGACHAT_MODEL_PRESETS = [
  { value: "GigaChat", label: "GigaChat" },
  { value: "GigaChat-Pro", label: "GigaChat-Pro" },
  { value: "GigaChat-Max", label: "GigaChat-Max" },
  { value: "GigaChat-2", label: "GigaChat-2" },
  { value: "GigaChat-2-Pro", label: "GigaChat-2-Pro" },
  { value: "GigaChat-2-Max", label: "GigaChat-2-Max" },
];

const MODEL_PRESETS = [
  { value: "openrouter/free", label: "openrouter/free" },
  { value: "openrouter/auto", label: "openrouter/auto" },
  { value: "nvidia/nemotron-3-embed-1b:free", label: "nvidia/nemotron-3-embed-1b:free" },
  { value: "google/gemini-2.0-flash-exp:free", label: "google/gemini-2.0-flash-exp:free" },
  { value: "meta-llama/llama-3.3-70b-instruct:free", label: "meta-llama/llama-3.3-70b-instruct:free" },
];

const TABS = [
  { id: "connections", label: "Подключения" },
  { id: "llm", label: "Агенты и LLM" },
  { id: "data", label: "Данные и слив" },
  { id: "infra", label: "Инфраструктура" },
];

function modelPresetValue(model) {
  if (!model) return "";
  if (MODEL_PRESETS.some((p) => p.value === model)) return model;
  return MODEL_PRESET_CUSTOM;
}

function gigachatModelPresetValue(model) {
  if (!model) return "";
  if (GIGACHAT_MODEL_PRESETS.some((p) => p.value === model)) return model;
  return GIGACHAT_MODEL_CUSTOM;
}

function ConnectionBadge({ ok }) {
  return (
    <span className={`connection-badge${ok ? " connection-badge--ok" : " connection-badge--muted"}`}>
      {ok ? "Настроено" : "Не задано"}
    </span>
  );
}

function EnvFieldStatus({ preview, configured, text }) {
  if (text) {
    return <span className="env-field-status env-field-status--ok">В .env: {text}</span>;
  }
  if (preview || configured) {
    return (
      <span className="env-field-status env-field-status--ok">
        В .env {preview || "(задан)"}
      </span>
    );
  }
  return <span className="env-field-status env-field-status--muted">Не задан в .env</span>;
}

export default function SettingsPage() {
  const [settings, setSettings] = useState(null);
  const [msg, setMsg] = useState("");
  const [tab, setTab] = useState("connections");
  const [envForm, setEnvForm] = useState({});
  const [policyForm, setPolicyForm] = useState({});
  const [llmRoutes, setLlmRoutes] = useState({});
  const [llmSubTab, setLlmSubTab] = useState("models");
  const [maxInvites, setMaxInvites] = useState([]);
  const [maxSubscribers, setMaxSubscribers] = useState([]);
  const [inviteModal, setInviteModal] = useState(null);
  const [inviteLabel, setInviteLabel] = useState("");
  const [lastEnvPreviews, setLastEnvPreviews] = useState({});

  const loadMaxLists = useCallback(() => {
    getJson("/api/settings/max/invites")
      .then((r) => setMaxInvites(r.invites || []))
      .catch(() => setMaxInvites([]));
    getJson("/api/settings/max/subscribers")
      .then((r) => setMaxSubscribers(r.subscribers || []))
      .catch(() => setMaxSubscribers([]));
  }, []);

  const load = useCallback(() => {
    getJson("/api/settings").then((s) => {
      setSettings(s);
      setPolicyForm({
        stats_poll_window_days: s.policy?.effective?.stats_poll_window_days,
        stats_backfill_max_days: s.policy?.effective?.stats_backfill_max_days,
        stats_backfill_chunk_days: s.policy?.effective?.stats_backfill_chunk_days,
        stats_backfill_auto_on_startup: s.policy?.effective?.stats_backfill_auto_on_startup ?? true,
        chart_default_days: s.policy?.effective?.chart_default_days,
        openrouter_daily_cap_usd: s.policy?.effective?.openrouter_daily_cap_usd,
        poll_stats_interval_minutes: s.policy?.effective?.poll_stats_interval_minutes,
        poll_budgets_interval_minutes: s.policy?.effective?.poll_budgets_interval_minutes,
        burn_window_minutes: s.policy?.effective?.burn_window_minutes,
        burn_min_spend_window_rub: s.policy?.effective?.burn_min_spend_window_rub,
        burn_daily_limit_pct_window: s.policy?.effective?.burn_daily_limit_pct_window,
        min_margin_ratio: s.policy?.effective?.min_margin_ratio,
      });
      const routes = s.llm_routes?.effective?.routes || {};
      setLlmRoutes(routes);
    });
    loadMaxLists();
  }, [loadMaxLists]);

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  const flash = (text) => {
    setMsg(text);
    setTimeout(() => setMsg(""), 5000);
  };

  const savePolicy = async () => {
    try {
      await patchJson("/api/settings/policy", policyForm);
      flash("Политика сохранена (SQLite override)");
      load();
    } catch (e) {
      alert(e.message);
    }
  };

  const saveLlmRoutes = async () => {
    try {
      await patchJson("/api/settings/llm", { routes: llmRoutes });
      flash("Маршруты LLM сохранены");
      load();
    } catch (e) {
      alert(e.message);
    }
  };

  const saveEnv = async () => {
    const values = {};
    Object.entries(envForm).forEach(([k, v]) => {
      if (v && String(v).trim()) values[k] = String(v).trim();
    });
    if (!Object.keys(values).length) {
      alert("Введите хотя бы одно значение");
      return;
    }
    try {
      const r = await patchJson("/api/settings/env", { values });
      if (r.previews) {
        setLastEnvPreviews((prev) => ({ ...prev, ...r.previews }));
      }
      setEnvForm({});
      const keys = r.updated?.length ? r.updated.join(", ") : Object.keys(values).join(", ");
      flash(`Ключи записаны в .env (${keys}) — перезапустите агент`);
      load();
    } catch (e) {
      alert(e.message);
    }
  };

  const updateRoute = (name, patch) => {
    const r = llmRoutes[name] || {};
    setLlmRoutes({ ...llmRoutes, [name]: { ...r, ...patch } });
  };

  const onModeChange = (name, mode) => {
    const r = llmRoutes[name] || {};
    const next = { ...r, mode };
    if (mode === "model" && !next.model) {
      next.model = MODEL_PRESETS[2].value;
    }
    if (mode !== "model") {
      next.model = null;
    }
    updateRoute(name, next);
  };

  const onModelPresetChange = (name, preset) => {
    if (preset === MODEL_PRESET_CUSTOM) {
      updateRoute(name, { model: llmRoutes[name]?.model || "" });
      return;
    }
    updateRoute(name, { model: preset });
  };

  const testWb = () =>
    postJson("/api/settings/test/wb")
      .then((r) => flash(r.ok ? `WB OK, кампаний: ${r.adverts_count}` : r.error))
      .catch((e) => alert(e.message));

  const testOr = () =>
    postJson("/api/settings/test/openrouter")
      .then((r) => flash(r.ok ? `OpenRouter OK, dim=${r.embedding_dim}` : r.error))
      .catch((e) => alert(e.message));

  const testGigachat = () =>
    postJson("/api/settings/test/gigachat")
      .then((r) => flash(r.ok ? `GigaChat OK (${r.model}): ${r.reply || "—"}` : r.error))
      .catch((e) => alert(e.message));

  const testMax = () =>
    postJson("/api/settings/test/max")
      .then((r) => flash(r.ok ? `MAX OK: ${r.bot}` : r.error))
      .catch((e) => alert(e.message));

  const registerMaxWebhook = () =>
    postJson("/api/settings/max/webhook/register")
      .then((r) => {
        if (r.ok) flash(`Webhook зарегистрирован: ${r.webhook_url}`);
        else alert(r.error || "Ошибка регистрации");
        load();
      })
      .catch((e) => alert(e.message));

  const createMaxInvite = async () => {
    const label = inviteLabel.trim();
    if (!label) {
      alert("Укажите описание (для кого код)");
      return;
    }
    try {
      const r = await postJson("/api/settings/max/invites", { label });
      setInviteModal({ code: r.code, expires_at: r.expires_at });
      setInviteLabel("");
      loadMaxLists();
    } catch (e) {
      alert(e.message);
    }
  };

  const deleteMaxInvite = (id) =>
    deleteJson(`/api/settings/max/invites/${id}`)
      .then(() => loadMaxLists())
      .catch((e) => alert(e.message));

  const revokeMaxSubscriber = (id) =>
    deleteJson(`/api/settings/max/subscribers/${id}`)
      .then(() => loadMaxLists())
      .catch((e) => alert(e.message));

  const copyInviteCode = (code) => {
    navigator.clipboard?.writeText(code).then(() => flash("Код скопирован"));
  };

  const startBackfill = () =>
    postJson("/api/backfill/stats").then(() => load()).catch((e) => alert(e.message));

  const resetBackfillCursor = () =>
    postJson("/api/settings/backfill/reset").then(() => flash("Курсор backfill сброшен")).then(load);

  const resetPolicy = () =>
    deleteJson("/api/settings/policy").then(() => load()).catch((e) => alert(e.message));

  const resetLlm = () =>
    deleteJson("/api/settings/llm").then(() => load()).catch((e) => alert(e.message));

  if (!settings) return <p>Загрузка…</p>;

  const c = settings.connections || {};
  const data = settings.data || {};
  const usage = settings.llm_usage || {};

  const previewFor = (envKey, slice) => lastEnvPreviews[envKey] || slice?.preview_last4 || null;
  const configuredFor = (envKey, slice) => Boolean(slice?.configured || previewFor(envKey, slice));

  const gigachatEnvGrid = (
    <div className="form-grid">
      <label>
        GIGACHAT_CREDENTIALS
        <input
          type="password"
          autoComplete="off"
          value={envForm.GIGACHAT_CREDENTIALS || ""}
          onChange={(e) => setEnvForm({ ...envForm, GIGACHAT_CREDENTIALS: e.target.value })}
        />
        <EnvFieldStatus
          preview={previewFor("GIGACHAT_CREDENTIALS", c.gigachat)}
          configured={configuredFor("GIGACHAT_CREDENTIALS", c.gigachat)}
        />
      </label>
      <label>
        GIGACHAT_SCOPE
        <input
          value={envForm.GIGACHAT_SCOPE || ""}
          placeholder="GIGACHAT_API_PERS"
          onChange={(e) => setEnvForm({ ...envForm, GIGACHAT_SCOPE: e.target.value })}
        />
      </label>
      <label>
        GIGACHAT_MODEL
        <select
          value={gigachatModelPresetValue(envForm.GIGACHAT_MODEL)}
          onChange={(e) => {
            const v = e.target.value;
            if (v === GIGACHAT_MODEL_CUSTOM) {
              setEnvForm({
                ...envForm,
                GIGACHAT_MODEL: envForm.GIGACHAT_MODEL || "",
              });
            } else {
              setEnvForm({ ...envForm, GIGACHAT_MODEL: v });
            }
          }}
        >
          <option value="">— по умолчанию (GigaChat в агенте) —</option>
          {GIGACHAT_MODEL_PRESETS.map((p) => (
            <option key={p.value} value={p.value}>{p.label}</option>
          ))}
          <option value={GIGACHAT_MODEL_CUSTOM}>Другая (вручную)</option>
        </select>
        {gigachatModelPresetValue(envForm.GIGACHAT_MODEL) === GIGACHAT_MODEL_CUSTOM && (
          <input
            className="model-custom-input"
            placeholder="Имя модели из кабинета Сбера"
            value={envForm.GIGACHAT_MODEL || ""}
            onChange={(e) => setEnvForm({ ...envForm, GIGACHAT_MODEL: e.target.value })}
          />
        )}
        <EnvFieldStatus
          text={
            (envForm.GIGACHAT_MODEL && String(envForm.GIGACHAT_MODEL).trim()) ||
            c.gigachat?.model ||
            null
          }
        />
        <span className="hint">
          Для теста и дефолта; маршруты review/launch в llm.yaml могут задавать свои model
        </span>
      </label>
    </div>
  );

  return (
    <>
      <h1>Настройки</h1>
      {settings.restart_required && (
        <div className="card card-warn">
          <strong>Перезапустите агент</strong> после смены ключей в .env
          (docker compose restart ai-wb или перезапуск python -m ai_wb.main).
        </div>
      )}
      {msg && <p className="hint">{msg}</p>}

      <div className="settings-tabs" role="tablist">
        {TABS.map((t) => (
          <button
            key={t.id}
            type="button"
            role="tab"
            aria-selected={tab === t.id}
            className={`settings-tab${tab === t.id ? " active" : ""}`}
            onClick={() => setTab(t.id)}
          >
            {t.label}
          </button>
        ))}
      </div>

      {tab === "connections" && (
        <div className="card" role="tabpanel">
          <h2 className="settings-section-head">
            Wildberries <ConnectionBadge ok={configuredFor("WB_TOKEN", c.wb)} />
          </h2>
          <div className="form-grid">
            <label>
              WB_TOKEN
              <input
                type="password"
                autoComplete="off"
                value={envForm.WB_TOKEN || ""}
                onChange={(e) => setEnvForm({ ...envForm, WB_TOKEN: e.target.value })}
              />
              <EnvFieldStatus
                preview={previewFor("WB_TOKEN", c.wb)}
                configured={configuredFor("WB_TOKEN", c.wb)}
              />
            </label>
            <label>
              WB_ANALYTICS_TOKEN
              <input
                type="password"
                autoComplete="off"
                value={envForm.WB_ANALYTICS_TOKEN || ""}
                onChange={(e) => setEnvForm({ ...envForm, WB_ANALYTICS_TOKEN: e.target.value })}
              />
              <EnvFieldStatus
                preview={previewFor("WB_ANALYTICS_TOKEN", c.wb_analytics)}
                configured={configuredFor("WB_ANALYTICS_TOKEN", c.wb_analytics)}
              />
            </label>
          </div>
          <div className="btn-toolbar">
            <button type="button" className="btn-secondary" onClick={testWb}>Проверить WB</button>
          </div>

          <h2 className="settings-section-head">
            OpenRouter <ConnectionBadge ok={configuredFor("OPENROUTER_API_KEY", c.openrouter)} />
          </h2>
          <p className="hint">Эмбеддинги (Qdrant) и probe circuit.</p>
          <div className="form-grid">
            <label>
              OPENROUTER_API_KEY
              <input
                type="password"
                autoComplete="off"
                value={envForm.OPENROUTER_API_KEY || ""}
                onChange={(e) => setEnvForm({ ...envForm, OPENROUTER_API_KEY: e.target.value })}
              />
              <EnvFieldStatus
                preview={previewFor("OPENROUTER_API_KEY", c.openrouter)}
                configured={configuredFor("OPENROUTER_API_KEY", c.openrouter)}
              />
            </label>
          </div>
          <div className="btn-toolbar">
            <button type="button" className="btn-secondary" onClick={testOr}>Проверить OpenRouter</button>
          </div>

          <h2 className="settings-section-head">
            GigaChat <ConnectionBadge ok={configuredFor("GIGACHAT_CREDENTIALS", c.gigachat)} />
          </h2>
          <p className="hint">Chat crew (review / launch / draft_copy).</p>
          {gigachatEnvGrid}
          <div className="btn-toolbar">
            <button type="button" className="btn-secondary" onClick={testGigachat}>Проверить GigaChat</button>
          </div>

          <h2 className="settings-section-head">
            Qdrant и почта{" "}
            <ConnectionBadge
              ok={
                Boolean(c.qdrant?.has_api_key || previewFor("QDRANT_API_KEY", null)) ||
                Boolean(c.smtp?.password_configured || previewFor("SMTP_PASSWORD", null))
              }
            />
          </h2>
          <p className="hint">Qdrant URL — вкладка «Инфраструктура».</p>
          <div className="form-grid">
            <label>
              QDRANT_API_KEY
              <input
                type="password"
                autoComplete="off"
                value={envForm.QDRANT_API_KEY || ""}
                onChange={(e) => setEnvForm({ ...envForm, QDRANT_API_KEY: e.target.value })}
              />
              <EnvFieldStatus
                preview={lastEnvPreviews.QDRANT_API_KEY || c.qdrant?.api_key_preview}
                configured={Boolean(c.qdrant?.has_api_key || lastEnvPreviews.QDRANT_API_KEY)}
              />
            </label>
            <label>
              SMTP_PASSWORD
              <input
                type="password"
                autoComplete="off"
                value={envForm.SMTP_PASSWORD || ""}
                onChange={(e) => setEnvForm({ ...envForm, SMTP_PASSWORD: e.target.value })}
              />
              <EnvFieldStatus
                preview={lastEnvPreviews.SMTP_PASSWORD || c.smtp?.password_preview}
                configured={Boolean(c.smtp?.password_configured || lastEnvPreviews.SMTP_PASSWORD)}
              />
            </label>
            <label>
              SMTP_USER
              <input
                value={envForm.SMTP_USER || ""}
                onChange={(e) => setEnvForm({ ...envForm, SMTP_USER: e.target.value })}
              />
              <EnvFieldStatus
                text={envForm.SMTP_USER?.trim() || c.smtp?.user || null}
              />
            </label>
          </div>

          <h2 className="settings-section-head">
            MAX <ConnectionBadge ok={configuredFor("MAX_BOT_TOKEN", c.max)} />
          </h2>
          <p className="hint">
            Бот
            {c.max?.webhook?.https_required && (
              <>
                {" · "}
                <strong>Нужен публичный HTTPS в APP_PUBLIC_URL</strong> (вкладка «Инфраструктура») для webhook
              </>
            )}
            {c.max?.webhook?.registered && c.max?.webhook?.registered_at && (
              <> · webhook с {c.max.webhook.registered_at.slice(0, 19)}</>
            )}
            {c.max?.webhook?.last_error && (
              <> · ошибка webhook: {c.max.webhook.last_error}</>
            )}
          </p>
          <div className="form-grid">
            <label>
              MAX_BOT_TOKEN
              <input
                type="password"
                autoComplete="off"
                value={envForm.MAX_BOT_TOKEN || ""}
                onChange={(e) => setEnvForm({ ...envForm, MAX_BOT_TOKEN: e.target.value })}
              />
              <EnvFieldStatus
                preview={previewFor("MAX_BOT_TOKEN", c.max)}
                configured={configuredFor("MAX_BOT_TOKEN", c.max)}
              />
            </label>
            <label>
              MAX_WEBHOOK_SECRET
              <input
                type="password"
                autoComplete="off"
                value={envForm.MAX_WEBHOOK_SECRET || ""}
                onChange={(e) => setEnvForm({ ...envForm, MAX_WEBHOOK_SECRET: e.target.value })}
              />
              <EnvFieldStatus
                preview={previewFor("MAX_WEBHOOK_SECRET", c.max?.webhook_secret)}
                configured={configuredFor("MAX_WEBHOOK_SECRET", c.max?.webhook_secret)}
              />
            </label>
          </div>
          <div className="btn-toolbar">
            <button type="button" className="btn-secondary" onClick={testMax}>Проверить MAX</button>
            <button
              type="button"
              className="btn-secondary"
              disabled={c.max?.webhook?.https_required}
              onClick={registerMaxWebhook}
            >
              Зарегистрировать webhook
            </button>
          </div>

          <h3>Коды привязки</h3>
          <div className="form-grid">
            <label>
              Описание (для кого)
              <input
                value={inviteLabel}
                onChange={(e) => setInviteLabel(e.target.value)}
                placeholder="Например: Иван, снабжение"
              />
            </label>
          </div>
          <div className="btn-toolbar">
            <button type="button" className="btn-secondary" onClick={createMaxInvite}>Создать код</button>
          </div>
          {inviteModal && (
            <div className="card card-warn">
              <p>
                Одноразовый код (скопируйте сейчас): <strong>{inviteModal.code}</strong>
              </p>
              <p className="hint">Действует до {inviteModal.expires_at?.slice(0, 19)}</p>
              <div className="btn-toolbar">
                <button type="button" className="btn-secondary" onClick={() => copyInviteCode(inviteModal.code)}>
                  Копировать
                </button>
                <button type="button" className="btn-secondary" onClick={() => setInviteModal(null)}>Закрыть</button>
              </div>
            </div>
          )}
          <table className="settings-llm-table">
            <thead>
              <tr>
                <th>Описание</th>
                <th>Создан</th>
                <th>Срок</th>
                <th>Использован</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {maxInvites.map((inv) => (
                <tr key={inv.id}>
                  <td>{inv.label}</td>
                  <td>{inv.created_at?.slice(0, 19) || "—"}</td>
                  <td>{inv.expires_at?.slice(0, 19) || "—"}</td>
                  <td>{inv.used_at ? inv.used_at.slice(0, 19) : "—"}</td>
                  <td>
                    {!inv.used_at && (
                      <button type="button" className="btn-danger" onClick={() => deleteMaxInvite(inv.id)}>
                        Отменить
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>

          <h3>Подписчики</h3>
          <table className="settings-llm-table">
            <thead>
              <tr>
                <th>Описание</th>
                <th>Chat</th>
                <th>Привязан</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {maxSubscribers.map((sub) => (
                <tr key={sub.id}>
                  <td>{sub.label}</td>
                  <td>{sub.chat_id}</td>
                  <td>{sub.linked_at?.slice(0, 19) || "—"}</td>
                  <td>
                    <button type="button" className="btn-danger" onClick={() => revokeMaxSubscriber(sub.id)}>
                      Отписать
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="hint">Подробнее: docs/max-bot.md</p>

          <div className="btn-toolbar connections-save-bar">
            <button type="button" className="btn-primary" onClick={saveEnv}>
              Сохранить все ключи в .env
            </button>
          </div>
          <p className="hint">После сохранения перезапустите агент (см. предупреждение вверху страницы).</p>
        </div>
      )}

      {tab === "llm" && (
        <div className="card" role="tabpanel">
          <h2>Агенты и LLM</h2>
          <div className="settings-subtabs">
            <button
              type="button"
              className={llmSubTab === "models" ? "subtab active" : "subtab"}
              onClick={() => setLlmSubTab("models")}
            >
              Модели
            </button>
            <button
              type="button"
              className={llmSubTab === "scenarios" ? "subtab active" : "subtab"}
              onClick={() => setLlmSubTab("scenarios")}
            >
              Сценарии и промпты
            </button>
          </div>
          <p className="hint">
            Ключи API — вкладка{" "}
            <button type="button" className="link-button" onClick={() => setTab("connections")}>
              Подключения
            </button>
            {" "}
            (badges «Настроено», под полями — «В .env …last4»). OpenRouter:{" "}
            {c.openrouter?.configured ? "ok" : "—"}, GigaChat: {c.gigachat?.configured ? "ok" : "—"}
            {" · "}
            Сегодня ${usage.daily_spend_usd?.toFixed(4) ?? "0"} / лимит ${usage.cap_usd}
            {usage.blocked_by_cap && " (лимит достигнут)"}
            {settings.agents?.source && ` · сценарии: ${settings.agents.source}`}
          </p>
          {llmSubTab === "scenarios" && (
            <AgentsScenariosPanel
              initialCrews={settings.agents?.effective?.crews || {}}
              initialCatalog={settings.agents?.catalog}
              wbWrite={settings.policy?.effective?.wb_write}
              agentsSource={settings.agents?.source}
              llmRoutes={settings.llm_routes?.effective?.routes || {}}
              onGoModels={() => setLlmSubTab("models")}
              onSaved={load}
              onFlash={flash}
            />
          )}
          {llmSubTab === "models" && (
          <>
          <div className="form-grid">
            <label>
              Суточный лимит USD (OpenRouter, учёт в llm_calls)
              <input
                type="number"
                step="0.1"
                value={policyForm.openrouter_daily_cap_usd ?? ""}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, openrouter_daily_cap_usd: parseFloat(e.target.value) })
                }
              />
            </label>
          </div>
          <p className="hint">
            Маршруты ниже — override `llm.yaml` (provider gigachat/openrouter, модели). См. docs/gigachat.md и llm-crewai.md
          </p>
          <table className="settings-llm-table">
            <thead>
              <tr>
                <th>Агент</th>
                <th>Режим</th>
                <th>Модель</th>
                <th>Free</th>
              </tr>
            </thead>
            <tbody>
              {ROUTE_NAMES.map((name) => {
                const r = llmRoutes[name] || {};
                const mode = r.mode || "free";
                const preset = modelPresetValue(r.model);
                const showCustom = mode === "model" && preset === MODEL_PRESET_CUSTOM;
                return (
                  <tr key={name}>
                    <td>
                      <strong>{ROUTE_LABELS[name]}</strong>
                      <div className="hint">{name}</div>
                    </td>
                    <td>
                      <select
                        value={mode}
                        onChange={(e) => onModeChange(name, e.target.value)}
                      >
                        {MODE_OPTIONS.map((o) => (
                          <option key={o.value} value={o.value}>{o.label}</option>
                        ))}
                      </select>
                    </td>
                    <td>
                      {mode === "model" ? (
                        <>
                          <select
                            value={preset}
                            onChange={(e) => onModelPresetChange(name, e.target.value)}
                          >
                            <option value="">— выберите —</option>
                            {MODEL_PRESETS.map((p) => (
                              <option key={p.value} value={p.value}>{p.label}</option>
                            ))}
                            <option value={MODEL_PRESET_CUSTOM}>Другая (вручную)</option>
                          </select>
                          {showCustom && (
                            <input
                              className="model-custom-input"
                              placeholder="provider/model:tag"
                              value={r.model || ""}
                              onChange={(e) => updateRoute(name, { model: e.target.value || null })}
                            />
                          )}
                        </>
                      ) : (
                        <span className="hint">
                          {mode === "free" ? "openrouter/free" : "openrouter/auto"}
                        </span>
                      )}
                    </td>
                    <td>
                      <input
                        type="checkbox"
                        checked={!!r.allow_free}
                        title="Разрешить режим free"
                        onChange={(e) => updateRoute(name, { allow_free: e.target.checked })}
                      />
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <p className="hint">
            Режим <em>free</em> и <em>auto</em> игнорируют поле модели. Источник: {settings.llm_routes?.source}
          </p>
          <div className="btn-toolbar">
            <button type="button" className="btn-primary" onClick={saveLlmRoutes}>Сохранить маршруты агентов</button>
            <button type="button" className="btn-primary" onClick={savePolicy}>Сохранить лимит USD</button>
            <button type="button" className="btn-danger" onClick={resetLlm}>Сбросить override LLM</button>
          </div>
          </>
          )}
        </div>
      )}

      {tab === "data" && (
        <div className="card" role="tabpanel">
          <h2>Опрос данных и детект слива</h2>
          <h3 className="settings-subhead">Интервалы</h3>
          <div className="form-grid form-grid-3">
            <label>
              Статистика (мин)
              <input
                type="number"
                min={5}
                max={60}
                value={policyForm.poll_stats_interval_minutes ?? ""}
                onChange={(e) =>
                  setPolicyForm({
                    ...policyForm,
                    poll_stats_interval_minutes: parseInt(e.target.value, 10),
                  })
                }
              />
            </label>
            <label>
              Бюджеты (мин)
              <input
                type="number"
                min={1}
                max={30}
                value={policyForm.poll_budgets_interval_minutes ?? ""}
                onChange={(e) =>
                  setPolicyForm({
                    ...policyForm,
                    poll_budgets_interval_minutes: parseInt(e.target.value, 10),
                  })
                }
              />
            </label>
            <label>
              Окно слива (мин)
              <input
                type="number"
                min={5}
                max={120}
                value={policyForm.burn_window_minutes ?? ""}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, burn_window_minutes: parseInt(e.target.value, 10) })
                }
              />
            </label>
          </div>
          <p className="hint">Интервалы опроса применяются без перезапуска (reschedule планировщика).</p>

          <h3 className="settings-subhead">Пороги слива и маржи</h3>
          <div className="form-grid form-grid-3">
            <label>
              Мин. траты за окно (₽)
              <input
                type="number"
                value={policyForm.burn_min_spend_window_rub ?? ""}
                onChange={(e) =>
                  setPolicyForm({
                    ...policyForm,
                    burn_min_spend_window_rub: parseFloat(e.target.value),
                  })
                }
              />
            </label>
            <label>
              % дневного лимита за окно
              <input
                type="number"
                step="0.01"
                value={policyForm.burn_daily_limit_pct_window ?? ""}
                onChange={(e) =>
                  setPolicyForm({
                    ...policyForm,
                    burn_daily_limit_pct_window: parseFloat(e.target.value),
                  })
                }
              />
            </label>
            <label>
              Мин. маржа (доля)
              <input
                type="number"
                step="0.01"
                value={policyForm.min_margin_ratio ?? ""}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, min_margin_ratio: parseFloat(e.target.value) })
                }
              />
            </label>
          </div>

          <h3 className="settings-subhead">История и графики</h3>
          <div className="form-grid form-grid-3">
            <label>
              Окно опроса stat (дней)
              <input
                type="number"
                value={policyForm.stats_poll_window_days ?? ""}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, stats_poll_window_days: parseInt(e.target.value, 10) })
                }
              />
            </label>
            <label>
              Backfill макс. (дней)
              <input
                type="number"
                value={policyForm.stats_backfill_max_days ?? ""}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, stats_backfill_max_days: parseInt(e.target.value, 10) })
                }
              />
            </label>
            <label>
              Backfill чанк (дней)
              <input
                type="number"
                value={policyForm.stats_backfill_chunk_days ?? ""}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, stats_backfill_chunk_days: parseInt(e.target.value, 10) })
                }
              />
            </label>
            <label>
              График кампаний (дней)
              <input
                type="number"
                value={policyForm.chart_default_days ?? ""}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, chart_default_days: parseInt(e.target.value, 10) })
                }
              />
            </label>
            <label className="checkbox-label">
              <input
                type="checkbox"
                checked={Boolean(policyForm.stats_backfill_auto_on_startup)}
                onChange={(e) =>
                  setPolicyForm({ ...policyForm, stats_backfill_auto_on_startup: e.target.checked })
                }
              />
              Автозагрузка истории при старте агента
            </label>
          </div>
          <div className="btn-toolbar">
            <button type="button" className="btn-primary" onClick={savePolicy}>Сохранить политику</button>
            <button type="button" className="btn-secondary" onClick={startBackfill}>Загрузить историю</button>
            <button type="button" className="btn-danger" onClick={resetBackfillCursor}>Сбросить курсор backfill</button>
          </div>
          {data.backfill_job?.state === "running" && (
            <p>
              Backfill: {data.backfill_job.phase} {data.backfill_job.chunk}/{data.backfill_job.chunks_total}
            </p>
          )}
          {data.stats_backfill_cursor_end && <p className="hint">Курсор: {data.stats_backfill_cursor_end}</p>}
          <p className="hint">Источник policy: {settings.policy?.source}</p>
        </div>
      )}

      {tab === "infra" && (
        <div className="card" role="tabpanel">
          <h2>Инфраструктура</h2>
          <p className="hint">Qdrant: {c.qdrant?.url || "—"}</p>
          <div className="form-grid">
            <label>
              QDRANT_URL
              <input
                value={envForm.QDRANT_URL || ""}
                onChange={(e) => setEnvForm({ ...envForm, QDRANT_URL: e.target.value })}
              />
            </label>
            <label>
              APP_PUBLIC_URL
              <input
                value={envForm.APP_PUBLIC_URL || ""}
                onChange={(e) => setEnvForm({ ...envForm, APP_PUBLIC_URL: e.target.value })}
              />
            </label>
          </div>
          <div className="btn-toolbar">
            <button type="button" className="btn-primary" onClick={saveEnv}>Сохранить в .env</button>
            <button type="button" className="btn-danger" onClick={resetPolicy}>Сбросить override policy</button>
          </div>
          <p className="hint">UI без авторизации — только localhost / доверенная сеть.</p>
        </div>
      )}
    </>
  );
}
