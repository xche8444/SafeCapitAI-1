import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { vi } from 'vitest';
import PortfolioEditorSheet from './PortfolioEditorSheet';

const { searchAssets, getPreferenceList } = vi.hoisted(() => ({
  searchAssets: vi.fn(),
  getPreferenceList: vi.fn(),
}));

vi.mock('../../services/portfolioService', () => ({
  default: {
    searchAssets,
    getPreferenceList,
  },
}));

const fixture = {
  name: 'Default Portfolio',
  base_currency: 'USD',
  available_assets: [
    { ticker: 'NVDA', name: 'NVIDIA', category: 'stock' },
    { ticker: 'BTC', name: 'Bitcoin', category: 'crypto' },
    { ticker: 'TSLA', name: 'Tesla', category: 'stock' },
    { ticker: 'CASH', name: 'Cash', category: 'cash' },
  ],
  holdings: [
    { ticker: 'NVDA', symbol: 'NVDA', name: 'NVIDIA', category: 'stock', weight: 0.45 },
    { ticker: 'BTC', symbol: 'BTC', name: 'Bitcoin', category: 'crypto', weight: 0.35 },
    { ticker: 'CASH', symbol: 'CASH', name: 'Cash', category: 'cash', weight: 0.2, is_cash: true },
  ],
};

describe('PortfolioEditorSheet', () => {
  beforeEach(() => {
    searchAssets.mockReset();
    getPreferenceList.mockReset();
    getPreferenceList.mockResolvedValue({
      assets: {
        us_stocks: [{ symbol: 'TSLA', name: 'Tesla Inc.' }],
        cryptocurrencies: [{ symbol: 'ETH', name: 'Ethereum' }],
        forex_pairs: [{ symbol: 'EUR/USD', name: 'Euro / U.S. Dollar' }],
        metal_futures: [{ symbol: 'XAU/USD', name: 'Gold Futures' }],
      },
    });
  });

  it('saves updated slider weights as portfolio holdings', async () => {
    const onSave = vi.fn();

    render(
      <PortfolioEditorSheet
        open
        onOpenChange={() => {}}
        portfolio={fixture}
        onSave={onSave}
      />
    );

    const slider = screen.getByLabelText('NVDA weight slider');
    fireEvent.change(slider, { target: { value: '55' } });

    fireEvent.click(screen.getByRole('button', { name: /save allocation/i }));

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledTimes(1);
    });

    const payload = onSave.mock.calls[0][0];
    expect(payload.holdings).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ ticker: 'NVDA', category: 'stock', weight: 0.55 }),
      ])
    );
  });

  it('restores a positive weight when an unchecked asset is selected again', async () => {
    render(
      <PortfolioEditorSheet
        open
        onOpenChange={() => {}}
        portfolio={fixture}
      />
    );

    const checkbox = screen.getAllByRole('checkbox')[0];
    fireEvent.click(checkbox);

    await waitFor(() => {
      expect(screen.getByText('0.00%')).toBeInTheDocument();
    });

    fireEvent.click(checkbox);

    await waitFor(() => {
      expect(screen.getByText('45.00%')).toBeInTheDocument();
    });
  });

  it('reopens with only the saved holdings instead of re-adding removed watchlist assets', () => {
    render(
      <PortfolioEditorSheet
        open
        onOpenChange={() => {}}
        portfolio={fixture}
      />
    );

    return waitFor(() => {
      expect(screen.queryByLabelText('TSLA weight slider')).not.toBeInTheDocument();
      expect(screen.queryByRole('button', { name: /remove tsla from portfolio/i })).not.toBeInTheDocument();
    });
  });

  it('adds a searched asset into the portfolio payload with a starter allocation', async () => {
    const onSave = vi.fn();
    searchAssets.mockResolvedValue({
      assets: [{ ticker: 'TSLA', name: 'Tesla', category: 'stock' }],
    });

    render(
      <PortfolioEditorSheet
        open
        onOpenChange={() => {}}
        portfolio={fixture}
        onSave={onSave}
      />
    );

    fireEvent.change(screen.getByPlaceholderText(/search and add/i), {
      target: { value: 'Tesla' },
    });

    await waitFor(() => {
      expect(screen.getByRole('button', { name: /add at 5%/i })).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole('button', { name: /add at 5%/i }));
    fireEvent.click(screen.getByRole('button', { name: /save allocation/i }));

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledTimes(1);
    });

    const payload = onSave.mock.calls[0][0];
    expect(payload.holdings).toEqual(
      expect.arrayContaining([
        expect.objectContaining({ ticker: 'TSLA', category: 'stock', weight: 0.05 }),
      ])
    );
  });

  it('ignores backend search entries that are not part of the real asset catalog', async () => {
    searchAssets.mockResolvedValue({
      assets: [{ ticker: '吧好久好久；就;;', name: '吧好久好久；就;;', category: 'forex' }],
    });

    render(
      <PortfolioEditorSheet
        open
        onOpenChange={() => {}}
        portfolio={fixture}
      />
    );

    fireEvent.change(screen.getByPlaceholderText(/search and add/i), {
      target: { value: '吧好久好久；就;;' },
    });

    await waitFor(() => {
      expect(screen.getByText(/no matching real assets were found/i)).toBeInTheDocument();
    });

    expect(screen.queryByRole('button', { name: /add at 5%/i })).not.toBeInTheDocument();
  });

  it('shows a category dropdown with catalog assets on hover', async () => {
    render(
      <PortfolioEditorSheet
        open
        onOpenChange={() => {}}
        portfolio={fixture}
      />
    );

    await waitFor(() => {
      expect(getPreferenceList).toHaveBeenCalled();
    });

    const stockButton = screen.getByRole('button', { name: 'STOCK' });
    fireEvent.click(stockButton);

    await waitFor(() => {
      expect(screen.getByText(/stock catalog/i)).toBeInTheDocument();
      expect(screen.getByText('TSLA')).toBeInTheDocument();
    });

    expect(screen.getByRole('button', { name: 'Close' })).toBeInTheDocument();
  });

  it('removes an existing asset from the saved portfolio payload', async () => {
    const onSave = vi.fn();

    render(
      <PortfolioEditorSheet
        open
        onOpenChange={() => {}}
        portfolio={fixture}
        onSave={onSave}
      />
    );

    fireEvent.click(screen.getByRole('button', { name: /remove btc from portfolio/i }));
    fireEvent.click(screen.getByRole('button', { name: /save allocation/i }));

    await waitFor(() => {
      expect(onSave).toHaveBeenCalledTimes(1);
    });

    const payload = onSave.mock.calls[0][0];
    expect(payload.holdings).not.toEqual(
      expect.arrayContaining([
        expect.objectContaining({ ticker: 'BTC' }),
      ])
    );
  });
});
