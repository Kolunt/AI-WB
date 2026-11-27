import { fmtNum, fmtRatioPct } from "../format";

export default function BurnSummary({ payload }) {
  if (!payload || payload.rule !== undefined) return null;
  const p = payload;
  return (
    <div className="burn-summary">
      <p>
        За {p.burn_window_minutes ?? "—"} мин: <strong>{fmtNum(p.spend_window_rub)} ₽</strong>
        {p.daily_limit_rub != null && (
          <>
            {" "}
            ({fmtNum((p.pct_of_daily_limit ?? 0) * 100)}% дневного лимита {fmtNum(p.daily_limit_rub)} ₽)
          </>
        )}
      </p>
      <p>
        Баланс {fmtNum(p.balance_rub)} ₽ · до нуля ~{fmtNum(p.hours_to_empty)} ч · заказы сегодня:{" "}
        {p.orders_today ?? 0} · DRR {fmtRatioPct(p.drr_today)}
      </p>
      {p.margin_estimated && (
        <p>
          Маржа: {fmtRatioPct(p.margin_ratio)} · после рекламы {fmtNum(p.net_after_ads_today)} ₽
        </p>
      )}
      {p.data_stale && <p className="hint">Данные окна устарели или мало снимков статистики.</p>}
    </div>
  );
}
