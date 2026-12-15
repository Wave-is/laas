"""
LAAS Telemetry Server.
Exposes host hardware metrics in standard Telegraf Prometheus format (:9273/metrics)
and JSON (:9273/api/telemetry).
Enables any Windows machine running LAAS to act as a native cluster node.
Zero external dependencies (uses standard library + psutil).
"""
import hmac
import http.server
import json
import logging
import os
import platform
import socket
import socketserver
import subprocess
import threading
import time
import psutil

from .config import config

log = logging.getLogger(__name__)

DEFAULT_TELEMETRY_PORT = 9273


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class TelemetryHandler(http.server.BaseHTTPRequestHandler):
    server_version = "LAASTelemetry/1.0"

    def _send_json(self, status_code, payload):
        body = json.dumps(payload, indent=2, ensure_ascii=False, default=str)
        data = body.encode("utf-8")
        self.send_response(status_code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _check_control_auth(self):
        if config.get("remote_control_enabled") is not True:
            return False, 403, "Remote control API is disabled"
        ref = (config.get("remote_control_token_ref") or "").strip()
        if not ref:
            return False, 403, "Remote control token is not configured"
        try:
            from .secrets_store import secret_store
            expected = (secret_store.get(ref) or "").strip()
        except Exception:
            expected = ""
        if not expected:
            return False, 403, "Remote control token is missing"
        auth = self.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return False, 401, "Unauthorized"
        provided = auth[7:].strip()
        if not hmac.compare_digest(provided, expected):
            return False, 401, "Unauthorized"
        return True, 200, ""

    def do_GET(self):
        path = self.path.split("?")[0].rstrip("/")
        if path == "" or path == "/":
            path = "/metrics"

        if path == "/metrics":
            self.send_prometheus_metrics()
        elif path == "/api/telemetry":
            self.send_json_telemetry()
        elif path == "/health":
            self.send_health()
        elif path == "/api/control/status":
            ok, code, msg = self._check_control_auth()
            if not ok:
                self._send_json(code, {"Success": False, "Message": msg})
                return
            try:
                from .process_manager import pm
                from .profile_storage import profile_storage
                from .gpu_modes import gpu_mode_manager
                info = pm.active_backend_info()
                models = [
                    {"id": m.id, "name": m.name, "provider_type": m.provider_type}
                    for m in profile_storage.model_profiles.values()
                    if m.id != "none" and m.status != "disabled"
                ]
                self._send_json(200, {
                    "Success": True,
                    "engine": info.get("engine"),
                    "online": info.get("online"),
                    "running_models": info.get("running_models") or [],
                    "active_model": config.get("active_model_profile", "none"),
                    "models": models,
                    "gpu_status": gpu_mode_manager.gpu_status(),
                })
            except Exception as exc:
                self._send_json(500, {"Success": False, "Message": str(exc)})
        else:
            self.send_error(404, "Not Found")

    def do_POST(self):
        path = self.path.split("?")[0].rstrip("/")
        ok, code, msg = self._check_control_auth()
        if not ok:
            self._send_json(code, {"Success": False, "Message": msg})
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._send_json(400, {"Success": False, "Message": "Invalid Content-Length"})
            return
        if length < 0 or length > 16384:
            self._send_json(413, {"Success": False, "Message": "Payload too large"})
            return
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8")) if raw.strip() else {}
            if not isinstance(body, dict):
                raise ValueError("Expected JSON object")
        except Exception as exc:
            self._send_json(400, {"Success": False, "Message": str(exc)})
            return
        try:
            from .gpu_modes import gpu_mode_manager
            if path == "/api/control/model/load":
                profile_id = str(body.get("profile_id") or "").strip()
                if not profile_id:
                    self._send_json(400, {"Success": False, "Message": "profile_id is required"})
                    return
                res = gpu_mode_manager.apply_model_profile_only(profile_id)
                self._send_json(200 if res.get("Success") else 400, res)
            elif path == "/api/control/model/unload":
                res = gpu_mode_manager.apply_model_profile_only("none")
                self._send_json(200 if res.get("Success") else 400, res)
            elif path == "/api/control/backend/start":
                res = gpu_mode_manager.start_backend()
                self._send_json(200 if res.get("Success") else 400, res)
            elif path == "/api/control/backend/stop":
                res = gpu_mode_manager.stop_backend()
                self._send_json(200 if res.get("Success") else 400, res)
            else:
                self._send_json(404, {"Success": False, "Message": "Not Found"})
        except Exception as exc:
            self._send_json(500, {"Success": False, "Message": str(exc)})

    def send_prometheus_metrics(self):
        try:
            body = self.server.telemetry_manager.get_prometheus_text()
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)
        except Exception as e:
            log.exception("Error generating prometheus metrics: %s", e)
            self.send_error(500, str(e))

    def send_json_telemetry(self):
        try:
            data_dict = self.server.telemetry_manager.get_telemetry_dict()
            body = json.dumps(data_dict, indent=2)
            data = body.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(data)
        except Exception as e:
            self.send_error(500, str(e))

    def send_health(self):
        body = json.dumps({"status": "online", "service": "laas-telemetry", "timestamp": time.time()})
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format, *args):
        # Suppress routine GET logs from flooding console
        pass


