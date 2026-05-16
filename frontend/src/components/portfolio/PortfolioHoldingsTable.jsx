import React, { useMemo, useState } from 'react';
import { ChevronDown, ChevronUp, MessageSquareText } from 'lucide-react';
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from '../ui/table';

const badgeClass = {
  LOW: 'border-emerald-500/25 bg-emerald-500/10 text-emerald-200',
  MEDIUM: 'border-amber-500/25 bg-amber-500/10 text-amber-200',
  HIGH: 'border-rose-500/25 bg-rose-500/10 text-rose-200',
};

const formatPct = (value) => {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return 'N/A';
  const numeric = Number(value);
  return `${numeric >= 0 ? '+' : ''}${numeric.toFixed(1)}%`;
};

const filters = ['all', 'Crypto', 'Stocks', 'Futures', 'Forex', 'Cash'];

export default function PortfolioHoldingsTable({ rows = [] }) {
  const [activeFilter, setActiveFilter] = useState('all');
  const [expandedSymbol, setExpandedSymbol] = useState(null);

  const filteredRows = useMemo(() => {
    if (activeFilter === 'all') return rows;
    return rows.filter((row) => row.asset_class === activeFilter);
  }, [activeFilter, rows]);

  return (
    <div className="rounded-3xl border border-border bg-card/80">
      <div className="flex flex-col gap-3 border-b border-border px-5 py-4">
        <div className="flex items-center justify-between gap-3">
          <div>
            <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Holdings</div>
            <div className="mt-1 text-lg font-semibold text-foreground">Position-level risk context</div>
          </div>
          <div className="flex flex-wrap gap-2">
            {filters.map((filter) => (
              <button
                key={filter}
                type="button"
                onClick={() => setActiveFilter(filter)}
                className={`rounded-full px-3 py-1.5 text-xs font-semibold transition ${
                  activeFilter === filter ? 'bg-primary text-primary-foreground' : 'bg-muted text-muted-foreground hover:bg-muted/80'
                }`}
              >
                {filter === 'all' ? 'All' : filter}
              </button>
            ))}
          </div>
        </div>
      </div>

      <Table className="min-w-[880px]">
        <TableHeader>
          <TableRow>
            <TableHead>Asset</TableHead>
            <TableHead>Class</TableHead>
            <TableHead>Allocation</TableHead>
            <TableHead>Risk</TableHead>
            <TableHead>1M Return</TableHead>
            <TableHead>Volatility</TableHead>
            <TableHead>Risk Group</TableHead>
            <TableHead>Events</TableHead>
            <TableHead>Notes</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {filteredRows.map((row) => {
            const expanded = expandedSymbol === row.symbol;
            const eventCount = row.message_indicator?.total || 0;
            return (
              <React.Fragment key={row.symbol}>
                <TableRow
                  className="cursor-pointer"
                  onClick={() => setExpandedSymbol(expanded ? null : row.symbol)}
                >
                  <TableCell>
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold text-foreground">{row.asset}</div>
                        <div className="mt-1 font-mono text-xs text-muted-foreground">{row.display_ticker || row.symbol}</div>
                      </div>
                      {expanded ? <ChevronUp className="mt-1 h-4 w-4 text-muted-foreground" /> : <ChevronDown className="mt-1 h-4 w-4 text-muted-foreground" />}
                    </div>
                  </TableCell>
                  <TableCell>{row.asset_class}</TableCell>
                  <TableCell>{row.allocation_pct.toFixed(1)}%</TableCell>
                  <TableCell>
                    <span className={`inline-flex rounded-full border px-2.5 py-1 text-xs font-semibold ${badgeClass[row.risk_badge] || badgeClass.MEDIUM}`}>
                      {row.risk_badge}
                    </span>
                  </TableCell>
                  <TableCell className={Number(row.one_month_return_pct || 0) >= 0 ? 'text-emerald-300' : 'text-rose-300'}>
                    {formatPct(row.one_month_return_pct)}
                  </TableCell>
                  <TableCell>{formatPct(row.volatility_pct)}</TableCell>
                  <TableCell>{row.risk_group}</TableCell>
                  <TableCell>
                    <div className="inline-flex items-center gap-2 rounded-full bg-muted px-2.5 py-1 text-xs font-semibold text-muted-foreground">
                      <MessageSquareText className="h-3.5 w-3.5" />
                      {eventCount}
                    </div>
                  </TableCell>
                  <TableCell className="text-muted-foreground">{row.notes}</TableCell>
                </TableRow>

                {expanded ? (
                  <TableRow className="bg-muted/20 hover:bg-muted/20">
                    <TableCell colSpan={9}>
                      <div className="grid gap-4 lg:grid-cols-3">
                        <div className="rounded-2xl border border-border bg-background/80 p-4">
                          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Why This Risk Badge</div>
                          <p className="mt-3 text-sm leading-6 text-muted-foreground">{row.details?.why_risky || 'No extra explanation available.'}</p>
                        </div>

                        <div className="rounded-2xl border border-border bg-background/80 p-4">
                          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Top Correlations</div>
                          <div className="mt-3 space-y-2">
                            {(row.details?.top_correlations || []).map((item) => (
                              <div key={`${row.symbol}-${item.symbol}`} className="flex items-center justify-between rounded-xl bg-card/70 px-3 py-2 text-sm">
                                <span className="font-semibold text-foreground">{item.symbol}</span>
                                <span className="text-muted-foreground">{item.correlation.toFixed(2)}</span>
                              </div>
                            ))}
                            {!row.details?.top_correlations?.length ? (
                              <div className="text-sm text-muted-foreground">Correlation peers are unavailable for this holding.</div>
                            ) : null}
                          </div>
                        </div>

                        <div className="rounded-2xl border border-border bg-background/80 p-4">
                          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Recent Message Context</div>
                          <div className="mt-3 space-y-3">
                            {(row.details?.recent_messages || []).map((item, index) => (
                              <div key={`${row.symbol}-${index}`} className="rounded-xl bg-card/70 px-3 py-3">
                                <div className="flex items-center justify-between gap-2 text-[11px] font-semibold uppercase tracking-[0.16em] text-muted-foreground">
                                  <span>{item.module}</span>
                                  <span>{item.source}</span>
                                </div>
                                <div className="mt-2 text-sm text-foreground">{item.title}</div>
                              </div>
                            ))}
                            {!row.details?.recent_messages?.length ? (
                              <div className="text-sm text-muted-foreground">No nearby saved message context is available for this holding.</div>
                            ) : null}
                          </div>
                        </div>
                      </div>
                    </TableCell>
                  </TableRow>
                ) : null}
              </React.Fragment>
            );
          })}
        </TableBody>
      </Table>
    </div>
  );
}
