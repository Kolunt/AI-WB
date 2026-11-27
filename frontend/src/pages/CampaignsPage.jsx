import { useEffect, useMemo, useState } from "react";
import {
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { getJson } from "../api";
import { fmtNum, fmtRatioPct } from "../format";

function statusClass(status) {
  if (status === 9) return "status-active";
  if (status === 11) return "status-paused";
  return "";
}

const SORT_KEYS = {
  spend_today: (c) => c.spend_today ?? 0,
  name: (c) => (c.name || "").toLowerCase(),
  balance: (c) => c.last_balance ?? -1,
  ctr: (c) => c.stats_today?.ctr ?? -1,
  margin: (c) => c.margin_ratio_today ?? -1,
};

function chartColor(i) {
  const h = (i * 137.508) % 360;
  return `hsl(${h}, 62%, 42%)`;
}

function campaignLineLabel(c) {
  const name = (c.name || "").trim();
  if (name) return `${c.advert_id}: ${name.length > 28 ? `${name.slice(0, 28)}…` : name}`;
  return String(c.advert_id);
}

export default function CampaignsPage() {
  const [campaigns, setCampaigns] = useState([]);
  const [spendDaily, setSpendDaily] = useState({ campaigns: [], points: [] });
  const [selected, setSelected] = useState(null);
  const [series, setSeries] = useState([]);
  const [intraday, setIntraday] = useState([]);
  const [chartDays, setChartDays] = useState(90);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [sortBy, setSortBy] = useState("spend_today");

  const load = () => {
    getJson("/api/campaigns").then(setCampaigns);
    getJson("/api/settings").then((s) => {
      const d = s.data?.chart_default_days ?? 90;
      setChartDays(d);
      getJson(`/api/charts/spend-daily?days=${d}`).then(setSpendDaily);
    });
  };

  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, []);

  useEffect(() => {
    if (!selected) {
      setSeries([]);
      setIntraday([]);
      return;
    }
    getJson(`/api/charts/budget-series?advert_id=${selected}`).then(setSeries);
    getJson(`/api/charts/spend-intraday?advert_id=${selected}`).then(setIntraday);
  }, [selected]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    let list = campaigns.filter((c) => {
      if (statusFilter === "9" && c.status !== 9) return false;
      if (statusFilter === "11" && c.status !== 11) return false;
      if (!q) return true;
      const id = String(c.advert_id);
      const name = (c.name || "").toLowerCase();
      return id.includes(q) || name.includes(q);
    });
    const keyFn = SORT_KEYS[sortBy] || SORT_KEYS.spend_today;
    list = [...list].sort((a, b) => {
      const va = keyFn(a);
      const vb = keyFn(b);
      if (typeof va === "string") return va.localeCompare(vb);
      return vb - va;
    });
    return list;
  }, [campaigns, search, statusFilter, sortBy]);

  const selectedCamp = campaigns.find((c) => c.advert_id === selected);

  const chartLines = useMemo(() => {
    const ids = new Set(filtered.map((c) => c.advert_id));
    const fromApi = spendDaily.campaigns?.filter((c) => ids.has(c.advert_id)) ?? [];
    if (fromApi.length) return fromApi;
    return filtered.map((c) => ({ advert_id: c.advert_id, name: c.name || "" }));
  }, [filtered, spendDaily.campaigns]);

  return (
    <>
      <h1>Кампании и данные</h1>
      <p>
        Загрузка истории и периоды опроса — в <a href="/settings">Настройках</a>.
      </p>

      <div className="card">
        <h2>
          Траты по дням ({chartLines.length} камп. в графике, {chartDays} дн.)
        </h2>
        <ResponsiveContainer width="100%" height={320}>
          <LineChart data={spendDaily.points ?? []}>
            <CartesianGrid strokeDasharray="3 3" />
            <XAxis dataKey="day" tick={{ fontSize: 11 }} />
            <YAxis tick={{ fontSize: 11 }} />
            <Tooltip />
            <Legend wrapperStyle={{ maxHeight: 96, overflowY: "auto", fontSize: 11 }} />
            <Line
              type="monotone"
              dataKey="total"
              name="Всего ₽"
              stroke="#0b57d0"
              strokeWidth={2.5}
              dot={false}
            />
            {chartLines.map((c, i) => {
              const key = String(c.advert_id);
              const sel = selected === c.advert_id;
              return (
                <Line
                  key={key}
                  type="monotone"
                  dataKey={key}
                  name={campaignLineLabel(c)}
                  stroke={chartColor(i)}
                  strokeWidth={sel ? 2.5 : 1}
                  strokeOpacity={sel ? 1 : 0.75}
                  dot={false}
                />
              );
            })}
          </LineChart>
        </ResponsiveContainer>
      </div>

      <div className="card">
        <h2>Кампании</h2>
        <div className="campaigns-toolbar">
          <input
            type="search"
            placeholder="ID или название"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            aria-label="Поиск кампании"
          />
          <select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)} aria-label="Фильтр статуса">
            <option value="all">Все статусы</option>
            <option value="9">Активные (9)</option>
            <option value="11">На паузе (11)</option>
          </select>
          <select value={sortBy} onChange={(e) => setSortBy(e.target.value)} aria-label="Сортировка">
            <option value="spend_today">Траты сегодня ↓</option>
            <option value="balance">Баланс ↓</option>
            <option value="ctr">CTR сегодня ↓</option>
            <option value="margin">Маржа ↓</option>
            <option value="name">Название</option>
          </select>
          <span className="hint">{filtered.length} из {campaigns.length}</span>
        </div>
        <table className="campaigns-table">
          <thead>
            <tr>
              <th>ID</th>
              <th>Название</th>
              <th>Статус</th>
              <th className="num">Показы 7д/сег</th>
              <th className="num" title="CTR за сегодня; в подсказке — за 7 дней">CTR</th>
              <th className="num">Заказы 7д/сег</th>
              <th className="num">DRR сег</th>
              <th className="num">7 дн ₽</th>
              <th className="num">Сегодня ₽</th>
              <th className="num">Окно ₽</th>
              <th className="num">Лимит/день</th>
              <th className="num">Маржа</th>
              <th className="num">Баланс</th>
            </tr>
          </thead>
          <tbody>
            {filtered.map((c) => (
              <tr
                key={c.advert_id}
                className={`${selected === c.advert_id ? "row-selected" : ""} campaigns-row`}
                onClick={() => setSelected(c.advert_id)}
              >
                <td>{c.advert_id}</td>
                <td>{c.name || "—"}</td>
                <td>
                  <span className={statusClass(c.status)}>{c.status_label}</span>
                </td>
                <td className="num">
                  {fmtNum(c.stats_7d?.views)} / {fmtNum(c.stats_today?.views)}
                </td>
                <td
                  className="num"
                  title={`7д: ${fmtRatioPct(c.stats_7d?.ctr)}`}
                >
                  {fmtRatioPct(c.stats_today?.ctr)}
                </td>
                <td className="num">
                  {fmtNum(c.stats_7d?.orders)} / {fmtNum(c.stats_today?.orders)}
                </td>
                <td className="num">{fmtRatioPct(c.stats_today?.drr)}</td>
                <td className="num">{fmtNum(c.spend_7d)}</td>
                <td className="num">{fmtNum(c.spend_today)}</td>
                <td className="num">
                  {c.spend_window_rub != null
                    ? `${fmtNum(c.spend_window_rub)} (${c.burn_window_minutes ?? "?"}м)`
                    : "—"}
                </td>
                <td className="num">{c.daily_limit_rub != null ? fmtNum(c.daily_limit_rub) : "—"}</td>
                <td className="num">
                  {c.margin_estimated && c.margin_ratio_today != null
                    ? fmtRatioPct(c.margin_ratio_today, 1)
                    : "—"}
                </td>
                <td className="num">{c.last_balance != null ? fmtNum(c.last_balance) : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {selected && (
        <div className="card">
          <h2>
            Кампания {selected}
            {selectedCamp?.name ? ` — ${selectedCamp.name}` : ""}
          </h2>
          <div className="campaigns-charts-grid">
            <div>
              <h3 className="chart-subhead">Траты за сегодня (intraday)</h3>
              {intraday.length > 0 ? (
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={intraday}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="at" tick={{ fontSize: 9 }} hide />
                    <YAxis yAxisId="left" tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Line
                      yAxisId="left"
                      type="monotone"
                      dataKey="spend"
                      name="Траты ₽"
                      stroke="#0b57d0"
                      dot={false}
                    />
                    <Line
                      yAxisId="right"
                      type="monotone"
                      dataKey="orders"
                      name="Заказы"
                      stroke="#e65100"
                      dot={false}
                    />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <p className="hint">Нет снимков intraday — нужен свежий poll_stats.</p>
              )}
            </div>
            <div>
              <h3 className="chart-subhead">Баланс</h3>
              {series.length > 0 ? (
                <ResponsiveContainer width="100%" height={220}>
                  <LineChart data={series}>
                    <CartesianGrid strokeDasharray="3 3" />
                    <XAxis dataKey="at" tick={{ fontSize: 10 }} hide />
                    <YAxis tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Line type="monotone" dataKey="balance" name="Баланс ₽" stroke="#2e7d32" dot={false} />
                  </LineChart>
                </ResponsiveContainer>
              ) : (
                <p className="hint">Нет снимков бюджета — нужен poll_budgets.</p>
              )}
            </div>
          </div>
        </div>
      )}
    </>
  );
}
