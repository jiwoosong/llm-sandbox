"""Keep generated state writable; the host model and config stay read-only."""
import json
import os
from pathlib import Path

state = Path('/data')
(state / 'cache').mkdir(parents=True, exist_ok=True)
config = json.loads(Path('/config/basalt_config.json').read_text())
config['server']['host'] = '0.0.0.0'
target = state / 'basalt_config.json'
target.write_text(json.dumps(config, indent=2) + '\n')
binary = '/opt/basalt/bin/basalt'
os.execv(binary, [binary, 'serve', '--config', str(target),
                 '--api-key-file', '/run/secrets/basalt-api-key'])
