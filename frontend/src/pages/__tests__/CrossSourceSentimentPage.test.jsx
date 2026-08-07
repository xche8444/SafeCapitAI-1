/**
 * CrossSourceSentimentPage — Component Integration Tests
 *
 * Tests the page-level React component with mocked API services.
 * Uses vi.hoisted + vi.mock pattern matching the existing project conventions.
 */

import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import CrossSourceSentimentPage from '../CrossSourceSentimentPage';
import {
  mockNewsFeed,
  mockSocialResponse,
  mockGovernmentPage,
  mockCalendarResponse,
  FIXTURE_SIGN_CONFLICT,
} from './service-mock-utils';

// ── Hoisted mocks (available at module level) ────────────────
const { mockNewsFeedFn, mockSocialRedditFn, mockGovernmentPageFn, mockCalendarFn } = vi.hoisted(() => ({
  mockNewsFeedFn: vi.fn(),
  mockSocialRedditFn: vi.fn(),
  mockGovernmentPageFn: vi.fn(),
  mockCalendarFn: vi.fn(),
}));

const mockNavigate = vi.fn();
const mockLocation = { state: {} };
const mockSearchParams = new URLSearchParams({
  asset: 'BTC',
  asset_type: 'crypto',
  display_name: 'Bitcoin',
});

vi.mock('react-router-dom', async () => {
  const actual = await vi.importActual('react-router-dom');
  return {
    ...actual,
    useNavigate: () => mockNavigate,
    useLocation: () => mockLocation,
    useSearchParams: () => [mockSearchParams],
  };
});

vi.mock('../../services/messageIntelligenceService', () => ({
  messageIntelligenceService: {
    getNewsFeed: (...args) => mockNewsFeedFn(...args),
    getNewsSummary: (...args) => mockNewsFeedFn(...args),
    getGovernmentPage: (...args) => mockGovernmentPageFn(...args),
    getGovernmentSummary: (...args) => mockGovernmentPageFn(...args),
  },
}));

vi.mock('../../services/api', () => ({
  apiService: {
    makeRequest: vi.fn(),
    getSocialRedditData: (...args) => mockSocialRedditFn(...args),
    getYahooEconomicCalendarEvents: (...args) => mockCalendarFn(...args),
  },
}));

vi.mock('../../services/marketShakeService', () => ({
  default: {
    getSummary: vi.fn().mockResolvedValue({ assets: [] }),
  },
}));

// Suppress framer-motion animations in test environment
vi.mock('framer-motion', () => ({
  motion: {
    div: ({ children, ...props }) => React.createElement('div', props, children),
  },
  AnimatePresence: ({ children }) => children,
}));

const renderPage = () =>
  render(
    <MemoryRouter>
      <CrossSourceSentimentPage />
    </MemoryRouter>
  );

const setupAllSources = () => {
  mockNewsFeedFn.mockResolvedValue(mockNewsFeed());
  mockSocialRedditFn.mockResolvedValue(mockSocialResponse());
  mockGovernmentPageFn.mockResolvedValue(mockGovernmentPage());
  mockCalendarFn.mockResolvedValue(mockCalendarResponse());
};

