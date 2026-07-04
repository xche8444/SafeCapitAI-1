import React from 'react';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import SymbolsSelector from './SymbolsSelector';
import { apiService } from '../services/api';

vi.mock('../services/api', () => ({
  apiService: {
    getComprehensiveMarketData: vi.fn(),
  },
}));

describe('SymbolsSelector', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    vi.spyOn(console, 'error').mockImplementation(() => {});
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('shows fallback symbols when the market symbol API fails', async () => {
    apiService.getComprehensiveMarketData.mockRejectedValue(new Error('HTTP error! status: 500'));

    render(
      <SymbolsSelector
        marketType="stocks"
        placeholder="Switch stock..."
      />
    );

    const trigger = await screen.findByRole('button', { name: /Switch stock/i });
    await waitFor(() => {
      expect(trigger).not.toBeDisabled();
    });

    trigger.focus();
    fireEvent.keyDown(trigger, { key: 'Enter', code: 'Enter' });

    await waitFor(() => {
      expect(screen.getByText('NVDA')).toBeInTheDocument();
    });
    expect(screen.getByText(/fallback symbols are shown/i)).toBeInTheDocument();
    expect(screen.queryByText(/^Error:/i)).not.toBeInTheDocument();
  });
});
