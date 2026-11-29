"use client";
import React, { useEffect, useState } from "react";
import { apiFetch } from "@/lib/api";

export default function DataTrustPage() {
  const [guidelines, setGuidelines] = useState<any[]>([]);
  const [standard, setStandard] = useState("IN_CPCB");
  const [pm25, setPm25] = useState("95");
  const [pm10, setPm10] = useState("150");
  const [no2, setNo2] = useState("55");
  const [hours, setHours] = useState(18);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    apiFetch<{ guidelines: any[] }>("/api/v1/air-quality/who-guidelines")
      .then((d) => setGuidelines(d.guidelines || []))
      .catch(() => setGuidelines([]));
  }, []);

  async function runValidatedCalc(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    const now = Date.now();
    const observations: any[] = [];
    for (let i = 0; i < hours; i++) {
      const ts = new Date(now - i * 3600 * 1000).toISOString();
      if (pm25) observations.push({ pollutant: "pm25", value: Number(pm25), unit: "ug/m3", timestamp: ts, station_id: "MANUAL-ST-1" });
      if (pm10) observations.push({ pollutant: "pm10", value: Number(pm10), unit: "ug/m3", timestamp: ts, station_id: "MANUAL-ST-1" });
      if (no2) observations.push({ pollutant: "no2", value: Number(no2), unit: "ug/m3", timestamp: ts, station_id: "MANUAL-ST-1" });
    }
    try {
      const res = await apiFetch<any>("/api/v1/air-quality/calculate", {
        method: "POST",
        body: JSON.stringify({ observations, standard, reject_stale: true }),
      });
      setResult(res);
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="space-y-5">
      <form onSubmit={runValidatedCalc} className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
        <h1 className="text-xl font-bold">Data Trust Centre &amp; Backend AQI Calculator</h1>
        <p className="text-xs text-slate-600">Sends timestamped single-station observations to <code>POST /api/v1/air-quality/calculate</code> enforcing CPCB 8-pollutant (&ge;16h) and US EPA truncation rules.</p>
        <div className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
          <select value={standard} onChange={(e) => setStandard(e.target.value)} className="border rounded-lg px-2 py-1.5">
            <option value="IN_CPCB">India CPCB</option>
            <option value="US_EPA">US EPA</option>
          </select>
          <input type="number" min="0" value={pm25} onChange={(e) => setPm25(e.target.value)} placeholder="PM2.5 ug/m3" className="border rounded-lg px-2 py-1.5" />
          <input type="number" min="0" value={pm10} onChange={(e) => setPm10(e.target.value)} placeholder="PM10 ug/m3" className="border rounded-lg px-2 py-1.5" />
          <input type="number" min="0" value={no2} onChange={(e) => setNo2(e.target.value)} placeholder="NO2 ug/m3" className="border rounded-lg px-2 py-1.5" />
          <input type="number" min="1" max="24" value={hours} onChange={(e) => setHours(Number(e.target.value))} placeholder="Hours (1-24)" className="border rounded-lg px-2 py-1.5" />
        </div>
        <button type="submit" className="bg-emerald-700 text-white px-4 py-2 rounded-xl text-xs font-semibold">Run Backend Validation</button>
        {error && <div className="text-xs text-rose-700">{error}</div>}
        {result && (
          <div className="p-4 bg-slate-50 border rounded-xl text-xs space-y-1">
            <div><strong>Status:</strong> {result.status} · <strong>AQI:</strong> {result.aqi ?? "Unavailable"} ({result.category})</div>
            <div><strong>Dominant:</strong> {result.dominant_pollutant ?? "None"} · <strong>Completeness:</strong> {result.completeness_status}</div>
          </div>
        )}
      </form>

      <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-3">
        <h2 className="font-bold text-base">WHO 2021 Global Air Quality Guidelines</h2>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          {guidelines.map((g) => (
            <div key={g.pollutant} className="p-3 bg-slate-50 border rounded-xl">
              <div className="font-bold">{g.pollutant} ({g.unit})</div>
              <div>Annual: {g.annual_guideline ?? "—"} · Short-term ({g.short_term_period}): {g.short_term_guideline}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
