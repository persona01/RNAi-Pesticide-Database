"""Parallel ready tools and reuse of identical successful calls within one run."""
import json
from .gate import call_fingerprint


class ToolBatch:
    def __init__(self, pool, executor):
        self.pool, self.executor, self.cache = pool, executor, {}

    def submit(self, call, kwargs, requirement):
        key = json.dumps({'call': call_fingerprint(call), 'requirement': requirement,
                          'role': kwargs.get('evidence_role'),
                          'provenance': kwargs.get('semantic_provenance')},
                         default=lambda value: value.model_dump(mode='json'), sort_keys=True)
        previous = self.cache.get(key)
        if previous is not None:
            # Failed calls are not replayed as if they were successful evidence.
            if not previous.done() or (previous.exception() is None and all(item.kind in {'content_evidence', 'empty_evidence'} for item in previous.result())):
                return previous, True
        future = self.pool.submit(self.executor.execute_many, call, **kwargs)
        self.cache[key] = future
        return future, False

    @staticmethod
    def resolve(ticket, call, evidence_id, round_number):
        future, reused = ticket
        items = future.result()
        if not reused:
            return items
        cloned = []
        for index, item in enumerate(items):
            cloned.append(item.model_copy(update={
                'id': evidence_id if index == 0 else f'{evidence_id}:{index}',
                'round': round_number, 'origin': 'restored', 'elapsed_ms': 0.0,
                'lineage': item.lineage.model_copy(update={'task_id': call.task_id, 'tool_call_id': call.id}),
            }))
        return tuple(cloned)
