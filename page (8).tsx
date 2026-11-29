"use client";
import React, { useState } from "react";
import { apiFetch } from "@/lib/api";

export default function PlannerPage() {
  const [lat, setLat] = useState("18.9894");
  const [lon, setLon] = useState("73.1175");
  const [rankBy, setRankBy] = useState("pm2_5");
  const [windows, setWindows] = useState<any>(null);
  const [error, setError] = useState("");

  async function findWindows() {
    setError("");
    try {
      const env = await apiFetch<any>(`/api/v1/air-quality/environment?lat=${lat}&lon=${lon}`);
      const ranked = await apiFetch<any>("/api/v1/planner/clean-windows", {
        method: "POST",
        body: JSON.stringify({ hourly: env.forecasts.hourly, rank_by: rankBy }),
      });
      setWindows(ranked);
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
      <h1 className="text-xl font-bold">Clean-Air Time Finder (Single-Pollutant Ranking)</h1>
      <div className="flex flex-wrap gap-3 text-xs items-end">
        <input value={lat} onChange={(e) => setLat(e.target.value)} placeholder="Latitude" className="border rounded-lg px-3 py-2" />
        <input value={lon} onChange={(e) => setLon(e.target.value)} placeholder="Longitude" className="border rounded-lg px-3 py-2" />
        <select value={rankBy} onChange={(e) => setRankBy(e.target.value)} className="border rounded-lg px-3 py-2">
          <option value="pm2_5">Lowest Forecast PM2.5</option>
          <option value="o3">Lowest Forecast Ozone (O3)</option>
          <option value="boundary_layer_height_m">Highest Forecast Dispersion (PBLH)</option>
        </select>
        <button onClick={findWindows} className="bg-emerald-700 text-white px-4 py-2 rounded-xl font-semibold">Rank Windows</button>
      </div>
      {error && <div className="text-xs text-rose-700">{error}</div>}
      {windows && (
        <div className="space-y-2 text-xs">
          <p className="text-slate-600">{windows.method_note} (Skipped {windows.missing_slots_skipped} missing slots)</p>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            {windows.top_windows.map((w: any, i: number) => (
              <div key={w.timestamp} className="p-3 bg-emerald-50 border border-emerald-200 rounded-xl">
                <div className="font-bold">#{i + 1} · {w.timestamp}</div>
                <div>PM2.5: {w.pm2_5 ?? "N/A"} · O3: {w.o3 ?? "N/A"} · PBLH: {w.boundary_layer_height_m ?? "N/A"}m</div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
