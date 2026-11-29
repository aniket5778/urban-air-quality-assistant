import React from "react";
import Link from "next/link";

export default function HomePage() {
  return (
    <div className="space-y-6">
      <section className="bg-white border border-slate-200 rounded-2xl p-6 sm:p-8 shadow-sm">
        <span className="inline-flex items-center text-xs font-semibold px-3 py-1 rounded-full bg-emerald-50 text-emerald-800 border border-emerald-200">
          Full-Stack Environmental Intelligence Platform
        </span>
        <h1 className="mt-4 text-3xl sm:text-4xl font-extrabold tracking-tight text-slate-900">Breathe Smarter. Live Healthier.</h1>
        <p className="mt-3 text-slate-600 max-w-2xl text-sm sm:text-base">
          Connected to your FastAPI backend, PostgreSQL persistence, separated Open-Meteo CAMS Global forecasts and OpenAQ v3 station observations, validated CPCB/US EPA AQI engines, and server-side AirCare AI.
        </p>
        <div className="mt-6 flex flex-wrap gap-3">
          <Link href="/dashboard" className="bg-emerald-700 hover:bg-emerald-800 text-white font-semibold px-5 py-2.5 rounded-xl text-sm">Check Air Quality</Link>
          <Link href="/aircare-ai" className="bg-white hover:bg-slate-50 text-slate-800 border border-slate-300 font-semibold px-5 py-2.5 rounded-xl text-sm">Meet AirCare AI</Link>
          <Link href="/login" className="bg-slate-900 hover:bg-slate-800 text-white font-semibold px-5 py-2.5 rounded-xl text-sm">Sign In / Register</Link>
        </div>
      </section>
    </div>
  );
}
