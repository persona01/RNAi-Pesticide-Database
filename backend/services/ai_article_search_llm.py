"""Bounded Reader requests with one transport retry and no model repair calls."""
from __future__ import annotations

import asyncio
import base64
import json
import os
import time

import httpx
from openai import AsyncOpenAI, APIConnectionError, APIStatusError

from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL


class ReaderRequestCancelled(Exception):
    pass


class _ResponseMeter(httpx.AsyncByteStream):
    """Count received bytes without retaining response content or credentials."""
    def __init__(self, stream, metric, started):
        self.stream, self.metric, self.started = stream, metric, started

    async def __aiter__(self):
        async for chunk in self.stream:
            now = round((time.perf_counter() - self.started) * 1000, 2)
            self.metric.setdefault('first_body_ms', now)
            self.metric['last_body_ms'] = now
            self.metric['received_bytes'] = self.metric.get('received_bytes', 0) + len(chunk)
            self.metric['non_whitespace_bytes'] = self.metric.get('non_whitespace_bytes', 0) + len(chunk.strip())
            yield chunk

    async def aclose(self):
        await self.stream.aclose()


class DeepSeekV4FlashLLM:
    def __init__(self, api_key=None, base_url=None, model=None, timeout=180.0):
        self.api_key = api_key or DEEPSEEK_API_KEY
        self.base_url = (base_url or DEEPSEEK_API_BASE).rstrip('/')
        self.model = model or DEEPSEEK_MODEL
        self.thinking_mode = os.getenv('AI_READER_THINKING', 'disabled').strip().lower()
        if self.thinking_mode not in {'enabled', 'disabled'}:
            raise ValueError('AI_READER_THINKING must be enabled or disabled')
        self.timeout = float(timeout if timeout is not None else 180.0)
        if not self.api_key:
            raise ValueError('DEEPSEEK_API_KEY environment variable is not set')

    async def _chat(self, messages, model, temperature, cancel_callback, metric_callback):
        started = time.perf_counter()
        active_model = model or self.model
        extra_body = ({'thinking': {'type': self.thinking_mode}}
                      if active_model.startswith(('deepseek-v4', 'deepseek-flash')) else {})
        metric = {'model': model or self.model, 'attempts': 0,
                  'thinking_mode': self.thinking_mode if extra_body else 'provider_default',
                  'input_chars': len(json.dumps(messages, ensure_ascii=False)), 'status': 'error'}
        timeout = httpx.Timeout(self.timeout, connect=10.0, write=30.0, pool=10.0)
        async def record_headers(response):
            metric['http_status'] = response.status_code
            metric['http_version'] = response.http_version
            metric['response_headers'] = {key: response.headers[key] for key in (
                'x-request-id', 'x-ds-trace-id', 'server', 'date', 'content-type',
                'transfer-encoding', 'content-length', 'cf-ray') if key in response.headers}
            response.stream = _ResponseMeter(response.stream, metric, started)
        try:
            async with AsyncOpenAI(api_key=self.api_key, base_url=self.base_url,
                                   timeout=timeout, max_retries=0,
                                   http_client=httpx.AsyncClient(trust_env=False, timeout=timeout,
                                       event_hooks={'response': [record_headers]})) as client:
                for attempt in range(2):
                    if cancel_callback and cancel_callback():
                        raise ReaderRequestCancelled('Task cancelled by user.')
                    metric['attempts'] = attempt + 1
                    for key in ('received_bytes', 'non_whitespace_bytes', 'first_body_ms',
                                'last_body_ms', 'response_headers', 'http_status', 'http_version'):
                        metric.pop(key, None)
                    try:
                        request = asyncio.create_task(client.chat.completions.create(
                            model=model or self.model, messages=messages, temperature=temperature,
                            response_format={'type': 'json_object'},
                            **({'extra_body': extra_body} if extra_body else {})))
                        deadline = time.monotonic() + self.timeout
                        try:
                            while not request.done():
                                await asyncio.wait({request}, timeout=0.5)
                                if cancel_callback and cancel_callback():
                                    raise ReaderRequestCancelled('Task cancelled by user.')
                                if time.monotonic() >= deadline:
                                    raise TimeoutError('Reader model request exceeded its deadline')
                            response = await request
                        finally:
                            if not request.done():
                                request.cancel()
                            await asyncio.gather(request, return_exceptions=True)
                        if not response.choices:
                            raise ValueError('Model returned no choices')
                        choice = response.choices[0]
                        content = choice.message.content or ''
                        metric.update(raw_response=content, output_chars=len(content),
                                      finish_reason=choice.finish_reason,
                                      usage=response.usage.model_dump() if response.usage else {})
                        if choice.finish_reason == 'length':
                            raise ValueError('Model output was truncated; incomplete records were not published')
                        if not content.strip():
                            raise ValueError('Model returned empty content')
                        metric['status'] = 'done'
                        return content
                    except (APIConnectionError, APIStatusError) as exc:
                        status = getattr(exc, 'status_code', None)
                        retryable = (isinstance(exc, APIConnectionError) and
                                     isinstance(exc.__cause__, (httpx.ConnectError, httpx.ConnectTimeout))) or status in {429, 500, 502, 503, 504}
                        if attempt or not retryable:
                            raise
                        for _ in range(4):
                            if cancel_callback and cancel_callback():
                                raise ReaderRequestCancelled('Task cancelled by user.')
                            await asyncio.sleep(0.25)
        except Exception as exc:
            metric['error_type'] = type(exc).__name__
            chain, current = [], exc
            seen = set()
            while current is not None and id(current) not in seen:
                seen.add(id(current))
                chain.append({'type': type(current).__name__, 'message': str(current)[:500]})
                current = current.__cause__
            metric['error_chain'] = chain
            raise
        finally:
            metric['elapsed_ms'] = round((time.perf_counter() - started) * 1000, 2)
            if metric_callback:
                metric_callback(metric)

    def chat(self, messages, model=None, temperature=0.0, *, cancel_callback=None, metric_callback=None):
        return asyncio.run(self._chat(messages, model, temperature, cancel_callback, metric_callback))

    def chat_json(self, messages, model=None, temperature=0.0, *, cancel_callback=None, metric_callback=None):
        content = self.chat(messages, model, temperature, cancel_callback=cancel_callback,
                            metric_callback=metric_callback).strip()
        if content.startswith('```') and content.endswith('```'):
            content = content.split('\n', 1)[1].rsplit('```', 1)[0].strip()
        # Never salvage a nested object out of a truncated or malformed response.
        return json.loads(content)

    def vision_chat(self, text_prompt, image_bytes, mime_type='image/png', model=None, temperature=0.0):
        data = base64.b64encode(image_bytes).decode('ascii')
        return self.chat([{'role': 'user', 'content': [
            {'type': 'text', 'text': text_prompt},
            {'type': 'image_url', 'image_url': {'url': f'data:{mime_type};base64,{data}'}}]}],
            model=model, temperature=temperature)
