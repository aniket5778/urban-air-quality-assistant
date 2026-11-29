"use client";
import React, { useState } from "react";
import InversionChart from "@/components/InversionChart";
import { apiFetch } from "@/lib/api";

export default function DashboardPage() {
  const [lat, setLat] = useState("18.9894");
  const [lon, setLon] = useState("73.1175");
  const [data, setData] = useState<any>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function loadEnvironment() {
    setLoading(true);
    setError("");
    try {
      const res = await apiFetch<any>(`/api/v1/air-quality/environment?lat=${lat}&lon=${lon}`);
      setData(res);
    } catch (err: any) {
      setError(err.message);
      setData(null);
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="space-y-4">
      <div className="bg-white border border-slate-200 rounded-2xl p-5 flex flex-wrap gap-3 items-end">
        <div>
          <label className="block text-xs font-medium">Latitude</label>
          <input className="border rounded-lg px-3 py-1.5 text-sm" value={lat} onChange={(e) => setLat(e.target.value)} />
        </div>
        <div>
          <label className="block text-xs font-medium">Longitude</label>
          <input className="border rounded-lg px-3 py-1.5 text-sm" value={lon} onChange={(e) => setLon(e.target.value)} />
        </div>
        <button onClick={loadEnvironment} disabled={loading} className="bg-emerald-700 text-white px-4 py-2 rounded-xl text-sm font-semibold">
          {loading ? "Loading..." : "Fetch Separated Forecast & Observations"}
        </button>
      </div>
      {error && <div className="p-4 bg-rose-50 border border-rose-200 text-rose-800 rounded-xl text-sm">{error}</div>}
      {data && (
        <div className="space-y-4">
          <div className="p-4 bg-sky-50 border border-sky-200 rounded-xl text-xs text-sky-900">
            <strong>{data.forecasts.provider}:</strong> {data.forecasts.spatial_limitation}
          </div>
          <InversionChart hourly={data.forecasts.hourly} />
        </div>
      )}
    </div>
  );
}
