# Message Intelligence News: Queue, GPU, and Calibration Corrections

## Context

This document captures the follow-up corrections made after the first Message Impact Scoring rollout.

The original phase completed the new scoring pipeline, but three practical issues remained visible in real usage:

1. Raw and Calibrated impact could appear identical.
2. Heavy scoring work needed stronger queue ownership so a user changing assets would not cancel or duplicate expensive work.
3. The Docker runtime was still using CPU-only PyTorch even though the host machine has an NVIDIA GPU.

This file records what was changed, why it was changed, and how the final system behaves now.

## Problems Observed

### 1. Raw and Calibrated looked the same

This was not caused by a wrong formula. The cause was the fallback behavior for `calibration_status = insufficient_history`.

In the earlier implementation:

- the system correctly detected that a fitted calibration model was not available,
- but it still copied the raw score into the calibrated fields,
- so the UI showed two columns with the same number,
- which looked like a bug and falsely implied that calibration had completed.

This was misleading because:

- raw impact means model-only immediate impact,
- calibrated impact means impact after backtest adjustment,
- and those should not be represented as the same completed value when calibration has not actually happened.

### 2. Request lifecycle and heavy jobs needed stronger separation

The durable DB queue already meant work was not tied to the request/response lifecycle, but the execution pattern still had room for improvement:

- the queue worker processed one impact task at a time,
- the scheduler path could also execute pending tasks inline,
- and FinBERT batching support existed in the scorer but was not being used effectively because enrichment called `predict([single_text])`.

That meant:

- switching assets could leave the user wondering whether background work was still continuing,
- multiple workers or scheduler-side inline execution could compete for memory,
- and GPU efficiency was lower than expected because the model saw many single-item inference calls.

### 3. Docker was CPU-only

The host machine has a GPU and `nvidia-smi` works on Windows, but the running backend container showed:

- `torch ... +cpu`
- `torch.cuda.is_available() == false`

Root cause:

- `backend/requirements.txt` forced the CPU PyTorch wheel index,
- and the standard compose stack did not expose GPU devices to the backend container.

So the code-level `cuda if available else cpu` logic was correct, but the runtime environment never made CUDA available.

## Design Goals for the Fix

The corrections were designed around these principles:

1. Never fake a completed calibrated score.
2. Keep heavy scoring durable and independent from the active page/request.
3. Serialize or batch GPU-sensitive work so multiple users cannot stampede VRAM.
4. Make GPU usage practical in Docker without breaking the default non-GPU stack.
5. Preserve current `/api/messages/news/*` compatibility.

## Implemented Changes

## A. Calibration semantics were corrected

File:

- `backend/application/services/messages/calibration.py`

Change:

- when `calibration_status` is not `complete`, the calibrated fields now remain `null`,
- instead of copying raw values into:
  - `impact_magnitude_calibrated`
  - `signed_impact_calibrated`
  - `classification_calibrated`

Justification:

- this preserves semantic honesty,
- avoids the impression that calibration is done when history is insufficient,
- and still keeps product behavior safe because the service-level `score` continues to fall back to raw when calibrated output is absent.

Result:

- Raw stays visible as the immediate score,
- Calibrated now clearly means "fitted backtest-adjusted score" only,
- and the UI can show `Pending` or `History needed` instead of a duplicated number.

## B. Durable queue execution was strengthened

Files:

- `backend/application/services/messages/cache.py`
- `backend/application/services/messages/tasks.py`
- `backend/application/services/messages/service.py`
- `data/news_ingestion.py`

### What changed

1. The task queue can now claim multiple tasks in one DB roundtrip through `claim_message_tasks(...)`.
2. The runtime worker now batches multiple `impact_enrichment` tasks together before calling the handler.
3. The service handler now accepts either:
   - a single `MessageTask`
   - or a list of `MessageTask`
4. Impact enrichment is now processed through `_process_impact_enrichment_batch(...)`.
5. The scheduler-side inline job execution is now opt-in only:
   - `MESSAGE_IMPACT_RUN_INLINE_JOBS=false` by default

### Why this matters

This has two important effects:

1. User navigation no longer matters to heavy work.
   - Once a task is inserted into `analytics.message_task_queue`, it will continue until completion even if the user switches assets, refreshes, or leaves the page.
2. The system now has a controlled backpressure point.
   - Instead of many requests forcing many concurrent model runs, the queue serializes ownership and batches work deliberately.

### Queue ownership model

The durable queue remains the source of truth:

- `impact_enrichment`
- `price_response`
- `calibration_refresh`

The backend API process is now the default owner of this queue.

The data scheduler still triggers news refreshes, but it does not also compete for heavy FinBERT work unless explicitly enabled.

This was chosen because the heaviest work should have one clear owner in normal operation.

## C. FinBERT batching is now used end-to-end

Files:

- `backend/application/services/messages/scoring.py`
- `backend/application/services/messages/service.py`
- `backend/application/services/messages/tasks.py`

### What changed

