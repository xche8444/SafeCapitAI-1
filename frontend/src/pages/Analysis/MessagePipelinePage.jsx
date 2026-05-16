import React, { useCallback, useEffect, useState } from 'react';
import { Activity, AlertTriangle, Clock3, LoaderCircle } from 'lucide-react';
import { messageIntelligenceService } from '../../services/messageIntelligenceService';

const pillClass = (status) => {
  if (status === 'running' || status === 'complete') return 'bg-green-500/10 text-green-400';
  if (status === 'ready') return 'bg-blue-500/10 text-blue-300';
  if (status === 'scheduled') return 'bg-slate-500/10 text-slate-300';
  if (status === 'stale_backlog') return 'bg-amber-500/10 text-amber-300';
  if (status === 'queued' || status === 'pending') return 'bg-blue-500/10 text-blue-300';
  if (status === 'failed' || status === 'unavailable') return 'bg-red-500/10 text-red-300';
  if (status === 'insufficient_history') return 'bg-amber-500/10 text-amber-300';
  return 'bg-muted text-muted-foreground';
};

const formatAge = (seconds) => {
  if (seconds === null || seconds === undefined) return 'n/a';
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m`;
  return `${Math.floor(seconds / 3600)}h`;
};

export default function MessagePipelinePage() {
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [pipeline, setPipeline] = useState(null);

  const loadPipeline = useCallback(async () => {
    setError(null);
    try {
      const response = await messageIntelligenceService.getNewsPipelineStatus({ limit: 40 });
      setPipeline(response || null);
    } catch (loadError) {
      setError(loadError.message || 'Failed to load pipeline status.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPipeline();
    const timer = globalThis.setInterval(loadPipeline, 5000);
    return () => globalThis.clearInterval(timer);
  }, [loadPipeline]);

  if (loading && !pipeline) {
    return <div className="mx-auto max-w-[1500px] py-10"><div className="rounded-2xl border border-border bg-card p-8 text-sm text-muted-foreground"><LoaderCircle className="mr-2 inline h-4 w-4 animate-spin text-primary" />Loading pipeline status...</div></div>;
  }

  return (
    <div className="mx-auto max-w-[1500px] py-10">
      <div className="mb-6 flex flex-col gap-3 md:flex-row md:items-end md:justify-between">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.24em] text-muted-foreground">Analysis</div>
          <h1 className="mt-2 text-3xl font-bold text-foreground">Message Pipeline Status</h1>
          <p className="mt-2 max-w-3xl text-sm leading-6 text-muted-foreground">Live view of active jobs, ready queue, and older backlog so the pipeline is easier to read at a glance.</p>
        </div>
        <button type="button" onClick={loadPipeline} className="inline-flex items-center gap-2 rounded-xl border border-border bg-card px-4 py-2.5 text-sm font-semibold text-foreground hover:bg-muted"><Activity className="h-4 w-4" />Refresh Status</button>
      </div>

      {error ? <div className="mb-5 rounded-2xl border border-red-500/20 bg-red-500/5 p-4 text-sm text-red-300">{error}</div> : null}

      <div className="mb-5 grid gap-4 md:grid-cols-4">
        <div className="rounded-2xl border border-border bg-card p-5"><div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Running Now</div><div className="mt-2 text-3xl font-bold text-foreground">{pipeline?.summary?.running_tasks || 0}</div></div>
        <div className="rounded-2xl border border-border bg-card p-5"><div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Ready Queue</div><div className="mt-2 text-3xl font-bold text-foreground">{pipeline?.summary?.ready_queue_tasks || 0}</div><div className="mt-1 text-xs text-muted-foreground">Refresh jobs ready: {pipeline?.summary?.ready_refresh_tasks || 0}</div></div>
        <div className="rounded-2xl border border-border bg-card p-5"><div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Older Backlog</div><div className="mt-2 text-3xl font-bold text-foreground">{pipeline?.summary?.stale_backlog_tasks || 0}</div><div className="mt-1 text-xs text-muted-foreground">Price-label backlog: {pipeline?.summary?.ready_price_response_tasks || 0}</div></div>
        <div className="rounded-2xl border border-border bg-card p-5"><div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground">Assets Waiting</div><div className="mt-2 text-3xl font-bold text-foreground">{pipeline?.summary?.assets_with_pending_work || 0}</div><div className="mt-1 text-xs text-muted-foreground">Failed tasks: {pipeline?.summary?.failed_tasks || 0}</div></div>
      </div>

      <div className="mb-5 rounded-2xl border border-border bg-card px-5 py-4 text-sm text-muted-foreground">
        <div className="font-semibold text-foreground">How to read this</div>
        <div className="mt-1">Running and Ready show live work. Older Backlog highlights stale queued work, which is usually historical price-label cleanup and does not mean the page itself is stuck.</div>
        <div className="mt-3 flex flex-wrap gap-2">
          {Object.entries(pipeline?.modules || {}).map(([module, info]) => (
            <span key={module} className="rounded-full bg-background px-3 py-1.5 text-xs font-semibold text-foreground">
              {module}: {info.tasks || 0} tasks / {info.pending_assets || 0} assets
            </span>
          ))}
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[1.1fr_1fr]">
        <div className="rounded-2xl border border-border bg-card">
          <div className="border-b border-border px-5 py-4 text-sm font-semibold text-foreground">Queue</div>
          <div className="max-h-[720px] overflow-auto px-5 py-3">
            {(pipeline?.tasks || []).length ? pipeline.tasks.map((task) => (
              <div key={task.task_id} className="border-b border-border py-4 last:border-b-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className={`rounded-full px-2.5 py-1 text-[11px] font-semibold ${pillClass(task.queue_state || task.status)}`}>{task.queue_state || task.status}</span>
                  <span className="rounded-full bg-background px-2.5 py-1 text-[11px] font-semibold text-foreground">{task.message_module || 'news'}</span>
                  <span className="rounded-full bg-muted px-2.5 py-1 text-[11px] font-semibold text-muted-foreground">{task.task_type}</span>
                  <span className="text-xs text-muted-foreground">age {formatAge(task.age_seconds)}</span>
                </div>
                <div className="mt-2 text-sm font-semibold text-foreground">{task.payload?.canonical_asset || task.task_key}</div>
                <div className="mt-1 text-xs text-muted-foreground">{task.task_key}</div>
                {task.available_at ? <div className="mt-2 inline-flex items-center gap-1 text-xs text-muted-foreground"><Clock3 className="h-3.5 w-3.5" />available {new Date(task.available_at).toLocaleString()}</div> : null}
                {task.last_error ? <div className="mt-2 flex items-start gap-2 rounded-xl bg-red-500/5 px-3 py-2 text-xs text-red-300"><AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />{task.last_error}</div> : null}
              </div>
            )) : <div className="py-6 text-sm text-muted-foreground">No queued, running, or failed tasks right now.</div>}
          </div>
        </div>

        <div className="rounded-2xl border border-border bg-card">
          <div className="border-b border-border px-5 py-4 text-sm font-semibold text-foreground">Pending Assets</div>
          <div className="max-h-[720px] overflow-auto px-5 py-3">
            {(pipeline?.pending_scores || []).length ? pipeline.pending_scores.map((item) => (
              <div key={`${item.message_module || 'news'}:${item.asset_type}:${item.canonical_asset}`} className="border-b border-border py-4 last:border-b-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="rounded-full bg-secondary px-2.5 py-1 text-[11px] font-semibold text-secondary-foreground">{item.asset_type}</span>
                  <span className="rounded-full bg-background px-2.5 py-1 text-[11px] font-semibold text-foreground">{item.message_module || 'news'}</span>
                  <span className="text-sm font-semibold text-foreground">{item.canonical_asset}</span>
                </div>
                <div className="mt-2 grid gap-2 text-sm text-muted-foreground md:grid-cols-3">
                  <div>scores: <span className="font-semibold text-foreground">{item.pending_scores}</span></div>
                  <div>price labels: <span className="font-semibold text-foreground">{item.pending_price_labels}</span></div>
                  <div>calibration: <span className="font-semibold text-foreground">{item.pending_calibrations}</span></div>
                </div>
                <div className="mt-2 text-xs text-muted-foreground">oldest pending age {formatAge(item.oldest_age_seconds)}</div>
                {item.insufficient_history_items ? <div className="mt-1 text-xs text-amber-300">history-limited items: {item.insufficient_history_items}</div> : null}
              </div>
            )) : <div className="py-6 text-sm text-muted-foreground">No assets are waiting on scoring, price-response, or calibration work.</div>}
          </div>
        </div>
      </div>
    </div>
  );
}
