import { useState } from 'react';
import { cn } from '../lib/utils';

const FAQ_GROUPS = [
  { id: 'system', title: 'System', questions: ['whatIs', 'whatData', 'symbols', 'updateFreq'] },
  { id: 'detection', title: 'Pattern Detection', questions: ['patternTypes', 'confirmedCandidate', 'harmonicShort', 'confidence', 'patternFail'] },
  { id: 'aggregation', title: 'Aggregation', questions: ['windows', 'aggModes', 'finalLabel', 'gauge'] },
  { id: 'ai', title: 'AI Analysis', questions: ['aiPanel', 'aiAvailable', 'aiAdvice'] },
  { id: 'legal', title: 'Legal & Risk', questions: ['isFree', 'isAdvice', 'buyOrSell', 'responsibility', 'dataError'] },
];

const FAQ_Q = {
  whatIs: 'What is SafeCapitAI?',
  whatData: 'What data does the system use?',
  symbols: 'Which cryptocurrencies are supported?',
  updateFreq: 'How often is data updated?',
  patternTypes: 'What types of patterns can be detected?',
  confirmedCandidate: 'What is the difference between a Confirmed and Candidate pattern?',
  harmonicShort: 'Why do harmonic patterns appear less often in short-term windows?',
  confidence: 'What does the confidence score represent?',
  patternFail: 'Why can a chart pattern fail even when it looks valid?',
  windows: 'How are the four time windows (Recent, Short, Mid, Long) defined?',
  aggModes: 'What is the difference between Fixed, Recency-weighted, and Dynamic mode?',
  finalLabel: 'How is the final Bullish / Bearish / Neutral label calculated?',
  gauge: 'What does the gauge percentage represent?',
  aiPanel: 'What is the AI Analysis panel?',
  aiAvailable: 'Is AI analysis always available?',
  aiAdvice: 'Can I use AI commentary as trading advice?',
  isFree: 'Is SafeCapitAI free to use?',
  isAdvice: 'Does SafeCapitAI provide investment advice?',
  buyOrSell: 'Does the platform tell me when to buy or sell?',
  responsibility: 'Who is responsible for trading decisions?',
  dataError: 'What should I do if I notice a data error?',
};

