import React from 'react';

export default function PortfolioPageSkeleton() {
  return (
    <div className="space-y-6" data-testid="portfolio-page-skeleton">
      <div className="h-28 animate-pulse rounded-3xl border border-border bg-card/70" />
      <div className="grid gap-6 xl:grid-cols-[360px_minmax(0,1fr)]">
        <div className="space-y-6">
          <div className="h-56 animate-pulse rounded-3xl border border-border bg-card/70" />
          <div className="h-56 animate-pulse rounded-3xl border border-border bg-card/70" />
          <div className="h-[28rem] animate-pulse rounded-3xl border border-border bg-card/70" />
        </div>
        <div className="space-y-6">
          <div className="grid gap-4 lg:grid-cols-4">
            {[0, 1, 2, 3].map((item) => (
              <div key={item} className="h-28 animate-pulse rounded-3xl border border-border bg-card/70" />
            ))}
          </div>
          <div className="h-72 animate-pulse rounded-3xl border border-border bg-card/70" />
          <div className="h-[34rem] animate-pulse rounded-3xl border border-border bg-card/70" />
        </div>
      </div>
    </div>
  );
}
