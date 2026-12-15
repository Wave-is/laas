"""Optional OpenCode CLI integration using opencode.json OpenAI-compatible provider."""
import os
import shutil
from pathlib import Path
from ..base import AgentRuntimeAdapter, Result, Support, probe, unsupported
from ...agent_sync import preview_merge
from ...i18n import tr
from ...model_server import effective_api_key
from ...storage import read_document
from ...supervisor import supervisor


def _opencode_provider_payload(models, base_url: str) -> dict:
    model_map = {}
    for m in models:
        ctx = int(getattr(m, 'context', 32768) or 32768)
        model_map[m.backend_model_id] = {
            'name': m.name,
            'limit': {
                'context': ctx,
                'output': min(16384, max(1024, ctx // 4)),
            },
        }
    return {
        'npm': '@ai-sdk/openai-compatible',
        'name': 'Local Agent AI Station',
        'options': {
            'baseURL': base_url,
            'apiKey': effective_api_key(),
        },
        'models': model_map,
    }


class OpenCodeAdapter(AgentRuntimeAdapter):
    def detect(self):
        exe = self.settings.get('executable') or shutil.which('opencode')
        self.command = [exe] if exe else []
        self.frontends = [{
            'id': 'opencode-terminal',
            'runtime_id': self.id,
            'name': tr('OpenCode — терминал'),
            'type': 'terminal',
            'optional': True,
            'status': 'INSTALLED' if exe else 'NOT INSTALLED',
        }]
        if not exe:
            return unsupported(tr('OpenCode не установлен (необязательный агент). Чтобы использовать его, установите OpenCode и нажмите «Найти агенты заново».'))
        try:
            self.version = probe(self.command + ['--version'])
            self.help_text = probe(self.command + ['--help'])
            return Result(Support.SUPPORTED, tr('OpenCode найден'), {'version': self.version})
        except Exception as exc:
            return Result(Support.DEGRADED, tr('OpenCode найден, но не отвечает на проверку версии: {error}', error=exc))

    def get_config_locations(self, workspace=None):
        root = Path(os.environ.get('OPENCODE_CONFIG_DIR') or (Path.home() / '.config' / 'opencode'))
        return Result(Support.SUPPORTED, data={'user': str(root / 'opencode.json')})

    def configure_model_provider(self, models, cluster_models=None):
        enabled = [m for m in list(models or []) + list(cluster_models or [])
                   if getattr(m, 'id', 'none') != 'none' and getattr(m, 'status', 'enabled') != 'disabled']
        if not enabled:
            return unsupported(tr('Сначала добавьте активный профиль модели в Station.'))
        endpoint = getattr(enabled[0], 'effective_endpoint', enabled[0].endpoint)
        path = self.get_config_locations().data['user']
        updates = [(['provider', 'laas'], _opencode_provider_payload(enabled, endpoint))]
        return Result(Support.SUPPORTED, data=preview_merge(path, updates))

    def configure_model_binding(self, model):
        endpoint = getattr(model, 'effective_endpoint', model.endpoint)
        path = self.get_config_locations().data['user']
        updates = [
            (['provider', 'laas'], _opencode_provider_payload([model], endpoint)),
            (['model'], f'laas/{model.backend_model_id}'),
        ]
        return Result(Support.SUPPORTED, data=preview_merge(path, updates))

    def binding_ready(self, model):
        try:
            doc = read_document(Path(self.get_config_locations().data['user']), {})
        except Exception:
            return False
        endpoint = getattr(model, 'effective_endpoint', model.endpoint)
        options = ((doc.get('provider') or {}).get('laas') or {}).get('options') or {}
        return (
            isinstance(doc, dict)
            and doc.get('model') == f'laas/{model.backend_model_id}'
            and options.get('baseURL') == endpoint
        )

    def start(self, workspace=None, model=None):
        if not self.command:
            return unsupported(tr('OpenCode не установлен. Установите его и нажмите «Найти агенты заново».'))
        args = list(self.command)
        env = dict(self.process_environment())
        env['OPENCODE_CONFIG_DIR'] = str(Path(self.get_config_locations().data['user']).parent)
        if model:
            if '--model' in self.help_text:
                args += ['--model', f'laas/{model.backend_model_id}']
            endpoint = getattr(model, 'effective_endpoint', model.endpoint)
            key = effective_api_key()
            env.update(OPENAI_BASE_URL=endpoint, OPENAI_API_KEY=key)
        try:
            return Result(Support.SUPPORTED, data=supervisor.start(
                'agent:' + self.id, args, cwd=workspace, env=env, visible=True
            ))
        except Exception as exc:
            return Result(Support.ERROR, str(exc))
