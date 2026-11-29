"use client";
import React, { useState } from "react";
import { apiFetch } from "@/lib/api";

export default function FamilySafetyPage() {
  const [aqi, setAqi] = useState("");
  const [hasChildren, setHasChildren] = useState(true);
  const [hasSeniors, setHasSeniors] = useState(false);
  const [outdoorWorker, setOutdoorWorker] = useState(false);
  const [resp, setResp] = useState(false);
  const [result, setResult] = useState<any>(null);

  async function fetchGuidance(e: React.FormEvent) {
    e.preventDefault();
    const res = await apiFetch<any>("/api/v1/family/recommendations", {
      method: "POST",
      body: JSON.stringify({
        aqi: aqi === "" ? null : Number(aqi),
        standard: "IN_CPCB",
        has_children: hasChildren,
        has_older_adults: hasSeniors,
        outdoor_worker: outdoorWorker,
        respiratory_sensitivity: resp,
      }),
    });
    setResult(res);
  }

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
      <h1 className="text-xl font-bold">Family &amp; Outdoor Worker Safety</h1>
      <form onSubmit={fetchGuidance} className="space-y-3 text-xs">
        <input type="number" min="0" value={aqi} onChange={(e) => setAqi(e.target.value)} placeholder="Verified CPCB AQI (leave blank if unavailable)" className="w-full max-w-xs border rounded-lg px-3 py-2" />
        <div className="flex flex-wrap gap-4">
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={hasChildren} onChange={(e) => setHasChildren(e.target.checked)} /> Children</label>
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={hasSeniors} onChange={(e) => setHasSeniors(e.target.checked)} /> Senior Citizens</label>
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={outdoorWorker} onChange={(e) => setOutdoorWorker(e.target.checked)} /> Outdoor Workers</label>
          <label className="flex items-center gap-1.5"><input type="checkbox" checked={resp} onChange={(e) => setResp(e.target.checked)} /> Respiratory/Cardiac Sensitivity</label>
        </div>
        <button type="submit" className="bg-emerald-700 text-white px-4 py-2 rounded-xl font-semibold">Get Guidance</button>
      </form>
      {result && (
        <div className="space-y-2 text-xs">
          {result.message && <div className="p-3 bg-amber-50 border border-amber-200 rounded-xl">{result.message}</div>}
          {(result.profiles || []).map((p: any) => (
            <div key={p.group} className="p-3 bg-slate-50 border rounded-xl">
              <div className="font-bold">{p.group}</div>
              <div>{p.guidance}</div>
            </div>
          ))}
          <div className="p-3 bg-rose-50 border border-rose-200 text-rose-900 rounded-xl">{result.medical_disclaimer}</div>
        </div>
      )}
    </div>
  );
}