class TelemetryServer:
    def __init__(self):
        self._server = None
        self._thread = None
        self._lock = threading.RLock()
        self._cache = {}
        self._last_sample = 0
        self._hostname = socket.gethostname()

    def sample_hardware(self):
        now = time.time()
        with self._lock:
            if now - self._last_sample < 1.0 and self._cache:
                return self._cache

        # 1. CPU & RAM via psutil
        cpu_cores = psutil.cpu_percent(interval=None, percpu=True)
        mem = psutil.virtual_memory()
        cpu_avg = round(sum(cpu_cores) / len(cpu_cores), 1) if cpu_cores else 0.0

        # 2. GPU via in-process NVML / hardware cache (fallback to nvidia-smi only if needed)
        gpus = []
        try:
            from .hardware import hardware
            from .gpu_details import gpu_details
            gpu_details.refresh()
            for row in hardware.query_all_gpus():
                if row.get("vendor") != "NVIDIA":
                    continue
                extra = gpu_details.get(row.get("uuid", ""))
                vram_used = row.get("vram_used_mib") or 0
                vram_total = row.get("vram_total_mib") or 0
                gpus.append({
                    "index": int(row.get("index", 0)),
                    "name": row.get("name", "NVIDIA GPU"),
                    "util_percent": float(row.get("load_percent") or 0.0),
                    "vram_used_mb": float(vram_used),
                    "vram_total_mb": float(vram_total),
                    "vram_used_gb": round(float(vram_used) / 1024.0, 2),
                    "vram_total_gb": round(float(vram_total) / 1024.0, 2),
                    "temp_c": float(row.get("temp_c") or 0.0),
                    "power_w": float(extra.get("power.draw") or 0.0),
                })
        except Exception as e:
            log.debug("NVML hardware poll error: %s", e)
        if not gpus:
            try:
                cmd = ["nvidia-smi", "--query-gpu=index,name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw", "--format=csv,noheader,nounits"]
                cflags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
                res = subprocess.run(cmd, capture_output=True, text=True, timeout=2.0, creationflags=cflags)
                if res.returncode == 0:
                    for line in res.stdout.strip().splitlines():
                        parts = [p.strip() for p in line.split(",")]
                        if len(parts) >= 7:
                            gpus.append({
                                "index": int(parts[0]) if parts[0].isdigit() else 0,
                                "name": parts[1],
                                "util_percent": float(parts[2]),
                                "vram_used_mb": float(parts[3]),
                                "vram_total_mb": float(parts[4]),
                                "vram_used_gb": round(float(parts[3]) / 1024.0, 2),
                                "vram_total_gb": round(float(parts[4]) / 1024.0, 2),
                                "temp_c": float(parts[5]),
                                "power_w": float(parts[6])
                            })
            except Exception as e:
                log.debug("nvidia-smi poll error: %s", e)

        snapshot = {
            "timestamp": now,
            "hostname": self._hostname,
            "cpu_cores": cpu_cores,
            "cpu_avg": cpu_avg,
            "physical_cpus": psutil.cpu_count(logical=False) or 1,
            "mem_total_bytes": mem.total,
            "mem_used_bytes": mem.used,
            "mem_total_gb": round(mem.total / (1024**3), 1),
            "mem_used_gb": round(mem.used / (1024**3), 1),
            "gpus": gpus
        }

        with self._lock:
            self._cache = snapshot
            self._last_sample = now

        return snapshot

    def get_prometheus_text(self) -> str:
        data = self.sample_hardware()
        host = data["hostname"]
        lines = []

        # Memory
        lines.append('# HELP mem_total Telegraf collected metric')
        lines.append('# TYPE mem_total gauge')
        lines.append(f'mem_total{{host="{host}"}} {data["mem_total_bytes"]}')
        lines.append('# HELP mem_used Telegraf collected metric')
        lines.append('# TYPE mem_used gauge')
        lines.append(f'mem_used{{host="{host}"}} {data["mem_used_bytes"]}')

        # Physical CPUs
        lines.append('# HELP system_n_physical_cpus Telegraf collected metric')
        lines.append('# TYPE system_n_physical_cpus gauge')
        lines.append(f'system_n_physical_cpus{{host="{host}"}} {data["physical_cpus"]}')

        # CPU per-core
        lines.append('# HELP cpu_usage_active Telegraf collected metric')
        lines.append('# TYPE cpu_usage_active gauge')
        for i, val in enumerate(data["cpu_cores"]):
            lines.append(f'cpu_usage_active{{cpu="cpu{i}",host="{host}"}} {val}')

        # GPUs
        if data["gpus"]:
            lines.append('# HELP nvidia_smi_utilization_gpu Telegraf collected metric')
            lines.append('# TYPE nvidia_smi_utilization_gpu untyped')
            for g in data["gpus"]:
                idx = g["index"]
                name = g["name"]
                lines.append(f'nvidia_smi_utilization_gpu{{host="{host}",index="{idx}",name="{name}"}} {g["util_percent"]}')

            lines.append('# HELP nvidia_smi_memory_used Telegraf collected metric')
            lines.append('# TYPE nvidia_smi_memory_used untyped')
            for g in data["gpus"]:
                idx = g["index"]
                name = g["name"]
                lines.append(f'nvidia_smi_memory_used{{host="{host}",index="{idx}",name="{name}"}} {int(g["vram_used_mb"])}')

            lines.append('# HELP nvidia_smi_memory_total Telegraf collected metric')
            lines.append('# TYPE nvidia_smi_memory_total untyped')
            for g in data["gpus"]:
                idx = g["index"]
                name = g["name"]
                lines.append(f'nvidia_smi_memory_total{{host="{host}",index="{idx}",name="{name}"}} {int(g["vram_total_mb"])}')

            lines.append('# HELP nvidia_smi_temperature_gpu Telegraf collected metric')
            lines.append('# TYPE nvidia_smi_temperature_gpu untyped')
            for g in data["gpus"]:
                idx = g["index"]
                name = g["name"]
                lines.append(f'nvidia_smi_temperature_gpu{{host="{host}",index="{idx}",name="{name}"}} {int(g["temp_c"])}')

            lines.append('# HELP nvidia_smi_power_draw Telegraf collected metric')
            lines.append('# TYPE nvidia_smi_power_draw untyped')
            for g in data["gpus"]:
                idx = g["index"]
                name = g["name"]
                lines.append(f'nvidia_smi_power_draw{{host="{host}",index="{idx}",name="{name}"}} {g["power_w"]}')

        lines.append('')
        return '\n'.join(lines)

    def get_telemetry_dict(self) -> dict:
        data = self.sample_hardware()
        return {
            "status": "online",
            "hostname": data["hostname"],
            "platform": platform.system(),
            "cpu": {
                "util_percent": data["cpu_avg"],
                "cores": len(data["cpu_cores"]),
                "physical_cpus": data["physical_cpus"]
            },
            "ram": {
                "total_gb": data["mem_total_gb"],
                "used_gb": data["mem_used_gb"],
                "free_gb": round(data["mem_total_gb"] - data["mem_used_gb"], 1)
            },
            "gpus": data["gpus"]
        }

    def start(self, host="0.0.0.0", port=None):
        if port is None:
            port = int(config.get("telemetry_port", DEFAULT_TELEMETRY_PORT))

        with self._lock:
            if self._server:
                return

            try:
                server = ThreadingHTTPServer((host, port), TelemetryHandler)
                server.telemetry_manager = self
                self._server = server
                self._thread = threading.Thread(target=server.serve_forever, name="LAASTelemetryServer", daemon=True)
                self._thread.start()
                log.info("LAAS Telegraf-compatible Telemetry Server listening on http://%s:%d/metrics", host, port)
            except Exception as e:
                log.warning("Could not start Telemetry Server on %s:%d: %s", host, port, e)

    def stop(self):
        with self._lock:
            if self._server:
                try:
                    self._server.shutdown()
                    self._server.server_close()
                except Exception:
                    pass
                self._server = None
                self._thread = None
                log.info("LAAS Telemetry Server stopped.")


telemetry_server = TelemetryServer()