const FAQ_A = {
  whatIs: 'SafeCapitAI is an educational and analytical chart-pattern recognition tool. It scans OHLCV candlestick data from the Binance API, detects patterns across multiple time windows, aggregates them into a directional signal, and presents the result alongside optional AI-generated commentary. It is designed to help users understand market structure, not to provide trading instructions.',
  whatData: 'The system uses OHLCV (Open, High, Low, Close, Volume) candlestick data sourced from the public Binance API. The specific data fetched depends on the symbol and interval you select. No account-level or personal trading data is accessed.',
  symbols: 'Any USDT-quoted symbol available on Binance can be analysed. The dropdown is populated dynamically from the Binance exchange info endpoint, typically including BTCUSDT, ETHUSDT, SOLUSDT, and hundreds more. Availability depends on what Binance currently lists.',
  updateFreq: 'Results update each time you click Analyse. Because the market continuously produces new candles, re-running the analysis at different times may give different results. There is no automatic polling or live streaming; each click is an independent API call.',
  patternTypes: 'The system detects three families of patterns: candlestick patterns such as Doji, Engulfing, Morning Star, and Hammer; chart patterns such as Head & Shoulders, Double Top/Bottom, Triangles, Wedges, Flags, Channels, and Cup & Handle; and harmonic patterns such as Gartley, Bat, Butterfly, Crab, Shark, and Cypher.',
  confirmedCandidate: 'A Confirmed pattern has met all detection rules including post-signal behaviour thresholds, such as a breakout that has already begun moving in the expected direction. A Candidate pattern has met the structural criteria but has not yet shown post-signal confirmation. Confirmed patterns carry more weight in the aggregation, but both types are reported.',
  harmonicShort: 'Harmonic patterns require price to complete a specific multi-leg XABCD structure with precise Fibonacci ratios. This typically requires a longer price history than short-term windows contain, so harmonics are excluded or reported less frequently in recent and short windows.',
  confidence: 'The confidence score from 0-100% reflects how strongly the detected data supports the labelled pattern, based on criteria such as ratio precision, volume confirmation, and post-signal behaviour. It does not predict future performance; a 90% confidence score does not mean a 90% probability of the expected move occurring.',
  patternFail: 'Chart patterns are based on historical price behaviour, not guaranteed future movement. Even a well-formed pattern can be invalidated when new price data arrives, such as a breakout reversing back into the previous range. External factors such as breaking news, economic releases, sudden sentiment shifts, or liquidity changes can all override what the chart pattern suggests.',
  windows: 'The four windows group detected patterns by recency. Recent covers the last approximately 5 formed candles, Short covers approximately 20 candles, Mid covers approximately 60 candles, and Long covers approximately 120 candles. Exact counts vary slightly by the interval selected.',
  aggModes: 'Fixed weights uses a preset allocation of 40% Recent, 25% Short, 20% Mid, and 15% Long. Recency-weighted increases the weight of more recent windows. Dynamic mode adjusts weights based on pattern density and confidence distribution across windows.',
  finalLabel: 'Each detected pattern scores between -1 and +1 based on direction and strength. Bullish patterns score positive; Bearish patterns score negative. These scores are weighted and summed according to the selected aggregation mode. If the total is above a positive threshold, the label is Bullish; below a negative threshold it is Bearish; within the middle band it is Neutral.',
  gauge: 'The gauge percentage maps the final weighted score to a 0-100 display scale, where 0% is maximally Bearish, 100% is maximally Bullish, and 50% represents a Neutral result. It is a visual summary of the aggregated directional signal, not a probability, price target, or recommended position size.',
  aiPanel: 'The AI Analysis panel translates the structured detection results into plain-language commentary using the OpenAI API. It receives the pattern list, confidence scores, window data, and the final label, then generates an explanatory summary. The commentary is informational and reflects the same underlying data as the visual results.',
  aiAvailable: 'AI commentary requires a live connection to the OpenAI API. If the API key is unavailable, the daily request limit has been reached, or the service is temporarily unreachable, the panel displays a fallback message. The rest of the detection results remain available regardless of AI availability.',
  aiAdvice: 'No. AI-generated commentary is an explanatory aid, not investment advice. It may be incomplete, simplified, or incorrect, especially when external factors such as news events, liquidity shifts, or sudden market volatility are not captured in the chart data.',
  isFree: 'SafeCapitAI is a research and educational project. There is no subscription, payment, or registration required to use the current version. Market data is sourced from the public Binance API at no cost; the AI analysis feature uses OpenAI and may be subject to API key availability.',
  isAdvice: 'No. SafeCapitAI does not provide financial advice, investment advice, legal advice, tax advice, or any form of personalised recommendation. The platform is for educational and analytical purposes only.',
  buyOrSell: 'No. SafeCapitAI does not provide direct buy, sell, hold, entry, exit, stop-loss, or take-profit instructions. Labels such as Bullish, Bearish, or Neutral are analytical descriptions of detected market structure, not commands.',
  responsibility: 'Users are solely responsible for their own trading, investment, and financial decisions. SafeCapitAI provides pattern context to support research, but it does not know your financial situation, risk tolerance, investment goals, or legal obligations.',
  dataError: 'If you notice a data discrepancy, try clicking Analyse again to refresh from the Binance API. If the issue persists, note the symbol, timeframe, and what appeared incorrect, then report it through the support channel.',
};

