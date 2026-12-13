"""Async graph adapter for psycopg's threaded pool, also usable on Windows Proactor loops.

Windows MCP subprocesses require Proactor, which psycopg's async driver rejects.
Database I/O therefore runs in worker threads on every platform, with the official saver.
"""

import asyncio

from langgraph.checkpoint.base import BaseCheckpointSaver


class ThreadedPostgresSaver(BaseCheckpointSaver):
    def __init__(self, saver):
        super().__init__(serde=saver.serde)
        self.saver = saver

    def get_next_version(self, current, channel):
        return self.saver.get_next_version(current, channel)

    async def aget_tuple(self, config):
        return await asyncio.to_thread(self.saver.get_tuple, config)

    async def alist(self, config, *, filter=None, before=None, limit=None):
        rows = await asyncio.to_thread(
            lambda: list(self.saver.list(config, filter=filter, before=before, limit=limit))
        )
        for row in rows:
            yield row

    async def aput(self, config, checkpoint, metadata, new_versions):
        return await asyncio.to_thread(
            self.saver.put, config, checkpoint, metadata, new_versions
        )

    async def aput_writes(self, config, writes, task_id, task_path=""):
        await asyncio.to_thread(self.saver.put_writes, config, writes, task_id, task_path)

    async def adelete_thread(self, thread_id):
        await asyncio.to_thread(self.saver.delete_thread, thread_id)
