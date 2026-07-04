import { describe, expect, it } from 'vitest';
import {
  fetchHomepageOpportunitySets,
  normalizeMarketRow,
  rankHomepageOpportunities,
} from './homepageOpportunities';

describe('homepage opportunity data layer', () => {
  it('normalizes comprehensive market data into the shared opportunity shape', () => {
    const item = normalizeMarketRow(
      {
        symbol: 'X:BTCUSD',
        name: 'Bitcoin - United States dollar',
        close: '105000',
        change_percent: '+2.4%',
        volume: '2,100,000,000',
        market_cap: '2000000000000',
      },
      { category: 'crypto', assetType: 'Crypto' }
    );

    expect(item).toMatchObject({
      name: 'Bitcoin',
      ticker: 'BTC',
      category: 'crypto',
      assetType: 'Crypto',
      price: 105000,
      change24h: 2.4,
    });
    expect(item.aiScore).toBeGreaterThan(60);
    expect(item.confidenceScore).toBeGreaterThan(60);
    expect(item.drivers.length).toBeGreaterThan(0);
  });

  it('filters low-confidence rows and ranks by score', () => {
    const ranked = rankHomepageOpportunities([
      { ticker: 'LOW', aiScore: 99, confidenceScore: 40 },
      { ticker: 'AAA', aiScore: 80, confidenceScore: 80 },
      { ticker: 'BBB', aiScore: 92, confidenceScore: 75 },
    ]);

    expect(ranked.map((item) => item.ticker)).toEqual(['BBB', 'AAA']);
    expect(ranked.map((item) => item.rank)).toEqual([1, 2]);
  });

  it('fetches all markets and returns top 20 plus top 3 sets', async () => {
    const api = {
      getComprehensiveMarketData: async (market) => ({
        data: [
          {
            symbol: market === 'crypto' ? 'X:ETHUSD' : 'NVDA',
            name: market === 'crypto' ? 'Ethereum - United States dollar' : 'NVIDIA',
            close: market === 'crypto' ? 3600 : 900,
            change_percent: market === 'crypto' ? '+3.2%' : '+1.4%',
            volume: '900,000,000',
          },
        ],
      }),
    };

    const { top20, top3 } = await fetchHomepageOpportunitySets({ api });

    expect(top20).toHaveLength(4);
    expect(top3).toHaveLength(3);
    expect(top20[0]).toHaveProperty('rank', 1);
    expect(top20.every((item) => item.aiScore >= top20[top20.length - 1].aiScore)).toBe(true);
  });
});
