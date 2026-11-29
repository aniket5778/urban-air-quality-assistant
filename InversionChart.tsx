"use client";

import React from "react";
import {
  ResponsiveContainer,
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from "recharts";

interface HourlyPoint {
  timestamp: string;
  pm2_5: number | null;
  boundary_layer_height_m: number | null;
}

export default function InversionChart({ hourly }: { hourly: HourlyPoint[] }) {
  const formatted = hourly.map((h) => ({
    hour: h.timestamp.slice(11, 16),
    pm25: h.pm2_5,
    lidHeight: h.boundary_layer_height_m !== null ? Math.round(h.boundary_layer_height_m) : null,
  }));

  return (
    <div className="bg-white border border-slate-200 rounded-2xl p-4 md:p-5 space-y-3 shadow-sm">
      <div>
        <h3 className="font-semibold text-base text-slate-900">
          24h Forecast Boundary-Layer Height vs. PM2.5 (Potential Poor Atmospheric Dispersion)
        </h3>
        <p className="text-xs text-slate-500">
          Lower forecast boundary-layer height may be associated with reduced vertical pollution dispersion.
          This indicator alone does not confirm a temperature inversion or predict the exact surface pollution concentration.
        </p>
      </div>
      <div className="h-64 w-full">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={formatted} margin={{ top: 10, right: 12, left: -16, bottom: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="hour" stroke="#64748b" fontSize={11} interval={2} />
            <YAxis yAxisId="left" stroke="#dc2626" fontSize={11} />
            <YAxis yAxisId="right" orientation="right" stroke="#0284c7" fontSize={11} />
            <Tooltip />
            <Area yAxisId="right" type="monotone" dataKey="lidHeight" name="Forecast PBLH (m)" fill="#0284c7" fillOpacity={0.16} stroke="#0284c7" strokeWidth={2} connectNulls={false} />
            <Line yAxisId="left" type="monotone" dataKey="pm25" name="Forecast PM2.5 (ug/m3)" stroke="#dc2626" strokeWidth={2.5} dot={false} connectNulls={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
