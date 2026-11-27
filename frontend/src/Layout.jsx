import { NavLink, Outlet } from "react-router-dom";
import StatusBar from "./StatusBar";

const NAV = [
  { to: "/", end: true, label: "Инциденты", title: "Подтверждённые — действия в WB" },
  { to: "/anomalies", label: "Аномалии", title: "Разбор до подтверждения" },
  { to: "/drafts", label: "Черновики" },
  { to: "/campaigns", label: "Кампании" },
  { to: "/status", label: "Статус" },
  { to: "/settings", label: "Настройки" },
];

export default function Layout() {
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="sidebar-brand">AI-WB</div>
        <nav className="sidebar-nav">
          {NAV.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              title={item.title}
              className={({ isActive }) => (isActive ? "active" : undefined)}
            >
              {item.label}
            </NavLink>
          ))}
        </nav>
      </aside>
      <main className="app-main">
        <StatusBar />
        <div className="app-main-content">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
