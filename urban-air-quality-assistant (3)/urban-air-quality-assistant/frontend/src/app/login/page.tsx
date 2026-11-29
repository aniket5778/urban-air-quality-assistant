"use client";
import React, { useState } from "react";
import { apiFetch, setToken } from "@/lib/api";

export default function LoginPage() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [fullName, setFullName] = useState("");
  const [isRegister, setIsRegister] = useState(false);
  const [status, setStatus] = useState("");

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setStatus("Submitting...");
    try {
      const path = isRegister ? "/api/v1/auth/register" : "/api/v1/auth/login";
      const body = isRegister ? { email, password, full_name: fullName } : { email, password };
      const res = await apiFetch<{ access_token: string }>(path, { method: "POST", body: JSON.stringify(body) });
      setToken(res.access_token);
      setStatus("Authenticated successfully. Session token stored.");
    } catch (err: any) {
      setStatus(`Error: ${err.message}`);
    }
  }

  return (
    <form onSubmit={onSubmit} className="max-w-md mx-auto bg-white border border-slate-200 rounded-2xl p-6 space-y-4 shadow-sm">
      <h1 className="text-xl font-bold">{isRegister ? "Create Account" : "Sign In"}</h1>
      {isRegister && (
        <input className="w-full border rounded-lg px-3 py-2 text-sm" placeholder="Full Name" value={fullName} onChange={(e) => setFullName(e.target.value)} required />
      )}
      <input className="w-full border rounded-lg px-3 py-2 text-sm" type="email" placeholder="Email" value={email} onChange={(e) => setEmail(e.target.value)} required />
      <input className="w-full border rounded-lg px-3 py-2 text-sm" type="password" placeholder="Password (min 8 chars)" value={password} onChange={(e) => setPassword(e.target.value)} required minLength={8} />
      <button type="submit" className="w-full bg-emerald-700 text-white py-2 rounded-xl text-sm font-semibold">{isRegister ? "Register" : "Login"}</button>
      <button type="button" onClick={() => setIsRegister(!isRegister)} className="text-xs text-emerald-700 underline">
        {isRegister ? "Already have an account? Sign in" : "Need an account? Register"}
      </button>
      {status && <p className="text-xs text-slate-600">{status}</p>}
    </form>
  );
}
