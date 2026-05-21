import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  Database,
  HardDrive,
  LoaderCircle,
  PauseCircle,
  PlayCircle,
  RefreshCw,
  Server,
  TerminalSquare,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { joinUrl } from '../../services/apiBaseUrl';

const STATUS_STYLES = {
  ok: 'bg-emerald-500/10 text-emerald-400 border-emerald-500/20',
  degraded: 'bg-amber-500/10 text-amber-300 border-amber-500/20',
  error: 'bg-red-500/10 text-red-300 border-red-500/20',
  unavailable: 'bg-slate-500/10 text-slate-300 border-slate-500/20',
};

const LOG_LEVEL_STYLES = {
  info: 'text-slate-200',
  warning: 'text-amber-300',
  error: 'text-rose-300',
};

const statusClass = (status) => STATUS_STYLES[status] || 'bg-slate-500/10 text-slate-300 border-slate-500/20';

const formatAge = (value) => {
  if (!value) return 'n/a';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'n/a';
  return date.toLocaleString();
};

const formatBytes = (value) => {
  const numeric = Number(value || 0);
  if (!numeric) return '0 B';
  if (numeric < 1024) return `${numeric} B`;
  if (numeric < 1024 * 1024) return `${(numeric / 1024).toFixed(1)} KB`;
  if (numeric < 1024 * 1024 * 1024) return `${(numeric / (1024 * 1024)).toFixed(1)} MB`;
  return `${(numeric / (1024 * 1024 * 1024)).toFixed(1)} GB`;
};

const levelMatches = (entry, level) => {
  if (!level || level === 'all') return true;
  return String(entry?.level || '').toLowerCase() === level;
};

const textMatches = (entry, search) => {
  const keyword = String(search || '').trim().toLowerCase();
  if (!keyword) return true;
  return [entry?.raw, entry?.message, entry?.logger].some((value) =>
    String(value || '').toLowerCase().includes(keyword)
  );
};

