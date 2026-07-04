import React, { useState, useEffect } from 'react';
import VisualComparison from '../Correlation/VisualComparison';
import CorrelationMatrix from '../Correlation/CorrelationMatrix';
import CorrelationAnalysis from '../Correlation/CorrelationAnalysis';
import { apiService } from '../../services/api';

const getCloseValue = (item) => Number(item?.c ?? item?.close ?? item?.price);

const getDateKey = (item, index) => {
  const raw = item?.t ?? item?.timestamp ?? item?.date ?? index;
  if (typeof raw === 'number') {
    return new Date(raw).toISOString().split('T')[0];
  }
  return String(raw);
};

const mean = (values) => {
  if (!values.length) return 0;
  return values.reduce((sum, value) => sum + value, 0) / values.length;
};

const standardDeviation = (values) => {
  if (values.length < 2) return 0;
  const avg = mean(values);
  const variance = values.reduce((sum, value) => sum + ((value - avg) ** 2), 0) / (values.length - 1);
  return Math.sqrt(variance);
};

const correlationStrength = (absCorrelation) => {
  if (absCorrelation >= 0.8) return 'Very Strong';
  if (absCorrelation >= 0.6) return 'Strong';
  if (absCorrelation >= 0.4) return 'Moderate';
  if (absCorrelation >= 0.2) return 'Weak';
  return 'Very Weak';
};

const pearsonCorrelation = (seriesA, seriesB) => {
  const length = Math.min(seriesA.length, seriesB.length);
  if (length < 2) return 0;

  const a = seriesA.slice(0, length);
  const b = seriesB.slice(0, length);
  const avgA = mean(a);
  const avgB = mean(b);
  let numerator = 0;
  let denomA = 0;
  let denomB = 0;

  for (let index = 0; index < length; index += 1) {
    const deltaA = a[index] - avgA;
    const deltaB = b[index] - avgB;
    numerator += deltaA * deltaB;
    denomA += deltaA ** 2;
    denomB += deltaB ** 2;
  }

  const denominator = Math.sqrt(denomA * denomB);
  return denominator === 0 ? 0 : numerator / denominator;
};

const calculateReturns = (prices) => {
  const returns = [];
  for (let index = 1; index < prices.length; index += 1) {
    const previous = prices[index - 1];
    const current = prices[index];
    if (previous) {
      returns.push((current - previous) / previous);
    }
  }
  return returns;
};

const buildLocalCorrelationData = (symbols, stockData, dateRange) => {
  const normalizedSeries = {};

  symbols.forEach((symbol) => {
    const rows = Array.isArray(stockData?.[symbol]) ? stockData[symbol] : [];
    const byDate = rows
      .map((item, index) => ({
        date: getDateKey(item, index),
        close: getCloseValue(item),
      }))
      .filter(item => Number.isFinite(item.close))
      .sort((a, b) => a.date.localeCompare(b.date));

    if (byDate.length > 1) {
      normalizedSeries[symbol] = byDate;
    }
  });

  const availableSymbols = symbols.filter(symbol => normalizedSeries[symbol]?.length > 1);
  if (availableSymbols.length < 2) return null;

  const sharedDates = availableSymbols
    .map(symbol => new Set(normalizedSeries[symbol].map(item => item.date)))
    .reduce((intersection, dateSet) => new Set([...intersection].filter(date => dateSet.has(date))));

  const alignedDates = [...sharedDates].sort();
  if (alignedDates.length < 2) return null;

  const pricesBySymbol = Object.fromEntries(
    availableSymbols.map(symbol => {
      const priceByDate = new Map(normalizedSeries[symbol].map(item => [item.date, item.close]));
      return [symbol, alignedDates.map(date => priceByDate.get(date)).filter(Number.isFinite)];
    })
  );

  const returnsBySymbol = Object.fromEntries(
    availableSymbols.map(symbol => [symbol, calculateReturns(pricesBySymbol[symbol])])
  );

  const correlationMatrix = {};
  availableSymbols.forEach(rowSymbol => {
    correlationMatrix[rowSymbol] = {};
    availableSymbols.forEach(colSymbol => {
      correlationMatrix[rowSymbol][colSymbol] = rowSymbol === colSymbol
        ? 1
        : Number(pearsonCorrelation(returnsBySymbol[rowSymbol], returnsBySymbol[colSymbol]).toFixed(6));
    });
  });

  const volatility = Object.fromEntries(
    availableSymbols.map(symbol => [symbol, standardDeviation(returnsBySymbol[symbol])])
  );
  const meanReturns = Object.fromEntries(
    availableSymbols.map(symbol => [symbol, mean(returnsBySymbol[symbol])])
  );

  const strongestCorrelations = [];
  availableSymbols.forEach((symbol1, index) => {
    availableSymbols.slice(index + 1).forEach(symbol2 => {
      const correlation = correlationMatrix[symbol1][symbol2];
      strongestCorrelations.push({
        symbol1,
        symbol2,
        correlation,
        strength: correlationStrength(Math.abs(correlation)),
      });
    });
  });
  strongestCorrelations.sort((a, b) => Math.abs(b.correlation) - Math.abs(a.correlation));

  const offDiagonal = strongestCorrelations.map(item => item.correlation);

  return {
    correlation_matrix: correlationMatrix,
    volatility,
    mean_returns: meanReturns,
    symbols: availableSymbols,
    data_points: alignedDates.length,
    strongest_correlations: strongestCorrelations.slice(0, 10),
    period: `${dateRange.start || alignedDates[0]} to ${dateRange.end || alignedDates[alignedDates.length - 1]}`,
    summary_stats: {
      period_start: dateRange.start || alignedDates[0],
      period_end: dateRange.end || alignedDates[alignedDates.length - 1],
      trading_days: alignedDates.length,
      average_daily_return: mean(Object.values(meanReturns)),
      average_volatility: mean(Object.values(volatility)),
      max_correlation: offDiagonal.length ? Math.max(...offDiagonal) : null,
      min_correlation: offDiagonal.length ? Math.min(...offDiagonal) : null,
    },
    provider: 'Browser fallback',
  };
};

