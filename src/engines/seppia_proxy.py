"""Lightweight zero-buffering HTTP/SSE telemetry compatibility proxy for seppia."""
import http.client
import http.server
import json
import logging
import socket
import socketserver
import threading
import time

log = logging.getLogger(__name__)

_HOP_BY_HOP = frozenset({
    'connection', 'keep-alive', 'proxy-authenticate', 'proxy-authorization',
    'te', 'trailers', 'transfer-encoding', 'upgrade', 'content-length',
})


def find_free_port(host='127.0.0.1', exclude_port=None):
    """Find an available local TCP port distinct from exclude_port."""
    bind_host = '127.0.0.1' if host in ('0.0.0.0', '::', '', None) else host
    for _ in range(16):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind((bind_host, 0))
            cand = sock.getsockname()[1]
        if cand != exclude_port:
            return cand
    raise RuntimeError('Unable to allocate an internal port for seppia')


def augment_chat_payload(payload, *, tok_s=None, reused=None, prefilled=None):
    """Non-destructively add missing timings.predicted_per_second and usage.prompt_tokens_details.cached_tokens."""
    if not isinstance(payload, dict):
        return payload

    timings = payload.get('timings')
    existing_tps = timings.get('predicted_per_second') if isinstance(timings, dict) else None
    if not (isinstance(existing_tps, (int, float)) and existing_tps > 0):
        if isinstance(tok_s, (int, float)) and tok_s > 0:
            if not isinstance(timings, dict):
                timings = {}
                payload['timings'] = timings
            timings['predicted_per_second'] = round(float(tok_s), 2)

    usage = payload.get('usage')
    details = usage.get('prompt_tokens_details') if isinstance(usage, dict) else None
    existing_cached = details.get('cached_tokens') if isinstance(details, dict) else None
    if not (isinstance(existing_cached, (int, float)) and existing_cached > 0):
        if isinstance(reused, int) and reused > 0 and (isinstance(usage, dict) or prefilled is not None):
            if not isinstance(usage, dict):
                usage = {}
                payload['usage'] = usage
            if not isinstance(details, dict):
                details = {}
                usage['prompt_tokens_details'] = details
            details['cached_tokens'] = int(reused)

    return payload


