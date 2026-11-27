import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getJson } from "../api";

export default function IncidentsListPage() {
  const [items, setItems] = useState([]);

  const load = useCallback(() => getJson("/api/incidents").then(setItems), []);

  useEffect(() => {
    load();
    const t = setInterval(load, 20000);
    return () => clearInterval(t);
  }, [load]);

  return (
    <>
      <h1>Инциденты</h1>
      <p className="hint">
        Подтверждённые кейсы — откройте строку для чата с агентом и действий в WB (пауза, лимит).
      </p>
      {items.length === 0 && <p>Нет открытых инцидентов.</p>}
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
            {items.map((i) => (
              <tr key={i.id} className="case-list-row">
                <td>
                  <Link to={`/incidents/${i.id}`}>{i.id}</Link>
                </td>
                <td>{i.rule}</td>
                <td>{i.campaign_name || `кампания ${i.advert_id}`}</td>
                <td>{i.status}</td>
                <td className="hint">{i.preview || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </>
  );
}
