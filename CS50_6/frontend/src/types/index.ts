export interface PatternResult {
  pattern_name: string;
  detected: boolean;
  confidence?: number;
  start_index?: number;
  end_index?: number;
  description?: string;
}

export interface StockData {
  date: string;
  time?: number;
  open: number;
  high: number;
  low: number;
  close: number;
  volume?: number;
}

export interface AnalysisResult {
  stock_symbol?: string;
  patterns: PatternResult[];
  data: StockData[];
  timestamp: string;
}

export interface Pattern {
  id: string;
  name: string;
  category: 'candlestick' | 'chart' | 'harmonic';
  description: string;
  bullish: boolean;
}

export const AVAILABLE_PATTERNS: Pattern[] = [
  { id: 'harami', name: 'Harami', category: 'candlestick', description: 'A two-candle reversal pattern', bullish: true },
  { id: 'bullish_harami', name: 'Bullish Harami', category: 'candlestick', description: 'Bullish reversal pattern', bullish: true },
  { id: 'bearish_harami', name: 'Bearish Harami', category: 'candlestick', description: 'Bearish reversal pattern', bullish: false },
  { id: 'doji', name: 'Doji', category: 'candlestick', description: 'Indecision pattern with equal open and close', bullish: true },
  { id: 'hammer', name: 'Hammer', category: 'candlestick', description: 'Bullish reversal with long lower shadow', bullish: true },
  { id: 'inv_hammer', name: 'Inverted Hammer', category: 'candlestick', description: 'Potential bullish reversal', bullish: true },
  { id: 'shooting_star', name: 'Shooting Star', category: 'candlestick', description: 'Bearish reversal pattern', bullish: false },
  { id: 'spinning_top', name: 'Spinning Top', category: 'candlestick', description: 'Indecision pattern', bullish: true },
  { id: 'morning_star', name: 'Morning Star', category: 'candlestick', description: 'Bullish three-candle reversal', bullish: true },
  { id: 'evening_star', name: 'Evening Star', category: 'candlestick', description: 'Bearish three-candle reversal', bullish: false },
  { id: 'bullish_engulfing', name: 'Bullish Engulfing', category: 'candlestick', description: 'Strong bullish reversal', bullish: true },
  { id: 'bearish_engulfing', name: 'Bearish Engulfing', category: 'candlestick', description: 'Strong bearish reversal', bullish: false },
  { id: 'double_bottom', name: 'Double Bottom', category: 'chart', description: 'W-shaped bullish reversal', bullish: true },
  { id: 'triple_top', name: 'Triple Top', category: 'chart', description: 'Bearish reversal with three peaks', bullish: false },
  { id: 'triple_bottom', name: 'Triple Bottom', category: 'chart', description: 'Bullish reversal with three troughs', bullish: true },
  { id: 'head_shoulders', name: 'Head and Shoulders', category: 'chart', description: 'Classic reversal pattern', bullish: false },
  { id: 'cup_and_handle', name: 'Cup and Handle', category: 'chart', description: 'Bullish continuation pattern', bullish: true },
  { id: 'ascending_channel', name: 'Ascending Channel', category: 'chart', description: 'Upward trending channel', bullish: true },
  { id: 'descending_channel', name: 'Descending Channel', category: 'chart', description: 'Downward trending channel', bullish: false },
  { id: 'symmetrical_triangle', name: 'Symmetrical Triangle', category: 'chart', description: 'Consolidation pattern', bullish: true },
  { id: 'ascending_triangle', name: 'Ascending Triangle', category: 'chart', description: 'Bullish continuation', bullish: true },
  { id: 'descending_triangle', name: 'Descending Triangle', category: 'chart', description: 'Bearish continuation', bullish: false },
  { id: 'rising_wedge', name: 'Rising Wedge', category: 'chart', description: 'Bearish reversal pattern', bullish: false },
  { id: 'falling_wedge', name: 'Falling Wedge', category: 'chart', description: 'Bullish reversal pattern', bullish: true },
  { id: 'rectangle', name: 'Rectangle', category: 'chart', description: 'Range-bound consolidation', bullish: true },
  { id: 'pennant', name: 'Pennant', category: 'chart', description: 'Short-term continuation', bullish: true },
  { id: 'megaphone', name: 'Megaphone', category: 'chart', description: 'Broadening formation', bullish: false },
  { id: 'diamond_top', name: 'Diamond Top', category: 'chart', description: 'Rare reversal pattern', bullish: false },
  { id: 'diamond_bottom', name: 'Diamond Bottom', category: 'chart', description: 'Rare bullish reversal', bullish: true },
  { id: 'bat_pattern', name: 'Bat Pattern', category: 'harmonic', description: 'Harmonic reversal pattern', bullish: true },
  { id: 'butterfly', name: 'Butterfly', category: 'harmonic', description: 'Harmonic pattern', bullish: true },
  { id: 'crab', name: 'Crab', category: 'harmonic', description: 'Harmonic pattern with extreme extension', bullish: true },
  { id: 'shark', name: 'Shark', category: 'harmonic', description: 'Newer harmonic pattern', bullish: true },
  { id: 'cypher_pattern', name: 'Cypher Pattern', category: 'harmonic', description: 'Harmonic pattern', bullish: true },
];
