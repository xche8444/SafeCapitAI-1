import React from 'react';

const cellClass = (value) => {
  const numeric = Number(value || 0);
  if (numeric >= 0.7) return 'bg-rose-500/30 text-rose-100';
  if (numeric >= 0.35) return 'bg-amber-500/25 text-amber-100';
  if (numeric >= 0.05) return 'bg-sky-500/20 text-sky-100';
  if (numeric <= -0.35) return 'bg-emerald-500/25 text-emerald-100';
  return 'bg-muted/50 text-muted-foreground';
};

export default function PortfolioCorrelationMatrix({ matrix }) {
  const symbols = matrix?.symbols || [];
  const rows = matrix?.rows || [];

  if (!symbols.length) {
    return (
      <div className="rounded-3xl border border-dashed border-border bg-card/60 p-6 text-sm text-muted-foreground">
        Correlation heatmap needs at least two risky assets with enough daily history.
      </div>
    );
  }

  return (
    <div className="overflow-auto rounded-3xl border border-border bg-card/80 p-5">
      <div className="mb-4">
        <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Correlation Matrix</div>
        <div className="mt-1 text-lg font-semibold text-foreground">Daily return clustering</div>
      </div>

      <div className="min-w-[520px]">
        <div
          className="grid gap-2"
          style={{ gridTemplateColumns: `120px repeat(${symbols.length}, minmax(64px, 1fr))` }}
        >
          <div />
          {symbols.map((symbol) => (
            <div key={`head-${symbol}`} className="px-2 text-center text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">
              {symbol}
            </div>
          ))}

          {rows.map((row) => (
            <React.Fragment key={row.symbol}>
              <div className="flex items-center text-xs font-semibold uppercase tracking-[0.14em] text-muted-foreground">
                {row.symbol}
              </div>
              {row.values.map((value, index) => (
                <div
                  key={`${row.symbol}-${symbols[index]}`}
                  className={`flex h-14 items-center justify-center rounded-2xl text-sm font-semibold ${cellClass(value)}`}
                >
                  {Number(value).toFixed(2)}
                </div>
              ))}
            </React.Fragment>
          ))}
        </div>
      </div>
    </div>
  );
}
