import { useState, useRef, useEffect, useCallback } from 'react';
import { fetchKlineData, fetchChartList, type SavedPattern, type TimeInterval, type ChartImage } from '../services/api';
import { useTranslation } from 'react-i18next';

interface KLineData {
  date: string;
  time: number;
  open: number;
  high: number;
  low: number;
  close: number;
}

interface KLineChartProps {
  isDark: boolean;
  symbol: string;
  patterns?: SavedPattern[];
  activeInterval: string;
  onIntervalChange: (interval: string) => void;
}

// ---- Pattern label layout constants ----------------------------------
// Labels are measured in PIXELS while candles are positioned in PERCENT.
// That mismatch is why tags pile up when the chart is zoomed out.
const PLOT_LEFT_PX = 56;        // chart body starts after the price axis (left-14)
const LABEL_LANE_HEIGHT = 26;   // vertical distance between stacked label rows
const LABEL_MAX_LANES = 4;      // stack at most 4 rows, then collapse into "+N"
const LABEL_GAP_PX = 6;
const LABEL_MAX_WIDTH = 116;

const estimateLabelWidth = (name: string, extraCount: number) => {
  const base = Math.min(LABEL_MAX_WIDTH, name.length * 5.6 + 20);
  return extraCount > 0 ? base + 26 : base;
};

