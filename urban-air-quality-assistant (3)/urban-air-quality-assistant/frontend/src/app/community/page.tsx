"use client";
import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

export default function CommunityPage() {
  const [reports, setReports] = useState<any[]>([]);
  const [category, setCategory] = useState("waste_burning");
  const [loc, setLoc] = useState("");
  const [desc, setDesc] = useState("");
  const [msg, setMsg] = useState("");

  async function load() {
    const res = await apiFetch<{ reports: any[] }>("/api/v1/community/reports").catch(() => ({ reports: [] }));
    setReports(res.reports || []);
  }
  useEffect(() => { load(); }, []);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setMsg("");
    try {
      await apiFetch("/api/v1/community/reports", {
        method: "POST",
        body: JSON.stringify({ category, approximate_location: loc, description: desc }),
      });
      setLoc(""); setDesc("");
      setMsg("Submitted (unverified observation, stored separately from official AQI).");
      load();
    } catch (err: any) {
      setMsg(`Error: ${err.message}`);
    }
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
      <form onSubmit={submit} className="bg-white border border-slate-200 rounded-2xl p-5 space-y-3 text-xs">
        <h1 className="text-lg font-bold">Submit Community Observation</h1>
        <select value={category} onChange={(e) => setCategory(e.target.value)} className="w-full border rounded-lg px-3 py-2">
          <option value="waste_burning">Open Waste Burning</option>
          <option value="construction_dust">Construction Dust</option>
          <option value="traffic_gridlock">Traffic Idling</option>
          <option value="industrial_plume">Industrial Plume</option>
          <option value="road_dust">Road Dust</option>
        </select>
        <input required value={loc} onChange={(e) => setLoc(e.target.value)} placeholder="Approximate locality (not exact home address)" className="w-full border rounded-lg px-3 py-2" />
        <textarea required value={desc} onChange={(e) => setDesc(e.target.value)} placeholder="Observation details..." className="w-full border rounded-lg px-3 py-2" rows={3} />
        <button type="submit" className="bg-emerald-700 text-white px-4 py-2 rounded-xl font-semibold">Submit Report</button>
        {msg && <div className="text-slate-600">{msg}</div>}
      </form>
      <div className="bg-white border border-slate-200 rounded-2xl p-5 space-y-2.5 text-xs">
        <h2 className="text-lg font-bold">Recent Unverified Observations</h2>
        {reports.length === 0 ? <p className="text-slate-500">No reports yet.</p> : reports.map((r) => (
          <div key={r.id} className="p-3 bg-slate-50 border rounded-xl">
            <div className="font-bold">{r.category} · {r.approximate_location}</div>
            <div>{r.description}</div>
          </div>
        ))}
      </div>
    </div>
  );
}