The scorer already supported batched inference internally, but the orchestration layer called it one article at a time.

That has been corrected.

Current flow:

1. the queue worker claims multiple `impact_enrichment` tasks,
2. the service loads the article texts for that batch,
3. texts are collected into one `predict([...])` call,
4. FinBERT processes them in batches sized for the active device,
5. the results are then written back per article.

### Device-aware batching

New device-related controls:

- `MESSAGE_FINBERT_DEVICE=auto|cuda|cpu`
- `MESSAGE_FINBERT_BATCH_SIZE`
- `MESSAGE_FINBERT_GPU_BATCH_SIZE`
- `MESSAGE_FINBERT_CPU_BATCH_SIZE`
- `MESSAGE_IMPACT_BATCH_SIZE`
- `MESSAGE_TASK_WORKERS`

Behavior:

- default device selection is still automatic,
- GPU and CPU can now use different effective batch sizes,
- and the queue worker count defaults to `1` to avoid GPU overcommit by default.

Justification:

- one queue worker plus batched GPU inference is safer than multiple independent model workers,
- especially for large article bursts or multi-user traffic,
- and it creates a cleaner path for future tuning.

## D. Docker GPU path was fixed without breaking the default stack

Files:

- `backend/requirements.txt`
- `docker-compose.gpu.yml`

### What changed

1. Removed the CPU-only PyTorch index from `backend/requirements.txt`.
2. Added a GPU compose override file:
   - `docker-compose.gpu.yml`

The override exposes:

- `gpus: all`
- NVIDIA visibility/capability environment variables
- Message Impact worker and batch settings

### Why an override file was chosen

This repository already has working non-GPU compose flows.

Replacing the default compose file with unconditional GPU requests would risk breaking:

- machines without NVIDIA support,
- CPU-only CI flows,
- and developers who are not using Docker GPU pass-through.

The override file preserves both cases cleanly:

- default compose remains portable,
- GPU compose is explicit and easy to enable.

### Recommended command

Use:

```powershell
docker compose -f docker-compose.yml -f docker-compose.gpu.yml build backend
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --force-recreate backend
```

For the dev stack:

```powershell
docker compose -f docker-compose.dev.yml -f docker-compose.gpu.yml build backend
docker compose -f docker-compose.dev.yml -f docker-compose.gpu.yml up -d --force-recreate backend
```

### Important note

If CUDA is still unavailable after using the override, the remaining cause is outside the application code and is usually one of:

1. Docker Desktop GPU support not enabled,
2. WSL / NVIDIA container integration not available,
3. a stale backend image still running,
4. or a PyTorch wheel mismatch that requires a rebuild with the current wheel set.

## Runtime Behavior After the Fix

## Raw vs Calibrated

Now the meanings are distinct:

- `raw`
  - immediate model-driven impact
- `calibrated`
  - only populated when a real calibration model exists

If calibration history is insufficient:

- `signed_calibrated = null`
- `classification_calibrated = null`
- `calibration_status = insufficient_history`
- the service-level effective score still falls back to raw for ranking and summary continuity

## Asset switching while jobs are pending

Background work continues because:

- jobs are persisted in `analytics.message_task_queue`,
- the queue is processed by backend workers outside the request lifecycle,
- and page navigation does not own the computation.

This means the correct mental model is:

- the user request schedules or reads work,
- but the queue completes work independently.

## Memory / VRAM protection

Protection now comes from four layers:

1. durable queue instead of request-tied heavy work,
2. default single worker for impact tasks,
3. batched FinBERT inference instead of many single-item calls,
4. CUDA OOM fallback back to CPU for the failed batch.

This is intentionally conservative. It is better to process slightly slower in a controlled queue than to allow many simultaneous GPU model loads or fragmented batches.

## Files Changed for This Follow-up

- `backend/application/services/messages/calibration.py`
- `backend/application/services/messages/cache.py`
- `backend/application/services/messages/tasks.py`
- `backend/application/services/messages/service.py`
- `backend/application/services/messages/scoring.py`
- `backend/application/main.py`
- `backend/requirements.txt`
- `data/news_ingestion.py`
- `frontend/src/components/messages/MessageFeed.jsx`
- `frontend/src/pages/Analysis/MessageIntelligencePage.jsx`
- `backend/test_message_impact_scoring.py`
- `docker-compose.gpu.yml`

## Remaining Limitations

1. Calibration still operates at asset-class granularity rather than symbol-level granularity.
2. Price-response labeling remains dependent on upstream market data availability.
3. Article extraction is still per-article work and may dominate runtime for sources without reusable extracted text.
4. GPU availability still depends on Docker runtime support, not just host GPU presence.

## Why this is the right compromise for now

This follow-up intentionally favors operational safety over theoretical maximum throughput.

That is the right tradeoff because the current bottlenecks are:

- correctness of score semantics,
- persistence of long-running work,
- and preventing uncontrolled memory / GPU pressure.

The revised system now makes those behaviors explicit and predictable while keeping the existing Message Intelligence acquisition path intact.
