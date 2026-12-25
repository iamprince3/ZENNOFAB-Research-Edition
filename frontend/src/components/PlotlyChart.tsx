import React, { useEffect, useRef, useState } from "react";
import { Download, Maximize2, Minimize2, RotateCcw } from "lucide-react";

let plotlyPromise: Promise<any> | null = null;
function loadPlotly() {
  if (!plotlyPromise) {
    plotlyPromise = import("plotly.js-dist-min").then((m) => m.default || m);
  }
  return plotlyPromise;
}

interface PlotlyChartProps {
  data: unknown[];
  layout?: Record<string, unknown>;
  className?: string;
  height?: number;
  dark?: boolean;
}

export const PlotlyChart: React.FC<PlotlyChartProps> = ({ data, layout = {}, className = "", height = 330, dark = false }) => {
  const containerRef = useRef<HTMLDivElement>(null);
  const hostRef = useRef<HTMLDivElement>(null);
  const [chartReady, setChartReady] = useState(false);
  const [expanded, setExpanded] = useState(false);

  const exportCsv = () => {
    const traces = (data || []) as Array<Record<string, any>>;
    if (!traces.length) return;
    const xs = Array.isArray(traces[0]?.x) ? traces[0].x : [];
    const maxLen = Math.max(xs.length, ...traces.map((t) => (Array.isArray(t?.y) ? t.y.length : 0)));
    if (maxLen === 0) return;
    const headers = ["index_or_x", ...traces.map((t, i) => String(t?.name || `series_${i + 1}`).replace(/[\r\n,]+/g, "_"))];
    const lines = [headers.join(",")];
    for (let i = 0; i < maxLen; i += 1) {
      const xv = xs[i] ?? i;
      const row = [JSON.stringify(xv), ...traces.map((t) => (Array.isArray(t?.y) && t.y[i] != null ? String(t.y[i]) : ""))];
      lines.push(row.join(","));
    }
    const blob = new Blob([lines.join("\n")], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "zennofab-chart-series.csv";
    a.click();
    URL.revokeObjectURL(url);
  };

  const resetView = async () => {
    const Plotly = await loadPlotly();
    if (hostRef.current) {
      void Plotly.relayout(hostRef.current, { "xaxis.autorange": true, "yaxis.autorange": true });
    }
  };

  const downloadImage = async (format: "png" | "svg") => {
    const Plotly = await loadPlotly();
    if (hostRef.current) {
      void Plotly.downloadImage(hostRef.current, { format, filename: "zennofab-chart", scale: 2 });
    }
  };

  useEffect(() => {
    let active = true;
    let resizeHandler: (() => void) | null = null;
    let loadedPlotly: any = null;

    const renderChart = async () => {
      const Plotly = await loadPlotly();
      loadedPlotly = Plotly;
      const el = hostRef.current;
      if (!active || !el) return;

      const layoutObj = layout as Record<string, any>;
      const hasTitle = Boolean(layoutObj.title);
      const rawTitle = typeof layoutObj.title === "string" ? { text: layoutObj.title } : layoutObj.title;
      const mergedLayout = {
        height: expanded ? Math.max(height, 560) : height,
        margin: { l: 64, r: 22, t: hasTitle ? 86 : 36, b: 48, ...(layoutObj.margin || {}) },
        paper_bgcolor: dark ? "#0C2630" : "#FFFFFF",
        plot_bgcolor: dark ? "#0C2630" : "#FFFFFF",
        font: {
          color: dark ? "#ECF2F0" : "#102A2B",
          family: "Manrope, -apple-system, BlinkMacSystemFont, 'Segoe UI', system-ui, sans-serif",
          size: 12,
        },
        xaxis: { showgrid: false, rangeslider: { visible: false }, ...(layoutObj.xaxis || {}) },
        yaxis: {
          gridcolor: dark ? "#1E3A3E" : "#E2E8F0",
          zerolinecolor: dark ? "#33585D" : "#94A3B8",
          ...(layoutObj.yaxis || {}),
        },
        legend: { orientation: "h", yanchor: "bottom", y: 1.02, x: 0, itemclick: "toggle", ...(layoutObj.legend || {}) },
        hovermode: "x unified",
        dragmode: "zoom",
        ...layoutObj,
        ...(hasTitle
          ? { title: { yref: "container", y: 0.96, yanchor: "top", x: 0.02, xanchor: "left", font: { size: 14 }, ...rawTitle } }
          : {}),
        ...(layoutObj.margin ? { margin: { l: 64, r: 22, t: hasTitle ? 78 : 36, b: 48, ...layoutObj.margin } } : {}),
      };

      await Plotly.react(el, data, mergedLayout, {
        displaylogo: false,
        responsive: true,
        modeBarButtonsToRemove: ["lasso2d", "select2d"],
      });
      if (!active) return;
      setChartReady(true);

      resizeHandler = () => {
        if (hostRef.current) Plotly.Plots.resize(hostRef.current);
      };
      window.addEventListener("resize", resizeHandler);
    };

    void renderChart();
    return () => {
      active = false;
      if (resizeHandler) window.removeEventListener("resize", resizeHandler);
      if (loadedPlotly && hostRef.current) {
        try {
          loadedPlotly.Plots?.resize;
        } catch {
          // ignore
        }
      }
    };
  }, [data, layout, height, dark, expanded]);

  useEffect(() => {
    return () => {
      if (plotlyPromise && hostRef.current) {
        const node = hostRef.current;
        void plotlyPromise.then((Plotly) => Plotly.purge(node)).catch(() => {});
      }
    };
  }, []);

  return (
    <div
      ref={containerRef}
      className={`relative w-full ${expanded ? "fixed inset-4 z-50 bg-white dark:bg-[#0C2630] rounded-2xl p-4 shadow-2xl border border-[#DCE3E0] dark:border-[#22343A] overflow-auto" : ""}`}
      style={{ minHeight: height }}
    >
      {chartReady && Array.isArray(data) && data.length > 0 && (
        <div className="flex items-center justify-end gap-1.5 pb-1 text-[10px] font-medium text-[#556965] dark:text-[#C4DCD8]">
          <button
            type="button"
            onClick={() => void resetView()}
            title="Reset zoom and pan"
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-[#DCE3E0] dark:border-[#22343A] hover:border-[#07866C] cursor-pointer"
          >
            <RotateCcw className="w-3 h-3" /> Reset
          </button>
          <button
            type="button"
            onClick={exportCsv}
            title="Download plotted series as CSV"
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-[#DCE3E0] dark:border-[#22343A] hover:border-[#07866C] cursor-pointer"
          >
            <Download className="w-3 h-3" /> CSV
          </button>
          <button
            type="button"
            onClick={() => void downloadImage("svg")}
            title="Download chart as SVG"
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-[#DCE3E0] dark:border-[#22343A] hover:border-[#07866C] cursor-pointer"
          >
            SVG
          </button>
          <button
            type="button"
            onClick={() => void downloadImage("png")}
            title="Download chart as PNG"
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-[#DCE3E0] dark:border-[#22343A] hover:border-[#07866C] cursor-pointer"
          >
            PNG
          </button>
          <button
            type="button"
            onClick={() => setExpanded((v) => !v)}
            title={expanded ? "Exit fullscreen" : "Expand fullscreen"}
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded border border-[#DCE3E0] dark:border-[#22343A] hover:border-[#07866C] cursor-pointer"
          >
            {expanded ? <Minimize2 className="w-3 h-3" /> : <Maximize2 className="w-3 h-3" />}
          </button>
        </div>
      )}
      {!chartReady && (
        <div className="absolute inset-0 rounded-xl bg-slate-100/80 dark:bg-[#081F23]/60 animate-pulse flex items-center justify-center text-xs text-slate-400">
          Loading scientific visualization…
        </div>
      )}
      <div ref={hostRef} className={`w-full js-zenno-plot ${className}`} />
    </div>
  );
};
