/**
 * Dashboard — Page Component Integration Tests
 *
 * Tests the Dashboard page with mocked AuthContext, apiService, and child components.
 * Uses the vi.hoisted + vi.mock pattern consistent with PortfolioPage.test.jsx.
 */

import React from 'react';
import { render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import Dashboard from '../Dashboard';
import {
  mockPreferenceAssets,
  mockSelectedAssetBTC,
  mockHistoricalTickerResponse,
} from './service-mock-utils';

// ── Hoisted mocks ───────────────────────────────────────────
const { mockGetUserPreferenceAssets, mockMakeRequest, mockMarketShakeSummary } =
  vi.hoisted(() => ({
    mockGetUserPreferenceAssets: vi.fn(),
    mockMakeRequest: vi.fn(),
    mockMarketShakeSummary: vi.fn(),
  }));

const mockNavigate = vi.fn();

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
  };
});

vi.mock('../../context/AuthContext', () => ({
  useAuth: () => ({
    user: { username: 'trader', name: 'Trader User' },
    loading: false,
  }),
}));

vi.mock('../../services/api', () => ({
  apiService: {
    getUserPreferenceAssets: (...args) => mockGetUserPreferenceAssets(...args),
    makeRequest: (...args) => mockMakeRequest(...args),
    getSocialRedditData: vi.fn().mockResolvedValue({ posts: [] }),
    getSentiment: vi.fn().mockResolvedValue([]),
  },
}));

vi.mock('../../services/marketShakeService', () => ({
  default: {
    getSummary: (...args) => mockMarketShakeSummary(...args),
  },
}));

vi.mock('../../services/apiBaseUrl', () => ({
  getApiBaseUrl: () => 'http://localhost:8000',
  joinUrl: (base, path) => `${base}${path}`,
}));

// Mock heavy child components to keep tests focused on Dashboard logic
vi.mock('../../components/PreferenceTable', () => ({
  default: ({ onAssetSelect, onAssetsChange }) => (
    <div data-testid="preference-table">
      <button data-testid="select-btc" onClick={() => onAssetSelect?.(mockSelectedAssetBTC())}>
        Select BTC
      </button>
    </div>
  ),
}));

vi.mock('../../components/DashboardTradeChartSingle', () => ({
  default: () => <div data-testid="trade-chart-single">Chart</div>,
}));

vi.mock('../../components/DashboardTradeComparison', () => ({
  default: () => <div data-testid="trade-comparison">Comparison</div>,
}));

vi.mock('../../components/NewsSection', () => ({
  default: () => <div data-testid="news-section">News</div>,
}));

vi.mock('../../components/SocialSection', () => ({
  default: () => <div data-testid="social-section">Social</div>,
}));

vi.mock('../../components/GovernmentSummaryWidget', () => ({
  default: () => <div data-testid="government-widget">Government</div>,
}));

vi.mock('../../components/MarketSummary', () => ({
  default: () => <div data-testid="market-summary">Summary</div>,
}));

vi.mock('../../components/MarketShakePlaceholder', () => ({
  default: () => <div data-testid="market-shake">Shake</div>,
}));

vi.mock('../../components/CurrencyConverterCard', () => ({
  default: () => <div data-testid="currency-converter-card">Converter</div>,
}));

vi.mock('../../components/CurrencyConverter', () => ({
  default: () => <div data-testid="currency-converter">FX</div>,
}));

vi.mock('../../components/WhalesTransaction', () => ({
  default: () => <div data-testid="whales">Whales</div>,
}));

vi.mock('../../components/SentimentAnalysisNoCoin', () => ({
  default: () => <div data-testid="sentiment-no-coin">Sentiment</div>,
}));

vi.mock('../../components/GeneralSentimentOverview', () => ({
  default: () => <div data-testid="general-sentiment">General</div>,
}));

vi.mock('../../components/SocialSentimentOverview', () => ({
  default: () => <div data-testid="social-sentiment-overview">Social Overview</div>,
}));

vi.mock('../../components/RiskDisclaimer', () => ({
  default: () => <div data-testid="risk-disclaimer">Disclaimer</div>,
}));

// Suppress framer-motion animation warnings in test environment
vi.mock('framer-motion', () => ({
  motion: {
    div: ({ children, ...props }) => React.createElement('div', props, children),
  },
  AnimatePresence: ({ children }) => children,
}));

