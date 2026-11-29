"use client";
import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

export default function SettingsPage() {
  const [size, setSize] = useState(4);
  const [budget, setBudget] = useState("low_cost");
  const [threshold, setThreshold] = useState(201);
  const [quiet, setQuiet] = useState(true);
  const [lang, setLang] = useState("en");
  const [status, setStatus] = useState("");

  useEffect(() => {
    apiFetch<any>("/api/v1/users/preferences")
      .then((p) => {
        setSize(p.household_size);
        setBudget(p.budget_category);
        setThreshold(p.alert_threshold);
        setQuiet(p.quiet_hours);
        setLang(p.preferred_language);
      })
      .catch(() => setStatus("Sign in to load and persist preferences to PostgreSQL."));
  }, []);

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setStatus("Saving...");
    try {
      await apiFetch("/api/v1/users/preferences", {
        method: "PUT",
        body: JSON.stringify({ household_size: size, budget_category: budget, alert_threshold: threshold, quiet_hours: quiet, preferred_language: lang }),
      });
      setStatus("Preferences saved to backend database.");
    } catch (err: any) {
      setStatus(`Error: ${err.message}`);
    }
  }

  return (
    <form onSubmit={save} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4 text-xs max-w-xl">
      <h1 className="text-xl font-bold">Household Profile &amp; Alert Preferences</h1>
      <div className="grid grid-cols-2 gap-3">
        <label className="space-y-1"><span>Household Size</span><input type="number" min="1" max="30" value={size} onChange={(e) => setSize(Number(e.target.value))} className="w-full border rounded-lg px-2 py-1.5" /></label>
        <label className="space-y-1"><span>Budget</span><select value={budget} onChange={(e) => setBudget(e.target.value)} className="w-full border rounded-lg px-2 py-1.5"><option value="free">Free</option><option value="low_cost">Low-Cost</option><option value="medium">Medium</option><option value="advanced">Advanced</option></select></label>
        <label className="space-y-1"><span>Alert Threshold</span><input type="number" min="50" max="500" value={threshold} onChange={(e) => setThreshold(Number(e.target.value))} className="w-full border rounded-lg px-2 py-1.5" /></label>
        <label className="space-y-1"><span>Language</span><select value={lang} onChange={(e) => setLang(e.target.value)} className="w-full border rounded-lg px-2 py-1.5"><option value="en">English</option><option value="hi">Hindi</option><option value="mr">Marathi</option><option value="es">Spanish</option></select></label>
      </div>
      <label className="flex items-center gap-2"><input type="checkbox" checked={quiet} onChange={(e) => setQuiet(e.target.checked)} /> Enable Quiet Hours (10 PM – 6 AM)</label>
      <button type="submit" className="bg-emerald-700 text-white px-4 py-2 rounded-xl font-semibold">Save to Database</button>
      {status && <div className="text-slate-600">{status}</div>}
    </form>
  );
}
