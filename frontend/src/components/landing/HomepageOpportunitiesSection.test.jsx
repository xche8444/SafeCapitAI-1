import React from 'react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import HomepageOpportunitiesSection from './HomepageOpportunitiesSection';

const opportunities = [
  {
    rank: 1,
    name: 'Bitcoin',
    ticker: 'BTC',
    category: 'crypto',
    assetType: 'Crypto',
    aiScore: 91,
    confidenceScore: 88,
    label: 'High Potential',
  },
  {
    rank: 2,
    name: 'NVIDIA',
    ticker: 'NVDA',
    category: 'stock',
    assetType: 'Stock',
    aiScore: 89,
    confidenceScore: 84,
    label: 'High Confidence',
  },
  {
    rank: 3,
    name: 'Gold',
    ticker: 'GOLD',
    category: 'futures',
    assetType: 'Commodity',
    aiScore: 87,
    confidenceScore: 82,
    label: 'Macro Candidate',
  },
  {
    rank: 4,
    name: 'Ethereum',
    ticker: 'ETH',
    category: 'crypto',
    assetType: 'Crypto',
    aiScore: 85,
    confidenceScore: 80,
    label: 'Extra Candidate',
  },
];

describe('HomepageOpportunitiesSection', () => {
  it('renders only the homepage top 3 opportunity cards', () => {
    render(
      <MemoryRouter>
        <HomepageOpportunitiesSection
          initialOpportunities={opportunities}
          loadLive={false}
        />
      </MemoryRouter>
    );

    expect(screen.getByText('Bitcoin')).toBeInTheDocument();
    expect(screen.getByText('NVIDIA')).toBeInTheDocument();
    expect(screen.getByText('Gold')).toBeInTheDocument();
    expect(screen.queryByText('Ethereum')).not.toBeInTheDocument();
    expect(screen.getByText('Crypto')).toBeInTheDocument();
    expect(screen.getByText('91')).toBeInTheDocument();
    expect(screen.getByText('88')).toBeInTheDocument();
    expect(screen.getByText('High Potential')).toBeInTheDocument();
    expect(screen.getAllByRole('link', { name: /View All/i })[0]).toHaveAttribute('href', '/opportunities');
    expect(screen.getByRole('link', { name: /Bitcoin/i })).toHaveAttribute(
      'href',
      '/analysis/ticker?symbol=BTCUSD&name=Bitcoin&market=crypto'
    );
  });
});
