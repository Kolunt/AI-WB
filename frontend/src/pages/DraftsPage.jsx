import { useEffect, useState } from "react";
import { getJson, postForm } from "../api";

export default function DraftsPage() {
  const [items, setItems] = useState([]);
  const load = () => getJson("/api/drafts").then(setItems);
  useEffect(() => {
    load();
  }, []);

  return (
    <>
      <h1>Черновики кампаний</h1>
      {items.length === 0 && <p>Нет черновиков.</p>}
      {items.map((d) => (
        <div className="card" key={d.id}>
          <strong>#{d.id}</strong> {d.name} — {d.status}
          <button type="button" onClick={() => postForm(`/drafts/${d.id}/reject`, {}).then(load)}>
            Отклонить
          </button>
          <button type="button" onClick={() => postForm(`/drafts/${d.id}/create`, {}).then(load)}>
            Создать
          </button>
        </div>
      ))}
    </>
  );
}
