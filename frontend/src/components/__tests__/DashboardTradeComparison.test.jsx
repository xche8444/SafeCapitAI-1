/**
 * DashboardTradeComparison — Component Tests
 *
 * Tests the multi-asset candlestick comparison chart component.
 */

import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import DashboardTradeComparison from '../DashboardTradeComparison';
import { mockTickerData } from '../../pages/__tests__/service-mock-utils';

// ── Hoisted mocks ─────────────────────────────────────────
const { mockMakeRequest } = vi.hoisted(() => ({
  mockMakeRequest: vi.fn(),
}));

// ── Mock apiService for historical ticker ─────────────────
vi.mock('../../services/api', () => ({
  apiService: {
    makeRequest: (...args) => mockMakeRequest(...args),
  },
}));

// ── Mock Recharts ─────────────────────────────────────────
vi.mock('recharts', () => ({
  ComposedChart: ({ children }) => <div data-testid="multi-composed-chart">{children}</div>,
  Area: () => <div data-testid="area" />,
  Bar: () => <div data-testid="bar" />,
  Line: () => <div data-testid="line" />,
  XAxis: () => <div data-testid="xaxis" />,
  YAxis: () => <div data-testid="yaxis" />,
  CartesianGrid: () => <div data-testid="cartesian-grid" />,
  Tooltip: () => <div data-testid="tooltip" />,
  Legend: () => <div data-testid="legend" />,
  ResponsiveContainer: ({ children }) => <div data-testid="responsive-container">{children}</div>,
  Cell: () => null,
  ReferenceLine: () => null,
  ReferenceDot: () => null,
}));

// ── Mock framer-motion ────────────────────────────────────
vi.mock('framer-motion', () => ({
  motion: {
    div: ({ children, ...props }) => React.createElement('div', props, children),
  },
}));

// ── Mock Correlation component ────────────────────────────
vi.mock('../ResearchHub/Correlation', () => ({
  default: () => <div data-testid="correlation">Correlation</div>,
}));

// ── Mock lucide-react icons ───────────────────────────────
vi.mock('lucide-react', () => ({
  DollarSign: () => <span>$</span>,
  TrendingUp: () => <span>Trend</span>,
  Calendar: () => <span>Cal</span>,
}));

// ── Tests ──────────────────────────────────────────────────
describe('DashboardTradeComparison', () => {
  const assetGroups = [
    { category: 'crypto', tickers: ['BTC', 'ETH'], isCrypto: true, isForex: false },
    { category: 'stock', tickers: ['AAPL'], isCrypto: false, isForex: false },
  ];

  const preferenceAssets = [
    { ticker: 'BTC', name: 'Bitcoin', category: 'crypto' },
    { ticker: 'ETH', name: 'Ethereum', category: 'crypto' },
    { ticker: 'AAPL', name: 'Apple Inc.', category: 'stock' },
  ];

  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('shows loading spinner while data is being fetched', () => {
    mockMakeRequest.mockReturnValue(new Promise(() => {}));

    render(
      <DashboardTradeComparison
        assetGroups={assetGroups}
        preferenceAssets={preferenceAssets}
      />
    );

    // Component shows a spinning loader, not text
    expect(document.querySelector('.animate-spin')).toBeTruthy();
  });

  it('renders asset stat cards after data loads', async () => {
    mockMakeRequest.mockResolvedValue({ success: true, data: mockTickerData() });

    render(
      <DashboardTradeComparison
        assetGroups={assetGroups}
        preferenceAssets={preferenceAssets}
      />
    );

    // Wait for chart to render (indicates data loaded)
    await waitFor(() => {
      expect(screen.getAllByTestId('responsive-container').length).toBeGreaterThan(0);
    }, { timeout: 4000 });

    // Stat cards should show ticker names
    await waitFor(() => {
      expect(screen.getByText('BTC')).toBeTruthy();
    }, { timeout: 2000 });
  });

  it('handles individual API error without crashing', async () => {
    // Individual ticker fetch errors are caught silently inside
    // fetchMultipleTickers per-ticker try/catch, so the component
    // gracefully degrades with empty data instead of showing error UI
    mockMakeRequest.mockRejectedValue(new Error('network error'));

    render(
      <DashboardTradeComparison
        assetGroups={assetGroups}
        preferenceAssets={preferenceAssets}
      />
    );

    // Component should render without error flash (individual errors are suppressed)
    await waitFor(() => {
      // Loading should eventually finish
      expect(screen.queryByText(/Loading/i)).toBeNull();
    }, { timeout: 4000 });

    // Error text should NOT appear (individual catches prevent setError)
    expect(screen.queryByText(/Error:/i)).toBeNull();
  });

  it('renders with empty asset groups', () => {
    mockMakeRequest.mockResolvedValue({ success: true, data: [] });

    render(
      <DashboardTradeComparison
        assetGroups={[]}
        preferenceAssets={[]}
      />
    );

    expect(screen.queryByText(/No assets/i)).toBeTruthy();
  });
});
