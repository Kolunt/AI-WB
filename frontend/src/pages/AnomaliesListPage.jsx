import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getJson, postJson } from "../api";

export default function AnomaliesListPage() {
  const [items, setItems] = useState([]);
  const [counts, setCounts] = useState(null);
  const [llmCircuit, setLlmCircuit] = useState(null);
  const [runMsg, setRunMsg] = useState("");

  const load = useCallback(() => {
    getJson("/api/anomalies").then(setItems);
    getJson("/api/status")
      .then((s) => {
        setCounts(s.counts || null);
        setLlmCircuit(s.llm_circuit || null);
      })
      .catch(() => {
        setCounts(null);
        setLlmCircuit(null);
      });
  }, []);

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);

  const runReview = async () => {
    try {
      await postJson("/api/run/review", {});
      setRunMsg("Проверка поставлена в очередь. Обновите через минуту.");
      setTimeout(() => setRunMsg(""), 8000);
      load();
    } catch (e) {
      alert(e.message);
    }
  };

  const retryExplains = async () => {
    try {
      const r = await postJson("/api/anomalies/retry-explains", { limit: 20 });
      setRunMsg(`В очередь на объяснение: ${r.enqueued ?? 0} карточек.`);
      setTimeout(() => setRunMsg(""), 12000);
      load();
    } catch (e) {
      alert(e.message);
    }
  };

  return (
    <>
      <h1>Аномалии</h1>
      <p className="hint">
        Подозрения по порогам policy. Откройте карточку — чат с агентом до подтверждения или отклонения.
      </p>
      {counts && (
        <p className="hint">
          В разметке: {counts.anomalies_open ?? 0} · агент анализирует: {counts.anomalies_analyzing ?? 0}
        </p>
      )}
      {runMsg && <p className="hint">{runMsg}</p>}
      {llmCircuit?.paused && (
        <p className="hint">OpenRouter на паузе — объяснения возобновятся после проверки доступности.</p>
      )}
      <div className="btn-toolbar" style={{ marginBottom: "1rem" }}>
        <button type="button" className="btn-primary" onClick={retryExplains}>
          Повторить объяснения
        </button>
        <button type="button" className="btn-secondary" onClick={runReview}>
          Проверка period + объяснения
        </button>
      </div>
      {items.length === 0 && (
        <div className="card anomalies-empty">
          <p>Нет карточек в очереди open / explained.</p>
          <button type="button" className="btn-secondary" onClick={runReview}>
            Запустить проверку аномалий
          </button>
        </div>
      )}
      {items.length > 0 && (
        <table className="case-list-table">
          <thead>
            <tr>
              <th>#</th>
              <th>Правило</th>
              <th>Кампания</th>
              <th>Статус</th>
              <th>Агент</th>
            </tr>
          </thead>
          <tbody>
            {items.map((a) => (
              <tr key={a.id} className="case-list-row">
                <td>
                  <Link to={`/anomalies/${a.id}`}>{a.id}</Link>
                </td>
                <td>
                  {a.rule || a.metric}
                  {a.period && ` · ${a.period}`}
                </td>
                <td>{a.campaign_name || `кампания ${a.advert_id}`}</td>
                <td>{a.status}</td>
                <td className="hint">
                  {a.preview ||
                    (a.status === "open" && !a.explanation
                      ? a.review_error || "в очереди…"
                      : "—")}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