export default function AdminObservabilityPanel({ adminApiBaseUrl, headers, token }) {
  const [health, setHealth] = useState(null);
  const [healthLoading, setHealthLoading] = useState(true);
  const [healthError, setHealthError] = useState('');
  const [streamState, setStreamState] = useState('connecting');
  const [streamError, setStreamError] = useState('');
  const [logs, setLogs] = useState([]);
  const [isPaused, setIsPaused] = useState(false);
  const [autoScroll, setAutoScroll] = useState(true);
  const [levelFilter, setLevelFilter] = useState('all');
  const [searchFilter, setSearchFilter] = useState('');
  const [connectionTick, setConnectionTick] = useState(0);
  const logContainerRef = useRef(null);
  const eventSourceRef = useRef(null);
  const pausedRef = useRef(isPaused);

  useEffect(() => {
    pausedRef.current = isPaused;
  }, [isPaused]);

  const fetchJson = useCallback(async (url) => {
    const response = await fetch(url, {
      credentials: 'include',
      headers,
    });
    if (!response.ok) {
      const text = await response.text();
      throw new Error(text || `HTTP ${response.status}`);
    }
    return response.json();
  }, [headers]);

  const loadHealth = useCallback(async () => {
    setHealthError('');
    try {
      const data = await fetchJson(joinUrl(adminApiBaseUrl, '/v1/admin/system/health'));
      setHealth(data || null);
    } catch (error) {
      setHealthError(error.message || 'Failed to load health data.');
    } finally {
      setHealthLoading(false);
    }
  }, [adminApiBaseUrl, fetchJson]);

  useEffect(() => {
    loadHealth();
    const timer = globalThis.setInterval(loadHealth, 10000);
    return () => globalThis.clearInterval(timer);
  }, [loadHealth]);

  useEffect(() => {
    if (autoScroll && logContainerRef.current) {
      logContainerRef.current.scrollTop = logContainerRef.current.scrollHeight;
    }
  }, [logs, autoScroll]);

  useEffect(() => {
    const streamUrl = new URL(joinUrl(adminApiBaseUrl, '/v1/admin/system/logs/stream'), window.location.origin);
    if (token) {
      streamUrl.searchParams.set('access_token', token);
    }
    streamUrl.searchParams.set('tail', '100');

    setStreamState('connecting');
    setStreamError('');
    setLogs([]);

    const source = new EventSource(streamUrl.toString(), { withCredentials: true });
    eventSourceRef.current = source;

    const appendEntries = (incoming, mode = 'append') => {
      if (pausedRef.current || !incoming?.length) return;
      setLogs((current) => {
        const next = mode === 'replace' ? incoming : [...current, ...incoming];
        return next.slice(-800);
      });
    };

    source.addEventListener('open', () => {
      setStreamState('live');
      setStreamError('');
    });

    source.addEventListener('snapshot', (event) => {
      try {
        const entry = JSON.parse(event.data);
        appendEntries([entry], 'append');
      } catch {
        // ignore malformed SSE payload
      }
    });

    source.addEventListener('log', (event) => {
      try {
        const entry = JSON.parse(event.data);
        appendEntries([entry], 'append');
      } catch {
        // ignore malformed SSE payload
      }
    });

    source.addEventListener('error', (event) => {
      if (event?.data) {
        try {
          const payload = JSON.parse(event.data);
          setStreamError(payload?.message || 'Log stream error.');
        } catch {
          setStreamError('Log stream error.');
        }
      } else {
        setStreamError('Log stream disconnected. Reconnecting...');
      }
      setStreamState('reconnecting');
    });

    return () => {
      source.close();
      eventSourceRef.current = null;
    };
  }, [adminApiBaseUrl, token, connectionTick]);

  const filteredLogs = useMemo(
    () => logs.filter((entry) => levelMatches(entry, levelFilter) && textMatches(entry, searchFilter)),
    [logs, levelFilter, searchFilter]
  );

  const moduleCards = useMemo(() => {
    const modules = health?.modules || {};
    return [
      {
        key: 'api',
        label: 'API',
        icon: Server,
        status: modules.api?.status || 'unavailable',
        rows: [
          ['Uptime', `${Math.round(health?.uptime_seconds || 0)}s`],
          ['Prefixes', (modules.api?.router_prefixes || []).join(', ') || 'n/a'],
        ],
      },
      {
        key: 'database',
        label: 'Database',
        icon: Database,
        status: modules.database?.status || 'unavailable',
        rows: [
          ['Ping', modules.database?.ping_ms ? `${modules.database.ping_ms} ms` : 'n/a'],
          ['Pool used', `${modules.database?.pool?.used ?? 0} / ${modules.database?.pool?.maxconn ?? 'n/a'}`],
          ['Pool idle', String(modules.database?.pool?.idle ?? 0)],
        ],
      },
      {
        key: 'cache',
        label: 'Cache',
        icon: HardDrive,
        status: modules.cache?.status || 'unavailable',
        rows: [
          ['Redis', modules.cache?.redis_connected ? 'connected' : 'offline'],
          ['L1 entries', String(modules.cache?.l1_entries ?? 0)],
          ['Refreshing', String(modules.cache?.refreshing_keys ?? 0)],
        ],
      },
      {
        key: 'queues',
        label: 'Queues',
        icon: Activity,
        status: modules.queues?.status || 'unavailable',
        rows: [
          ['Shared queue', String(modules.queues?.shared_refresh?.queue_size ?? 0)],
          ['Running tasks', String(modules.queues?.pipeline?.running_tasks ?? 0)],
          ['Failed tasks', String(modules.queues?.pipeline?.failed_tasks ?? 0)],
        ],
      },
    ];
  }, [health]);

  return (
    <section className="rounded-[28px] border border-border bg-card/95 p-6 shadow-[0_24px_80px_rgba(0,0,0,0.18)]">
      <div className="flex flex-col gap-4 xl:flex-row xl:items-end xl:justify-between">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.26em] text-muted-foreground">Observability</div>
          <h2 className="mt-2 text-2xl font-bold text-foreground">System Health & Live Logs</h2>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">
            Live module status for API, database, cache, queues, plus a real-time server log stream for fast incident triage.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={loadHealth}
            className="inline-flex items-center gap-2 rounded-xl border border-border bg-background px-4 py-2 text-sm font-semibold text-foreground hover:bg-muted"
          >
            <RefreshCw className="h-4 w-4" />
            Refresh Health
          </button>
          <button
            type="button"
            onClick={() => setConnectionTick((value) => value + 1)}
            className="inline-flex items-center gap-2 rounded-xl border border-border bg-background px-4 py-2 text-sm font-semibold text-foreground hover:bg-muted"
          >
            {streamState === 'live' ? <Wifi className="h-4 w-4" /> : <WifiOff className="h-4 w-4" />}
            Reconnect Logs
          </button>
        </div>
      </div>

      {healthError ? (
        <div className="mt-5 rounded-2xl border border-red-500/20 bg-red-500/5 px-4 py-3 text-sm text-red-300">
          {healthError}
        </div>
      ) : null}
      {streamError ? (
        <div className="mt-4 rounded-2xl border border-amber-500/20 bg-amber-500/5 px-4 py-3 text-sm text-amber-200">
          {streamError}
        </div>
      ) : null}

      <div className="mt-6 grid gap-4 md:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-2xl border border-border bg-background/70 p-4">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Overall</div>
          <div className={`mt-3 inline-flex rounded-full border px-3 py-1 text-xs font-semibold ${statusClass(health?.status || 'unavailable')}`}>
            {health?.status || 'loading'}
          </div>
          <div className="mt-3 text-xs text-muted-foreground">Updated {formatAge(health?.generated_at)}</div>
        </div>
        <div className="rounded-2xl border border-border bg-background/70 p-4">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Live Stream</div>
          <div className={`mt-3 inline-flex rounded-full border px-3 py-1 text-xs font-semibold ${statusClass(streamState === 'live' ? 'ok' : streamState === 'reconnecting' ? 'degraded' : 'unavailable')}`}>
            {streamState}
          </div>
          <div className="mt-3 text-xs text-muted-foreground">Buffered lines {logs.length}</div>
        </div>
        <div className="rounded-2xl border border-border bg-background/70 p-4">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Recent Errors</div>
          <div className="mt-3 text-3xl font-bold text-foreground">{health?.modules?.logs?.recent_levels?.error || 0}</div>
          <div className="mt-1 text-xs text-muted-foreground">Last 200 lines</div>
        </div>
        <div className="rounded-2xl border border-border bg-background/70 p-4">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Log File Size</div>
          <div className="mt-3 text-3xl font-bold text-foreground">{formatBytes(health?.modules?.logs?.size_bytes)}</div>
          <div className="mt-1 text-xs text-muted-foreground">{health?.modules?.logs?.path || 'n/a'}</div>
        </div>
      </div>

      <div className="mt-6 grid gap-4 xl:grid-cols-4">
        {moduleCards.map(({ key, label, icon: Icon, status, rows }) => (
          <div key={key} className="rounded-2xl border border-border bg-background/70 p-4">
            <div className="flex items-center justify-between gap-3">
              <div className="inline-flex items-center gap-2 text-sm font-semibold text-foreground">
                <Icon className="h-4 w-4 text-primary" />
                {label}
              </div>
              <span className={`inline-flex rounded-full border px-2.5 py-1 text-[11px] font-semibold ${statusClass(status)}`}>
                {status}
              </span>
            </div>
            <div className="mt-4 space-y-2 text-sm">
              {rows.map(([left, right]) => (
                <div key={`${key}-${left}`} className="flex items-center justify-between gap-4">
                  <span className="text-muted-foreground">{left}</span>
                  <span className="text-right font-medium text-foreground">{right}</span>
                </div>
              ))}
            </div>
            {key === 'database' && health?.modules?.database?.error ? (
              <div className="mt-4 rounded-xl border border-red-500/20 bg-red-500/5 px-3 py-2 text-xs text-red-300">
                {health.modules.database.error}
              </div>
            ) : null}
          </div>
        ))}
      </div>

      <div className="mt-8 grid gap-5 xl:grid-cols-[320px_minmax(0,1fr)]">
        <div className="rounded-2xl border border-border bg-background/70 p-4">
          <div className="flex items-center gap-2 text-sm font-semibold text-foreground">
            <TerminalSquare className="h-4 w-4 text-primary" />
            Log Controls
          </div>
          <div className="mt-4 space-y-4">
            <div>
              <label className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Severity</label>
              <select
                value={levelFilter}
                onChange={(event) => setLevelFilter(event.target.value)}
                className="mt-2 w-full rounded-xl border border-border bg-card px-3 py-2 text-sm text-foreground"
              >
                <option value="all">All</option>
                <option value="info">Info</option>
                <option value="warning">Warning</option>
                <option value="error">Error</option>
              </select>
            </div>

            <div>
              <label className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Search</label>
              <input
                value={searchFilter}
                onChange={(event) => setSearchFilter(event.target.value)}
                placeholder="endpoint, queue, error..."
                className="mt-2 w-full rounded-xl border border-border bg-card px-3 py-2 text-sm text-foreground placeholder:text-muted-foreground"
              />
            </div>

            <div className="space-y-2 rounded-2xl border border-border bg-card p-3 text-sm">
              <button
                type="button"
                onClick={() => setIsPaused((value) => !value)}
                className="flex w-full items-center justify-between rounded-xl px-3 py-2 hover:bg-muted"
              >
                <span className="inline-flex items-center gap-2 text-foreground">
                  {isPaused ? <PauseCircle className="h-4 w-4 text-amber-300" /> : <PlayCircle className="h-4 w-4 text-emerald-400" />}
                  Stream
                </span>
                <span className="text-muted-foreground">{isPaused ? 'paused' : 'live'}</span>
              </button>
              <button
                type="button"
                onClick={() => setAutoScroll((value) => !value)}
                className="flex w-full items-center justify-between rounded-xl px-3 py-2 hover:bg-muted"
              >
                <span className="inline-flex items-center gap-2 text-foreground">
                  {autoScroll ? <Wifi className="h-4 w-4 text-blue-300" /> : <WifiOff className="h-4 w-4 text-slate-400" />}
                  Auto-scroll
                </span>
                <span className="text-muted-foreground">{autoScroll ? 'on' : 'off'}</span>
              </button>
            </div>

            <div className="rounded-2xl border border-border bg-card p-3 text-xs text-muted-foreground">
              <div>Visible lines: <span className="font-semibold text-foreground">{filteredLogs.length}</span></div>
              <div className="mt-1">Updated: <span className="font-semibold text-foreground">{formatAge(health?.generated_at)}</span></div>
              <div className="mt-1">Modified: <span className="font-semibold text-foreground">{formatAge(health?.modules?.logs?.modified_at)}</span></div>
            </div>
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-[#07111e] shadow-inner">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-white/10 px-5 py-4">
            <div>
              <div className="text-sm font-semibold text-white">Live Server Log</div>
              <div className="mt-1 text-xs text-slate-400">SSE-backed log tail from backend `api_logs.log`.</div>
            </div>
            <div className="flex items-center gap-2">
              <span className={`inline-flex rounded-full border px-2.5 py-1 text-[11px] font-semibold ${statusClass(streamState === 'live' ? 'ok' : streamState === 'reconnecting' ? 'degraded' : 'unavailable')}`}>
                {streamState}
              </span>
              {healthLoading ? <LoaderCircle className="h-4 w-4 animate-spin text-slate-300" /> : null}
            </div>
          </div>

          <div ref={logContainerRef} className="max-h-[620px] overflow-auto px-5 py-4 font-mono text-[12px] leading-6">
            {!filteredLogs.length ? (
              <div className="rounded-2xl border border-dashed border-white/10 bg-white/5 px-4 py-6 text-sm text-slate-400">
                No log lines match the current filters.
              </div>
            ) : (
              filteredLogs.map((entry, index) => (
                <div key={`${entry.id}-${index}-${entry.raw}`} className="grid grid-cols-[150px_90px_minmax(0,1fr)] gap-3 border-b border-white/5 py-1.5">
                  <div className="truncate text-slate-500">{entry.timestamp || 'live'}</div>
                  <div className={`uppercase ${LOG_LEVEL_STYLES[entry.level] || LOG_LEVEL_STYLES.info}`}>{entry.level}</div>
                  <div className={`${LOG_LEVEL_STYLES[entry.level] || LOG_LEVEL_STYLES.info}`}>
                    {entry.logger && entry.logger !== 'unknown' ? <span className="mr-2 text-slate-500">[{entry.logger}]</span> : null}
                    {entry.message || entry.raw}
                  </div>
                </div>
              ))
            )}
          </div>

          {health?.modules?.queues?.message_workers?.length ? (
            <div className="border-t border-white/10 px-5 py-4">
              <div className="mb-3 flex items-center gap-2 text-sm font-semibold text-white">
                <AlertTriangle className="h-4 w-4 text-amber-300" />
                Worker Overview
              </div>
              <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">
                {health.modules.queues.message_workers.map((worker) => (
                  <div key={worker.task_type} className="rounded-2xl border border-white/10 bg-white/5 p-3 text-sm">
                    <div className="font-semibold text-white">{worker.task_type}</div>
                    <div className="mt-2 text-slate-400">workers {worker.workers_running} / {worker.workers_configured}</div>
                    <div className="mt-1 text-slate-400">poll {worker.poll_seconds}s</div>
                    <div className="mt-1 text-slate-400">batch {worker.batch_size}</div>
                  </div>
                ))}
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}
