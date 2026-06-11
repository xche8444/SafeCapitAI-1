import React from 'react';
import { act, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';

const { chatTurnMock } = vi.hoisted(() => ({ chatTurnMock: vi.fn() }));

vi.mock('../../services/chatService', async (importOriginal) => {
  const original = await importOriginal();
  return { ...original, chatTurn: chatTurnMock };
});

import useChatSession from '../useChatSession';

function Harness() {
  const session = useChatSession();
  return (
    <div>
      <div data-testid="count">{session.messages.length}</div>
      <div data-testid="sending">{String(session.sending)}</div>
      <div data-testid="asset">{session.activeAsset?.symbol || 'none'}</div>
      <div data-testid="limit">{String(session.limitReached)}</div>
      <button type="button" onClick={() => session.send('how is bitcoin?')}>
        go
      </button>
      <button type="button" onClick={() => session.clear()}>
        clear
      </button>
    </div>
  );
}

const answerTurn = {
  turn_id: 't1',
  kind: 'answer',
  asset: { symbol: 'BTC', name: 'Bitcoin', market: 'crypto' },
  conclusion: { mode: 'template', headline: 'BTC snapshot', body_markdown: '- x' },
  evidence: [],
  follow_ups: [],
  actions: [],
  quota: { authenticated: false, remaining: 2, limit: 3 },
};

beforeEach(() => {
  window.localStorage.clear();
  window.sessionStorage.clear();
  chatTurnMock.mockReset();
});

describe('useChatSession', () => {
  it('optimistically appends user + pending, then hydrates the turn', async () => {
    let resolveTurn;
    chatTurnMock.mockImplementation(
      () => new Promise((resolve) => { resolveTurn = resolve; })
    );
    render(<Harness />);
    act(() => { screen.getByText('go').click(); });

    // user msg + pending placeholder appear immediately (no artificial delay)
    expect(screen.getByTestId('count').textContent).toBe('2');
    expect(screen.getByTestId('sending').textContent).toBe('true');

    await act(async () => { resolveTurn(answerTurn); });
    await waitFor(() => expect(screen.getByTestId('sending').textContent).toBe('false'));
    expect(screen.getByTestId('asset').textContent).toBe('BTC');
  });

  it('marks the turn failed on network error without losing the thread', async () => {
    chatTurnMock.mockRejectedValue(new Error('boom'));
    render(<Harness />);
    await act(async () => { screen.getByText('go').click(); });
    await waitFor(() => expect(screen.getByTestId('sending').textContent).toBe('false'));
    expect(screen.getByTestId('count').textContent).toBe('2'); // user + failed
  });

  it('persists done turns and clears legacy storage keys', async () => {
    window.localStorage.setItem('safecapitai:landing-chat-smart:v2', '{"old":true}');
    window.sessionStorage.setItem('safecapitai:smart-pending-prompt', 'old');
    chatTurnMock.mockResolvedValue(answerTurn);
    render(<Harness />);
    // legacy keys removed on mount
    expect(window.localStorage.getItem('safecapitai:landing-chat-smart:v2')).toBeNull();
    expect(window.sessionStorage.getItem('safecapitai:smart-pending-prompt')).toBeNull();

    await act(async () => { screen.getByText('go').click(); });
    await waitFor(() => {
      const stored = JSON.parse(window.localStorage.getItem('safecapitai:copilot-chat:v1') || '{}');
      expect(stored.version).toBe(1);
      expect(stored.messages?.length).toBe(2);
    });
  });

  it('flags limitReached when a limit_reached turn arrives and clear() resets', async () => {
    chatTurnMock.mockResolvedValue({ ...answerTurn, kind: 'limit_reached' });
    render(<Harness />);
    await act(async () => { screen.getByText('go').click(); });
    await waitFor(() => expect(screen.getByTestId('limit').textContent).toBe('true'));

    act(() => { screen.getByText('clear').click(); });
    expect(screen.getByTestId('count').textContent).toBe('0');
    // Cleared session persists as empty — a reload shows a fresh thread.
    await waitFor(() => {
      const stored = JSON.parse(window.localStorage.getItem('safecapitai:copilot-chat:v1') || '{}');
      expect(stored.messages).toEqual([]);
    });
  });
});
