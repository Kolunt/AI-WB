import { useEffect, useMemo, useState } from "react";
import { deleteJson, patchJson } from "../api";
import { resolveAgentsCatalog } from "../agentsCatalogLocal";

function updateCrew(crews, crewId, patch) {
  return { ...crews, [crewId]: { ...crews[crewId], ...patch } };
}

function updateAgent(crews, crewId, agentId, patch) {
  const crew = crews[crewId];
  return {
    ...crews,
    [crewId]: {
      ...crew,
      agents: { ...crew.agents, [agentId]: { ...crew.agents[agentId], ...patch } },
    },
  };
}

function updateTask(crews, crewId, taskId, patch) {
  const crew = crews[crewId];
  return {
    ...crews,
    [crewId]: {
      ...crew,
      tasks: { ...crew.tasks, [taskId]: { ...crew.tasks[taskId], ...patch } },
    },
  };
}

const LLM_ROUTE_LABELS = {
  review: "Разбор инцидентов и аномалий",
  launch: "Черновики кампаний",
  embed: "Эмбеддинги (память Qdrant)",
  draft_copy: "Тексты черновиков",
};

function llmRouteModelSummary(routes, routeName) {
  const r = routes?.[routeName];
  if (!r) return "не задан";
  if (r.mode === "free") return "openrouter/free";
  if (r.mode === "auto") return "openrouter/auto";
  if (r.mode === "model" && r.model) return r.model;
  return r.mode || "—";
}

function RulesList({ title, items, onChange }) {
  return (
    <div className="rules-list">
      <strong>{title}</strong>
      {items.map((line, i) => (
        <div key={i} className="rules-list-row">
          <input
            type="text"
            value={line}
            onChange={(e) => {
              const next = [...items];
              next[i] = e.target.value;
              onChange(next);
            }}
          />
          <button
            type="button"
            className="btn-danger"
            onClick={() => onChange(items.filter((_, j) => j !== i))}
          >
            ×
          </button>
        </div>
      ))}
      <button type="button" className="btn-secondary" onClick={() => onChange([...items, ""])}>
        + строка
      </button>
    </div>
  );
}