const Correlation = ({ symbols = [], stockData = {}, dateRange = {} }) => {
  const [correlationData, setCorrelationData] = useState(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [usingLocalFallback, setUsingLocalFallback] = useState(false);

  // Fetch correlation data from backend when symbols/stockData changes
  useEffect(() => {
    const fetchCorrelationData = async () => {
      // Only calculate if we have at least 2 symbols with data
      if (!symbols || symbols.length < 2 || Object.keys(stockData).length < 2) {
        setCorrelationData(null);
        setUsingLocalFallback(false);
        return;
      }

      const localCorrelationData = buildLocalCorrelationData(symbols, stockData, dateRange);

      try {
        setLoading(true);
        setError(null);
        setUsingLocalFallback(false);

        // Prepare request payload
        const requestData = {
          symbols: symbols,
          stock_data: stockData,
          start_date: dateRange.start || new Date(Date.now() - 30 * 24 * 60 * 60 * 1000).toISOString().split('T')[0],
          end_date: dateRange.end || new Date().toISOString().split('T')[0]
        };

        console.log('Sending correlation request:', requestData);

        // Call backend API
        const response = await apiService.makeRequest(
          '/correlation',
          {
            method: 'POST',
            headers: {
              'Content-Type': 'application/json',
            },
            body: JSON.stringify(requestData),
          },
          '/api'
        );

        console.log('Correlation response:', response);
        if (response?.correlation_matrix) {
          setCorrelationData(response);
        } else if (localCorrelationData) {
          setCorrelationData(localCorrelationData);
          setUsingLocalFallback(true);
        } else {
          setCorrelationData(null);
          setError(response?.error || 'Failed to calculate correlation');
        }
      } catch (err) {
        console.error('Error fetching correlation data:', err);
        if (localCorrelationData) {
          setCorrelationData(localCorrelationData);
          setUsingLocalFallback(true);
          setError(null);
        } else {
          setError(err.message || 'Failed to calculate correlation');
        }
      } finally {
        setLoading(false);
      }
    };

    fetchCorrelationData();
  }, [symbols, stockData, dateRange]);

  return (
    <div className="w-full">
      {/* Two Column Layout - Always Visible */}
      <div className="space-y-6">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          {/* Left Column - Correlation Matrix */}
          <div className="lg:col-span-1">
            <CorrelationMatrix
              correlationData={loading ? null : correlationData}
              symbols={symbols}
            />
          </div>

          {/* Right Column - Visual Comparison */}
          <div className="lg:col-span-1">
            <VisualComparison
              correlationData={loading ? null : correlationData}
              symbols={symbols}
            />
          </div>
        </div>

        {/* Full Width AI Analysis Section */}
        <div className="w-full">
          <CorrelationAnalysis
            correlationData={loading ? null : correlationData}
          />
        </div>
      </div>

      {usingLocalFallback && !loading && (
        <div className="mt-4 rounded-xl border border-cyan-400/30 bg-cyan-400/10 p-4">
          <p className="text-sm font-semibold text-cyan-100">Correlation API unavailable</p>
          <p className="mt-1 text-xs text-cyan-50/75">
            The backend correlation API returned an error, so this section is using the loaded price series to calculate correlation locally in the browser.
          </p>
        </div>
      )}

      {/* Error State Overlay */}
      {error && !loading && (
        <div className="mt-4 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4">
          <p className="text-sm text-red-600 dark:text-red-400">Error: {error}</p>
          <p className="text-xs text-red-500 dark:text-red-500 mt-1">Please try again or select different stocks.</p>
        </div>
      )}
    </div>
  );
}

export default Correlation;
