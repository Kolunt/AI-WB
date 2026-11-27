/** Client-side catalog when API has no agents.catalog (older agents bundle). */

export const FALLBACK_NON_CREW = [
  { id: "embed", note: "Эмбеддинги для Qdrant, не CrewAI" },
  { id: "draft_copy", note: "Маршрут зарезервирован, crew не подключён" },
];

export const FALLBACK_TOOLS = [
  {
    id: "get_incident_details",
    label: "Детали инцидента",
    description: "Строка инцидента и payload из SQLite",
  },
  {
    id: "get_campaign_stats_7d",
    label: "Статистика 7 дней",
    description: "Дневные траты, заказы, выручка по кампании",
  },
  {
    id: "search_similar_cases",
    label: "Похожие случаи",
    description: "Поиск в Qdrant по прошлым объяснениям",
  },
];

const ACTION_LABELS = {
  lower_daily_limit: "Снизить дневной лимит",
  pause: "Пауза кампании",
  clean_clusters: "Очистить кластеры",
  create_campaign: "Создать кампанию",
  no_action: "Без действия",
};

const WB_WRITE_ACTION_MAP = {
  pause: "pause",
  lower_daily_limit: "daily_limit",
  create_campaign: "create_campaign",
};

export function recommendedActionsFromWbWrite(wbWrite) {
  const wb = wbWrite || {};
  return Object.entries(ACTION_LABELS).map(([id, label]) => {
    const wbKey = WB_WRITE_ACTION_MAP[id];
    const execEnabled = wbKey == null ? true : Boolean(wb[wbKey]);
    return {
      id,
      label,
      recommendable: true,
      wb_execute_enabled: execEnabled,
    };
  });
}

export function buildLocalAgentsCatalog(crews, wbWrite) {
  const entries = Object.entries(crews || {});
  return {
    crews: entries.map(([id, c]) => ({
      id,
      label: c.label || id,
      description: c.description || "",
      llm_route: c.llm_route,
      agent_ids: Object.keys(c.agents || {}),
      task_ids: Object.keys(c.tasks || {}),
    })),
    llm_routes_without_crew: FALLBACK_NON_CREW,
    tools: FALLBACK_TOOLS,
    recommended_actions: recommendedActionsFromWbWrite(wbWrite),
    output_schemas: ["AnalysisBrief", "ExplanationOut", "DraftOut", "CriticVerdict"],
  };
}

export function resolveAgentsCatalog(serverCatalog, crews, wbWrite) {
  if (serverCatalog?.crews?.length) return serverCatalog;
  return buildLocalAgentsCatalog(crews, wbWrite);
}