class _ThreadingProxyServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _SeppiaProxyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'

    def log_message(self, format, *args):
        pass

    def do_GET(self):
        self._forward()

    def do_POST(self):
        self._forward()

    def do_PUT(self):
        self._forward()

    def do_DELETE(self):
        self._forward()

    def do_OPTIONS(self):
        self._forward()

    def do_HEAD(self):
        self._forward()

    def _read_request_body(self):
        length = self.headers.get('Content-Length')
        if not length:
            return None
        try:
            size = int(length)
        except ValueError:
            return None
        return self.rfile.read(size) if size > 0 else b''

    def _forward(self):
        proxy = self.server.proxy
        body = self._read_request_body()
        req_headers = {
            k: v for k, v in self.headers.items()
            if k.lower() not in _HOP_BY_HOP and k.lower() != 'host'
        }
        req_headers['Host'] = f'{proxy.upstream_host}:{proxy.upstream_port}'
        req_headers['Connection'] = 'close'

        conn = http.client.HTTPConnection(proxy.upstream_host, proxy.upstream_port, timeout=600)
        t_start = time.monotonic()
        try:
            conn.request(self.command, self.path, body=body, headers=req_headers)
            resp = conn.getresponse()
            is_chat = self.path.split('?')[0].rstrip('/').endswith('/chat/completions')
            ctype = (resp.getheader('Content-Type') or '').lower()

            if is_chat and 'text/event-stream' in ctype:
                self._stream_sse(resp, proxy, t_start)
            elif is_chat and 'application/json' in ctype:
                self._relay_chat_json(resp, proxy, t_start)
            else:
                raw = resp.read()
                self.send_response(resp.status, resp.reason)
                for k, v in resp.getheaders():
                    if k.lower() not in _HOP_BY_HOP:
                        self.send_header(k, v)
                self.send_header('Content-Length', str(len(raw)))
                self.send_header('Connection', 'close')
                self.end_headers()
                if self.command != 'HEAD' and raw:
                    self.wfile.write(raw)
                    self.wfile.flush()
        except Exception as exc:
            log.debug('Seppia proxy upstream error on %s: %s', self.path, exc)
            err = json.dumps({'error': {'message': str(exc), 'type': 'proxy_error'}}).encode('utf-8')
            try:
                self.send_response(502)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', str(len(err)))
                self.send_header('Connection', 'close')
                self.end_headers()
                self.wfile.write(err)
                self.wfile.flush()
            except Exception:
                pass
        finally:
            self.close_connection = True
            try:
                conn.close()
            except Exception:
                pass

    def _relay_chat_json(self, resp, proxy, t_start):
        raw = resp.read()
        elapsed = max(0.001, time.monotonic() - t_start)
        log_metrics = proxy.read_log_metrics()
        try:
            payload = json.loads(raw.decode('utf-8'))
        except Exception:
            payload = None

        if isinstance(payload, dict) and resp.status == 200:
            comp_tokens = (payload.get('usage') or {}).get('completion_tokens')
            est_tok_s = (comp_tokens / elapsed) if isinstance(comp_tokens, (int, float)) and comp_tokens > 0 else None
            tok_s = log_metrics.get('tok_s') or est_tok_s
            augment_chat_payload(
                payload,
                tok_s=tok_s,
                reused=log_metrics.get('reused'),
                prefilled=log_metrics.get('prefilled'),
            )
            proxy.record_metrics(
                tok_s=payload.get('timings', {}).get('predicted_per_second') or tok_s,
                ttft_ms=round(elapsed * 1000.0, 1),
                log_metrics=log_metrics,
            )
            raw = json.dumps(payload, ensure_ascii=False).encode('utf-8')

        self.send_response(resp.status, resp.reason)
        for k, v in resp.getheaders():
            if k.lower() not in _HOP_BY_HOP:
                self.send_header(k, v)
        self.send_header('Content-Length', str(len(raw)))
        self.send_header('Connection', 'close')
        self.end_headers()
        if raw:
            self.wfile.write(raw)
            self.wfile.flush()

    def _stream_sse(self, resp, proxy, t_start):
        self.send_response(resp.status, resp.reason)
        for k, v in resp.getheaders():
            if k.lower() not in _HOP_BY_HOP and k.lower() != 'content-length':
                self.send_header(k, v)
        self.send_header('Cache-Control', 'no-cache')
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.flush()

        first_token_time = None
        token_chunks = 0
        completion_tokens = None
        augmented_sent = False
        last_chunk_id = 'chatcmpl-seppia'
        last_model = None

        while True:
            line_bytes = resp.fp.readline()
            if not line_bytes:
                break
            line = line_bytes.decode('utf-8', errors='replace')
            stripped = line.strip()

            if stripped.startswith('data:'):
                data_str = stripped[5:].strip()
                if data_str == '[DONE]':
                    now = time.monotonic()
                    log_metrics = proxy.read_log_metrics()
                    stream_tok_s = self._calc_tok_s(first_token_time, now, token_chunks, completion_tokens)
                    eff_tok_s = stream_tok_s or log_metrics.get('tok_s')
                    if not augmented_sent:
                        tail_chunk = {
                            'id': last_chunk_id,
                            'object': 'chat.completion.chunk',
                            'created': int(time.time()),
                            'choices': [],
                        }
                        if last_model:
                            tail_chunk['model'] = last_model
                        augment_chat_payload(
                            tail_chunk,
                            tok_s=eff_tok_s,
                            reused=log_metrics.get('reused'),
                            prefilled=log_metrics.get('prefilled'),
                        )
                        if 'timings' in tail_chunk or 'usage' in tail_chunk:
                            self.wfile.write(('data: ' + json.dumps(tail_chunk, ensure_ascii=False) + '\n\n').encode('utf-8'))
                    ttft_ms = round((first_token_time - t_start) * 1000.0, 1) if first_token_time else None
                    proxy.record_metrics(tok_s=eff_tok_s, ttft_ms=ttft_ms, log_metrics=log_metrics)
                    self.wfile.write(line_bytes)
                    self.wfile.flush()
                    continue

                try:
                    chunk = json.loads(data_str)
                except Exception:
                    chunk = None

                if isinstance(chunk, dict):
                    last_chunk_id = chunk.get('id') or last_chunk_id
                    last_model = chunk.get('model') or last_model
                    choices = chunk.get('choices') or []
                    has_delta = False
                    finished = False
                    for ch in choices:
                        if not isinstance(ch, dict):
                            continue
                        delta = ch.get('delta') or {}
                        if delta.get('content') or delta.get('reasoning_content') or delta.get('tool_calls'):
                            has_delta = True
                        if ch.get('finish_reason'):
                            finished = True
                    if has_delta:
                        now = time.monotonic()
                        if first_token_time is None:
                            first_token_time = now
                        token_chunks += 1
                    usage = chunk.get('usage')
                    if isinstance(usage, dict) and isinstance(usage.get('completion_tokens'), (int, float)):
                        completion_tokens = usage.get('completion_tokens')

                    if isinstance(usage, dict) or finished or isinstance(chunk.get('timings'), dict):
                        now = time.monotonic()
                        log_metrics = proxy.read_log_metrics()
                        stream_tok_s = self._calc_tok_s(first_token_time, now, token_chunks, completion_tokens)
                        eff_tok_s = stream_tok_s or log_metrics.get('tok_s')
                        augment_chat_payload(
                            chunk,
                            tok_s=eff_tok_s,
                            reused=log_metrics.get('reused'),
                            prefilled=log_metrics.get('prefilled'),
                        )
                        augmented_sent = True
                        ttft_ms = round((first_token_time - t_start) * 1000.0, 1) if first_token_time else None
                        proxy.record_metrics(
                            tok_s=(chunk.get('timings') or {}).get('predicted_per_second') or eff_tok_s,
                            ttft_ms=ttft_ms,
                            log_metrics=log_metrics,
                        )
                        out_bytes = ('data: ' + json.dumps(chunk, ensure_ascii=False) + '\n').encode('utf-8')
                        self.wfile.write(out_bytes)
                        self.wfile.flush()
                        continue

            self.wfile.write(line_bytes)
            self.wfile.flush()

    @staticmethod
    def _calc_tok_s(first_token_time, now, token_chunks, completion_tokens):
        if first_token_time is None:
            return None
        gen_elapsed = now - first_token_time
        if gen_elapsed <= 0.02:
            return None
        count = completion_tokens if isinstance(completion_tokens, (int, float)) and completion_tokens > 0 else token_chunks
        if count and count > 0:
            return round(float(count) / gen_elapsed, 2)
        return None