export default function AgentsScenariosPanel({
  initialCrews,
  initialCatalog,
  wbWrite,
  agentsSource,
  llmRoutes,
  onGoModels,
  onSaved,
  onFlash,
}) {
  const [crews, setCrews] = useState(initialCrews || {});
  const [openCrew, setOpenCrew] = useState(null);

  const catalog = useMemo(
    () => resolveAgentsCatalog(initialCatalog, initialCrews, wbWrite),
    [initialCatalog, initialCrews, wbWrite],
  );

  useEffect(() => {
    setCrews(initialCrews || {});
  }, [initialCrews]);

  const save = async () => {
    try {
      await patchJson("/api/settings/agents", { crews });
      onFlash("Сценарии агентов сохранены");
      onSaved();
    } catch (e) {
      alert(e.message);
    }
  };

  const reset = async () => {
    try {
      await deleteJson("/api/settings/agents");
      onFlash("Override агентов сброшен");
      onSaved();
    } catch (e) {
      alert(e.message);
    }
  };

  const crewIds = Object.keys(crews);
  const catalogCrews = catalog?.crews || [];

  return (
    <>
      <div className="scenarios-intro">
        <h3 className="settings-subhead">Поведение CrewAI</h3>
        <p className="scenarios-intro-lead">
          Здесь настраиваются роли, правила и тексты задач для сценариев с несколькими агентами. Изменения
          сохраняются в SQLite (override к <code>agents.yaml</code>
          {agentsSource ? `, сейчас: ${agentsSource}` : ""}). Состав tools и схемы ответов задаются только в
          yaml.
        </p>

        {catalogCrews.length > 0 && (
          <div className="scenarios-overview">
            <table className="scenarios-overview-table">
              <thead>
                <tr>
                  <th>Сценарий</th>
                  <th>Маршрут LLM</th>
                  <th>Модель (вкладка «Модели»)</th>
                  <th>Состав</th>
                </tr>
              </thead>
              <tbody>
                {catalogCrews.map((meta) => (
                  <tr key={meta.id}>
                    <td>
                      <strong>{meta.label}</strong>
                      <div className="hint">{meta.id}</div>
                    </td>
                    <td><code>{meta.llm_route}</code></td>
                    <td>
                      <span title={LLM_ROUTE_LABELS[meta.llm_route]}>
                        {llmRouteModelSummary(llmRoutes, meta.llm_route)}
                      </span>
                    </td>
                    <td className="hint">
                      {meta.agent_ids?.length ?? 0} агент.
                      {", "}
                      {meta.task_ids?.length ?? 0} задач
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {onGoModels && (
              <button type="button" className="btn-secondary scenarios-link-models" onClick={onGoModels}>
                Сменить модель для review / launch →
              </button>
            )}
          </div>
        )}

        {catalog?.llm_routes_without_crew?.length > 0 && (
          <div className="scenarios-non-crew">
            <h4 className="settings-subhead">Маршруты LLM без Crew</h4>
            <p className="hint">
              Эти вызовы не используют <code>agents.yaml</code> — один запрос к модели, без цепочки агентов.
            </p>
            <ul className="scenarios-non-crew-list">
              {catalog.llm_routes_without_crew.map((row) => (
                <li key={row.id}>
                  <strong>{LLM_ROUTE_LABELS[row.id] || row.id}</strong>
                  <code className="scenarios-route-id">{row.id}</code>
                  <span className="hint"> — {row.note}</span>
                  <span className="scenarios-route-model">
                    Модель: {llmRouteModelSummary(llmRoutes, row.id)}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {catalog?.tools?.length > 0 && (
          <div className="scenarios-tools-readonly">
            <span className="hint">Доступные tools (только чтение + поиск в памяти): </span>
            {catalog.tools.map((t) => (
              <span className="tool-badge" key={t.id} title={t.description}>
                {t.label}
              </span>
            ))}
          </div>
        )}
      </div>

      <h3 className="settings-subhead">Редактирование сценариев</h3>
      <p className="hint">Раскройте карточку, измените промпты и нажмите «Сохранить сценарии».</p>

      {catalog?.recommended_actions && (
        <div className="permissions-block">
          <h3 className="settings-subhead">Рекомендации и WB</h3>
          <p className="hint">
            Агенты review могут рекомендовать действия; выполнение в кабинете — только через UI и
            только если включено в policy.wb_write.
          </p>
          <ul className="permissions-list">
            {catalog.recommended_actions.map((a) => (
              <li key={a.id}>
                {a.label} ({a.id})
                {a.wb_execute_enabled ? (
                  <span className="badge-ok"> выполнение разрешено</span>
                ) : (
                  <span className="badge-warn"> только рекомендация</span>
                )}
              </li>
            ))}
          </ul>
        </div>
      )}

      {crewIds.map((crewId) => {
        const crew = crews[crewId];
        const expanded = openCrew === crewId;
        return (
          <div className="card crew-card" key={crewId}>
            <button
              type="button"
              className="crew-card-toggle"
              onClick={() => setOpenCrew(expanded ? null : crewId)}
            >
              <strong>{crew.label || crewId}</strong>
              <span className="hint"> · LLM: {crew.llm_route}</span>
            </button>
            {expanded && (
              <div className="crew-card-body">
                <label>
                  Описание сценария
                  <textarea
                    rows={2}
                    value={crew.description || ""}
                    onChange={(e) => setCrews(updateCrew(crews, crewId, { description: e.target.value }))}
                  />
                </label>
                <RulesList
                  title="Можно"
                  items={crew.rules_can || []}
                  onChange={(rules_can) => setCrews(updateCrew(crews, crewId, { rules_can }))}
                />
                <RulesList
                  title="Нельзя"
                  items={crew.rules_cannot || []}
                  onChange={(rules_cannot) => setCrews(updateCrew(crews, crewId, { rules_cannot }))}
                />

                <h3 className="settings-subhead">Агенты</h3>
                {Object.entries(crew.agents || {}).map(([agentId, agent]) => (
                  <div className="agent-block" key={agentId}>
                    <h4>{agentId}</h4>
                    <div className="tool-badges">
                      {(agent.tools || []).map((t) => (
                        <span className="tool-badge" key={t}>{t}</span>
                      ))}
                      {!(agent.tools || []).length && <span className="hint">без tools</span>}
                    </div>
                    <label>
                      Роль
                      <input
                        value={agent.role || ""}
                        onChange={(e) =>
                          setCrews(updateAgent(crews, crewId, agentId, { role: e.target.value }))
                        }
                      />
                    </label>
                    <label>
                      Цель (goal)
                      <input
                        value={agent.goal || ""}
                        onChange={(e) =>
                          setCrews(updateAgent(crews, crewId, agentId, { goal: e.target.value }))
                        }
                      />
                    </label>
                    <label>
                      Backstory
                      <textarea
                        rows={3}
                        value={agent.backstory || ""}
                        onChange={(e) =>
                          setCrews(updateAgent(crews, crewId, agentId, { backstory: e.target.value }))
                        }
                      />
                    </label>
                  </div>
                ))}

                <h3 className="settings-subhead">Задачи (Task)</h3>
                {Object.entries(crew.tasks || {}).map(([taskId, task]) => (
                  <div className="agent-block" key={taskId}>
                    <h4>
                      {taskId} → {task.agent}
                      {task.context?.length ? ` · context: ${task.context.join(", ")}` : ""}
                    </h4>
                    <p className="hint">output: {task.output_schema}</p>
                    <label>
                      Description
                      <textarea
                        rows={5}
                        value={task.description || ""}
                        onChange={(e) =>
                          setCrews(updateTask(crews, crewId, taskId, { description: e.target.value }))
                        }
                      />
                    </label>
                    <label>
                      Expected output
                      <input
                        value={task.expected_output || ""}
                        onChange={(e) =>
                          setCrews(updateTask(crews, crewId, taskId, { expected_output: e.target.value }))
                        }
                      />
                    </label>
                  </div>
                ))}
              </div>
            )}
          </div>
        );
      })}

      <div className="btn-toolbar">
        <button type="button" className="btn-primary" onClick={save}>Сохранить сценарии</button>
        <button type="button" className="btn-danger" onClick={reset}>Сбросить override агентов</button>
      </div>
    </>
  );
}
