"use client";
import React, { useState } from "react";
import { apiFetch } from "@/lib/api";

export default function TravelPage() {
  const [dist, setDist] = useState(18);
  const [currentMode, setCurrentMode] = useState("petrol_car");
  const [sustainableMode, setSustainableMode] = useState("metro");
  const [occupancy, setOccupancy] = useState(1);
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");

  async function calculate(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res = await apiFetch<any>("/api/v1/emissions/calculate", {
        method: "POST",
        body: JSON.stringify({ daily_distance_km: dist, current_mode: currentMode, sustainable_mode: sustainableMode, occupancy }),
      });
      setResult(res);
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
      <h1 className="text-xl font-bold">Sustainable Travel &amp; CO₂ Impact Simulator</h1>
      <form onSubmit={calculate} className="grid grid-cols-2 sm:grid-cols-5 gap-3 text-xs">
        <input type="number" min="1" value={dist} onChange={(e) => setDist(Number(e.target.value))} className="border rounded-lg px-2 py-1.5" placeholder="Daily km" />
        <select value={currentMode} onChange={(e) => setCurrentMode(e.target.value)} className="border rounded-lg px-2 py-1.5">
          <option value="petrol_car">Petrol Car</option>
          <option value="diesel_car">Diesel Car</option>
          <option value="two_wheeler">Two-Wheeler</option>
        </select>
        <select value={sustainableMode} onChange={(e) => setSustainableMode(e.target.value)} className="border rounded-lg px-2 py-1.5">
          <option value="metro">Metro</option>
          <option value="electric_bus">Electric Bus</option>
          <option value="cycling">Cycling (Zero direct operational)</option>
          <option value="walking">Walking (Zero direct operational)</option>
        </select>
        <input type="number" min="1" value={occupancy} onChange={(e) => setOccupancy(Number(e.target.value))} className="border rounded-lg px-2 py-1.5" placeholder="Occupancy" />
        <button type="submit" className="bg-emerald-700 text-white rounded-xl py-2 font-semibold">Simulate</button>
      </form>
      {error && <div className="text-xs text-rose-700">{error}</div>}
      {result && (
        <div className="p-4 bg-slate-50 border rounded-xl text-xs space-y-1">
          <div><strong>Tailpipe Before:</strong> {result.before.tailpipe_co2_kg} kg | <strong>Upstream Before:</strong> {result.before.upstream_co2_kg} kg</div>
          <div><strong>Annual Per-Passenger CO₂ Saved:</strong> {result.annual_passenger_co2_saved_kg} kg</div>
          <div className="text-slate-600">{result.local_pollutant_note}</div>
        </div>
      )}
    </div>
  );
}
