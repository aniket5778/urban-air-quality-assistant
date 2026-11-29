"use client";
import React, { useState } from "react";
import { apiFetch } from "@/lib/api";

export default function IndoorAirPage() {
  const [lengthM, setLengthM] = useState(4.2);
  const [widthM, setWidthM] = useState(3.5);
  const [heightM, setHeightM] = useState(2.9);
  const [targetAch, setTargetAch] = useState(4.8);
  const [hasPurifier, setHasPurifier] = useState(false);
  const [cookingFuel, setCookingFuel] = useState("lpg");
  const [result, setResult] = useState<any>(null);
  const [error, setError] = useState("");

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res = await apiFetch<any>("/api/v1/indoor/assessment", {
        method: "POST",
        body: JSON.stringify({
          length_m: lengthM, width_m: widthM, ceiling_height_m: heightM,
          target_ach: targetAch, has_purifier: hasPurifier, cooking_fuel: cookingFuel,
        }),
      });
      setResult(res);
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
      <h1 className="text-xl font-bold">Indoor Clean-Air Coach &amp; CADR Calculator</h1>
      <form onSubmit={onSubmit} className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-sm">
        <label className="space-y-1"><span className="text-xs">Length (m)</span><input type="number" step="0.1" min="1" value={lengthM} onChange={(e) => setLengthM(Number(e.target.value))} className="w-full border rounded-lg px-2 py-1.5" /></label>
        <label className="space-y-1"><span className="text-xs">Width (m)</span><input type="number" step="0.1" min="1" value={widthM} onChange={(e) => setWidthM(Number(e.target.value))} className="w-full border rounded-lg px-2 py-1.5" /></label>
        <label className="space-y-1"><span className="text-xs">Ceiling (m)</span><input type="number" step="0.1" min="2" value={heightM} onChange={(e) => setHeightM(Number(e.target.value))} className="w-full border rounded-lg px-2 py-1.5" /></label>
        <label className="space-y-1"><span className="text-xs">Target ACH</span><input type="number" step="0.1" min="1" value={targetAch} onChange={(e) => setTargetAch(Number(e.target.value))} className="w-full border rounded-lg px-2 py-1.5" /></label>
        <label className="flex items-center gap-2 text-xs col-span-2"><input type="checkbox" checked={hasPurifier} onChange={(e) => setHasPurifier(e.target.checked)} /> Has HEPA Purifier</label>
        <select value={cookingFuel} onChange={(e) => setCookingFuel(e.target.value)} className="border rounded-lg px-2 py-1.5 text-xs">
          <option value="lpg">LPG / Gas</option>
          <option value="electric">Electric / Induction</option>
          <option value="biomass">Biomass</option>
        </select>
        <button type="submit" className="bg-emerald-700 text-white rounded-xl py-2 text-xs font-semibold">Calculate</button>
      </form>
      {error && <div className="text-xs text-rose-700">{error}</div>}
      {result && (
        <div className="p-4 bg-emerald-50 border border-emerald-200 rounded-xl text-xs space-y-1">
          <div className="font-bold">Recommended CADR: {result.cadr_sizing.recommended_cadr_m3h} m³/h ({result.cadr_sizing.recommended_cadr_cfm} CFM)</div>
          <div>{result.guidance.decision_note}</div>
          <div>{result.guidance.ventilation_guidance}</div>
        </div>
      )}
    </div>
  );
}
