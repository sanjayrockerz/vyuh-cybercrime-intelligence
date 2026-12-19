"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import React, { useEffect, useState } from "react";
import {
  BarChart2,
  ChevronDown,
  ClipboardCheck,
  Folder,
  Home,
  Layers,
  Link2,
  Bot,
  Menu,
  MessageSquare,
  Share2,
  User as UserIcon,
  X,
} from "lucide-react";
import {
  DEV_IDENTITIES,
  getSelectedDevUserId,
  isSyntheticFallbackMode,
  setSelectedDevUserId,
} from "@/lib/api";

const NAV_ITEMS = [
  { href: "/overview", label: "Overview", icon: Home },
  { href: "/cases", label: "Cases", icon: Folder },
  { href: "/conversations", label: "Conversations", icon: MessageSquare },
  { href: "/evidence", label: "Evidence", icon: Layers },
  { href: "/graph", label: "Intelligence graph", icon: Share2 },
  { href: "/review", label: "Review queue", icon: ClipboardCheck },
  { href: "/reports", label: "Reports", icon: BarChart2 },
  { href: "/honeypot", label: "AI Honeypot", icon: Bot },
  { href: "/integrations", label: "Integrations", icon: Link2 },
];

const PAGE_TITLES: Record<string, { title: string; subtitle: string }> = {
  "/overview": {
    title: "Investigation overview",
    subtitle: "Evidence and review activity",
  },
  "/cases": {
    title: "Case registry",
    subtitle: "Persistent cybercrime cases and jurisdiction assignments",
  },
  "/honeypot": {
    title: "AI honeypot engagements",
    subtitle: "Approve, monitor and control AI-managed conversations on authorized accounts",
  },
  "/conversations": {
    title: "Opt-in conversations",
    subtitle: "Complainant and victim messaging threads",
  },
  "/evidence": {
    title: "Evidence vault",
    subtitle: "Immutable T0-hashed records separated from derived leads",
  },
  "/graph": {
    title: "Intelligence graph",
    subtitle: "Interactive bitemporal entity and evidence relationship explorer",
  },
  "/review": {
    title: "Review queue",
    subtitle: "Mandatory officer and forensic expert verification",
  },
  "/reports": {
    title: "Evidentiary reports",
    subtitle: "BSA 2023 Section 63 & BNSS 2023 Section 193(3) dossier export",
  },
  "/integrations": {
    title: "Messaging integrations",
    subtitle: "Official API contract status and policy guardrails",
  },
};

