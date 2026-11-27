import { useEffect, useState } from "react";
import { getJson } from "../api";

function FreshBadge({ fresh }) {
  return fresh ? <span className="badge-ok">Свежие</span> : <span className="badge-warn">Нужен опрос</span>;
}

export default function StatusPage() {
  const [s, setS] = useState(null);
  useEffect(() => {
    getJson("/api/status").then(setS);
    const t = setInterval(() => getJson("/api/status").then(setS), 8000);
    return () => clearInterval(t);
  }, []);

  if (!s) return <p>Загрузка…</p>;

  const cov = s.coverage || {};
  const det = cov.detection || {};
  const jobs = s.jobs || {};

  return (
    <>
      <h1>Статус агента</h1>
      <div className="card">
        <h2>Сводка</h2>
        <p>
          Бюджеты (health): <strong>{s.ok ? "норма" : "внимание"}</strong>
        </p>
        <p>Qdrant: {s.qdrant_ok ? "доступен" : "нет"}</p>
        <p>Последний crew: {s.crew?.last_crew_run_at || "—"}</p>
      </div>

      <div className="card">
        <h2>Опросы</h2>
        <table>
          <thead>
            <tr>
              <th>Канал</th>
              <th>Свежесть</th>
              <th>Последний раз</th>
              <th>Возраст (с)</th>
              <th>Job</th>
              <th>Ошибка</th>
            </tr>
          </thead>
          <tbody>
            {["budgets", "stats", "stocks"].map((key) => {
              const p = s.pipelines?.[key];
              const f = s.freshness?.[key];
              return (
                <tr key={key}>
                  <td>{p?.label || key}</td>
                  <td><FreshBadge fresh={p?.fresh} /></td>
                  <td>{f?.last_at || "—"}</td>
                  <td>{f?.age_sec ?? "—"}</td>
                  <td>{p?.job_state}</td>
                  <td>{p?.error_human?.title || p?.last_error || "—"}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="card">
        <h2>Данные в базе</h2>
        <ul>
          <li>
            Бюджет: {cov.budgets?.snapshot_count ?? 0} снимков,{" "}
            {cov.budgets?.campaigns_with_data ?? 0} кампаний, период{" "}
            {cov.budgets?.min_at?.slice(0, 19) || "—"} — {cov.budgets?.max_at?.slice(0, 19) || "—"}
            {cov.budgets?.median_interval_sec != null && (
              <> (медиана интервала ~{Math.round(cov.budgets.median_interval_sec / 60)} мин)</>
            )}
            {cov.poll_intervals && (
              <>
                {" "}
                · опрос: бюджеты {cov.poll_intervals.poll_budgets} мин, статистика{" "}
                {cov.poll_intervals.poll_stats} мин, окно слива {cov.burn_window_minutes} мин
              </>
            )}
          </li>
          <li>
            Статистика: с {cov.stats?.min_day || "—"} по {cov.stats?.max_day || "—"},{" "}
            {cov.stats?.distinct_days ?? 0} дней, траты{" "}
            {Math.round(cov.stats?.total_spend_rub || 0)} ₽
          </li>
          <li>Остатки: последний снимок {cov.stocks?.last_at?.slice(0, 19) || "—"}, SKU {cov.stocks?.sku_count ?? 0}</li>
          <li>
            Детект: инцидентов всего {det.incidents_total}, за 30 д {det.incidents_last_30d}, аномалий открыто{" "}
            {det.anomalies_open}
          </li>
        </ul>
      </div>

      <div className="card">
        <h2>История статистики (backfill)</h2>
        {s.backfill ? (
          <ul>
            <li>
              Очередь: <strong>{s.backfill.pending ? "есть незагруженные дни" : "до цели или лимит WB"}</strong>
            </li>
            <li>Цель: с {s.backfill.target_earliest_day || "—"}</li>
            <li>Курсор: {s.backfill.cursor_end || "—"}</li>
            <li>Завершён: {s.backfill.completed_at?.slice(0, 19) || "—"}</li>
            <li>
              Лимит API WB:{" "}
              {s.backfill.api_limit ? (
                <span className="badge-warn">достигнут — сбросьте курсор в Настройках</span>
              ) : (
                "нет"
              )}
            </li>
            {s.backfill.job?.state === "running" && (
              <li>
                Прогресс: {s.backfill.job.phase}{" "}
                {s.backfill.job.chunk}/{s.backfill.job.chunks_total}
              </li>
            )}
          </ul>
        ) : (
          <p className="hint">Нет данных backfill</p>
        )}
      </div>

      <div className="card">
        <h2>Готовность</h2>
        <ul>
          {Object.entries(s.readiness || {}).map(([k, v]) => (
            <li key={k}>
              <strong>{k}:</strong> {v.ready ? "да" : "нет"} — {v.note}
            </li>
          ))}
        </ul>
      </div>

      <div className="card">
        <h2>Фоновые задачи</h2>
        <table>
          <thead>
            <tr>
              <th>Задача</th>
              <th>Состояние</th>
              <th>Фаза</th>
              <th>Прогресс</th>
              <th>Ошибка</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(jobs).map(([name, j]) => (
              <tr key={name}>
                <td>{s.labels?.jobs?.[name] || name}</td>
                <td>{j.state}</td>
                <td>{s.labels?.phases?.[j.phase] || j.phase || "—"}</td>
                <td>
                  {j.chunks_total ? `${j.chunk || 0}/${j.chunks_total}` : "—"}
                </td>
                <td>{j.error_human?.title || j.last_error || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
