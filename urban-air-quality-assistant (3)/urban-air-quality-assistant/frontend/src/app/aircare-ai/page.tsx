"use client";
import React, { useState } from "react";
import { apiFetch } from "@/lib/api";

export default function AirCareAiPage() {
  const [locationId, setLocationId] = useState("");
  const [message, setMessage] = useState("");
  const [reply, setReply] = useState<any>(null);
  const [error, setError] = useState("");

  async function askAi(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      const res = await apiFetch<any>("/api/v1/ai/chat", {
        method: "POST",
        body: JSON.stringify({ location_id: locationId, message }),
      });
      setReply(res);
    } catch (err: any) {
      setError(err.message);
    }
  }

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-6 space-y-4">
      <h1 className="text-xl font-bold">AirCare AI (Snapshot-Grounded)</h1>
      <form onSubmit={askAi} className="space-y-3">
        <input className="w-full border rounded-lg px-3 py-2 text-sm" placeholder="Saved Location UUID" value={locationId} onChange={(e) => setLocationId(e.target.value)} required />
        <textarea className="w-full border rounded-lg px-3 py-2 text-sm" rows={3} placeholder="Ask about today's air quality, indoor protection, or travel..." value={message} onChange={(e) => setMessage(e.target.value)} required />
        <button type="submit" className="bg-emerald-700 text-white px-4 py-2 rounded-xl text-sm font-semibold">Ask AirCare AI</button>
      </form>
      {error && <div className="p-3 bg-rose-50 text-rose-800 rounded-xl text-xs">{error}</div>}
      {reply && (
        <div className="p-4 bg-slate-50 border rounded-xl text-xs space-y-2">
          <div><strong>Status:</strong> {reply.status} | <strong>Data Status:</strong> {reply.data_status}</div>
          <div><strong>Answer:</strong> {reply.answer}</div>
          <div><strong>Safety Notice:</strong> {reply.safety_notice}</div>
        </div>
      )}
    </div>
  );
}
