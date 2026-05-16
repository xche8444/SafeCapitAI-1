from __future__ import annotations

import asyncio
import logging
import os
from typing import Callable, Optional

from application.services.messages.cache import (
    MessageTask,
    claim_message_task,
    claim_message_tasks,
    mark_message_task_done,
    mark_message_task_failed,
    recover_stale_message_tasks,
)


logger = logging.getLogger(__name__)


class MessageTaskQueue:
    def __init__(
        self,
        handler: Callable[[MessageTask | list[MessageTask]], None],
        *,
        task_type: str,
        worker_name_prefix: str,
        num_workers: int,
        poll_seconds: float = 2.0,
        batch_task_type: Optional[str] = None,
        batch_size: int = 1,
        recover_on_start: bool = False,
    ) -> None:
        self._handler = handler
        self._task_type = task_type
        self._worker_name_prefix = worker_name_prefix
        self._num_workers = max(1, int(num_workers or 1))
        self._poll_seconds = poll_seconds
        self._batch_task_type = batch_task_type
        self._batch_size = max(1, int(batch_size or 1))
        self._recover_on_start = recover_on_start
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        if self._tasks:
            return
        if self._recover_on_start:
            await asyncio.to_thread(recover_stale_message_tasks, force_all=True)
        for worker_id in range(self._num_workers):
            task = asyncio.create_task(self._worker(worker_id), name=f"{self._worker_name_prefix}-{worker_id}")
            self._tasks.append(task)
        logger.info(
            "[MessageTaskQueue:%s] Started %s worker(s)",
            self._task_type,
            self._num_workers,
        )

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks = []
        logger.info("[MessageTaskQueue:%s] Workers stopped", self._task_type)

    async def _worker(self, worker_id: int) -> None:
        worker_name = f"{self._worker_name_prefix}-{worker_id}"
        logger.info("[MessageTaskQueue:%s] %s ready", self._task_type, worker_name)
        while True:
            primary_task = await asyncio.to_thread(claim_message_task, worker_name, task_type=self._task_type)
            if primary_task is None:
                await asyncio.sleep(self._poll_seconds)
                continue

            claimed_tasks = [primary_task]
            if primary_task.task_type == self._batch_task_type and self._batch_size > 1:
                siblings = await asyncio.to_thread(
                    claim_message_tasks,
                    worker_name,
                    limit=self._batch_size - 1,
                    task_type=self._task_type,
                )
                claimed_tasks.extend(siblings)

            try:
                handler_input: MessageTask | list[MessageTask] = (
                    claimed_tasks[0] if len(claimed_tasks) == 1 else claimed_tasks
                )
                await asyncio.to_thread(self._handler, handler_input)
                for task in claimed_tasks:
                    await asyncio.to_thread(mark_message_task_done, task.task_id)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # pragma: no cover - runtime dependent
                logger.exception(
                    "[MessageTaskQueue:%s] Task batch failed: %s",
                    self._task_type,
                    ", ".join(task.task_key for task in claimed_tasks),
                )
                for task in claimed_tasks:
                    await asyncio.to_thread(mark_message_task_failed, task.task_id, str(exc), task.attempts)

    def stats(self) -> dict:
        return {
            "task_type": self._task_type,
            "workers_configured": self._num_workers,
            "workers_running": len(self._tasks),
            "poll_seconds": self._poll_seconds,
            "batch_size": self._batch_size if self._task_type == self._batch_task_type else 1,
            "recover_on_start": self._recover_on_start,
        }
