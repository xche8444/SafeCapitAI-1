import React from 'react';
import { fireEvent, render, screen } from '@testing-library/react';
import { vi } from 'vitest';
import { MemoryRouter } from 'react-router-dom';
import TurnMessage from '../TurnMessage';

const renderTurn = (message, props = {}) =>
  render(
    <MemoryRouter>
      <TurnMessage
        message={message}
        sending={false}
        onChoose={props.onChoose || vi.fn()}
        onFollowUp={props.onFollowUp || vi.fn()}
        onRetryBlock={props.onRetryBlock || vi.fn()}
        originalPrompt={props.originalPrompt || 'how is bitcoin?'}
      />
    </MemoryRouter>
  );

const baseTurn = {
  turn_id: 't1',
  kind: 'answer',
  asset: { symbol: 'BTC', name: 'Bitcoin', market: 'crypto' },
  conclusion: {
    mode: 'template',
    headline: 'BTC +2.10% over 24h',
    body_markdown: '- Bitcoin is trading at $67,240, +2.10% over 24h, RSI 58.',
    model: null,
    generated_at: new Date().toISOString(),
  },
  evidence: [
    {
      id: 'price',
      type: 'price_tape',
      status: 'ok',
      source: { label: 'Technical Indicators', module_route: '/analysis/ticker?ticker=BTC&market=crypto' },
      as_of: new Date().toISOString(),
      data: { price: 67240.5, change_24h_percent: 2.1, rsi: 58 },
    },
    {
      id: 'news',
      type: 'news_sentiment',
      status: 'error',
      source: { label: 'News Sentiment (FinBERT)' },
      error: 'timeout',
      data: null,
    },
    {
      id: 'whale',
      type: 'whale_events',
      status: 'empty',
      source: { label: 'BTC Whale Tracker' },
      as_of: new Date().toISOString(),
      data: { transactions: [] },
    },
  ],
  follow_ups: ['Show recent whale activity'],
  actions: [{ label: 'Open full analysis', route: '/analysis/ticker?ticker=BTC&market=crypto' }],
  quota: { authenticated: true },
};

describe('TurnMessage', () => {
  it('renders pending skeletons (honest loading, no fake thinking text)', () => {
    renderTurn({ id: 'a1', role: 'assistant', status: 'pending' });
    expect(screen.getByText('Price')).toBeInTheDocument();
    expect(screen.queryByText(/thinking/i)).not.toBeInTheDocument();
  });

  it('renders an answer with ok, error and empty evidence blocks', () => {
    renderTurn({ id: 'a1', role: 'assistant', status: 'done', turn: baseTurn });
    // conclusion + honesty badge
    expect(screen.getByText('BTC +2.10% over 24h')).toBeInTheDocument();
    expect(screen.getByText('Data summary')).toBeInTheDocument();
    // ok price card with formatted number
    expect(screen.getByText('$67,241')).toBeInTheDocument();
    // degraded error card with retry
    expect(screen.getByText(/News Sentiment \(FinBERT\) unavailable/)).toBeInTheDocument();
    expect(screen.getByText('Retry')).toBeInTheDocument();
    // empty card message
    expect(screen.getByText('No data for this window.')).toBeInTheDocument();
    // follow-up + action chips
    expect(screen.getByText('Show recent whale activity')).toBeInTheDocument();
    expect(screen.getByText(/Open full analysis/)).toBeInTheDocument();
  });

  it('shows the AI badge when conclusion mode is llm', () => {
    const turn = {
      ...baseTurn,
      conclusion: { ...baseTurn.conclusion, mode: 'llm', model: 'deepseek-proxy' },
    };
    renderTurn({ id: 'a1', role: 'assistant', status: 'done', turn });
    expect(screen.getByText(/AI summary · deepseek-proxy/i)).toBeInTheDocument();
  });

  it('renders disambiguation choices and fires onChoose with the original prompt', () => {
    const onChoose = vi.fn();
    const turn = {
      kind: 'disambiguation',
      choices: [
        { symbol: 'GOLD', name: 'Barrick Gold', market: 'stock' },
        { symbol: 'XAU/USD', name: 'Gold Spot', market: 'futures' },
      ],
    };
    renderTurn({ id: 'a1', role: 'assistant', status: 'done', turn }, { onChoose, originalPrompt: 'gold?' });
    expect(screen.getByText('Which market did you mean?')).toBeInTheDocument();
    fireEvent.click(screen.getByText('XAU/USD'));
    expect(onChoose).toHaveBeenCalledWith(
      expect.objectContaining({ symbol: 'XAU/USD', market: 'futures' }),
      'gold?'
    );
  });

  it('renders the login wall on limit_reached', () => {
    const turn = { kind: 'limit_reached', quota: { remaining: 0, reset_at: new Date().toISOString() } };
    renderTurn({ id: 'a1', role: 'assistant', status: 'done', turn });
    expect(screen.getByText('Free preview limit reached')).toBeInTheDocument();
    expect(screen.getByText('Sign in')).toBeInTheDocument();
  });

  it('renders clarify suggestions and fires onFollowUp', () => {
    const onFollowUp = vi.fn();
    const turn = { kind: 'clarify', follow_ups: ['How is Bitcoin doing today?'] };
    renderTurn({ id: 'a1', role: 'assistant', status: 'done', turn }, { onFollowUp });
    fireEvent.click(screen.getByText('How is Bitcoin doing today?'));
    expect(onFollowUp).toHaveBeenCalledWith('How is Bitcoin doing today?');
  });

  it('renders a failed turn with retry', () => {
    const onFollowUp = vi.fn();
    renderTurn({ id: 'a1', role: 'assistant', status: 'failed', error: 'network down' }, { onFollowUp });
    expect(screen.getByText(/network down/)).toBeInTheDocument();
    fireEvent.click(screen.getByText('Try again'));
    expect(onFollowUp).toHaveBeenCalledWith('how is bitcoin?');
  });
});
