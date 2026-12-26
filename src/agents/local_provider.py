"""OpenAI-compatible provider records shared by Pi and OpenClaw adapters."""
import hashlib
import re
from ..model_server import effective_api_key


def provider_id(model):
    slug = re.sub('[^a-z0-9-]', '-', model.id.lower()).strip('-')[:40] or 'model'
    return 'local-agent-station-' + slug + '-' + hashlib.sha256(model.id.encode()).hexdigest()[:8]


def provider_record(model):
    provider = getattr(model, 'provider_type', 'llama_cpp')
    is_seppia = provider == 'seppia'
    is_strata = provider == 'strata'
    endpoint = getattr(model, 'effective_endpoint', model.endpoint)
    vision_on = bool(model.vision and model.qualified) or (
        is_seppia and getattr(model, 'seppia_vision_mode', 'off') in ('on', 'auto')
    )
    max_tokens = min(16384 if (is_seppia or is_strata) else 4096, max(1, model.context // 4))
    return {
        'baseUrl': endpoint, 'api': 'openai-completions', 'apiKey': effective_api_key(),
        'models': [{
            'id': model.backend_model_id, 'name': model.name,
            'reasoning': True if (is_seppia or is_strata) else bool(getattr(model, 'reasoning', False)),
            'input': ['text', 'image'] if vision_on else ['text'],
            'contextWindow': model.context,
            'maxTokens': max_tokens,
            'cost': {'input': 0, 'output': 0, 'cacheRead': 0, 'cacheWrite': 0},
            'compat': {'supportsDeveloperRole': False, 'supportsStore': False,
                       'supportsReasoningEffort': False, 'maxTokensField': 'max_tokens'},
        }],
    }


def enabled_models(models):
    return [m for m in models if m.id != 'none' and m.status != 'disabled']
