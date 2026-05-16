# AI Modules Map

## 1. Scope

The repository has two different kinds of AI-related functionality:

- request-time AI endpoints inside `backend/`
- offline or scheduled AI scripts inside `ai/`

This file documents the standalone `ai/` module.

## 2. Top-level structure

Files present under `ai/`:

- `ai/runner.py`
- `ai/Dockerfile`
- `ai/Dockerfile.ollama.complete`
- `ai/requirements.txt`
- `ai/sentiment/metadata/`
- `ai/sentiment/models/`
- `ai/sentiment/src/`
- `ai/sentiment/test_scripts/`

## 3. Main entry files

### `ai/runner.py`

Simple wrapper/entry module that appends the repository path and imports the sentiment pipeline. It appears to expose a programmatic `run_sentiment()` entry for non-HTTP execution contexts.

### `ai/sentiment/src/coins_and_market_sentiment_analysis.py`

Main scheduled sentiment analysis script referenced by `data/scheduler.py`.

Role:

- derive coin/market sentiment outputs
- likely feed analytics tables used by the backend/frontend

### `ai/sentiment/src/government_sentiment_analysis.py`

Government/macro sentiment analysis script.

Role:

- derive country/global macro sentiment
- populate government-related tables used by `/api/government/*`

## 4. Supporting directories

### `ai/sentiment/models/`

Contains model-oriented implementation logic, including:

- `coins_and_market_sentiment_analysis.py`

This suggests the `src/` layer is more execution-oriented while `models/` contains reusable logic.

### `ai/sentiment/metadata/`

Contains metadata/helper files supporting the sentiment subsystem.

### `ai/sentiment/test_scripts/`

Contains AI/sentiment-specific testing support:

- requirements
- sentiment analysis test script

## 5. How AI is used by the rest of the system

### Scheduled/offline use

The `data` scheduler calls:

- `ai/sentiment/src/coins_and_market_sentiment_analysis.py`
- `ai/forecasting/src/multicoin_run_pipeline.py` (currently missing from repo)

This means part of the platform’s “AI” is batch-oriented and tied to data freshness rather than request-time inference.

### Request-time use

The backend separately exposes:

- `/api/ai/chat`
- `/api/ai/landing-chat`
- `/api/ai/generate-report`
- `/api/deepseek/tickernormalizer`
- `/api/deepseek/correlationsummary`

Those request-time APIs are implemented under `backend/application/clients/`, not inside the standalone `ai/` folder.

## 6. Current repository gap

The scheduler references:

- `ai/forecasting/src/multicoin_run_pipeline.py`

But the checked-in repository currently does not include:

- `ai/forecasting/`

Implications:

- scheduler logs may show failures for this task
- README or operational expectations may assume forecasting exists when it does not in the current checkout
- any documentation of forecasting should note that it is currently absent from the repo snapshot

## 7. Docker note

The repository still contains:

- `ai/Dockerfile.ollama.complete`

But the current Docker stack for this project has intentionally been adjusted to run without Ollama.

That means:

- AI-related request-time features depend on backend integrations and configured external providers
- the standalone AI Dockerfiles are not part of the current default runtime stack

## 8. Recommended reading order for AI contributors

1. `ai/runner.py`
2. `ai/sentiment/src/coins_and_market_sentiment_analysis.py`
3. `ai/sentiment/models/coins_and_market_sentiment_analysis.py`
4. `ai/sentiment/src/government_sentiment_analysis.py`
5. `backend/application/clients/chatgpt_client.py`
6. `backend/application/clients/chat_logic.py`
7. `backend/application/clients/deepseek_client.py`
