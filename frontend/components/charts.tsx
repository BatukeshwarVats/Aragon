"use client";

import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  Cell,
  Legend,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

const AXIS = { stroke: "#8b97ad", fontSize: 11 };
const GRID = "#222c3f";

export function VolumeChart({ data }: { data: { date: string; count: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <defs>
          <linearGradient id="vol" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor="#6d7cff" stopOpacity={0.5} />
            <stop offset="100%" stopColor="#6d7cff" stopOpacity={0} />
          </linearGradient>
        </defs>
        <XAxis dataKey="date" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} minTickGap={24} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip />
        <Area type="monotone" dataKey="count" stroke="#6d7cff" strokeWidth={2} fill="url(#vol)" />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function BucketChart({ data }: { data: { name: string; value: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <XAxis dataKey="name" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip cursor={{ fill: "rgba(109,124,255,0.08)" }} />
        <Bar dataKey="value" radius={[6, 6, 0, 0]} fill="#6d7cff" />
      </BarChart>
    </ResponsiveContainer>
  );
}

const CSAT_COLORS: Record<string, string> = {
  "1": "#fb7185",
  "2": "#fb923c",
  "3": "#fbbf24",
  "4": "#a3e635",
  "5": "#34d399",
};

export function DonutChart({
  data,
  colors,
}: {
  data: { name: string; value: number }[];
  colors: Record<string, string>;
}) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" innerRadius={52} outerRadius={80} paddingAngle={2} stroke="none">
          {data.map((d) => (
            <Cell key={d.name} fill={colors[d.name] ?? "#6d7cff"} />
          ))}
        </Pie>
        <Tooltip />
        <Legend iconType="circle" wrapperStyle={{ fontSize: 12, color: "#8b97ad" }} />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function CsatChart({ data }: { data: { name: string; value: number }[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <XAxis dataKey="name" tick={AXIS} tickLine={false} axisLine={{ stroke: GRID }} />
        <YAxis tick={AXIS} tickLine={false} axisLine={false} allowDecimals={false} />
        <Tooltip cursor={{ fill: "rgba(109,124,255,0.08)" }} />
        <Bar dataKey="value" radius={[6, 6, 0, 0]}>
          {data.map((d) => (
            <Cell key={d.name} fill={CSAT_COLORS[d.name] ?? "#6d7cff"} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
