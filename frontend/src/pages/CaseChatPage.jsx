import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";

import { getJson, postForm, postJson } from "../api";
import BurnSummary from "../components/BurnSummary";

export default function CaseChatPage({ caseType }) {
  const { id } = useParams();
  const navigate = useNavigate();
  const [data, setData] = useState(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState(null);
  const [draft, setDraft] = useState("");
  const [limitRub, setLimitRub] = useState(3000);
  const [busy, setBusy] = useState(false);
  const [llmCircuit, setLlmCircuit] = useState(null);

  const apiBase = caseType === "anomaly" ? `/api/anomalies/${id}` : `/api/incidents/${id}`;
  const listPath = caseType === "anomaly" ? "/anomalies" : "/";

  const load = useCallback(() => {
    if (!id || id === "undefined") {
      setLoading(false);
      setLoadError("Некорректная ссылка (нет id). Откройте кейс из списка.");
      setData(null);
      return;
    }
    setLoading(true);
    setLoadError(null);
    const listUrl = caseType === "anomaly" ? "/api/anomalies" : "/api/incidents";

    getJson(apiBase)
      .then((d) => {
        setData(d);
        setLoadError(null);
      })
      .catch(async (e) => {
        const msg = String(e.message || e);
        if (msg.includes("404")) {
          try {
            const list = await getJson(listUrl);
            const row = list.find((x) => String(x.id) === String(id));
            if (row) {
              const messages = [];
              if (row.explanation) {
                messages.push({
                  id: "ex-fallback",
                  role: "assistant",
                  body: row.explanation,
                  meta: { action: row.suggested_action, source: "list_fallback" },
                });
              }
              setData({
                ...row,
                messages,
                can_review: caseType === "anomaly" && row.status === "explained",
                reexplain_pending: false,
                read_only: false,
                api_degraded: true,
              });
              setLoadError(
                "Чат API ещё не подключён на сервере. Выполните: docker compose restart ai-wb. Ниже — объяснение из списка; отправка сообщений может не работать.",
              );
              return;
            }
          } catch {
            /* ignore */
          }
          setData(null);
          setLoadError(
            "Карточка не найдена или уже закрыта. Если она есть в списке — перезапустите контейнер: docker compose restart ai-wb",
          );
          return;
        }
        setData(null);
        if (msg.includes("500")) {
          setLoadError(
            "Ошибка сервера при загрузке чата. Перезапустите ai-wb (docker compose restart ai-wb).",
          );
        } else {
          setLoadError(`Не удалось загрузить чат: ${msg}`);
        }
      })
      .finally(() => setLoading(false));
    getJson("/api/status")
      .then((s) => setLlmCircuit(s.llm_circuit || null))
      .catch(() => setLlmCircuit(null));
  }, [apiBase, id]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(() => {
    if (!data) return;
    const poll =
      data.status === "open" ||
      data.reexplain_pending ||
      (caseType === "anomaly" && data.status === "open" && !data.explanation);
    if (!poll) return;
    const t = setInterval(load, 10000);
    return () => clearInterval(t);
  }, [data, caseType, load]);

  const sendMessage = async (reexplain) => {
    const text = draft.trim();
    if (!text && !reexplain) return;
    setBusy(true);
    try {
      const r = await fetch(`${apiBase}/messages`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: text || undefined, reexplain: !!reexplain }),
      });
      if (!r.ok) {
        const err = await r.json().catch(() => ({}));
        if (r.status === 503) {
          alert("OpenRouter на паузе — переобъяснение недоступно.");
        } else {
          throw new Error(err.detail || `HTTP ${r.status}`);
        }
      }
      setDraft("");
      load();
    } catch (e) {
      alert(e.message);
    } finally {
      setBusy(false);
    }
  };

  const submitReview = async (verdict) => {
    const comment = draft.trim();
    if (!comment) {
      alert("Добавьте комментарий в поле ввода");
      return;
    }
    setBusy(true);
    try {
      const res = await postJson(`/api/anomalies/${id}/review`, { verdict, comment });
      setDraft("");
      if (res.incident_id) {
        navigate(`/incidents/${res.incident_id}`);
      } else {
        navigate(listPath);
      }
    } catch (e) {
      alert(e.message);
    } finally {
      setBusy(false);
    }
  };

  const dismiss = async () => {
    await postForm(`/incidents/${id}/dismiss`, {});
    load();
  };

  const pause = async () => {
    await postForm(`/incidents/${id}/pause`, {});
    load();
  };

  const limit = async () => {
    await postForm(`/incidents/${id}/daily_limit`, { limit_rub: String(limitRub) });
    load();
  };

  if (loading) {
    return (
      <p className="hint">
        <Link to={listPath}>← К списку</Link> — загрузка чата…
      </p>
    );
  }

  if (!data) {
    return (
      <div className="case-chat-empty">
        <p>
          <Link to={listPath}>← К списку</Link>
        </p>
        <p>{loadError || "Карточка недоступна."}</p>
        <p className="hint">
          API: <code>{apiBase}</code>
          {caseType === "anomaly" ? (
            <>
              {" "}
              · список: <Link to="/anomalies">Аномалии</Link>
            </>
          ) : (
            <>
              {" "}
              · список: <Link to="/">Инциденты</Link>
            </>
          )}
        </p>
        <button type="button" className="btn-secondary" onClick={load}>
          Повторить
        </button>
      </div>
    );
  }

  const titleRule = data.rule || data.metric || "кейс";
  const campaign = data.campaign_name || `кампания ${data.advert_id}`;

  return (
    <div className="case-chat">
      <p className="case-chat-back">
        <Link to={listPath}>← К списку</Link>
      </p>
      <header className="case-chat-header">
        <h1>
          #{data.id} · {titleRule} — {campaign}
        </h1>
        <span className="hint"> ({data.status})</span>
      </header>

      {(data.rule === "burn" || data.period === "legacy") && data.payload && (
        <BurnSummary payload={data.payload} />
      )}

      {data.review_error && !data.explanation && (
        <p className="hint">Разбор не выполнен: {data.review_error}</p>
      )}
      {data.reexplain_pending && <p className="hint">Агент обновляет объяснение…</p>}
      {loadError && data?.api_degraded && <p className="hint">{loadError}</p>}
      {llmCircuit?.paused && <p className="hint">OpenRouter на паузе.</p>}

      <div className="message-list">
        {(data.messages || []).map((m) => (
          <div key={m.id} className={`message message-${m.role}`}>
            <div className="message-meta">
              {m.role === "assistant" && "Агент"}
              {m.role === "user" && "Вы"}
              {m.role === "system" && "Система"}
              {m.meta?.action && <span className="hint"> · {m.meta.action}</span>}
              {m.meta?.verdict && <span className="hint"> · {m.meta.verdict}</span>}
            </div>
            <div className="message-body">{m.body}</div>
          </div>
        ))}
        {(!data.messages || data.messages.length === 0) && data.explanation && (
          <div className="message message-assistant">
            <div className="message-meta">Агент</div>
            <div className="message-body">{data.explanation}</div>
          </div>
        )}
      </div>

      {!data.read_only && !data.api_degraded && (
        <div className="case-chat-composer">
          <textarea
            rows={3}
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={
              caseType === "anomaly" && data.can_review
                ? "Комментарий для подтверждения / отклонения или уточнение агенту"
                : "Сообщение агенту"
            }
            disabled={busy}
          />
          <div className="btn-toolbar">
            <button type="button" className="btn-primary" disabled={busy} onClick={() => sendMessage(false)}>
              Отправить
            </button>
            <button type="button" className="btn-secondary" disabled={busy} onClick={() => sendMessage(true)}>
              Переобъяснить
            </button>
          </div>
        </div>
      )}

      {caseType === "anomaly" && data.can_review && !data.read_only && !data.api_degraded && (
        <div className="case-chat-actions">
          <button type="button" className="btn-primary" disabled={busy} onClick={() => submitReview("confirmed")}>
            Подтвердить инцидент
          </button>
          <button type="button" className="btn-danger" disabled={busy} onClick={() => submitReview("rejected")}>
            Не инцидент
          </button>
        </div>
      )}

      {caseType === "incident" && !data.read_only && (
        <div className="case-chat-actions incident-actions">
          <button type="button" className="btn-secondary" onClick={dismiss}>Закрыть</button>
          <button type="button" className="btn-primary" onClick={pause}>Пауза</button>
          <input
            type="number"
            aria-label="Дневной лимит ₽"
            value={limitRub}
            onChange={(e) => setLimitRub(e.target.value)}
          />
          <button type="button" className="btn-secondary" onClick={limit}>Лимит ₽</button>
        </div>
      )}

      {data.read_only && <p className="hint">Инцидент закрыт — только просмотр ленты.</p>}
    </div>
  );
}
