import React, { useEffect, useState } from 'react';
import { motion, AnimatePresence } from 'framer-motion';
import {
  Activity,
  BarChart3,
  Bot,
  CalendarDays,
  CandlestickChart,
  ChevronLeft,
  ChevronRight,
  Database,
  Keyboard,
  Landmark,
  LayoutDashboard,
  Newspaper,
  Search,
  ShieldCheck,
  Target,
} from 'lucide-react';
import image1 from '../picture/1.png';
import image2 from '../picture/2.jpg';
import image3 from '../picture/3.png';
import image4 from '../picture/4.jpg';

const MotionHeader = motion.header;
const MotionDiv = motion.div;
MotionHeader.displayName = 'MotionHeader';
MotionDiv.displayName = 'MotionDiv';

const patternWorkbench = {
  symbol: 'AAPL',
  interval: '1h',
  latestClose: '$194.32',
  patternLibrary: 36,
  signals: 6,
  confidence: 67,
  score: '0.52',
  riskLabel: 'Moderate',
  timeframes: [
    { label: 'SHORT', value: 'Negative', className: 'text-rose-300 bg-rose-500/10 border-rose-400/20' },
    { label: 'MID', value: 'Neutral', className: 'text-slate-200 bg-slate-500/10 border-slate-400/20' },
    { label: 'LONG', value: 'Positive', className: 'text-emerald-300 bg-emerald-500/10 border-emerald-400/20' },
  ],
  patterns: [
    { name: 'Descending Triangle', time: '2024-03-15 14:00', confidence: '82%', context: 'Negative' },
    { name: 'Inverse Head & Shoulders', time: '2024-03-15 10:00', confidence: '74%', context: 'Positive' },
    { name: 'Symmetric Triangle', time: '2024-03-14 16:00', confidence: '69%', context: 'Neutral' },
  ],
  news: [
    ['Event risk', 'Large-cap technology names are approaching a high-attention reporting cycle.'],
    ['Mixed breadth', 'Narrow participation can make reversal patterns less reliable.'],
  ],
  macro: [
    ['Rates', 'Restrictive', 'Higher discount-rate pressure can cap growth multiples.'],
    ['Volatility', 'Elevated', 'Wider intraday ranges increase false-signal risk.'],
  ],
};

const chapters = [
  {
    title: 'Comprehensive Market Data',
    eyebrow: 'Market coverage',
    Icon: Database,
    summary: 'Scan the markets from one place before you decide where to spend attention.',
    bullets: [
      ['Crypto, stocks, forex, and futures', 'Move between asset classes without changing mental models.'],
      ['Comparable market metrics', 'Rankings, 24h change, VWAP, highs, lows, and volume sit together.'],
      ['Fast orientation', 'Use the table view to narrow a watchlist before deeper analysis.'],
    ],
    image: image1,
    imageStyle: 'object-cover',
  },
  {
    title: 'Personalized Dashboard',
    eyebrow: 'Portfolio workspace',
    Icon: LayoutDashboard,
    summary: 'Bring portfolio context, market movement, and your preferred assets into one working surface.',
    bullets: [
      ['Asset insights', 'Review summaries, news, social signals, and large transaction activity.'],
      ['Price comparison', 'Place multiple assets side by side with interactive chart context.'],
      ['Risk profile', 'Keep recommendations aligned with your stated investment style and goals.'],
    ],
    image: image2,
    imageStyle: 'object-cover',
  },
  {
    title: 'Events Calendar',
    eyebrow: 'Market timing',
    Icon: CalendarDays,
    summary: 'See scheduled and breaking events next to market movement so context is easier to connect.',
    bullets: [
      ['Price trend overlay', 'Compare event timing with price behavior instead of reading news in isolation.'],
      ['Multi-asset tracking', 'Follow events for the symbols you care about most.'],
      ['Event filters', 'Separate launches, announcements, market events, and breaking news.'],
    ],
    image: image3,
    imageStyle: 'object-cover',
  },
  {
    title: 'AI-Powered Assistant',
    eyebrow: 'Natural-language analysis',
    Icon: Bot,
    summary: 'Ask for explanations, comparisons, and chart context without leaving the product flow.',
    bullets: [
      ['Real-time analysis', 'Ask about current conditions, recent changes, and portfolio context.'],
      ['Interactive charts', 'Turn questions into visual comparisons and trend checks.'],
      ['Smart context', 'The assistant keeps your assets and preferences in view while answering.'],
    ],
    image: image4,
    imageStyle: 'object-contain',
  },
  {
    title: 'Chart Pattern Workbench',
    eyebrow: 'Merged from Guide UI',
    Icon: CandlestickChart,
    summary: 'Use pattern detection as a review workflow: identify structures, inspect the chart window, and compare supporting context.',
    bullets: [
      ['Pattern library', 'Candlestick, classic, and harmonic formations are grouped into a searchable detection workflow.'],
      ['Detected matches', 'Recent structures show pattern name, time, confidence, trend, and close context.'],
      ['Template view', 'Shape examples help users understand what was found before reading the risk context.'],
    ],
    preview: 'patternWorkbench',
  },
  {
    title: 'Risk Context and Boundaries',
    eyebrow: 'Clarity before action',
    Icon: ShieldCheck,
    summary: 'SafeCapitAI presents technical and market context as information for review, not as buy or sell instructions.',
    bullets: [
      ['ML market context', 'Model labels summarize recent candle features as risk context, not guaranteed forecasts.'],
      ['News and macro rail', 'Market pressure, rates, volatility, breadth, and headlines help explain signal quality.'],
      ['Legal boundary', 'Pattern detection can be incomplete, delayed, or wrong. Users should verify with independent sources.'],
    ],
    preview: 'riskContext',
  },
];

