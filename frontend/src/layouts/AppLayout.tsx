import React, { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import {
  BarChart3,
  ChevronLeft,
  ChevronRight,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Moon,
  Package,
  Settings,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Sun,
  Upload,
  X,
} from "lucide-react";
import { ThemeToggle } from "../components/ThemeToggle";
import { LogoutConfirmModal } from "../components/ui/LogoutConfirmModal";
import { OriginAwareMenu } from "../components/ui/OriginAwareMenu";
import { useAuth } from "../hooks/useAuth";
import { useTheme } from "../hooks/useTheme";

interface NavItem {
  to: string;
  label: string;
  icon: React.ComponentType<{ className?: string }>;
  end?: boolean;
}

interface NavGroup {
  label: string;
  items: NavItem[];
}

const NAV_GROUPS: NavGroup[] = [
  {
    label: "Overview",
    items: [
      { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
    ],
  },
  {
    label: "Operations",
    items: [
      { to: "/orders", label: "Orders", icon: Package },
      { to: "/predictions", label: "Predictions", icon: Sparkles },
      { to: "/imports", label: "CSV Data Import", icon: Upload },
      { to: "/interventions", label: "Interventions", icon: ShieldCheck },
    ],
  },
  {
    label: "Insights",
    items: [
      { to: "/analytics", label: "Analytics", icon: BarChart3 },
      { to: "/pincodes", label: "Pincode Heatmap", icon: MapPin },
      { to: "/products", label: "Products", icon: ShoppingBag },
    ],
  },
  {
    label: "System",
    items: [
      { to: "/settings", label: "Settings & ML", icon: Settings },
    ],
  },
];

const ROUTE_TITLES: Record<string, string> = {
  "/": "Dashboard",
  "/orders": "Orders",
  "/predictions": "Predictions",
  "/imports": "CSV Data Import",
  "/interventions": "Interventions",
  "/analytics": "Analytics",
  "/pincodes": "Pincode Heatmap",
  "/products": "Products",
  "/settings": "Settings & ML",
};

const SIDEBAR_STORAGE_KEY = "rto_sidebar_collapsed";

function getInitialCollapsed(): boolean {
  try {
    return window.localStorage.getItem(SIDEBAR_STORAGE_KEY) === "true";
  } catch {
    return false;
  }
}

export const AppLayout: React.FC = () => {
  const { user, logout } = useAuth();
  const { isDark, toggleTheme } = useTheme();
  const navigate = useNavigate();
  const location = useLocation();
  const [collapsed, setCollapsed] = useState<boolean>(getInitialCollapsed);
  const [mobileOpen, setMobileOpen] = useState<boolean>(false);
  const [logoutOpen, setLogoutOpen] = useState<boolean>(false);

  useEffect(() => {
    try {
      window.localStorage.setItem(SIDEBAR_STORAGE_KEY, String(collapsed));
    } catch {
      // Ignore storage access errors
    }
  }, [collapsed]);

  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const requestLogout = () => {
    setMobileOpen(false);
    setLogoutOpen(true);
  };

  const handleConfirmLogout = () => {
    setLogoutOpen(false);
    logout();
    navigate("/login");
  };

  const pageTitle = ROUTE_TITLES[location.pathname] || "RTO Radar";
  const initials = (user?.full_name || user?.business_name || "S")
    .split(/\s+/)
    .slice(0, 2)
    .map((p) => p[0]?.toUpperCase() || "")
    .join("");

  const renderNavContent = (isCompact: boolean, isMobile = false) => (
    <div className="flex flex-col h-full">
      {/* Brand header */}
      <div
        className={`h-16 flex items-center border-b border-slate-200 dark:border-slate-800/90 shrink-0 ${
          isCompact ? "justify-center px-2" : "justify-between px-4"
        }`}
      >
        <NavLink
          to="/"
          className={`flex items-center gap-2.5 min-w-0 ${
            isCompact ? "justify-center" : ""
          }`}
          title="RTO Radar"
        >
          <img
            src="/logo.png"
            alt="RTO Radar"
            className="h-9 w-9 rounded-xl object-cover shrink-0"
          />
          {!isCompact && (
            <div className="min-w-0">
              <div className="text-sm font-bold tracking-tight text-slate-900 dark:text-white truncate">
                RTO Radar
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                {user?.business_name || "Seller Workspace"}
              </div>
            </div>
          )}
        </NavLink>

        {isMobile && (
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            aria-label="Close navigation menu"
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
          >
            <X className="w-5 h-5" />
          </button>
        )}
      </div>

      {/* Navigation groups */}
      <nav className="flex-1 overflow-y-auto overflow-x-hidden py-4 px-2.5 space-y-5">
        {NAV_GROUPS.map((group) => (
          <div key={group.label} className="space-y-1">
            {!isCompact ? (
              <div className="px-3 mb-1.5 text-[10px] font-semibold uppercase tracking-wider text-slate-400 dark:text-slate-500">
                {group.label}
              </div>
            ) : (
              <div className="mx-3 mb-2 border-t border-slate-200/80 dark:border-slate-800 first:hidden" />
            )}
            {group.items.map((item) => {
              const Icon = item.icon;
              return (
                <NavLink
                  key={item.to}
                  to={item.to}
                  end={item.end}
                  title={isCompact ? item.label : undefined}
                  className={({ isActive }) =>
                    `group relative flex items-center rounded-lg text-sm font-medium transition-all duration-150 ${
                      isCompact
                        ? "justify-center h-10 w-10 mx-auto"
                        : "gap-3 px-3 py-2"
                    } ${
                      isActive
                        ? "bg-indigo-600 text-white shadow-sm shadow-indigo-600/25"
                        : "text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800/80 hover:text-slate-900 dark:hover:text-white"
                    }`
                  }
                >
                  <Icon className="w-[18px] h-[18px] shrink-0" />
                  {!isCompact && <span className="truncate">{item.label}</span>}
                  {isCompact && (
                    <span className="pointer-events-none fixed left-[76px] z-50 hidden group-hover:flex items-center px-2.5 py-1 rounded-md text-xs font-medium bg-slate-900 dark:bg-slate-800 text-white shadow-lg border border-slate-700/50 whitespace-nowrap">
                      {item.label}
                    </span>
                  )}
                </NavLink>
              );
            })}
          </div>
        ))}
      </nav>

      {/* Footer: collapse toggle + seller profile + sign out */}
      <div className="border-t border-slate-200 dark:border-slate-800/90 p-2.5 space-y-2 shrink-0">
        {!isMobile && (
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
            className={`w-full flex items-center rounded-lg text-xs font-medium text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 hover:text-slate-800 dark:hover:text-slate-200 transition-colors ${
              isCompact ? "justify-center h-9" : "justify-between px-3 py-2"
            }`}
          >
            {!isCompact && <span>Collapse Sidebar</span>}
            {collapsed ? (
              <ChevronRight className="w-4 h-4 shrink-0" />
            ) : (
              <ChevronLeft className="w-4 h-4 shrink-0" />
            )}
          </button>
        )}

        <div
          className={`flex items-center rounded-xl bg-slate-100/80 dark:bg-slate-900/90 border border-slate-200/70 dark:border-slate-800 ${
            isCompact ? "flex-col gap-2 p-2" : "gap-2.5 p-2.5"
          }`}
        >
          <div
            className="w-8 h-8 rounded-full bg-indigo-100 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-300 flex items-center justify-center text-xs font-bold shrink-0"
            title={user?.email || ""}
          >
            {initials}
          </div>
          {!isCompact && (
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">
                {user?.full_name || user?.business_name || "Seller"}
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                {user?.email}
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={requestLogout}
            title="Sign Out"
            aria-label="Sign Out"
            className="p-1.5 rounded-lg text-slate-500 hover:text-rose-600 hover:bg-rose-50 dark:text-slate-400 dark:hover:text-rose-400 dark:hover:bg-rose-500/10 transition-colors shrink-0"
          >
            <LogOut className="w-4 h-4" />
          </button>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-[#0b1120] text-slate-900 dark:text-slate-100 transition-colors duration-200">
      {/* Desktop Sticky Sidebar */}
      <aside
        className={`hidden lg:flex flex-col sticky top-0 h-screen bg-white dark:bg-[#0f172a] border-r border-slate-200 dark:border-slate-800/90 shrink-0 transition-[width] duration-200 ease-out z-30 ${
          collapsed ? "w-[72px]" : "w-64"
        }`}
      >
        {renderNavContent(collapsed)}
      </aside>

      {/* Mobile Slide-Over Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-[2px]"
            onClick={() => setMobileOpen(false)}
          />
          <aside className="relative w-72 max-w-[85vw] h-full bg-white dark:bg-[#0f172a] border-r border-slate-200 dark:border-slate-800 shadow-2xl z-10">
            {renderNavContent(false, true)}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Sticky Top Header Bar */}
        <header className="sticky top-0 z-20 h-16 bg-white/85 dark:bg-[#0b1120]/85 backdrop-blur-md border-b border-slate-200/80 dark:border-slate-800/80 px-4 sm:px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation menu"
              className="lg:hidden inline-flex items-center justify-center w-9 h-9 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-700"
            >
              <Menu className="w-5 h-5" />
            </button>
            <div className="min-w-0">
              <div className="text-sm font-semibold text-slate-900 dark:text-slate-100 truncate">
                {pageTitle}
              </div>
              <div className="hidden sm:block text-[11px] text-slate-500 dark:text-slate-400 truncate">
                {user?.business_name || "Seller Workspace"}
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2.5 shrink-0">
            <ThemeToggle />
            <div className="hidden sm:flex items-center pl-2.5 border-l border-slate-200 dark:border-slate-800">
              <OriginAwareMenu
                align="right"
                widthClass="w-60"
                header={
                  <div className="flex items-center gap-2.5">
                    <div className="w-8 h-8 rounded-full bg-indigo-100 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-300 flex items-center justify-center text-xs font-bold shrink-0">
                      {initials}
                    </div>
                    <div className="min-w-0">
                      <div className="text-xs font-semibold text-slate-900 dark:text-white truncate">
                        {user?.full_name || "Seller"}
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                        {user?.email}
                      </div>
                    </div>
                  </div>
                }
                trigger={(triggerProps) => (
                  <button
                    type="button"
                    {...triggerProps}
                    aria-label="Open account menu"
                    className={`flex items-center gap-2.5 px-2 py-1.5 rounded-xl transition-colors ${
                      triggerProps.open
                        ? "bg-slate-100 dark:bg-slate-800"
                        : "hover:bg-slate-100 dark:hover:bg-slate-800/70"
                    }`}
                  >
                    <div className="w-8 h-8 rounded-full bg-indigo-100 dark:bg-indigo-500/20 text-indigo-700 dark:text-indigo-300 flex items-center justify-center text-xs font-bold">
                      {initials}
                    </div>
                    <div className="hidden md:block leading-tight text-left">
                      <div className="text-xs font-semibold text-slate-800 dark:text-slate-100 max-w-[140px] truncate">
                        {user?.full_name || "Seller"}
                      </div>
                      <div className="text-[11px] text-slate-500 dark:text-slate-400 max-w-[140px] truncate">
                        {user?.business_name || "Workspace"}
                      </div>
                    </div>
                  </button>
                )}
                items={[
                  {
                    id: "theme",
                    label: isDark ? "Switch to Light Mode" : "Switch to Dark Mode",
                    icon: isDark ? (
                      <Sun className="w-4 h-4 text-amber-400" />
                    ) : (
                      <Moon className="w-4 h-4 text-slate-500" />
                    ),
                    onSelect: toggleTheme,
                  },
                  {
                    id: "settings",
                    label: "Settings & ML",
                    description: "Thresholds, calibration & integrations",
                    icon: <Settings className="w-4 h-4 text-slate-500" />,
                    onSelect: () => navigate("/settings"),
                  },
                  {
                    id: "logout",
                    label: "Sign Out",
                    icon: <LogOut className="w-4 h-4" />,
                    danger: true,
                    dividerBefore: true,
                    onSelect: requestLogout,
                  },
                ]}
              />
            </div>
          </div>
        </header>

        {/* Scrollable page body */}
        <main className="flex-1 p-4 sm:p-6 lg:p-8 max-w-[1600px] w-full mx-auto">
          <Outlet />
        </main>
      </div>

      {/* Logout Confirmation Modal */}
      <LogoutConfirmModal
        open={logoutOpen}
        sellerName={user?.full_name || user?.business_name}
        sellerEmail={user?.email}
        onCancel={() => setLogoutOpen(false)}
        onConfirm={handleConfirmLogout}
      />
    </div>
  );
};
