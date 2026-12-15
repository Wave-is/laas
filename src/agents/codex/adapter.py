"""Optional OpenAI Codex CLI integration launched against Station OpenAI-compatible API."""
import os
import shutil
from pathlib import Path
from ..base import AgentRuntimeAdapter, Result, Support, probe, unsupported
from ...i18n import tr
from ...model_server import effective_api_key
from ...supervisor import supervisor


class CodexAdapter(AgentRuntimeAdapter):
    def detect(self):
        exe = self.settings.get('executable') or shutil.which('codex')
        self.command = [exe] if exe else []
        self.frontends = [{
            'id': 'codex-terminal',
            'runtime_id': self.id,
            'name': tr('Codex CLI — терминал'),
            'type': 'terminal',
            'optional': True,
            'status': 'INSTALLED' if exe else 'NOT INSTALLED',
        }]
        if not exe:
            return unsupported(tr('OpenAI Codex CLI не установлен (необязательный агент). Чтобы использовать его, установите Codex CLI и нажмите «Найти агенты заново».'))
        try:
            self.version = probe(self.command + ['--version'])
            self.help_text = probe(self.command + ['--help'])
            return Result(Support.SUPPORTED, tr('OpenAI Codex CLI найден'), {'version': self.version})
        except Exception as exc:
            return Result(Support.DEGRADED, tr('OpenAI Codex CLI найден, но не отвечает на проверку версии: {error}', error=exc))

    def get_config_locations(self, workspace=None):
        root = Path(os.environ.get('CODEX_HOME') or (Path.home() / '.codex'))
        return Result(Support.SUPPORTED, data={'user': str(root / 'config.toml')})

    def start(self, workspace=None, model=None):
        if not self.command:
            return unsupported(tr('OpenAI Codex CLI не установлен. Установите его и нажмите «Найти агенты заново».'))
        args = list(self.command)
        env = dict(self.process_environment())
        env['CODEX_HOME'] = str(Path(self.get_config_locations().data['user']).parent)
        if model:
            if '--model' in self.help_text:
                args += ['--model', model.backend_model_id]
            endpoint = getattr(model, 'effective_endpoint', model.endpoint)
            key = effective_api_key()
            env.update(OPENAI_BASE_URL=endpoint, OPENAI_API_KEY=key)
        try:
            return Result(Support.SUPPORTED, data=supervisor.start(
                'agent:' + self.id, args, cwd=workspace, env=env, visible=True
            ))
        except Exception as exc:
            return Result(Support.ERROR, str(exc))
