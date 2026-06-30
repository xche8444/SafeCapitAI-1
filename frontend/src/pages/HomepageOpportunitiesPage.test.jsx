import React from 'react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, expect, it } from 'vitest';
import HomepageOpportunitiesPage from './HomepageOpportunitiesPage';

describe('HomepageOpportunitiesPage', () => {
  it('renders the top 20 page and links assets to technical analysis routes', () => {
    render(
      <MemoryRouter>
        <HomepageOpportunitiesPage loadLive={false} />
      </MemoryRouter>
    );

    expect(screen.getByRole('heading', { name: /AI Top Opportunities/i })).toBeInTheDocument();
    expect(screen.getByText('Personalised Top 20')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: /Bitcoin/i })).toHaveAttribute(
      'href',
      '/analysis/ticker?symbol=BTCUSD&name=Bitcoin&market=crypto'
    );
    expect(screen.getByRole('link', { name: /Gold/i })).toHaveAttribute(
      'href',
      '/analysis/futures?symbol=GOLD&name=Gold'
    );
  });
});
