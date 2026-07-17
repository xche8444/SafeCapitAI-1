import React, { useEffect, useMemo, useState } from 'react';
import {
  Activity,
  ArrowUpRight,
  Building2,
  ChevronDown,
  Crown,
  LockKeyhole,
  Plus,
  MessageCircle,
  Newspaper,
  Sparkles,
} from 'lucide-react';
import NewsSection from '../components/NewsSection';
import SocialSection from '../components/SocialSection';
import GovernmentSummaryWidget from '../components/GovernmentSummaryWidget';
import DashboardTradeChartSingle from '../components/DashboardTradeChartSingle';
import DashboardTradeComparison from '../components/DashboardTradeComparison';
import GeneralSentimentOverview from '../components/GeneralSentimentOverview';
import SocialSentimentOverview from '../components/SocialSentimentOverview';
import PreferenceTable from '../components/PreferenceTable';
import MarketSummary from '../components/MarketSummary';
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from '../components/ui/sheet';
import { useAuth } from '../context/AuthContext';
import { apiService } from '../services/api';
import paymentService from '../services/paymentService';

const ASSETS = [
  { ticker: 'BTC', name: 'Bitcoin', category: 'crypto' },
  { ticker: 'ETH', name: 'Ethereum', category: 'crypto' },
  { ticker: 'AAPL', name: 'Apple', category: 'stock' },
  { ticker: 'EUR/USD', name: 'Euro / US Dollar', category: 'forex' },
];

const CHANNELS = [
  { key: 'news', label: 'News', description: 'Verified market coverage', Icon: Newspaper },
  { key: 'social', label: 'Social', description: 'What communities are discussing', Icon: MessageCircle },
  { key: 'government', label: 'Government', description: 'Policy and macro signals', Icon: Building2 },
];

function IntelligenceContent({ channel, asset }) {
  if (channel === 'news') {
    return (
      <NewsSection
        coin={{ symbol: asset.ticker, name: asset.name, category: asset.category }}
        preferredCoins={[asset.ticker]}
        isStock={asset.category === 'stock'}
        isForex={asset.category === 'forex'}
      />
    );
  }

  if (channel === 'social') {
    return (
      <SocialSection
        coin={{ symbol: asset.ticker, name: asset.name, category: asset.category }}
        preferredCoins={[asset.ticker]}
        selectedAsset={asset}
      />
    );
  }

  return <GovernmentSummaryWidget />;
}

function IntelligencePanel({ channel, asset, compact = false }) {
  const meta = CHANNELS.find((item) => item.key === channel);
  const Icon = meta.Icon;

  return (
    <section className="flex min-h-0 flex-col overflow-hidden rounded-2xl border border-border/70 bg-card/80 shadow-[0_18px_50px_-35px_rgba(15,23,42,0.55)] backdrop-blur">
      <header className="flex items-start justify-between gap-4 border-b border-border/60 px-5 py-4">
        <div className="flex min-w-0 items-center gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-foreground text-background">
            <Icon className="h-4 w-4" />
          </span>
          <div className="min-w-0">
            <h2 className="truncate p-0 text-base font-semibold tracking-tight">{meta.label}</h2>
            <p className="mt-0 truncate text-xs leading-5 text-muted-foreground">{meta.description}</p>
          </div>
        </div>
        <span className="mt-1 h-2 w-2 shrink-0 rounded-full bg-emerald-500 shadow-[0_0_0_4px_rgba(16,185,129,0.12)]" />
      </header>
      <div className={`${compact ? 'h-[610px]' : 'h-[660px]'} overflow-y-auto p-4`}>
        <IntelligenceContent channel={channel} asset={asset} />
      </div>
    </section>
  );
}

