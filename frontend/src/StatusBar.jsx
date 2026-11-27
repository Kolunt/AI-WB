import { useEffect, useState } from "react";
import { getJson } from "./api";

function formatAge(sec) {
  if (sec == null) return "нет данных";
  if (sec < 60) return `${sec} с назад`;
  if (sec < 3600) return `${Math.floor(sec / 60)} мин назад`;
  return `${Math.floor(sec / 3600)} ч назад`;
}

function phaseLabel(phase) {
  const m = { list: "список кампаний", budgets: "бюджеты", detect: "детект слива" };
  return m[phase] || phase || "";
}

export default function StatusBar() {
  const [s, setS] = useState(null);
  const [err, setErr] = useState(null);

  useEffect(() => {
    let t;
    const load = async () => {
      try {
        setS(await getJson("/api/status"));
        setErr(null);
      } catch (e) {
        setErr("Нет связи с агентом на :8080");
      }
    };
    load();
    t = setInterval(load, 8000);
    return () => clearInterval(t);
  }, []);

  if (err) {
    return <div id="status-bar" className="error">{err}</div>;
  }
  if (!s) {
    return <div id="status-bar" className="stale">Загрузка статуса…</div>;
  }

  const pb = s.jobs?.poll_budgets;
  const counts = s.counts || {};
  let cls = "ok";
  let html = "";

  const llmPaused = s.llm_circuit?.paused;
  if (llmPaused) {
    cls = "stale";
    html = `OpenRouter на паузе (лимит) · проверка ~1 мин`;
    if (s.llm_circuit?.deferred_count) {
      html += ` · в очереди ${s.llm_circuit.deferred_count}`;
    }
  } else if (pb?.state === "running") {
    cls = "running";
    html = `Бюджеты: опрос… ${phaseLabel(pb.phase)}`;
    if (pb.chunks_total && pb.phase === "budgets") {
      html += ` · пачка ${pb.chunk || 0}/${pb.chunks_total}`;
    }
  } else if (pb?.state === "error") {
    cls = "error";
    const h = pb.error_human?.title || pb.last_error || "неизвестно";
    html = `Ошибка опроса бюджетов: ${h}`;
  } else {
    const f = s.freshness?.budgets;
    cls = f?.stale ? "stale" : "ok";
    html = `Бюджеты: ${formatAge(f?.age_sec)} · кампаний ${counts.campaigns || 0}`;
    const cov = s.coverage?.budgets;
    if (cov?.min_at && cov?.max_at) {
      html += ` · снимки ${cov.min_at.slice(0, 10)} — ${cov.max_at.slice(0, 10)}`;
    }
    if (!s.qdrant_ok) html += " · Qdrant недоступен";
  }

  const pipes = s.pipelines;
  if (pipes?.stats && !pipes.stats.fresh) {
    html += " · статистика устарела";
  }

  return (
    <div id="status-bar" className={cls} aria-live="polite">
      {html}
    </div>
  );
}