const pageVariants = {
  enter: (direction) => ({
    x: direction > 0 ? 80 : -80,
    opacity: 0,
    filter: 'blur(8px)',
  }),
  center: {
    x: 0,
    opacity: 1,
    filter: 'blur(0px)',
  },
  exit: (direction) => ({
    x: direction > 0 ? -80 : 80,
    opacity: 0,
    filter: 'blur(8px)',
  }),
};

const contextClass = {
  Positive: 'bg-emerald-500/10 text-emerald-300 border-emerald-400/20',
  Neutral: 'bg-slate-500/10 text-slate-200 border-slate-400/20',
  Negative: 'bg-rose-500/10 text-rose-300 border-rose-400/20',
};

const miniCandles = [
  [42, 58, 'bg-emerald-300'],
  [54, 72, 'bg-emerald-300'],
  [66, 48, 'bg-rose-300'],
  [44, 64, 'bg-emerald-300'],
  [60, 38, 'bg-rose-300'],
  [36, 68, 'bg-emerald-300'],
  [70, 46, 'bg-rose-300'],
  [52, 62, 'bg-emerald-300'],
  [64, 42, 'bg-rose-300'],
  [40, 56, 'bg-emerald-300'],
  [58, 34, 'bg-rose-300'],
  [32, 52, 'bg-emerald-300'],
];

function MetricTile({ icon, label, value, detail }) {
  return (
    <div className="rounded-lg border border-white/10 bg-white/[0.04] p-3">
      <div className="flex items-center gap-2 text-[10px] font-medium uppercase tracking-[0.16em] text-slate-400">
        {React.createElement(icon, { className: 'h-3.5 w-3.5' })}
        {label}
      </div>
      <div className="mt-2 font-mono text-xl font-semibold text-white">{value}</div>
      <div className="mt-1 text-xs leading-relaxed text-slate-400">{detail}</div>
    </div>
  );
}

