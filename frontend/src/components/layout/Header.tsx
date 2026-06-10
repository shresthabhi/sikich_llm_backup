import { NavLink } from "react-router-dom";
import JobsIndicator from "./JobsIndicator";

const links = [
  { to: "/chat", label: "Chat" },
  { to: "/files", label: "Files" },
  { to: "/ingestion", label: "Ingestion" },
  { to: "/templates", label: "Templates" },
  { to: "/anonymization", label: "Anonymization" },
  { to: "/presentations", label: "Presentations" },
  // { to: "/explorer", label: "Explorer" },  // hidden — graph explorer not exposed to users
  // { to: "/documents", label: "Documents" },  // disabled for now
] as const;

export default function Header() {
  return (
    <header className="sticky top-0 z-40 border-b bg-white">
      <div className="mx-auto flex h-14 max-w-7xl items-center justify-between px-4 sm:px-6">
        <NavLink to="/chat" className="flex items-center gap-2">
          <img src="/sikich-logo.svg" alt="Sikich" className="h-7 w-7" />
          <span className="text-lg font-bold text-gray-900">
            Sikich <span className="text-blue-600">Compass</span>
          </span>
        </NavLink>

        <div className="flex items-center gap-3">
          <nav className="flex gap-1">
            {links.map((l) => (
              <NavLink
                key={l.to}
                to={l.to}
                className={({ isActive }) =>
                  `rounded-lg px-3 py-1.5 text-sm font-medium transition-colors ${
                    isActive
                      ? "bg-blue-50 text-blue-700"
                      : "text-gray-600 hover:bg-gray-100 hover:text-gray-900"
                  }`
                }
              >
                {l.label}
              </NavLink>
            ))}
          </nav>
          <JobsIndicator />
        </div>
      </div>
    </header>
  );
}
