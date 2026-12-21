import type { CSSProperties } from "react";

export interface ChartColors {
  grid: string;
  axis: string;
  tooltipStyle: CSSProperties;
  tooltipLabelStyle: CSSProperties;
  tooltipItemStyle: CSSProperties;
  legendColor: string;
}

export function getChartColors(isDark: boolean): ChartColors {
  return {
    grid: isDark ? "#1e293b" : "#e2e8f0",
    axis: isDark ? "#94a3b8" : "#64748b",
    legendColor: isDark ? "#cbd5e1" : "#475569",
    tooltipStyle: {
      backgroundColor: isDark ? "#0f172a" : "#ffffff",
      borderColor: isDark ? "#334155" : "#e2e8f0",
      borderRadius: "10px",
      boxShadow: isDark
        ? "0 10px 25px -5px rgba(0,0,0,0.6)"
        : "0 10px 20px -5px rgba(15,23,42,0.12)",
      fontSize: "12px",
      color: isDark ? "#f1f5f9" : "#0f172a",
    },
    tooltipLabelStyle: {
      color: isDark ? "#e2e8f0" : "#0f172a",
      fontWeight: 600,
      marginBottom: "4px",
    },
    tooltipItemStyle: {
      color: isDark ? "#cbd5e1" : "#334155",
      padding: "1px 0",
    },
  };
}