const KLineChart = ({ isDark, symbol, patterns = [], activeInterval, onIntervalChange }: KLineChartProps) => {
  const { t } = useTranslation();
  const [klineData, setKlineData] = useState<KLineData[]>([]);
  const [hoverPos, setHoverPos] = useState<{ x: number; y: number } | null>(null);
  const [hoverIndex, setHoverIndex] = useState<number | null>(null);
  const [dataWindow, setDataWindow] = useState<{ start: number; end: number } | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [hoveredPatternId, setHoveredPatternId] = useState<number | null>(null);
  const [lightboxImg, setLightboxImg] = useState<ChartImage | null>(null);
  const [lightboxLoading, setLightboxLoading] = useState(false);

  const chartRef = useRef<HTMLDivElement>(null);
  const lastMousePos = useRef<{ x: number, y: number } | null>(null);
  const chartStateRef = useRef({ dataWindow, klineDataLength: klineData.length });
  const hasManualZoomRef = useRef(false);

  // Track the container width in pixels so label collision can be measured in px.
  const [chartWidth, setChartWidth] = useState(900);
  useEffect(() => {
    const el = chartRef.current;
    if (!el) return;
    const update = () => setChartWidth(el.clientWidth || 900);
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  const intervalMap: Record<string, TimeInterval> = { "1H": "1h", "1D": "1d", "1W": "1wk", "1M": "1mo", "3M": "3mo" };
  const windowLimitByInterval: Record<string, { min: number; max: number }> = {
    "1H": { min: 12, max: 36 },
    "1D": { min: 45, max: 160 },
    "1W": { min: 36, max: 120 },
    "1M": { min: 24, max: 96 },
    "3M": { min: 20, max: 80 },
  };

  const getDynamicWindowSize = (dataLength: number) => {
    const chartWidth = chartRef.current?.clientWidth ?? 900;
    const drawableWidth = Math.max(300, chartWidth - 72);
    const targetCandlePx = activeInterval === "1H" ? 22 : 9;
    const barsByWidth = Math.floor(drawableWidth / targetCandlePx);
    const limits = windowLimitByInterval[activeInterval] ?? { min: 30, max: 120 };
    const bars = Math.max(limits.min, Math.min(limits.max, barsByWidth));
    return Math.max(1, Math.min(dataLength, bars));
  };

  const handlePatternClick = useCallback(async (patternName: string, patternTime: string | null) => {
    setLightboxLoading(true);
    try {
      const results = await fetchChartList({ ticker: symbol, pattern: patternName });
      if (results.length === 0) {
        setLightboxLoading(false);
        return;
      }
      if (patternTime) {
        const targetMs = new Date(patternTime).getTime();
        results.sort((a, b) => {
          const da = Math.abs(new Date(a.date).getTime() - targetMs);
          const db = Math.abs(new Date(b.date).getTime() - targetMs);
          return da - db;
        });
      }
      setLightboxImg(results[0]);
    } catch (err) {
      console.error('Failed to load chart image:', err);
    } finally {
      setLightboxLoading(false);
    }
  }, [symbol]);

  const resetAutoWindow = (dataLength: number) => {
    const end = dataLength;
    const preferredWindow = getDynamicWindowSize(dataLength);
    const start = Math.max(0, end - preferredWindow);
    setDataWindow({ start, end });
    hasManualZoomRef.current = false;
  };

  const zoomByFactor = (factor: number) => {
    if (!dataWindow || klineData.length === 0) return;
    const currLen = dataWindow.end - dataWindow.start;
    const limits = windowLimitByInterval[activeInterval] ?? { min: 15, max: 160 };
    const minLen = limits.min;
    const maxLen = Math.min(klineData.length, limits.max);
    const nextLen = Math.max(minLen, Math.min(maxLen, currLen * factor));
    const anchorEnd = dataWindow.end;
    const nextStart = Math.max(0, anchorEnd - nextLen);
    setDataWindow({ start: nextStart, end: anchorEnd });
    hasManualZoomRef.current = true;
  };

  useEffect(() => {
    chartStateRef.current = { dataWindow, klineDataLength: klineData.length };
  }, [dataWindow, klineData]);

  useEffect(() => {
    setHoverIndex(null);
    setHoverPos(null);
    setIsLoading(true);
    fetchKlineData(symbol, intervalMap[activeInterval])
      .then(data => {
        setKlineData(data);
        if (data.length > 0) {
          resetAutoWindow(data.length);
        }
        setIsLoading(false);
      })
      .catch(err => {
        console.error("Kline error:", err);
        setIsLoading(false);
      });
  }, [symbol, activeInterval]);

  useEffect(() => {
    const el = chartRef.current;
    if (!el || klineData.length === 0) return;

    const updateWindow = () => {
      if (hasManualZoomRef.current) return;
      setDataWindow((prev) => {
        if (!prev) return prev;
        const nextWindowSize = getDynamicWindowSize(klineData.length);
        const prevWindowSize = prev.end - prev.start;
        if (Math.abs(prevWindowSize - nextWindowSize) < 2) return prev;
        const nextEnd = klineData.length;
        const nextStart = Math.max(0, nextEnd - nextWindowSize);
        return { start: nextStart, end: nextEnd };
      });
    };

    const observer = new ResizeObserver(() => updateWindow());
    observer.observe(el);
    return () => observer.disconnect();
  }, [activeInterval, klineData]);

  useEffect(() => {
    const el = chartRef.current;
    if (!el) return;
    
    const onWheel = (e: WheelEvent) => {
      const state = chartStateRef.current;
      if (!state.dataWindow || state.klineDataLength === 0) return;
      
      let { start, end } = state.dataWindow;
      const len = end - start;
      const klineLen = state.klineDataLength;

      if (e.ctrlKey || e.metaKey) {
        // Zooming via pinch or ctrl+wheel
        e.preventDefault();
        const rect = el.getBoundingClientRect();
        const cursorRatio = (e.clientX - rect.left) / rect.width;
        
        // speed factor
        const zoomAmount = e.deltaY * (len / 200); 
        start -= zoomAmount * cursorRatio;
        end += zoomAmount * (1 - cursorRatio);
      } else {
        // Panning via touchpad swipe
        if (Math.abs(e.deltaX) > Math.abs(e.deltaY)) {
           e.preventDefault(); // block back/forward navigation
           const shift = e.deltaX * (len / 500);
           start += shift;
           end += shift;
        } else {
           // Normal vertical scroll, let it scroll the page
           return; 
        }
      }

      // Clamping logic
      const minLen = 15; 
      if (end - start < minLen) {
        const mid = (start + end) / 2;
        start = mid - minLen / 2;
        end = mid + minLen / 2;
      }
      
      if (start < 0) {
        const shift = -start;
        start += shift;
        end += shift;
      }
      if (end > klineLen) {
        const shift = end - klineLen;
        start -= shift;
        end -= shift;
      }
      
      start = Math.max(0, start);
      end = Math.min(klineLen, end);
      
      // only update state if changed significantly to avoid jitter
      setDataWindow({ start, end });
      hasManualZoomRef.current = true;
    };
    
    el.addEventListener('wheel', onWheel, { passive: false });
    return () => el.removeEventListener('wheel', onWheel);
  }, []);

  if (klineData.length === 0 || !dataWindow) {
    return <div>Loading chart...</div>;
  }

  const startIdx = Math.max(0, Math.floor(dataWindow.start));
  const endIdx = Math.min(klineData.length, Math.ceil(dataWindow.end));
  const visibleData = klineData.slice(startIdx, endIdx);

  const validHoverIndex = hoverIndex !== null && hoverIndex >= 0 && hoverIndex < klineData.length ? hoverIndex : null;
  const current = validHoverIndex !== null ? klineData[validHoverIndex] : klineData[klineData.length - 1];
  const prev = validHoverIndex !== null && validHoverIndex > 0 ? klineData[validHoverIndex - 1] : current;

  const price = current?.close || 0;
  const change = (current?.close || 0) - (prev?.close || 0);
  const changePercent = prev?.close ? (change / prev.close) * 100 : 0;

  const rawMin = Math.min(...visibleData.map(d => d.low));
  const rawMax = Math.max(...visibleData.map(d => d.high));
  const pad = Math.max((rawMax - rawMin) * 0.02, 0.01);
  const min = rawMin - pad;
  const max = rawMax + pad;
  const visibleSpan = Math.max(1, endIdx - startIdx - 1);

  const resolveNearestCandleIndex = (targetTimeMs: number) => {
    let closestIndex = -1;
    let minDiff = Number.POSITIVE_INFINITY;
    for (let i = 0; i < klineData.length; i += 1) {
      const candleTime = klineData[i].time * 1000;
      if (!Number.isFinite(candleTime)) continue;
      const diff = Math.abs(candleTime - targetTimeMs);
      if (diff < minDiff) {
        minDiff = diff;
        closestIndex = i;
      }
    }
    return closestIndex;
  };

  const rawPatternRanges = patterns
    .map((pattern) => {
      const startMs = pattern.time ? new Date(pattern.time).getTime() : NaN;
      const endMs = pattern.end_time ? new Date(pattern.end_time).getTime() : NaN;
      const safeStart = Number.isFinite(startMs) ? startMs : Number.isFinite(endMs) ? endMs : NaN;
      const safeEnd = Number.isFinite(endMs) ? endMs : Number.isFinite(startMs) ? startMs : NaN;
      if (!Number.isFinite(safeStart) || !Number.isFinite(safeEnd)) return null;

      const rangeStartTime = Math.min(safeStart, safeEnd);
      const rangeEndTime = Math.max(safeStart, safeEnd);
      const rangeStartIndex = resolveNearestCandleIndex(rangeStartTime);
      const rangeEndIndex = resolveNearestCandleIndex(rangeEndTime);
      if (rangeStartIndex < 0 || rangeEndIndex < 0) return null;

      const leftIdx = Math.min(rangeStartIndex, rangeEndIndex);
      const rightIdx = Math.max(rangeStartIndex, rangeEndIndex);
      if (rightIdx < startIdx || leftIdx >= endIdx) return null;

      const clippedStartIdx = Math.max(leftIdx, startIdx);
      const clippedEndIdx = Math.min(rightIdx, endIdx - 1);
      const widthBars = Math.max(1, clippedEndIdx - clippedStartIdx + 1);
      const startPercent = ((clippedStartIdx - startIdx) / visibleSpan) * 100;
      const endPercent = ((clippedEndIdx - startIdx) / visibleSpan) * 100;

      const signal = String(pattern.signal || '').toLowerCase();
      const color = signal === 'bullish' || signal === 'positive'
        ? '#10B981'
        : signal === 'neutral'
          ? '#6B7280'
          : '#EF4444';

      return {
        id: pattern.id,
        name: pattern.name,
        signal,
        score: typeof pattern.score === 'number' && Number.isFinite(pattern.score) ? pattern.score.toFixed(2) : "N/A",
        color,
        startIndex: clippedStartIdx,
        endIndex: clippedEndIdx,
        startPercent,
        endPercent,
        widthPercent: Math.max((widthBars / (visibleSpan + 1)) * 100, 0.8),
      };
    })
    .filter((marker): marker is NonNullable<typeof marker> => marker !== null);

  // ---- Collision-aware label placement --------------------------------
  // Old behaviour: only stacked labels that sat on the exact same candle, so
  // patterns on *neighbouring* candles still overlapped once zoomed out.
  // New behaviour: convert each label to a pixel span, then place it in the
  // first free lane. When all lanes are full the label is folded into its left
  // neighbour as a "+N" counter -- never relabelled as another pattern.
  type PlacedMarker = (typeof rawPatternRanges)[number] & {
    lane: number;
    centerPx: number;
    centerPercent: number;
    hiddenNames: string[];
  };

  const plotWidthPx = Math.max(1, chartWidth - PLOT_LEFT_PX);
  const patternMarkers: PlacedMarker[] = [];
  const laneRightEdge: number[] = new Array(LABEL_MAX_LANES).fill(-Infinity);

  [...rawPatternRanges]
    .sort((a, b) => (a.startPercent + a.endPercent) - (b.startPercent + b.endPercent))
    .forEach((marker) => {
      const centerPercent = (marker.startPercent + marker.endPercent) / 2;
      const centerPx = PLOT_LEFT_PX + (centerPercent / 100) * plotWidthPx;
      const width = estimateLabelWidth(marker.name, 0);

      let lane = -1;
      for (let i = 0; i < LABEL_MAX_LANES; i += 1) {
        if (centerPx - width / 2 > laneRightEdge[i] + LABEL_GAP_PX) {
          lane = i;
          break;
        }
      }

      if (lane === -1) {
        const host = patternMarkers[patternMarkers.length - 1];
        if (host) {
          host.hiddenNames.push(marker.name);
          const hostWidth = estimateLabelWidth(host.name, host.hiddenNames.length);
          laneRightEdge[host.lane] = Math.max(
            laneRightEdge[host.lane],
            host.centerPx + hostWidth / 2
          );
          return;
        }
        lane = 0;
      }

      laneRightEdge[lane] = Math.max(laneRightEdge[lane], centerPx + width / 2);
      patternMarkers.push({ ...marker, lane, centerPx, centerPercent, hiddenNames: [] });
    });

  const formatTimeframe = (startIndex: number, endIndex: number) => {
    const start = klineData[startIndex]?.date;
    const end = klineData[endIndex]?.date;
    if (start && end) return `${start} -> ${end}`;
    return "N/A";
  };

  const handlePointerDown = (e: React.PointerEvent) => {
    // Only start panning with the primary pointer/button.
    if (!e.isPrimary || (e.pointerType === 'mouse' && e.button !== 0)) return;
    setIsDragging(true);
    lastMousePos.current = { x: e.clientX, y: e.clientY };
    e.currentTarget.setPointerCapture(e.pointerId);
  }

  const handlePointerUp = (e: React.PointerEvent) => {
    setIsDragging(false);
    lastMousePos.current = null;
    e.currentTarget.releasePointerCapture(e.pointerId);
  }

  const handlePointerCancel = (e: React.PointerEvent) => {
    setIsDragging(false);
    lastMousePos.current = null;
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
  }

  const handlePointerMove = (e: React.PointerEvent) => {
    if (!chartRef.current) return;
    const rect = chartRef.current.getBoundingClientRect();
    const x = e.clientX - rect.left;
    const y = e.clientY - rect.top;

    if (isDragging && lastMousePos.current && dataWindow) {
      const dx = e.clientX - lastMousePos.current.x;
      const len = dataWindow.end - dataWindow.start;
      
      const shift = -(dx / rect.width) * len; 
      let newStart = dataWindow.start + shift;
      let newEnd = dataWindow.end + shift;

      if (newStart < 0) {
        newStart = 0;
        newEnd = len;
      }
      if (newEnd > klineData.length) {
        newEnd = klineData.length;
        newStart = klineData.length - len;
      }

      setDataWindow({ start: newStart, end: newEnd });
      hasManualZoomRef.current = true;
      lastMousePos.current = { x: e.clientX, y: e.clientY };
      setHoverPos(null);
      setHoverIndex(null);
    } else {
      const ratio = x / rect.width;
      const exactIndex = dataWindow.start + ratio * (dataWindow.end - dataWindow.start);
      const index = Math.floor(exactIndex);

      if (index >= 0 && index < klineData.length) {
        setHoverIndex(index);
        setHoverPos({ x, y });
      } else {
        setHoverPos(null);
        setHoverIndex(null);
      }
    }
  }

  const handlePointerLeave = () => {
    // Keep drag state if pointer is captured; otherwise dragging can get
    // interrupted as soon as the cursor crosses chart bounds.
    if (!isDragging) {
      setHoverPos(null);
      setHoverIndex(null);
    }
  }

  return (
    <div className={`rounded-[16px] border ${isDark ? 'bg-gradient-to-b from-[#1C2039] to-[#121626] border-[#2A3150] shadow-2xl' : 'bg-white border-gray-200 shadow-sm'} p-6 flex flex-col h-full`}>
      <div className="flex justify-between items-start mb-6">
        <div>
          <div className="flex items-center gap-2 mb-1">
            <span className={`text-[10px] px-1 rounded border ${isDark ? 'bg-blue-900/30 text-blue-400 border-blue-500/30' : 'bg-blue-50 text-blue-600 border-blue-200'}`}>US</span>
            <span className={`font-black text-xl tracking-wide ${isDark ? 'text-gray-100' : 'text-gray-900'}`}>{symbol}</span>
          </div>
          <div className={`text-xs ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>{t("Selected Date:")} {current.date}</div>
          <div className="mt-4">
            <div className="text-[42px] leading-none font-bold text-[#EF4444]">{price.toFixed(2)}</div>
            <div className="text-[#EF4444] font-bold text-sm mt-3">
              {change > 0 ? '+' : ''}{change.toFixed(2)} ({changePercent.toFixed(2)}%)
            </div>
          </div>
        </div>
      </div>

      <div className={`flex gap-8 border-b ${isDark ? 'border-[#2A3150]' : 'border-gray-200'} pb-2 mb-6 text-sm font-bold tracking-wide uppercase`}>
        <span className={`border-b-[3px] pb-2 -mb-[11px] ${isDark ? 'text-white border-white' : 'text-black border-black'}`}>{t("CHART")}</span>
      </div>

      <div
        className={`relative h-[420px] w-full border-b ${isDark ? 'border-[#2A3150]/60' : 'border-gray-100'} mb-3 ${isDragging ? 'cursor-grabbing' : 'cursor-crosshair'}`}
        style={{ touchAction: 'none' }} // crucial for trackpad/touch
        ref={chartRef}
        onPointerDown={handlePointerDown}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerCancel}
        onPointerMove={handlePointerMove}
        onPointerLeave={handlePointerLeave}
      >
        {isLoading && (
          <div className="absolute inset-0 flex items-center justify-center bg-black/10 z-10 backdrop-blur-sm rounded-lg">
            <div className="animate-spin rounded-full h-8 w-8 border-b-2 border-blue-500"></div>
          </div>
        )}
        {[max, max - (max - min) * 0.33, max - (max - min) * 0.66, min].map((v, i) => (
          <div key={i} className="absolute w-full flex items-center gap-2 pointer-events-none" style={{ top: `${(i / 3) * 100}%`, transform: i > 0 ? 'translateY(-50%)' : '' }}>
            <span className={`text-[10px] w-10 text-right ${isDark ? 'text-gray-500' : 'text-gray-400'}`}>{v.toFixed(2)}</span>
            <div className={`flex-1 border-t ${isDark ? 'border-[#2A3150]/30' : 'border-gray-100'}`}></div>
          </div>
        ))}

        <div className="absolute top-0 left-14 right-0 bottom-8 pointer-events-none overflow-hidden">
          <svg width="100%" height="100%" preserveAspectRatio="none">
            {visibleData.map((d, i) => {
              // Map index `i` of visibleData into position
              const len = visibleData.length > 1 ? visibleData.length - 1 : 1;
              const xInfoPercent = (i / len) * 100;
              const yOpen = ((max - d.open) / (max - min)) * 100;
              const yClose = ((max - d.close) / (max - min)) * 100;
              const yHigh = ((max - d.high) / (max - min)) * 100;
              const yLow = ((max - d.low) / (max - min)) * 100;
              
              const isUp = d.close >= d.open;
              const strokeColor = isUp ? "#EF4444" : "#10B981";
              
              const candleWidthPercent = Math.max(0.1, 80 / len);

              return (
                <g key={d.date + i}>
                  <line x1={`${xInfoPercent}%`} y1={`${yHigh}%`} x2={`${xInfoPercent}%`} y2={`${yLow}%`} stroke={strokeColor} strokeWidth="1" />
                  <rect
                    x={`${Math.max(0, xInfoPercent - candleWidthPercent / 2)}%`}
                    y={`${Math.min(yOpen, yClose)}%`}
                    width={`${candleWidthPercent}%`}
                    height={`${Math.max(Math.abs(yOpen - yClose), 0.5)}%`}
                    fill={strokeColor}
                  />
                </g>
              );
            })}
            {patternMarkers.map((marker) => (
              <rect
                key={`range-${marker.id}-${marker.startPercent}-${marker.endPercent}`}
                x={`${marker.startPercent}%`}
                y="0%"
                width={`${marker.widthPercent}%`}
                height="100%"
                fill={marker.color}
                fillOpacity={hoveredPatternId === marker.id ? "0.38" : "0.16"}
                stroke={hoveredPatternId === marker.id ? "#FFFFFF" : marker.color}
                strokeOpacity={hoveredPatternId === marker.id ? "0.9" : "0.45"}
                strokeWidth={hoveredPatternId === marker.id ? "2" : "1"}
              />
            ))}
          </svg>
        </div>

        {patternMarkers.map((marker) => {
          const srcPattern = patterns.find((p) => p.id === marker.id);
          const extraCount = marker.hiddenNames.length;
          const labelWidth = estimateLabelWidth(marker.name, extraCount);

          // Position in PERCENT of the plot area, not in measured pixels, so the
          // tag always lines up with its candles even before the width observer
          // has settled. Percent here is relative to the whole container, so the
          // PLOT_LEFT_PX axis gutter has to be compensated for explicitly:
          //   target = PLOT_LEFT_PX + pct/100 * (W - PLOT_LEFT_PX)
          //          = pct% of W + PLOT_LEFT_PX - pct * PLOT_LEFT_PX / 100
          const halfPct = plotWidthPx > 0 ? (labelWidth / 2 / plotWidthPx) * 100 : 0;
          const pct = Math.min(Math.max(marker.centerPercent, halfPct), 100 - halfPct);
          const offsetPx = PLOT_LEFT_PX - (pct * PLOT_LEFT_PX) / 100;

          return (
            <div
              key={`tag-${marker.id}`}
              className="absolute pointer-events-auto"
              style={{
                left: `calc(${pct}% + ${offsetPx.toFixed(2)}px)`,
                top: `${10 + marker.lane * LABEL_LANE_HEIGHT}px`,
                transform: 'translateX(-50%)',
                zIndex: 10 + marker.lane,
              }}
              onPointerDown={(e) => e.stopPropagation()}
              onMouseEnter={() => setHoveredPatternId(marker.id)}
              onMouseLeave={() => setHoveredPatternId((prev) => (prev === marker.id ? null : prev))}
            >
              <div className="flex items-center gap-1">
                <div
                  className="px-2 py-1 rounded-xl text-[10px] font-semibold border truncate max-w-[116px] shadow-lg backdrop-blur-sm cursor-pointer transition-transform hover:scale-105 active:scale-95"
                  style={{
                    color: marker.color,
                    borderColor: isDark ? `${marker.color}88` : `${marker.color}66`,
                    backgroundColor: isDark ? '#0F172AAA' : '#FFFFFFB8',
                    boxShadow: isDark
                      ? '0 8px 24px rgba(0,0,0,0.35)'
                      : '0 8px 24px rgba(15,23,42,0.12)',
                  }}
                  title={`Click to view chart — ${marker.name} (${marker.signal || 'unknown'})`}
                  onClick={(e) => {
                    e.stopPropagation();
                    handlePatternClick(marker.name, srcPattern?.time ?? null);
                  }}
                >
                  {marker.name}
                </div>
                {extraCount > 0 && (
                  <div
                    className={`px-1.5 py-0.5 rounded-full text-[10px] font-bold border shrink-0 ${
                      isDark
                        ? 'bg-[#111827CC] border-[#4B5563] text-gray-200'
                        : 'bg-white/90 border-gray-300 text-gray-700'
                    }`}
                    title={`${extraCount} more pattern(s) here: ${marker.hiddenNames.join(', ')}`}
                  >
                    +{extraCount}
                  </div>
                )}
              </div>

              {hoveredPatternId === marker.id && (
                <div
                  className={`absolute left-0 top-[110%] mt-1 w-[220px] p-2 rounded-lg text-[11px] leading-4 border z-30 shadow-xl ${
                    isDark
                      ? 'bg-[#0B1220E8] border-[#334155] text-gray-200'
                      : 'bg-white/95 border-gray-300 text-gray-700'
                  }`}
                >
                  <div className="font-semibold mb-1">{marker.name}</div>
                  <div>Direction: {marker.signal || "N/A"}</div>
                  <div>Score: {marker.score}</div>
                  <div>Timeframe: {formatTimeframe(marker.startIndex, marker.endIndex)}</div>
                  {extraCount > 0 && (
                    <div className="mt-1 pt-1 border-t border-current/20">
                      Also here: {marker.hiddenNames.join(', ')}
                    </div>
                  )}
                  <div className="mt-1 text-[10px] opacity-60">Click name to view full chart</div>
                </div>
              )}
            </div>
          );
        })}

        {hoverPos && (
          <>
            <div
              className={`absolute top-0 bottom-0 border-l border-dashed pointer-events-none ${isDark ? 'border-gray-400/50' : 'border-gray-400'}`}
              style={{ left: hoverPos.x }}
            />
            <div
              className={`absolute left-0 right-0 border-t border-dashed pointer-events-none ${isDark ? 'border-gray-400/50' : 'border-gray-400'}`}
              style={{ top: hoverPos.y }}
            />
            <div
              className={`absolute w-1.5 h-1.5 rounded-full pointer-events-none ${isDark ? 'bg-white shadow-[0_0_8px_rgba(255,255,255,1)]' : 'bg-blue-600 shadow-[0_0_8px_rgba(37,99,235,0.7)]'}`}
              style={{ left: hoverPos.x - 3, top: hoverPos.y - 3 }}
            />
          </>
        )}

        {visibleData.length > 0 && (
          <div className="absolute bottom-1 left-14 right-0 flex justify-around text-xs font-medium text-gray-500 pointer-events-none">
            <span>{visibleData[0].date}</span>
            <span>{visibleData[Math.floor(visibleData.length / 2)].date}</span>
            <span>{visibleData[visibleData.length - 1].date}</span>
          </div>
        )}
      </div>

      <div className={`flex justify-center items-center gap-6 text-xs font-bold px-4 pt-1 ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => zoomByFactor(1.25)}
            className={`px-2 py-1 rounded border transition ${isDark ? 'border-[#394066] text-gray-200 hover:bg-[#252D4A]' : 'border-gray-300 text-gray-700 hover:bg-gray-100'}`}
            title="Zoom out"
          >
            -
          </button>
          <button
            type="button"
            onClick={() => zoomByFactor(0.8)}
            className={`px-2 py-1 rounded border transition ${isDark ? 'border-[#394066] text-gray-200 hover:bg-[#252D4A]' : 'border-gray-300 text-gray-700 hover:bg-gray-100'}`}
            title="Zoom in"
          >
            +
          </button>
          <button
            type="button"
            onClick={() => resetAutoWindow(klineData.length)}
            className={`px-2 py-1 rounded border transition ${isDark ? 'border-[#394066] text-gray-200 hover:bg-[#252D4A]' : 'border-gray-300 text-gray-700 hover:bg-gray-100'}`}
          >
            {t("Reset")}
          </button>
        </div>
        {["1H", "1D", "1W", "1M", "3M"].map((lbl) => (
          <span
            key={lbl}
            onClick={() => onIntervalChange(lbl)}
            className={`cursor-pointer ${
              activeInterval === lbl
                ? `px-2 py-1 rounded ${isDark ? 'bg-gray-700 text-white' : 'bg-gray-200 text-gray-800'}`
                : 'hover:text-blue-500'
            }`}
          >
            {lbl}
          </span>
        ))}
      </div>

      {/* Loading indicator for chart image */}
      {lightboxLoading && (
        <div className="fixed inset-0 z-[100] flex items-center justify-center bg-black/60 backdrop-blur-sm">
          <div className="flex items-center gap-3">
            <div className="w-6 h-6 border-2 border-blue-400 border-t-transparent rounded-full animate-spin" />
            <span className="text-white text-sm font-medium">Loading chart...</span>
          </div>
        </div>
      )}

      {/* Lightbox for pattern chart image */}
      {lightboxImg && (
        <div
          className="fixed inset-0 z-[100] flex items-center justify-center bg-black/80 backdrop-blur-sm p-4"
          onClick={() => setLightboxImg(null)}
        >
          <div
            className={`relative max-w-5xl w-full rounded-2xl overflow-hidden shadow-2xl ${isDark ? 'bg-[#0E111C]' : 'bg-white'}`}
            onClick={(e) => e.stopPropagation()}
          >
            <button
              onClick={() => setLightboxImg(null)}
              className="absolute top-3 right-3 z-10 w-8 h-8 rounded-full bg-black/50 hover:bg-black/70 text-white flex items-center justify-center transition-colors"
            >
              <svg xmlns="http://www.w3.org/2000/svg" className="h-5 w-5" viewBox="0 0 20 20" fill="currentColor">
                <path fillRule="evenodd" d="M4.293 4.293a1 1 0 011.414 0L10 8.586l4.293-4.293a1 1 0 111.414 1.414L11.414 10l4.293 4.293a1 1 0 01-1.414 1.414L10 11.414l-4.293 4.293a1 1 0 01-1.414-1.414L8.586 10 4.293 5.707a1 1 0 010-1.414z" clipRule="evenodd" />
              </svg>
            </button>
            <img
              src={lightboxImg.url}
              alt={`${lightboxImg.pattern} — ${lightboxImg.ticker}`}
              className="w-full h-auto"
            />
            <div className={`px-5 py-3 flex items-center justify-between border-t ${isDark ? 'border-[#2A3150]/60' : 'border-gray-200'}`}>
              <div>
                <p className={`font-bold text-base ${isDark ? 'text-white' : 'text-gray-900'}`}>{lightboxImg.pattern}</p>
                <p className={`text-xs ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
                  {lightboxImg.ticker} &middot; {lightboxImg.date}
                </p>
              </div>
              <span className={`text-xs font-semibold px-2.5 py-1 rounded-full border ${
                isDark ? 'bg-blue-500/15 border-blue-500/40 text-blue-400' : 'bg-blue-50 border-blue-300 text-blue-700'
              }`}>
                {lightboxImg.family}
              </span>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};

export default KLineChart;