class SeppiaTelemetryProxy:
    """Local HTTP/SSE proxy that injects missing seppia telemetry non-destructively."""

    def __init__(self, listen_host, listen_port, upstream_host, upstream_port, log_metrics_fn=None):
        self.listen_host = listen_host or '127.0.0.1'
        self.listen_port = int(listen_port)
        self.upstream_host = upstream_host or '127.0.0.1'
        self.upstream_port = int(upstream_port)
        self.log_metrics_fn = log_metrics_fn
        self._server = None
        self._thread = None
        self._lock = threading.RLock()
        self.live_metrics = {
            'tok_s': None,
            'ttft_ms': None,
            'cache_hit_pct': None,
            'reused': None,
            'prefilled': None,
            'accept': None,
            'updated_at': None,
        }

    def read_log_metrics(self):
        if callable(self.log_metrics_fn):
            try:
                return dict(self.log_metrics_fn() or {})
            except Exception:
                pass
        return {}

    def record_metrics(self, *, tok_s=None, ttft_ms=None, log_metrics=None):
        lm = log_metrics or {}
        with self._lock:
            if tok_s is not None:
                self.live_metrics['tok_s'] = round(float(tok_s), 2)
            elif lm.get('tok_s') is not None:
                self.live_metrics['tok_s'] = round(float(lm['tok_s']), 2)
            if ttft_ms is not None:
                self.live_metrics['ttft_ms'] = round(float(ttft_ms), 1)
            for k in ('reused', 'prefilled', 'accept', 'cache_hit_pct'):
                if lm.get(k) is not None:
                    self.live_metrics[k] = lm[k]
            self.live_metrics['updated_at'] = time.time()

    def get_metrics(self):
        with self._lock:
            return dict(self.live_metrics)

    def start(self):
        with self._lock:
            if self._server is not None:
                return
            server = _ThreadingProxyServer((self.listen_host, self.listen_port), _SeppiaProxyHandler)
            server.proxy = self
            self._server = server
            self._thread = threading.Thread(target=server.serve_forever, name='SeppiaTelemetryProxy', daemon=True)
            self._thread.start()

    def stop(self):
        with self._lock:
            if self._server is not None:
                try:
                    self._server.shutdown()
                    self._server.server_close()
                except Exception:
                    pass
                self._server = None
                self._thread = None
