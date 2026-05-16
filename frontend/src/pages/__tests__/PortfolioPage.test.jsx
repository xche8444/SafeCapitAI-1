import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import PortfolioPage from '../PortfolioPage';

const { getPortfolioPage, savePortfolio, previewCustomStressScenario, saveCustomStressScenario, deleteCustomStressScenario } = vi.hoisted(() => ({
  getPortfolioPage: vi.fn(),
  savePortfolio: vi.fn(),
  previewCustomStressScenario: vi.fn(),
  saveCustomStressScenario: vi.fn(),
  deleteCustomStressScenario: vi.fn(),
}));

vi.mock('../../context/AuthContext', () => ({
  useAuth: () => ({
    user: {
      username: 'analyst',
      name: 'Analyst User',
    },
  }),
}));

vi.mock('../../services/portfolioService', () => ({
  default: {
    getPortfolioPage,
    savePortfolio,
    previewCustomStressScenario,
    saveCustomStressScenario,
    deleteCustomStressScenario,
  },
}));

const fixture = {
  portfolio: {
    name: 'Default Portfolio',
    base_currency: 'USD',
    available_assets: [
      { ticker: 'NVDA', name: 'NVIDIA', category: 'stock' },
      { ticker: 'BTC', name: 'Bitcoin', category: 'crypto' },
      { ticker: 'CASH', name: 'Cash', category: 'cash' },
    ],
    holdings: [
      { ticker: 'NVDA', symbol: 'NVDA', name: 'NVIDIA', category: 'stock', asset_class: 'Stocks', weight: 0.45 },
      { ticker: 'BTC', symbol: 'BTC', name: 'Bitcoin', category: 'crypto', asset_class: 'Crypto', weight: 0.35 },
      { ticker: 'CASH', symbol: 'CASH', name: 'Cash', category: 'cash', asset_class: 'Cash', weight: 0.2, is_cash: true },
    ],
  },
  meta: {
    as_of: '2026-04-21',
    coverage_weight_pct: 88.0,
    warnings: ['12.0% of allocation was excluded from reference analytics because daily history was unavailable for XYZ.'],
    caveats: ['Allocation-based analytics', 'Daily data', 'Reference portfolio', 'No trade history'],
  },
  overview: {
    portfolio_health: {
      score: 54,
      label: 'STRESSED',
      reasons: [
        'Major holdings are moving together, which weakens diversification when stress rises.',
        'Reference portfolio volatility is running at 25.4% annualized.',
      ],
      summary: 'The portfolio is investable but correlation and concentration are elevated.',
    },
    snapshot: {
      reference_nav: 101.2,
      concentration_index: 0.33,
      diversification_score: 58,
      defensive_share_pct: 20,
    },
    kpis: [
      { label: 'Portfolio volatility', display_value: '25.4%', help_text: 'Reference portfolio annualized volatility.' },
      { label: 'Max drawdown', display_value: '-12.1%', help_text: 'Worst peak-to-trough decline on the reference portfolio.' },
      { label: 'Sharpe', display_value: '0.64', help_text: 'Zero-rate Sharpe on the reference portfolio.' },
      { label: 'VaR (95%)', display_value: '-2.1%', help_text: 'Historical simulation 95% daily VaR.' },
      { label: 'Expected shortfall', display_value: '-3.4%', help_text: 'Historical simulation 95% tail average.' },
    ],
  },
  left_rail: {
    asset_class_breakdown: [
      { asset_class: 'Stocks', weight_pct: 45, risk_contribution_pct: 48, count: 1 },
      { asset_class: 'Crypto', weight_pct: 35, risk_contribution_pct: 42, count: 1 },
      { asset_class: 'Cash', weight_pct: 20, risk_contribution_pct: 0, count: 1 },
    ],
    holdings: [
      {
        asset: 'NVIDIA',
        symbol: 'NVDA',
        display_ticker: 'NVDA',
        asset_class: 'Stocks',
        allocation_pct: 45,
        risk_badge: 'HIGH',
        one_month_return_pct: 8.2,
        volatility_pct: 35.2,
        risk_group: 'Growth beta',
        message_indicator: { total: 5, news: 3, government: 1, social: 1 },
        notes: 'Active coverage',
        details: { why_risky: 'High volatility and high risk contribution.', top_correlations: [], recent_messages: [] },
      },
    ],
  },
  performance: {
    method_label: 'Fixed-weight daily-rebalanced reference portfolio',
    caveat_label: 'Approximate performance based on current allocation and daily closes.',
    curve: [
      { date: '2026-04-01', nav: 100, drawdown_pct: 0, daily_return_pct: 0.1 },
      { date: '2026-04-02', nav: 101, drawdown_pct: 0, daily_return_pct: 1.0 },
      { date: '2026-04-03', nav: 99.5, drawdown_pct: -1.5, daily_return_pct: -1.5 },
    ],
    major_move_days: [
      {
        date: '2026-04-03',
        portfolio_return_pct: -1.5,
        drawdown_pct: -1.5,
        explanation: 'Approximate contribution based on current weights and daily returns around the move date.',
        top_contributors: [{ symbol: 'NVDA', weighted_contribution_pct: -0.8 }],
        nearby_messages: [{ module: 'news', source: 'Reuters', title: 'Tech rout context' }],
      },
    ],
  },
  risk_structure: {
    correlation_matrix: {
      symbols: ['NVDA', 'BTC'],
      rows: [
        { symbol: 'NVDA', values: [1, 0.55] },
        { symbol: 'BTC', values: [0.55, 1] },
      ],
    },
    risk_contributors: [
      { symbol: 'NVDA', risk_contribution_pct: 52, asset_class: 'Stocks' },
      { symbol: 'BTC', risk_contribution_pct: 48, asset_class: 'Crypto' },
    ],
    concentration: [
      { symbol: 'NVDA', weight_pct: 45, asset_class: 'Stocks' },
      { symbol: 'BTC', weight_pct: 35, asset_class: 'Crypto' },
    ],
    explainability: {
      summary: 'Diversification scores 58/100. The largest risky sleeve is 45.0% and average absolute cross-asset correlation is about 55%.',
    },
  },
  stress: {
    scenarios: [
      {
        key: 'market_shake',
        name: 'Market Shake',
        description: 'Broad cross-asset risk-off shock.',
        estimated_impact_pct: -8.3,
        confidence: 'High',
        top_damage_driver: { symbol: 'NVDA' },
        top_protection_driver: { symbol: 'CASH' },
        caveat: 'Deterministic scenario shocks are mapped by asset class and a small set of transparent overrides.',
      },
      {
        key: 'rate_surprise',
        name: 'Rate Surprise',
        description: 'Unexpectedly tighter policy and higher yields.',
        estimated_impact_pct: -5.6,
        confidence: 'Medium',
        top_damage_driver: { symbol: 'NVDA' },
        top_protection_driver: { symbol: 'CASH' },
        caveat: 'Deterministic scenario shocks are mapped by asset class and a small set of transparent overrides.',
      },
      {
        key: 'crypto_liquidity_shock',
        name: 'Crypto Liquidity Shock',
        description: 'Liquidity air-pocket centered on digital assets.',
        estimated_impact_pct: -7.4,
        confidence: 'High',
        top_damage_driver: { symbol: 'BTC' },
        top_protection_driver: { symbol: 'CASH' },
        caveat: 'Deterministic scenario shocks are mapped by asset class and a small set of transparent overrides.',
      },
    ],
    killer_output: {
      worst_scenario: { name: 'Market Shake', estimated_impact_pct: -8.3 },
      best_protection_scenario: { name: 'Rate Surprise', top_protection_driver: { symbol: 'CASH' } },
      most_sensitive_factor: { factor: 'Equity beta', estimated_portfolio_hit_pct: 8.3 },
    },
    historical_var_95_pct: -2.1,
    historical_es_95_pct: -3.4,
  },
  optimization: {
    status: 'ok',
    method: 'Long-only GMVP with preserved cash sleeve',
    before_after: {
      current_volatility_pct: 25.4,
      optimized_volatility_pct: 18.8,
      current_max_drawdown_pct: -12.1,
      optimized_max_drawdown_pct: -8.4,
      current_diversification_score: 58,
      optimized_diversification_score: 72,
    },
    frontier: [
      { risk: 15, return: 8 },
      { risk: 18, return: 9 },
      { risk: 22, return: 10.5 },
    ],
  },
  commentary: {
    text: 'The portfolio screens as stressed on an allocation-based reference basis.',
    bullets: ['A constrained GMVP sleeve lowers reference volatility.', 'Cash is the strongest current loss reducer.'],
  },
  loss_reducers: {
    title: 'What reduces your losses?',
    items: [
      { label: 'Best current protection', value: 'Cash', detail: 'Shows up as the strongest offset inside Rate Surprise.' },
    ],
  },
};