function VyuhShieldLogo() {
  return (
    <svg
      width="34"
      height="34"
      viewBox="0 0 36 36"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      className="shrink-0"
    >
      <path
        d="M18 2.5L5 7.8V16.8C5 25.1 10.55 32.1 18 34C25.45 32.1 31 25.1 31 16.8V7.8L18 2.5Z"
        fill="#13314B"
        stroke="#4CD1CA"
        strokeWidth="1.75"
      />
      <path
        d="M11.5 12.2L18 24.5L24.5 12.2"
        stroke="#4CD1CA"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="11.5" cy="12.2" r="1.9" fill="#4CD1CA" />
      <circle cx="24.5" cy="12.2" r="1.9" fill="#4CD1CA" />
      <circle cx="18" cy="24.5" r="2" fill="#4CD1CA" />
      <path
        d="M15 16.5H21"
        stroke="#4CD1CA"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const [devUserId, setDevUserId] = useState(DEV_IDENTITIES[0].id);
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const [profileMenuOpen, setProfileMenuOpen] = useState(false);
  const [demoFallback, setDemoFallback] = useState(false);

  useEffect(() => {
    setDevUserId(getSelectedDevUserId());
    setDemoFallback(isSyntheticFallbackMode());
  }, []);

  const currentIdentity =
    DEV_IDENTITIES.find((i) => i.id === devUserId) || DEV_IDENTITIES[0];

  const handleIdentitySelect = (id: string) => {
    setSelectedDevUserId(id);
    setDevUserId(id);
    setProfileMenuOpen(false);
    window.location.reload();
  };

  const matchedRoute =
    Object.keys(PAGE_TITLES).find(
      (k) => pathname === k || pathname.startsWith(k + "/")
    ) || "/overview";
  const headerInfo =
    pathname.startsWith("/cases/") && pathname !== "/cases"
      ? {
          title: "Case dossier",
          subtitle: "Immutable evidence, bounded analysis, and custody timeline",
        }
      : PAGE_TITLES[matchedRoute];

  const sidebarContent = (
    <div className="flex h-full flex-col justify-between bg-vyuh-navy text-white">
      <div>
        <div className="px-5 pt-5 pb-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2.5">
              <VyuhShieldLogo />
              <span className="text-[22px] font-bold tracking-wider text-white">
                VYUH
              </span>
            </div>
            <button
              type="button"
              onClick={() => setMobileMenuOpen(false)}
              className="rounded p-1 text-slate-300 hover:bg-vyuh-navyHover lg:hidden"
              aria-label="Close navigation"
            >
              <X className="h-5 w-5" />
            </button>
          </div>
          <p className="mt-3 text-[13px] font-semibold text-white leading-snug">
            Tamil Nadu Police
          </p>
          <p className="mt-0.5 text-[11.5px] leading-snug text-slate-300">
            Cybercrime
            <br />
            Evidence Intelligence
            <br />
            Workspace
          </p>
        </div>

        <nav className="mt-2 px-3 space-y-1" aria-label="Primary navigation">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active =
              pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileMenuOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${
                  active
                    ? "bg-vyuh-teal text-white shadow-sm"
                    : "text-slate-200 hover:bg-vyuh-navyHover hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0 stroke-[1.75]" />
                <span>{item.label}</span>
              </Link>
            );
          })}
        </nav>
      </div>

      <div className="m-3 rounded-lg border border-white/10 bg-[#0B1B2B] p-3">
        <div className="flex items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-vyuh-teal text-xs font-semibold text-white">
            {currentIdentity.shortLabel.slice(0, 2).toUpperCase()}
          </div>
          <div className="min-w-0">
            <p className="truncate text-xs font-semibold text-white">
              {currentIdentity.shortLabel}
            </p>
            <p className="truncate text-[11px] text-slate-300">
              {currentIdentity.unit}
            </p>
          </div>
        </div>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex bg-vyuh-bg text-vyuh-navy">
      {/* Desktop Sidebar */}
      <aside className="hidden lg:block lg:w-[236px] lg:shrink-0">
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile / Tablet Drawer */}
      {mobileMenuOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/40"
            onClick={() => setMobileMenuOpen(false)}
          />
          <div className="relative z-10 w-[236px] max-w-[80vw] h-full">
            {sidebarContent}
          </div>
        </div>
      )}

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="px-4 sm:px-7 pt-5 pb-4 flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileMenuOpen(true)}
              className="rounded-lg border border-slate-200 bg-white p-2 text-vyuh-navy shadow-sm hover:bg-slate-50 lg:hidden"
              aria-label="Open navigation"
            >
              <Menu className="h-5 w-5" />
            </button>
            <div className="min-w-0">
              <h1 className="text-[24px] sm:text-[26px] font-bold tracking-tight text-vyuh-navy leading-tight truncate">
                {headerInfo.title}
              </h1>
              <p className="text-[13px] text-slate-500 mt-0.5 truncate">
                {headerInfo.subtitle}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-[#72B8B5] bg-[#ECF8F7] px-3 py-1 text-xs font-medium text-[#0B5A5D]">
              <Layers className="h-3.5 w-3.5 text-vyuh-teal" />
              <span>
                {demoFallback ? "Synthetic workspace (Demo API)" : "Synthetic workspace"}
              </span>
            </span>

            <div className="relative border-l border-slate-200 pl-3">
              <button
                type="button"
                onClick={() => setProfileMenuOpen((v) => !v)}
                className="flex items-center gap-2 rounded-lg px-2 py-1 text-xs font-medium text-vyuh-navy hover:bg-white transition"
                aria-expanded={profileMenuOpen}
              >
                <span className="flex h-7 w-7 items-center justify-center rounded-full bg-vyuh-teal text-white">
                  <UserIcon className="h-3.5 w-3.5" />
                </span>
                <span className="hidden sm:inline">{currentIdentity.shortLabel}</span>
                <ChevronDown className="h-3.5 w-3.5 text-slate-500" />
              </button>

              {profileMenuOpen && (
                <div className="absolute right-0 mt-2 w-64 rounded-lg border border-slate-200 bg-white p-1.5 shadow-lg z-40">
                  <p className="px-2.5 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Dev Test Identity (Isolated)
                  </p>
                  {DEV_IDENTITIES.map((ident) => (
                    <button
                      key={ident.id}
                      type="button"
                      onClick={() => handleIdentitySelect(ident.id)}
                      className={`w-full text-left rounded-md px-2.5 py-1.5 text-xs transition ${
                        ident.id === devUserId
                          ? "bg-vyuh-tealPale font-semibold text-vyuh-teal"
                          : "text-vyuh-navy hover:bg-slate-50"
                      }`}
                    >
                      {ident.label}
                    </button>
                  ))}
                </div>
              )}
            </div>
          </div>
        </header>

        <main className="flex-1 px-4 sm:px-7 pb-8 max-w-[1440px] w-full">
          {children}
        </main>
      </div>
    </div>
  );
}