const renderDashboard = () =>
  render(
    <MemoryRouter>
      <Dashboard />
    </MemoryRouter>
  );

const setupDashboardWithAssets = () => {
  mockGetUserPreferenceAssets.mockResolvedValue({ assets: mockPreferenceAssets() });
  mockMarketShakeSummary.mockResolvedValue({ assets: [] });
  mockMakeRequest.mockResolvedValue(mockHistoricalTickerResponse());
};

// ── Tests ────────────────────────────────────────────────────
describe('Dashboard', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    localStorage.clear();
  });

  // ──────────────────────────────────────────────────────────
  // Auth not loading — renders dashboard shell
  // ──────────────────────────────────────────────────────────
  it('renders dashboard without auth loading blocker', async () => {
    mockGetUserPreferenceAssets.mockResolvedValue({ assets: [] });
    mockMarketShakeSummary.mockResolvedValue({ assets: [] });

    renderDashboard();

    // Should not show the "Loading your dashboard..." auth blocker
    await waitFor(() => {
      expect(screen.queryByText('Loading your dashboard...')).toBeNull();
    });
  });

  // ──────────────────────────────────────────────────────────
  // Happy path — preference assets loaded, chart rendered
  // ──────────────────────────────────────────────────────────
  it('renders Dashboard with preference assets', async () => {
    setupDashboardWithAssets();

    renderDashboard();

    // Wait for preference table to appear (confirms assets loaded)
    await waitFor(() => {
      expect(screen.getByTestId('preference-table')).toBeTruthy();
    }, { timeout: 5000 });

    // Wait for the ticker data fetch to complete and the chart to render
    await waitFor(() => {
      expect(screen.getByTestId('trade-chart-single')).toBeTruthy();
    }, { timeout: 5000 });

    // Sentiment panels should be present
    expect(screen.getByTestId('news-section')).toBeTruthy();
    expect(screen.getByTestId('social-section')).toBeTruthy();
    expect(screen.getByTestId('government-widget')).toBeTruthy();
  });

  // ──────────────────────────────────────────────────────────
  // Cross-source button renders
  // ──────────────────────────────────────────────────────────
  it('renders Cross-source Sentiment Analysis button', async () => {
    setupDashboardWithAssets();

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByTestId('preference-table')).toBeTruthy();
    }, { timeout: 5000 });

    const btn = screen.getByText(/Cross-source/i);
    expect(btn).toBeTruthy();
  });

  // ──────────────────────────────────────────────────────────
  // Trade comparison renders
  // ──────────────────────────────────────────────────────────
  it('displays trade comparison section', async () => {
    setupDashboardWithAssets();

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByTestId('preference-table')).toBeTruthy();
    }, { timeout: 5000 });

    expect(screen.getByTestId('trade-comparison')).toBeTruthy();
  });

  // ──────────────────────────────────────────────────────────
  // Risk disclaimer
  // ──────────────────────────────────────────────────────────
  it('renders RiskDisclaimer', async () => {
    setupDashboardWithAssets();

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByTestId('preference-table')).toBeTruthy();
    }, { timeout: 5000 });

    expect(screen.getByTestId('risk-disclaimer')).toBeTruthy();
  });

  // ──────────────────────────────────────────────────────────
  // Empty preferences state
  // ──────────────────────────────────────────────────────────
  it('shows "No Preferred Assets" when preference assets are empty', async () => {
    mockGetUserPreferenceAssets.mockResolvedValue({ assets: [] });
    mockMarketShakeSummary.mockResolvedValue({ assets: [] });

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByText(/No Preferred Assets/i)).toBeTruthy();
    }, { timeout: 5000 });
  });

  // ──────────────────────────────────────────────────────────
  // Market Shake section exists
  // ──────────────────────────────────────────────────────────
  it('renders MarketShakePlaceholder', async () => {
    setupDashboardWithAssets();

    renderDashboard();

    await waitFor(() => {
      expect(screen.getByTestId('preference-table')).toBeTruthy();
    }, { timeout: 5000 });

    expect(screen.getByTestId('market-shake')).toBeTruthy();
  });

  // ──────────────────────────────────────────────────────────
  // Cleanup on unmount
  // ──────────────────────────────────────────────────────────
  it('cleans up without errors on unmount', () => {
    setupDashboardWithAssets();

    const { unmount } = renderDashboard();
    expect(() => unmount()).not.toThrow();
  });
});