// ── Tests ────────────────────────────────────────────────────
describe('CrossSourceSentimentPage', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  // ═══════════════════════════════════════════════════════════
  // 1. Loading State
  // ═══════════════════════════════════════════════════════════
  it('shows loading indicator while data is being fetched', () => {
    mockNewsFeedFn.mockReturnValue(new Promise(() => {}));
    mockSocialRedditFn.mockReturnValue(new Promise(() => {}));
    mockGovernmentPageFn.mockReturnValue(new Promise(() => {}));
    mockCalendarFn.mockReturnValue(new Promise(() => {}));

    renderPage();

    expect(screen.queryByText(/loading/i)).toBeTruthy();
  });

  // ═══════════════════════════════════════════════════════════
  // 2. Happy Path — All Sources Load
  // ═══════════════════════════════════════════════════════════
  it('renders three source cards with titles', async () => {
    setupAllSources();

    renderPage();

    await waitFor(() => {
      expect(screen.queryByText(/News Sentiment/i)).toBeTruthy();
    }, { timeout: 5000 });

    // "Reddit" and "Government" appear in card titles
    expect(screen.getAllByText(/Reddit/i).length).toBeGreaterThan(0);
    expect(screen.getAllByText(/Government/i).length).toBeGreaterThan(0);
  });

  // ═══════════════════════════════════════════════════════════
  // 3. Page Structure After Load
  // ═══════════════════════════════════════════════════════════
  it('renders weight explanation and back navigation', async () => {
    setupAllSources();

    renderPage();

    // Wait for the weight explanation section to appear
    await waitFor(() => {
      expect(screen.getByText('How Source Weights Are Calculated')).toBeTruthy();
    }, { timeout: 5000 });

    // Back navigation always present
    expect(screen.getAllByText(/Dashboard/i).length).toBeGreaterThan(0);

    // Weight steps appear in multiple places (cards, table headers, explanation)
    expect(screen.getAllByText('Source Importance').length).toBeGreaterThan(0);
    expect(screen.getAllByText('Final Weight').length).toBeGreaterThan(0);
    expect(screen.getByTestId('integrity-scenario-lab')).toBeTruthy();
  });

  it('refreshes the controlled Integrity test with a new seed and keeps validation history', async () => {
    setupAllSources();
    renderPage();

    const refreshButton = await screen.findByRole('button', {
      name: 'Refresh controlled Integrity Risk test seed',
    });
    expect(screen.getByTestId('integrity-ordering-check').textContent).toContain('PASSED');
    expect(screen.getByTestId('integrity-seed-label').textContent).toContain('Run 1');

    fireEvent.click(refreshButton);

    await waitFor(() => {
      expect(screen.getByTestId('integrity-seed-label').textContent).toContain('Run 2');
    });
    expect(screen.getByTestId('integrity-run-history')).toBeTruthy();
    expect(screen.getByTestId('integrity-ordering-check').textContent).toContain('PASSED');
  });

  it('shows generated post inputs and a sampled live Reddit validation group', async () => {
    setupAllSources();
    renderPage();

    expect(await screen.findByText('Live Sample Validation')).toBeTruthy();
    const generatedPosts = screen.getByTestId('integrity-post-sample-baseline');
    const liveSample = screen.getByTestId('integrity-post-sample-liveSample');

    expect(generatedPosts.textContent).toContain('View 8 generated posts');
    expect(generatedPosts.textContent).toContain('BTC');
    expect(liveSample.textContent).toContain('View 8 sampled live posts');
    expect(liveSample.textContent).toContain('Reddit post');
    expect(liveSample.textContent).toContain('N/A');
  });

  it('filters the government schedule by country and meeting level', async () => {
    setupAllSources();
    renderPage();

    const openButton = await screen.findByRole('button', { name: /Open 10-day government meeting schedule/i });
    fireEvent.click(openButton);
    expect(await screen.findByText('Fed Chair Speech')).toBeTruthy();
    expect(screen.getByText('BoJ Summary of Opinions')).toBeTruthy();
    expect(screen.getByText('BCB Interest Rate Decision')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: /BR · Brazil · 1/i }));
    fireEvent.click(screen.getByRole('button', { name: /^critical$/i }));

    expect(screen.getByText('BCB Interest Rate Decision')).toBeTruthy();
    expect(screen.queryByText('Fed Chair Speech')).toBeNull();
    expect(screen.queryByText('BoJ Summary of Opinions')).toBeNull();
    expect(screen.getByText('1/3')).toBeTruthy();
  });

  // ═══════════════════════════════════════════════════════════
  // 4. All-Failure Graceful Degradation
  // ═══════════════════════════════════════════════════════════
  it('handles all sources failing without crash', async () => {
    mockNewsFeedFn.mockRejectedValue(new Error('network error'));
    mockSocialRedditFn.mockRejectedValue(new Error('timeout'));
    mockGovernmentPageFn.mockRejectedValue(new Error('server error'));
    mockCalendarFn.mockRejectedValue(new Error('calendar error'));

    renderPage();

    // Page should eventually render with fallback content
    await waitFor(() => {
      expect(screen.queryByText(/How Source Weights Are Calculated/i)).toBeTruthy();
    }, { timeout: 5000 });

    expect(screen.getAllByText(/Dashboard/i).length).toBeGreaterThan(0);
  });

  // ═══════════════════════════════════════════════════════════
  // 5. Cleanup
  // ═══════════════════════════════════════════════════════════
  it('cleans up without errors on unmount during fetch', () => {
    mockNewsFeedFn.mockReturnValue(new Promise(() => {}));
    mockSocialRedditFn.mockReturnValue(new Promise(() => {}));
    mockGovernmentPageFn.mockReturnValue(new Promise(() => {}));
    mockCalendarFn.mockReturnValue(new Promise(() => {}));

    const { unmount } = renderPage();
    expect(() => unmount()).not.toThrow();
  });

  // ═══════════════════════════════════════════════════════════
  // 6. Sign Conflict Fixture
  // ═══════════════════════════════════════════════════════════
  it('renders without error with sign conflict fixture', async () => {
    mockNewsFeedFn.mockResolvedValue(FIXTURE_SIGN_CONFLICT.news);
    mockSocialRedditFn.mockResolvedValue(FIXTURE_SIGN_CONFLICT.social);
    mockGovernmentPageFn.mockResolvedValue(FIXTURE_SIGN_CONFLICT.government);
    mockCalendarFn.mockResolvedValue(mockCalendarResponse());

    renderPage();

    await waitFor(() => {
      expect(screen.queryByText(/How Source Weights Are Calculated/i)).toBeTruthy();
    }, { timeout: 5000 });
  });
});