function PatternWorkbenchPreview() {
  return (
    <div className="h-full min-h-[520px] bg-[#080b10] p-4 text-slate-100 sm:p-5">
      <div className="flex flex-col gap-3 border-b border-white/10 pb-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.18em] text-cyan-200/80">
            <CandlestickChart className="h-4 w-4" />
            Pattern Detection Workspace
          </div>
          <h3 className="mt-2 text-2xl font-semibold tracking-tight text-white">
            Interpret signals. Understand risk.
          </h3>
          <p className="mt-2 max-w-2xl text-sm leading-relaxed text-slate-400">
            Technical context from the asset Guide UI has been condensed into a browsable, non-advisory workbench preview.
          </p>
        </div>
        <div className="rounded-lg border border-white/10 bg-white/[0.04] px-3 py-2 text-right">
          <div className="font-mono text-lg text-white">{patternWorkbench.symbol}</div>
          <div className="text-xs uppercase tracking-[0.16em] text-slate-400">{patternWorkbench.interval}</div>
        </div>
      </div>

      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <MetricTile icon={CandlestickChart} label="Library" value={patternWorkbench.patternLibrary} detail="Classic, candle, harmonic" />
        <MetricTile icon={Target} label="Signals" value={patternWorkbench.signals} detail="Detected structures" />
        <MetricTile icon={BarChart3} label="Latest close" value={patternWorkbench.latestClose} detail="Matched candle close" />
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-[1.2fr_0.8fr]">
        <section className="rounded-xl border border-white/10 bg-white/[0.035] p-4">
          <div className="flex items-center justify-between gap-3">
            <div>
              <div className="text-xs font-medium uppercase tracking-[0.18em] text-slate-400">Live chart window</div>
              <div className="mt-1 text-sm text-slate-300">Selected detection highlighted on the recent candle range.</div>
            </div>
            <span className="rounded-full border border-amber-300/25 bg-amber-300/10 px-3 py-1 text-xs text-amber-200">
              Risk context only
            </span>
          </div>

          <div className="mt-6 h-56 rounded-lg border border-white/10 bg-[linear-gradient(rgba(255,255,255,0.07)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.06)_1px,transparent_1px)] bg-[size:42px_42px] p-4">
            <div className="relative flex h-full items-end justify-between gap-2">
              <div className="absolute left-[52%] top-0 h-full w-[24%] rounded-md border border-cyan-300/35 bg-cyan-300/10" />
              {miniCandles.map(([wick, body, color], index) => (
                <div key={index} className="relative z-10 flex h-full flex-1 items-center justify-center">
                  <div className="absolute w-px rounded-full bg-slate-500" style={{ height: `${wick}%` }} />
                  <div className={`relative w-full max-w-[14px] rounded-sm ${color}`} style={{ height: `${body}%` }} />
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-white/10 bg-white/[0.035] p-4">
          <div className="text-xs font-medium uppercase tracking-[0.18em] text-slate-400">ML market context</div>
          <div className="mt-3 text-4xl font-semibold text-slate-100">Neutral</div>
          <div className="mt-4 grid grid-cols-3 gap-2">
            <div>
              <div className="text-[10px] uppercase tracking-[0.16em] text-slate-500">Confidence</div>
              <div className="font-mono text-lg text-white">{patternWorkbench.confidence}%</div>
            </div>
            <div>
              <div className="text-[10px] uppercase tracking-[0.16em] text-slate-500">Score</div>
              <div className="font-mono text-lg text-white">{patternWorkbench.score}</div>
            </div>
            <div>
              <div className="text-[10px] uppercase tracking-[0.16em] text-slate-500">Risk</div>
              <div className="text-lg text-white">{patternWorkbench.riskLabel}</div>
            </div>
          </div>

          <div className="mt-5 grid grid-cols-3 overflow-hidden rounded-lg border border-white/10">
            {patternWorkbench.timeframes.map((timeframe) => (
              <div key={timeframe.label} className={`border-r px-3 py-3 text-center last:border-r-0 ${timeframe.className}`}>
                <div className="text-[10px] tracking-[0.14em] text-slate-400">{timeframe.label}</div>
                <div className="mt-1 text-sm font-semibold">{timeframe.value}</div>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="mt-4 rounded-xl border border-white/10 bg-white/[0.035] p-4">
        <div className="flex items-center justify-between gap-3">
          <div className="text-xs font-medium uppercase tracking-[0.18em] text-slate-400">Recent detected structures</div>
          <Search className="h-4 w-4 text-slate-400" />
        </div>
        <div className="mt-3 space-y-2">
          {patternWorkbench.patterns.map((pattern, index) => (
            <div key={pattern.name} className="grid gap-3 rounded-lg border border-white/10 bg-black/20 px-3 py-3 sm:grid-cols-[1fr_auto_auto] sm:items-center">
              <div className="flex min-w-0 items-center gap-3">
                <span className="font-mono text-xs text-slate-500">{index + 1}</span>
                <div className="min-w-0">
                  <div className="truncate text-sm font-medium text-white">{pattern.name}</div>
                  <div className="font-mono text-[11px] text-slate-500">{pattern.time}</div>
                </div>
              </div>
              <span className="font-mono text-xs text-slate-400">{pattern.confidence}</span>
              <span className={`w-fit rounded-full border px-2 py-1 text-xs ${contextClass[pattern.context]}`}>
                {pattern.context}
              </span>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function RiskContextPreview() {
  return (
    <div className="h-full min-h-[520px] bg-[#080b10] p-4 text-slate-100 sm:p-5">
      <div className="rounded-xl border border-amber-300/25 bg-amber-300/10 p-4">
        <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.18em] text-amber-200">
          <ShieldCheck className="h-4 w-4" />
          Informational risk insights only
        </div>
        <p className="mt-3 text-sm leading-relaxed text-amber-50/80">
          Pattern detections and ML labels are review context. They are not investment, financial, trading, legal, tax, or professional advice.
        </p>
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-2">
        <section className="rounded-xl border border-white/10 bg-white/[0.035] p-4">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.18em] text-slate-400">
            <Newspaper className="h-4 w-4" />
            News context
          </div>
          <div className="mt-3 space-y-3">
            {patternWorkbench.news.map(([tone, detail]) => (
              <div key={tone} className="rounded-lg border border-white/10 bg-black/20 p-3">
                <div className="text-sm font-medium text-white">{tone}</div>
                <p className="mt-1 text-xs leading-relaxed text-slate-400">{detail}</p>
              </div>
            ))}
          </div>
        </section>

        <section className="rounded-xl border border-white/10 bg-white/[0.035] p-4">
          <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.18em] text-slate-400">
            <Landmark className="h-4 w-4" />
            Macro context
          </div>
          <div className="mt-3 space-y-3">
            {patternWorkbench.macro.map(([label, value, detail]) => (
              <div key={label} className="rounded-lg border border-white/10 bg-black/20 p-3">
                <div className="flex items-center justify-between gap-3">
                  <span className="text-sm text-slate-300">{label}</span>
                  <span className="font-mono text-sm text-white">{value}</span>
                </div>
                <p className="mt-1 text-xs leading-relaxed text-slate-400">{detail}</p>
              </div>
            ))}
          </div>
        </section>
      </div>

      <section className="mt-4 rounded-xl border border-white/10 bg-white/[0.035] p-4">
        <div className="flex items-center gap-2 text-xs font-medium uppercase tracking-[0.18em] text-slate-400">
          <Activity className="h-4 w-4" />
          What users should verify
        </div>
        <div className="mt-4 grid gap-3 sm:grid-cols-3">
          {[
            ['No trade instruction', 'No buy, sell, hold, or timing recommendation is given.'],
            ['Signal quality varies', 'Detected patterns can be incomplete, delayed, or incorrect.'],
            ['Independent review', 'Users should compare outside sources and form their own assessment.'],
          ].map(([title, detail]) => (
            <div key={title} className="rounded-lg border border-white/10 bg-black/20 p-3">
              <div className="text-sm font-medium text-white">{title}</div>
              <p className="mt-2 text-xs leading-relaxed text-slate-400">{detail}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

function ChapterVisual({ chapter }) {
  if (chapter.preview === 'patternWorkbench') {
    return <PatternWorkbenchPreview />;
  }

  if (chapter.preview === 'riskContext') {
    return <RiskContextPreview />;
  }

  return (
    <div className="relative h-full min-h-[360px] overflow-hidden bg-[#080b10]">
      <img
        src={chapter.image}
        alt={chapter.title}
        className={`h-full min-h-[360px] w-full ${chapter.imageStyle || 'object-cover'}`}
      />
      <div className="absolute inset-0 bg-gradient-to-t from-black/45 via-transparent to-black/10" />
    </div>
  );
}

const UserGuide = () => {
  const [currentPage, setCurrentPage] = useState(0);
  const [direction, setDirection] = useState(0);

  const goToPage = (index) => {
    if (index === currentPage) return;
    setDirection(index > currentPage ? 1 : -1);
    setCurrentPage(index);
  };

  const nextPage = () => {
    setDirection(1);
    setCurrentPage((page) => Math.min(page + 1, chapters.length - 1));
  };

  const prevPage = () => {
    setDirection(-1);
    setCurrentPage((page) => Math.max(page - 1, 0));
  };

  useEffect(() => {
    const handleKeyDown = (event) => {
      if (event.key === 'ArrowLeft') {
        setDirection(-1);
        setCurrentPage((page) => Math.max(page - 1, 0));
      }
      if (event.key === 'ArrowRight') {
        setDirection(1);
        setCurrentPage((page) => Math.min(page + 1, chapters.length - 1));
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, []);

  const currentChapter = chapters[currentPage];
  const ChapterIcon = currentChapter.Icon;

  return (
    <div className="relative min-h-screen overflow-hidden bg-background px-3 py-6 text-foreground sm:px-5 lg:px-8">
      <div className="absolute inset-0 bg-[linear-gradient(rgba(255,255,255,0.035)_1px,transparent_1px),linear-gradient(90deg,rgba(255,255,255,0.03)_1px,transparent_1px)] bg-[size:48px_48px]" />
      <div className="absolute inset-x-0 top-0 h-80 bg-gradient-to-b from-cyan-500/10 via-transparent to-transparent" />

      <div className="relative z-10 mx-auto w-full max-w-7xl">
        <MotionHeader
          initial={{ opacity: 0, y: -16 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.45 }}
          className="mb-6"
        >
          <div className="flex flex-col gap-5 lg:flex-row lg:items-end lg:justify-between">
            <div className="max-w-3xl">
              <div className="inline-flex items-center gap-2 rounded-full border border-cyan-400/25 bg-cyan-400/10 px-3 py-1 text-xs font-medium uppercase tracking-[0.18em] text-cyan-200">
                <ShieldCheck className="h-3.5 w-3.5" />
                SafeCapitAI Guide
              </div>
              <h1 className="mt-4 text-3xl font-semibold tracking-tight text-foreground sm:text-4xl lg:text-5xl">
                Welcome to SafeCapitAI
              </h1>
              <p className="mt-3 max-w-2xl text-base leading-relaxed text-muted-foreground sm:text-lg">
                A concise walkthrough of the product surfaces, including the chart pattern and risk-context workflow from the Guide UI asset.
              </p>
            </div>

            <div className="rounded-xl border border-border/70 bg-card/70 p-3 text-sm text-muted-foreground shadow-xl shadow-black/10 backdrop-blur">
              <div className="flex items-center gap-2">
                <Keyboard className="h-4 w-4" />
                Use Left / Right arrow keys or the buttons to navigate.
              </div>
            </div>
          </div>
        </MotionHeader>

        <nav aria-label="Guide chapters" className="mb-5 grid gap-2 sm:grid-cols-2 lg:grid-cols-6">
          {chapters.map((chapter, index) => {
            const Icon = chapter.Icon;
            const isActive = index === currentPage;

            return (
              <button
                key={chapter.title}
                type="button"
                onClick={() => goToPage(index)}
                className={`group flex min-h-[76px] min-w-0 items-center gap-3 rounded-xl border px-3 py-3 text-left transition-all ${
                  isActive
                    ? 'border-cyan-300/40 bg-cyan-300/10 text-foreground shadow-lg shadow-cyan-500/10'
                    : 'border-border/70 bg-card/55 text-muted-foreground hover:border-cyan-300/30 hover:bg-card/80 hover:text-foreground'
                }`}
              >
                <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg border ${
                  isActive ? 'border-cyan-300/35 bg-cyan-300/15 text-cyan-200' : 'border-border bg-background/40'
                }`}>
                  <Icon className="h-4 w-4" />
                </span>
                <span className="min-w-0">
                  <span className="block text-[10px] font-medium uppercase tracking-[0.14em] opacity-70">
                    {String(index + 1).padStart(2, '0')}
                  </span>
                  <span className="block truncate text-sm font-medium">{chapter.title}</span>
                </span>
              </button>
            );
          })}
        </nav>

        <section className="relative overflow-hidden rounded-2xl border border-border bg-card/75 shadow-2xl shadow-black/20 backdrop-blur-xl">
          <AnimatePresence initial={false} custom={direction} mode="wait">
            <MotionDiv
              key={currentPage}
              custom={direction}
              variants={pageVariants}
              initial="enter"
              animate="center"
              exit="exit"
              transition={{
                x: { type: 'spring', stiffness: 260, damping: 28 },
                opacity: { duration: 0.18 },
                filter: { duration: 0.18 },
              }}
              className="grid min-h-[620px] grid-cols-1 lg:grid-cols-[0.86fr_1.14fr]"
            >
              <div className="flex flex-col justify-between gap-8 border-b border-border bg-card/70 p-5 sm:p-8 lg:border-b-0 lg:border-r lg:p-10">
                <div>
                  <div className="inline-flex items-center gap-2 rounded-full border border-border bg-background/50 px-3 py-1 text-xs font-medium uppercase tracking-[0.16em] text-muted-foreground">
                    <ChapterIcon className="h-3.5 w-3.5" />
                    {currentChapter.eyebrow}
                  </div>

                  <h2 className="mt-5 text-3xl font-semibold tracking-tight text-foreground sm:text-4xl">
                    {currentChapter.title}
                  </h2>
                  <p className="mt-4 max-w-xl text-base leading-relaxed text-muted-foreground">
                    {currentChapter.summary}
                  </p>

                  <div className="mt-7 space-y-3">
                    {currentChapter.bullets.map(([title, detail]) => (
                      <div key={title} className="rounded-xl border border-border/70 bg-background/35 p-4">
                        <div className="flex gap-3">
                          <div className="mt-1 h-2 w-2 shrink-0 rounded-full bg-cyan-300" />
                          <div>
                            <h3 className="text-base font-semibold text-foreground">{title}</h3>
                            <p className="mt-1 text-sm leading-relaxed text-muted-foreground">{detail}</p>
                          </div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
                  <div className="text-sm text-muted-foreground">
                    Chapter <span className="font-mono text-foreground">{currentPage + 1}</span> of{' '}
                    <span className="font-mono text-foreground">{chapters.length}</span>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={prevPage}
                      disabled={currentPage === 0}
                      aria-label="Previous guide chapter"
                      className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-border bg-background/70 text-foreground transition hover:border-cyan-300/40 hover:bg-cyan-300/10 disabled:cursor-not-allowed disabled:opacity-35"
                    >
                      <ChevronLeft className="h-5 w-5" />
                    </button>
                    <button
                      type="button"
                      onClick={nextPage}
                      disabled={currentPage === chapters.length - 1}
                      aria-label="Next guide chapter"
                      className="inline-flex h-11 w-11 items-center justify-center rounded-full border border-border bg-background/70 text-foreground transition hover:border-cyan-300/40 hover:bg-cyan-300/10 disabled:cursor-not-allowed disabled:opacity-35"
                    >
                      <ChevronRight className="h-5 w-5" />
                    </button>
                  </div>
                </div>
              </div>

              <ChapterVisual chapter={currentChapter} />
            </MotionDiv>
          </AnimatePresence>

          <div className="absolute bottom-4 left-1/2 z-20 flex -translate-x-1/2 gap-2 rounded-full border border-border bg-background/70 px-3 py-2 backdrop-blur">
            {chapters.map((chapter, index) => (
              <button
                key={chapter.title}
                type="button"
                aria-label={`Go to ${chapter.title}`}
                onClick={() => goToPage(index)}
                className={`h-2 rounded-full transition-all ${
                  index === currentPage ? 'w-8 bg-cyan-300' : 'w-2 bg-muted-foreground/35 hover:bg-muted-foreground/60'
                }`}
              />
            ))}
          </div>
        </section>
      </div>
    </div>
  );
};

export default UserGuide;
