import { describe, expect, it } from 'vitest';
import { buildAnalysisRoute } from './landingChatRouting';

describe('buildAnalysisRoute', () => {
  it('uses the crypto USD pair expected by the technical analysis endpoint', () => {
    expect(buildAnalysisRoute({
      name: 'Bitcoin',
      ticker: 'BTC',
      category: 'crypto',
    })).toBe('/analysis/ticker?symbol=BTCUSD&name=Bitcoin&market=crypto');
  });

  it('keeps futures on the existing futures analysis route', () => {
    expect(buildAnalysisRoute({
      name: 'Gold',
      ticker: 'GOLD',
      category: 'futures',
    })).toBe('/analysis/futures?symbol=GOLD&name=Gold');
  });
});
