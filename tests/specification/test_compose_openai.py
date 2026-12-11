"""Compose supplies optional OpenAI credentials without baking in a secret."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest

ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not shutil.which('docker'), reason='requires Docker Compose CLI')


@pytest.mark.parametrize('dotenv_key,host_key,expected', [
    ('', None, ''),
    ('test-dotenv-key', None, 'test-dotenv-key'),
    ('test-dotenv-key', 'test-host-key', 'test-host-key'),
])
def test_openai_key_from_host_or_dotenv(tmp_path, dotenv_key, host_key, expected):
    dotenv = tmp_path / '.env'
    dotenv.write_text(f'OPENAI_API_KEY={dotenv_key}\n')
    env = os.environ.copy()
    env.pop('OPENAI_API_KEY', None)
    if host_key is not None:
        env['OPENAI_API_KEY'] = host_key
    result = subprocess.run(
        ['docker', 'compose', '--env-file', str(dotenv), '-f', str(ROOT / 'compose.yaml'),
         'config', '--format', 'json'],
        env=env, check=True, capture_output=True, text=True,
    )
    services = json.loads(result.stdout)['services']
    webui = services['open-webui']['environment']
    assert webui['OPENAI_API_KEY'] == expected
    assert webui['OPENAI_API_BASE_URL'] == 'https://api.openai.com/v1'
    assert webui['ENABLE_OPENAI_API'] == 'true'
    assert webui['ENABLE_PERSISTENT_CONFIG'] == 'false'
    assert webui['OLLAMA_BASE_URL'] == 'http://ollama:11434'
    assert json.loads(webui['TOOL_SERVER_CONNECTIONS'])[0]['info']['id'] == 'netdisco'
    assert all('OPENAI_API_KEY' not in service.get('environment', {})
               for name, service in services.items() if name != 'open-webui')