function FreeMarketBrief({ asset }) {
  const [summary, setSummary] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    setLoading(true);
    apiService.getMarketSummaryWithIndicators(asset.ticker, asset.category, 12)
      .then((response) => {
        if (active) setSummary(response?.success ? response : null);
      })
      .catch(() => {
        if (active) setSummary(null);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [asset]);

  if (loading) {
    return <div className="py-5 text-sm text-muted-foreground">Loading market snapshot…</div>;
  }

  if (!summary) {
    return <div className="py-5 text-sm text-muted-foreground">A basic market snapshot is not available for this asset yet.</div>;
  }

  const change = Number(summary.change_24h_percent || 0);
  return (
    <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <div className="text-3xl font-semibold tracking-tight">
          ${Number(summary.current_price || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}
        </div>
        <div className={`mt-1 text-sm font-medium ${change >= 0 ? 'text-emerald-500' : 'text-red-500'}`}>
          {change >= 0 ? '+' : ''}{change.toFixed(2)}% today
        </div>
      </div>
      <div className="flex gap-6 text-sm">
        <div><span className="block text-xs text-muted-foreground">24h high</span><span className="font-medium">${Number(summary.high_24h || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}</span></div>
        <div><span className="block text-xs text-muted-foreground">24h low</span><span className="font-medium">${Number(summary.low_24h || 0).toLocaleString(undefined, { maximumFractionDigits: 2 })}</span></div>
      </div>
    </div>
  );
}

function ProAnalytics({ asset, watchlistAssets }) {
  const [tickerData, setTickerData] = useState([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    let active = true;
    const end = new Date();
    const start = new Date();
    start.setMonth(end.getMonth() - 1);
    const market = asset.category === 'stock' ? 'stocks' : asset.category;

    setLoading(true);
    apiService.makeRequest(
      `/historical/ticker?ticker=${encodeURIComponent(asset.ticker)}&start_date=${start.toISOString().slice(0, 10)}&end_date=${end.toISOString().slice(0, 10)}&market=${market}`,
      { method: 'GET' },
      '/api'
    ).then((response) => {
      if (!active) return;
      const rows = Array.isArray(response?.data) ? response.data : [];
      setTickerData(rows.map((item) => ({
        date: new Date(item.timestamp).toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
        timestamp: item.timestamp,
        price: Number(item.close),
        open: Number(item.open),
        high: Number(item.high),
        low: Number(item.low),
        volume: Number(item.volume || 0),
      })));
    }).catch(() => {
      if (active) setTickerData([]);
    }).finally(() => {
      if (active) setLoading(false);
    });

    return () => { active = false; };
  }, [asset]);

  const comparisonAssets = useMemo(
    () => watchlistAssets.filter((item) => item.category === asset.category),
    [asset.category, watchlistAssets]
  );
  const comparisonGroups = useMemo(() => comparisonAssets.length > 0
    ? [{
        category: asset.category,
        tickers: comparisonAssets.map((item) => item.ticker),
        isCrypto: asset.category === 'crypto',
        isForex: asset.category === 'forex',
      }]
    : [], [asset.category, comparisonAssets]);

  return (
    <section className="mt-8 border-t border-border/60 pt-8">
      <div className="mb-5 flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <div className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.18em] text-amber-500">
            <Crown className="h-3.5 w-3.5" /> Pro workspace
          </div>
          <h2 className="p-0 text-2xl font-semibold tracking-tight">Deeper market context</h2>
          <p className="mt-2 text-sm text-muted-foreground">Price action and cross-source signals for {asset.name}.</p>
        </div>
        <span className="inline-flex w-fit items-center gap-2 rounded-full border border-amber-500/25 bg-amber-500/10 px-3 py-1.5 text-xs font-semibold text-amber-500">
          <Activity className="h-3.5 w-3.5" /> Live analytics
        </span>
      </div>

      <div className="rounded-2xl border border-border/70 bg-card/80 p-5 shadow-[0_18px_50px_-35px_rgba(15,23,42,0.55)]">
        <div className="mb-4">
          <h3 className="text-base font-semibold">{asset.name} price &amp; volume</h3>
          <p className="mt-1 text-xs text-muted-foreground">One-month market history</p>
        </div>
        {loading ? (
          <div className="flex h-[360px] items-center justify-center text-sm text-muted-foreground">Loading market history…</div>
        ) : tickerData.length > 0 ? (
          <DashboardTradeChartSingle tickerData={tickerData} height={400} />
        ) : (
          <div className="flex h-[260px] flex-col items-center justify-center rounded-xl bg-muted/25 px-6 text-center">
            <p className="mt-0 text-sm font-medium">Market history unavailable</p>
            <p className="mt-1 max-w-md text-xs leading-5 text-muted-foreground">The configured data provider did not return price history for this asset. Try another watchlist asset.</p>
          </div>
        )}
      </div>

      <div className="mt-5 grid grid-cols-1 gap-5 xl:grid-cols-2">
        <GeneralSentimentOverview market={asset.category} windowHours={24} />
        <SocialSentimentOverview windowHours={24} />
      </div>

      <div className="mt-5">
        {comparisonAssets.length > 1 ? (
          <DashboardTradeComparison assetGroups={comparisonGroups} preferenceAssets={comparisonAssets} />
        ) : (
          <div className="flex h-[220px] flex-col items-center justify-center rounded-2xl border border-border/70 bg-card/70 px-6 text-center">
            <p className="mt-0 text-sm font-medium">Add another {asset.category} asset to compare</p>
            <p className="mt-1 text-xs text-muted-foreground">Use Manage watchlist above to build a same-market comparison.</p>
          </div>
        )}
      </div>

    </section>
  );
}

export default function DashboardRedesign() {
  const { user, loading: authLoading } = useAuth();
  const [selectedTicker, setSelectedTicker] = useState(ASSETS[0].ticker);
  const [watchlistAssets, setWatchlistAssets] = useState(ASSETS);
  const [activeChannel, setActiveChannel] = useState('news');
  const [subscriptionTier, setSubscriptionTier] = useState('free');
  const [isDesktop, setIsDesktop] = useState(() =>
    typeof window === 'undefined' ? true : window.matchMedia('(min-width: 1024px)').matches
  );

  useEffect(() => {
    const media = window.matchMedia('(min-width: 1024px)');
    const handleChange = (event) => setIsDesktop(event.matches);
    setIsDesktop(media.matches);
    media.addEventListener('change', handleChange);
    return () => media.removeEventListener('change', handleChange);
  }, []);

  useEffect(() => {
    let active = true;
    const workspaceUsername = user?.username || 'guest';
    apiService.getUserPreferenceAssets(workspaceUsername)
      .then((response) => {
        if (!active || !Array.isArray(response?.assets) || response.assets.length === 0) return;
        setWatchlistAssets(response.assets);
        setSelectedTicker((current) => (
          response.assets.some((asset) => asset.ticker === current) ? current : response.assets[0].ticker
        ));
      })
      .catch(() => {});
    return () => { active = false; };
  }, [user?.username]);

  useEffect(() => {
    let active = true;
    if (!user?.username) {
      setSubscriptionTier('free');
      return () => { active = false; };
    }

    paymentService.getUserSubscription(user.username)
      .then((response) => {
        if (!active) return;
        setSubscriptionTier(response?.plan_tier || response?.tier || 'free');
      })
      .catch(() => {
        if (active) setSubscriptionTier('free');
      });

    return () => { active = false; };
  }, [user?.username]);

  const isDevProPreview = import.meta.env.DEV
    && new URLSearchParams(window.location.search).get('preview') === 'pro';
  const isPro = isDevProPreview || ['premium', 'enterprise'].includes(String(subscriptionTier).toLowerCase());

  const selectedAsset = useMemo(
    () => watchlistAssets.find((asset) => asset.ticker === selectedTicker) || watchlistAssets[0] || ASSETS[0],
    [selectedTicker, watchlistAssets]
  );

  const handleWatchlistChange = (nextAssets = []) => {
    setWatchlistAssets(nextAssets);
    if (nextAssets.length > 0 && !nextAssets.some((asset) => asset.ticker === selectedTicker)) {
      setSelectedTicker(nextAssets[0].ticker);
    }
  };

  return (
    <div className="relative isolate min-h-[calc(100vh-8rem)] overflow-hidden rounded-[2rem] bg-background">
      <div className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-80 bg-[radial-gradient(circle_at_20%_0%,rgba(59,130,246,0.13),transparent_38%),radial-gradient(circle_at_85%_10%,rgba(16,185,129,0.10),transparent_34%)]" />

      <div className="mx-auto max-w-[1680px] px-2 pb-12 pt-3 sm:px-4 lg:px-6">
        <header className="mb-7 flex flex-col justify-between gap-5 border-b border-border/60 pb-7 md:flex-row md:items-end">
          <div className="max-w-2xl">
            <div className="mb-3 flex items-center gap-2 text-xs font-semibold uppercase tracking-[0.2em] text-muted-foreground">
              <Sparkles className="h-3.5 w-3.5" />
              Market intelligence
              {isPro && (
                <span className="ml-1 inline-flex items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 tracking-normal text-amber-500">
                  <Crown className="h-3 w-3" /> Pro
                </span>
              )}
            </div>
            <h1 className="text-3xl font-semibold tracking-[-0.04em] sm:text-4xl">See what is moving the market.</h1>
            <p className="mt-3 max-w-xl text-sm leading-6 text-muted-foreground sm:text-base">
              One focused view of the stories, conversations and policy signals that matter now.
            </p>
          </div>

          <div className="hidden items-center gap-2 text-xs text-muted-foreground md:flex">
            Live workspace <ChevronDown className="h-3.5 w-3.5" />
          </div>
        </header>

        <section className="mb-4 border-b border-border/60 pb-4">
          <div className="mb-3 flex items-center justify-between gap-4">
            <div>
              <p className="mt-0 text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Your watchlist</p>
              <p className="mt-1 text-xs text-muted-foreground">Choose an asset to update every signal.</p>
            </div>
            <Sheet>
              <SheetTrigger asChild>
                <button type="button" className="inline-flex h-9 items-center gap-2 rounded-lg border border-border bg-background px-3 text-xs font-medium transition hover:bg-muted">
                  <Plus className="h-3.5 w-3.5" /> Manage
                </button>
              </SheetTrigger>
              <SheetContent side="right" className="w-[92vw] sm:max-w-lg">
                <SheetHeader className="mb-5">
                  <SheetTitle>Manage watchlist</SheetTitle>
                  <SheetDescription>Search, add or remove assets from your intelligence workspace.</SheetDescription>
                </SheetHeader>
                <PreferenceTable
                  selectedAsset={selectedAsset}
                  onAssetSelect={(asset) => asset?.ticker && setSelectedTicker(asset.ticker)}
                  assetsOverride={watchlistAssets}
                  onAssetsChange={handleWatchlistChange}
                  allowManage
                  openOnHover={false}
                  maxAssets={isPro ? null : 3}
                />
              </SheetContent>
            </Sheet>
          </div>
          <div className="flex gap-2 overflow-x-auto pb-1">
            {watchlistAssets.slice(0, 8).map((asset) => {
              const selected = asset.ticker === selectedAsset.ticker;
              return (
                <button
                  key={`${asset.category}:${asset.ticker}`}
                  type="button"
                  onClick={() => setSelectedTicker(asset.ticker)}
                  className={`shrink-0 rounded-xl border px-3.5 py-2 text-left transition ${selected
                    ? 'border-foreground bg-foreground text-background shadow-sm'
                    : 'border-border bg-background hover:border-foreground/30 hover:bg-muted/50'
                  }`}
                >
                  <span className="block text-sm font-semibold">{asset.ticker}</span>
                  <span className={`block max-w-28 truncate text-[10px] ${selected ? 'text-background/65' : 'text-muted-foreground'}`}>{asset.name}</span>
                </button>
              );
            })}
          </div>
        </section>

        <section className={`mb-5 rounded-2xl border border-border/60 bg-card/55 px-5 py-4 ${isPro ? '' : 'flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between'}`}>
          <div className={`shrink-0 ${isPro ? 'mb-4 border-b border-border/60 pb-4' : ''}`}>
            <p className="mt-0 text-xs font-semibold uppercase tracking-[0.16em] text-muted-foreground">Market brief</p>
            <h2 className="mt-1 p-0 text-base font-semibold">{selectedAsset.name} at a glance</h2>
          </div>
          <div className={`min-w-0 flex-1 ${isPro ? '' : 'lg:max-w-3xl'}`}>
            {isPro ? <MarketSummary selectedAsset={selectedAsset} /> : <FreeMarketBrief asset={selectedAsset} />}
          </div>
        </section>

        {!isDesktop && (
          <div className="mb-4 grid grid-cols-3 rounded-xl border border-border bg-muted/40 p-1" role="tablist">
            {CHANNELS.map(({ key, label, Icon }) => (
              <button
                key={key}
                type="button"
                role="tab"
                aria-selected={activeChannel === key}
                onClick={() => setActiveChannel(key)}
                className={`flex items-center justify-center gap-2 rounded-lg px-2 py-2.5 text-xs font-medium transition sm:text-sm ${
                  activeChannel === key
                    ? 'bg-background text-foreground shadow-sm'
                    : 'text-muted-foreground hover:text-foreground'
                }`}
              >
                {React.createElement(Icon, { className: 'h-3.5 w-3.5' })}
                {label}
              </button>
            ))}
          </div>
        )}

        {isDesktop ? (
          <div className="grid grid-cols-3 gap-4 xl:gap-5">
            {CHANNELS.map(({ key }) => (
              <IntelligencePanel key={key} channel={key} asset={selectedAsset} />
            ))}
          </div>
        ) : (
          <IntelligencePanel channel={activeChannel} asset={selectedAsset} compact />
        )}

        {isPro ? (
          <ProAnalytics asset={selectedAsset} watchlistAssets={watchlistAssets} />
        ) : (
        <aside className="mt-5 flex flex-col justify-between gap-4 rounded-2xl border border-border/60 bg-muted/25 px-5 py-4 sm:flex-row sm:items-center">
          <div className="flex items-center gap-3">
            <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl border border-border bg-background">
              <LockKeyhole className="h-4 w-4 text-muted-foreground" />
            </span>
            <div>
              <p className="mt-0 text-sm font-medium">Advanced intelligence</p>
              <p className="mt-0 text-xs leading-5 text-muted-foreground">Forecasts, correlations and deeper signal analysis are available with Pro.</p>
            </div>
          </div>
          <a href="/pricing" className="inline-flex shrink-0 items-center gap-2 text-sm font-medium hover:opacity-70">
            Explore Pro <ArrowUpRight className="h-4 w-4" />
          </a>
        </aside>
        )}

        {!authLoading && !user && !isPro && (
          <p className="mt-3 text-center text-xs text-muted-foreground">
            Already a Pro member? <a href="/login" className="font-medium text-foreground hover:underline">Sign in to unlock your workspace.</a>
          </p>
        )}
      </div>
    </div>
  );
}