function FAQItem({ qId, isOpen, onToggle }) {
  return (
    <div className={cn('border-b border-border/60 last:border-0', isOpen && 'bg-primary/[0.03]')}>
      <button
        type="button"
        className={cn(
          'w-full flex justify-between items-center gap-4 px-5 py-4 bg-transparent text-left cursor-pointer transition-colors duration-150',
          isOpen ? 'bg-primary/5' : 'hover:bg-muted/40'
        )}
        onClick={() => onToggle(qId)}
        aria-expanded={isOpen}
      >
        <span className={cn('text-sm font-semibold leading-snug', isOpen ? 'text-primary' : 'text-foreground')}>
          {FAQ_Q[qId]}
        </span>
        <span className={cn('flex-shrink-0 text-lg leading-none transition-colors', isOpen ? 'text-primary' : 'text-muted-foreground')}>
          {isOpen ? '-' : '+'}
        </span>
      </button>

      {isOpen && (
        <div className="px-5 pb-4 bg-primary/[0.03] border-t border-border/30" role="region">
          <p className="mt-3 text-sm text-muted-foreground leading-relaxed">{FAQ_A[qId]}</p>
        </div>
      )}
    </div>
  );
}

export default function FAQPage() {
  const [activeGroup, setActiveGroup] = useState(FAQ_GROUPS[0].id);
  const [openItems, setOpenItems] = useState(new Set());

  const currentGroup = FAQ_GROUPS.find((group) => group.id === activeGroup);

  const handleGroupChange = (id) => {
    setActiveGroup(id);
    setOpenItems(new Set());
  };

  const handleToggle = (qId) => {
    setOpenItems((prev) => {
      const next = new Set(prev);
      if (next.has(qId)) next.delete(qId);
      else next.add(qId);
      return next;
    });
  };

  const totalQuestions = FAQ_GROUPS.reduce((sum, group) => sum + group.questions.length, 0);

  return (
    <div className="flex flex-col gap-5 min-h-screen">
      <section className="flex justify-between items-start gap-5 p-7 rounded-3xl border border-border bg-card/90 shadow-lg backdrop-blur-sm">
        <div>
          <p className="text-[11px] font-semibold tracking-widest uppercase text-primary mb-2.5">Help Center</p>
          <h1 className="text-4xl font-bold tracking-tight text-foreground mb-2.5">
            Frequently Asked Questions
          </h1>
          <p className="text-sm text-muted-foreground leading-relaxed max-w-2xl">
            Find answers about how SafeCapitAI works, what our patterns mean, and how to interpret results.
          </p>
        </div>
        <div className="flex-shrink-0">
          <span className="border border-border/60 rounded-full text-xs font-medium text-muted-foreground bg-card/80 px-2.5 py-1.5 whitespace-nowrap">
            {totalQuestions} questions across {FAQ_GROUPS.length} topics
          </span>
        </div>
      </section>

      <nav
        className="grid gap-1 p-2 rounded-2xl border border-border bg-muted/60 backdrop-blur-sm"
        style={{ gridTemplateColumns: `repeat(${FAQ_GROUPS.length}, minmax(0, 1fr))` }}
        aria-label="Topic groups"
      >
        {FAQ_GROUPS.map((group) => (
          <button
            key={group.id}
            type="button"
            onClick={() => handleGroupChange(group.id)}
            className={cn(
              'border text-xs font-bold px-2 py-2.5 rounded-xl cursor-pointer whitespace-nowrap text-ellipsis overflow-hidden transition-all duration-200',
              activeGroup === group.id
                ? 'bg-card border-border text-foreground shadow-md scale-[1.04]'
                : 'border-transparent bg-transparent text-muted-foreground hover:bg-card/50 hover:text-foreground hover:scale-[1.02]'
            )}
          >
            {group.title}
          </button>
        ))}
      </nav>

      <div className="border border-border rounded-2xl bg-card/90 shadow-md backdrop-blur-sm overflow-hidden" role="list">
        {currentGroup?.questions.map((qId) => (
          <FAQItem
            key={qId}
            qId={qId}
            isOpen={openItems.has(qId)}
            onToggle={handleToggle}
          />
        ))}
      </div>
    </div>
  );
}