describe('PortfolioPage', () => {
  beforeEach(() => {
    getPortfolioPage.mockReset();
    savePortfolio.mockReset();
    previewCustomStressScenario.mockReset();
    saveCustomStressScenario.mockReset();
    deleteCustomStressScenario.mockReset();
  });

  it('renders the portfolio cockpit with honest caveat labels and stress cards', async () => {
    getPortfolioPage.mockResolvedValue(fixture);

    render(<PortfolioPage />);

    await waitFor(() => expect(screen.getByText('Portfolio')).toBeInTheDocument());
    expect(screen.getByText('Portfolio Risk & Scenario Intelligence')).toBeInTheDocument();
    expect(screen.getByText('Allocation-based analytics')).toBeInTheDocument();
    expect(screen.getByText('Daily data')).toBeInTheDocument();
    expect(screen.getByText('Reference portfolio')).toBeInTheDocument();
    expect(screen.getByText('No trade history')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /run stress test/i }));
    expect(screen.getByTestId('portfolio-stress-cards')).toBeInTheDocument();
    fireEvent.click(screen.getByRole('button', { name: /optimize portfolio/i }));
    expect(screen.getByTestId('portfolio-optimization-compare')).toBeInTheDocument();
  });

  it('shows loading skeleton before the portfolio page resolves', () => {
    getPortfolioPage.mockImplementation(() => new Promise(() => {}));

    render(<PortfolioPage />);

    expect(screen.getByTestId('portfolio-page-skeleton')).toBeInTheDocument();
  });

  it('shows partial-data warnings from the backend payload', async () => {
    getPortfolioPage.mockResolvedValue(fixture);

    render(<PortfolioPage />);

    await waitFor(() => expect(screen.getByTestId('portfolio-warning-banner')).toBeInTheDocument());
    expect(screen.getByText(/excluded from reference analytics/i)).toBeInTheDocument();
  });

  it('lets the performance chart switch between curve, daily return, and combined views', async () => {
    getPortfolioPage.mockResolvedValue(fixture);

    render(<PortfolioPage />);

    await waitFor(() => expect(screen.getByText('Portfolio')).toBeInTheDocument());
    const performanceTab = screen.getByRole('tab', { name: /performance & drivers/i });
    fireEvent.mouseDown(performanceTab);
    fireEvent.click(performanceTab);

    await waitFor(() => expect(screen.getByRole('button', { name: 'Both' })).toBeInTheDocument());
    expect(screen.getByRole('button', { name: 'Curve' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Daily Return' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: 'Daily Return' }));
    expect(screen.getByRole('button', { name: /show drawdown/i })).toBeDisabled();

    fireEvent.click(screen.getByRole('button', { name: 'Curve' }));
    expect(screen.getByRole('button', { name: /show drawdown/i })).not.toBeDisabled();
  });

  it('renders the custom stress scenario studio alongside preset cards', async () => {
    getPortfolioPage.mockResolvedValue(fixture);

    render(<PortfolioPage />);

    await waitFor(() => expect(screen.getByText('Portfolio')).toBeInTheDocument());
    const stressTab = screen.getByRole('tab', { name: /stress & tail risk/i });
    fireEvent.mouseDown(stressTab);
    fireEvent.click(stressTab);

    await waitFor(() => expect(screen.getByText(/scenario studio/i)).toBeInTheDocument());
    expect(screen.getByPlaceholderText(/global liquidity crunch/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /run custom scenario/i })).toBeInTheDocument();
  });
});
