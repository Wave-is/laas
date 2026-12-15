"""Optional Claude Code CLI integration configured via ~/.claude/settings.json."""
import os
import shutil
from pathlib import Path
from ..base import AgentRuntimeAdapter, Result, Support, probe, unsupported
from ...agent_sync import preview_merge
from ...i18n import tr
from ...model_server import effective_api_key
from ...storage import read_document
from ...supervisor import supervisor


def _anthropic_base_url(endpoint: str) -> str:
    value = str(endpoint or '').strip().rstrip('/')
    if value.endswith('/v1'):
        value = value[:-3]
    return value


class ClaudeCodeAdapter(AgentRuntimeAdapter):
    def detect(self):
        exe = self.settings.get('executable') or shutil.which('claude')
        self.command = [exe] if exe else []
        self.frontends = [{
            'id': 'claude-code-terminal',
            'runtime_id': self.id,
            'name': tr('Claude Code — терминал'),
            'type': 'terminal',
            'optional': True,
            'status': 'INSTALLED' if exe else 'NOT INSTALLED',
        }]
        if not exe:
            return unsupported(tr('Claude Code не установлен (необязательный агент). Чтобы использовать его, установите Claude Code и нажмите «Найти агенты заново».'))
        try:
            self.version = probe(self.command + ['--version'])
            self.help_text = probe(self.command + ['--help'])
            return Result(Support.SUPPORTED, tr('Claude Code найден'), {'version': self.version})
        except Exception as exc:
            return Result(Support.DEGRADED, tr('Claude Code найден, но не отвечает на проверку версии: {error}', error=exc))

    def get_config_locations(self, workspace=None):
        root = Path(os.environ.get('CLAUDE_CONFIG_DIR') or (Path.home() / '.claude'))
        return Result(Support.SUPPORTED, data={'user': str(root / 'settings.json')})

    def configure_model_provider(self, models, cluster_models=None):
        enabled = [m for m in list(models or []) + list(cluster_models or [])
                   if getattr(m, 'id', 'none') != 'none' and getattr(m, 'status', 'enabled') != 'disabled']
        if not enabled:
            return unsupported(tr('Сначала добавьте активный профиль модели в Station.'))
        return self.configure_model_binding(enabled[0])

    def configure_model_binding(self, model):
        endpoint = getattr(model, 'effective_endpoint', model.endpoint)
        base_url = _anthropic_base_url(endpoint)
        key = effective_api_key()
        path = self.get_config_locations().data['user']
        updates = [
            (['model'], model.backend_model_id),
            (['env', 'ANTHROPIC_BASE_URL'], base_url),
            (['env', 'ANTHROPIC_AUTH_TOKEN'], key),
            (['env', 'ANTHROPIC_API_KEY'], key),
            (['env', 'ANTHROPIC_DEFAULT_SONNET_MODEL'], model.backend_model_id),
            (['env', 'ANTHROPIC_DEFAULT_HAIKU_MODEL'], model.backend_model_id),
            (['env', 'ANTHROPIC_DEFAULT_OPUS_MODEL'], model.backend_model_id),
        ]
        return Result(Support.SUPPORTED, data=preview_merge(path, updates))

    def binding_ready(self, model):
        try:
            doc = read_document(Path(self.get_config_locations().data['user']), {})
        except Exception:
            return False
        endpoint = _anthropic_base_url(getattr(model, 'effective_endpoint', model.endpoint))
        env = doc.get('env', {}) if isinstance(doc, dict) else {}
        return (
            isinstance(doc, dict)
            and doc.get('model') == model.backend_model_id
            and isinstance(env, dict)
            and env.get('ANTHROPIC_BASE_URL') == endpoint
        )

    def start(self, workspace=None, model=None):
        if not self.command:
            return unsupported(tr('Claude Code не установлен. Установите его и нажмите «Найти агенты заново».'))
        args = list(self.command)
        env = dict(self.process_environment())
        cfg_dir = str(Path(self.get_config_locations().data['user']).parent)
        env['CLAUDE_CONFIG_DIR'] = cfg_dir
        if model:
            if '--model' in self.help_text:
                args += ['--model', model.backend_model_id]
            base_url = _anthropic_base_url(getattr(model, 'effective_endpoint', model.endpoint))
            key = effective_api_key()
            env.update(
                ANTHROPIC_BASE_URL=base_url,
                ANTHROPIC_AUTH_TOKEN=key,
                ANTHROPIC_API_KEY=key,
            )
        try:
            return Result(Support.SUPPORTED, data=supervisor.start(
                'agent:' + self.id, args, cwd=workspace, env=env, visible=True
            ))
        except Exception as exc:
            return Result(Support.ERROR, str(exc))
