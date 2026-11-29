import type { Metadata } from "next";
import React from "react";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "Urban Air Quality Assistant — AirCare AI",
  description: "Full-stack environmental intelligence platform connected to FastAPI, PostgreSQL, Open-Meteo, OpenAQ v3, CPCB, and OpenAI Responses API.",
};

const NAV_LINKS = [
  { href: "/", label: "Overview" },
  { href: "/dashboard", label: "Dashboard & Dispersion" },
  { href: "/air-quality", label: "Data Trust & WHO" },
  { href: "/planner", label: "Exposure & Planner" },
  { href: "/indoor-air", label: "Indoor Air Coach" },
  { href: "/family-safety", label: "Family & Workers" },
  { href: "/travel", label: "Travel & CO2 Impact" },
  { href: "/aircare-ai", label: "AirCare AI Chat" },
  { href: "/community", label: "Community Action" },
  { href: "/settings", label: "Alerts & Profile" },
];

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="bg-slate-50 text-slate-900 antialiased min-h-screen flex flex-col">
        <header className="sticky top-0 z-30 bg-white/95 backdrop-blur border-b border-slate-200 px-4 py-3 flex items-center justify-between gap-3">
          <Link href="/" className="flex items-center gap-2.5">
            <span className="w-8 h-8 rounded-xl bg-emerald-700 text-white flex items-center justify-center font-bold text-sm">A</span>
            <div>
              <div className="font-bold text-sm text-slate-900 leading-tight">Urban Air Quality Assistant</div>
              <div className="text-[11px] text-emerald-700 font-medium">AirCare AI · Full-Stack Platform</div>
            </div>
          </Link>
          <div className="flex items-center gap-3 text-xs font-semibold">
            <Link href="/settings" className="text-slate-600 hover:text-emerald-700">Profile</Link>
            <Link href="/login" className="bg-emerald-700 hover:bg-emerald-800 text-white px-3 py-1.5 rounded-lg">Sign In</Link>
          </div>
        </header>

        <div className="flex flex-1 min-h-0">
          <aside className="hidden lg:flex flex-col w-60 shrink-0 bg-white border-r border-slate-200 p-3 gap-1">
            <div className="px-3 py-1.5 text-[11px] font-semibold uppercase tracking-wider text-slate-400">Platform</div>
            {NAV_LINKS.map((item) => (
              <Link key={item.href} href={item.href} className="px-3 py-2 rounded-xl text-sm text-slate-700 hover:bg-emerald-50 hover:text-emerald-800 font-medium">
                {item.label}
              </Link>
            ))}
          </aside>

          <main className="flex-1 p-4 sm:p-6 pb-20 lg:pb-8 max-w-6xl mx-auto w-full">{children}</main>
        </div>

        <nav className="lg:hidden fixed bottom-0 inset-x-0 z-30 bg-white border-t border-slate-200 flex justify-around py-2 text-[11px] font-medium text-slate-600">
          <Link href="/dashboard">Dashboard</Link>
          <Link href="/planner">Planner</Link>
          <Link href="/indoor-air">Indoor</Link>
          <Link href="/aircare-ai">AirCare AI</Link>
          <Link href="/settings">Settings</Link>
        </nav>
      </body>
    </html>
  );
}
