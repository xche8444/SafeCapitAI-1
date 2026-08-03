/**
 * DashboardTradeChartSingle — Component Tests
 *
 * Tests the single-asset candlestick + volume chart component.
 */

import React from 'react';
import { render, screen } from '@testing-library/react';
import { vi } from 'vitest';
import DashboardTradeChartSingle from '../DashboardTradeChartSingle';
import { mockTickerData } from '../../pages/__tests__/service-mock-utils';

// ── Mock Recharts (heavy SVG rendering) ───────────────────
vi.mock('recharts', () => ({
  ComposedChart: ({ children }) => <div data-testid="composed-chart">{children}</div>,
  Area: () => <div data-testid="area" />,
  Bar: () => <div data-testid="bar" />,
  XAxis: () => <div data-testid="xaxis" />,
  YAxis: () => <div data-testid="yaxis" />,
  CartesianGrid: () => <div data-testid="cartesian-grid" />,
  Tooltip: () => <div data-testid="tooltip" />,
  Legend: () => <div data-testid="legend" />,
  ResponsiveContainer: ({ children }) => <div data-testid="responsive-container">{children}</div>,
  Cell: () => null,
}));

// ── Tests ──────────────────────────────────────────────────
describe('DashboardTradeChartSingle', () => {
  const tickerData = [
    {
      date: 'Jul 1',
      timestamp: new Date('2026-07-01').toISOString(),
      price: 45000,
      open: 44800,
      high: 45500,
      low: 44500,
      volume: 1.2e9,
    },
    {
      date: 'Jul 2',
      timestamp: new Date('2026-07-02').toISOString(),
      price: 45200,
      open: 45000,
      high: 46000,
      low: 44900,
      volume: 1.5e9,
    },
    {
      date: 'Jul 3',
      timestamp: new Date('2026-07-03').toISOString(),
      price: 44700,
      open: 45200,
      high: 45300,
      low: 44400,
      volume: 0.9e9,
    },
  ];

  const formatPrice = (v) => `$${v.toFixed(2)}`;
  const formatVolume = (v) => v >= 1e9 ? `${(v / 1e9).toFixed(2)}B` : v.toLocaleString();

  it('renders chart component with data', () => {
    render(
      <DashboardTradeChartSingle
        tickerData={tickerData}
        height={400}
        showTitle
        title="BTC Chart"
        formatPrice={formatPrice}
        formatVolume={formatVolume}
      />
    );

    expect(screen.getByTestId('composed-chart')).toBeTruthy();
  });

  it('renders with default title', () => {
    render(
      <DashboardTradeChartSingle
        tickerData={tickerData}
        height={300}
        formatPrice={formatPrice}
        formatVolume={formatVolume}
      />
    );

    expect(screen.getByTestId('composed-chart')).toBeTruthy();
  });

  it('shows "No data available" for empty tickerData', () => {
    render(
      <DashboardTradeChartSingle
        tickerData={[]}
        height={400}
        formatPrice={formatPrice}
        formatVolume={formatVolume}
      />
    );

    expect(screen.queryByText(/No data/i)).toBeTruthy();
  });
});
