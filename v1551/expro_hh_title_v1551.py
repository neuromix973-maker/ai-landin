#!/usr/bin/env python3
"""EXCAVATOR PRO V155.1: hh.ru title-restricted search for excavator queries.

Safely extends the params immediately before the existing hh.ru GET. No secrets
are printed. Backups, syntax QA, live search regression and rollback included.
"""
from pathlib import Path
from datetime import datetime
from urllib.parse import urlencode
from urllib.request import urlopen
import ast
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time

ROOT = Path(os.getenv('EXPRO_ROOT', '/opt/excavator-pro/current'))
SRC = ROOT / 'backend/integrations.py'
DRY = os.getenv('EXPRO_DRY_RUN') == '1'
MARK = 'EXPRO_HH_TITLE_V1551_20261207'
print('=== EXPRO HH TITLE V155.1 ===', flush=True)

if not SRC.is_file() or SRC.is_symlink():
    sys.exit('STOP: integrations.py missing or symlink')
if not (ROOT / 'frontend/version.json').is_file():
    sys.exit('STOP: frontend version unavailable')
version = json.loads((ROOT / 'frontend/version.json').read_text(encoding='utf-8'))
if version.get('version') != '1.5.0-rc1':
    sys.exit('STOP: unexpected version: ' + str(version.get('version')))
source = SRC.read_text(encoding='utf-8')
if MARK in source:
    sys.exit('STOP: V155.1 already installed')

# Locate the actual hh_search() scope, not unrelated requests in other handlers.
try:
    old_tree = ast.parse(source)
except SyntaxError as exc:
    sys.exit('STOP: current integrations.py has syntax error: ' + str(exc))
funcs = [x for x in old_tree.body
         if isinstance(x, (ast.FunctionDef, ast.AsyncFunctionDef))
         and x.name == 'hh_search']
if len(funcs) != 1:
    sys.exit('STOP: hh_search() not uniquely found')
func = funcs[0]
lines = source.splitlines(keepends=True)
start, end = func.lineno - 1, func.end_lineno
candidates = [i for i in range(start, end)
              if "https://api.hh.ru/vacancies" in lines[i]
              and 'client.get(' in lines[i]
              and 'params=params' in lines[i]]
if len(candidates) != 1:
    sys.exit('STOP: hh.ru GET call not uniquely found in hh_search')
i = candidates[0]
line = lines[i]
indent = line[:len(line)-len(line.lstrip())]
if not re.search(r'\btry\s*:\s*r\s*=\s*await\s+client\.get\(', line):
    sys.exit('STOP: expected inline try/GET line changed')
if len(indent) < 4 or not indent.isspace():
    sys.exit('STOP: unexpected indentation')

# The mode comes from the request params (not hard-coded q variable names).
# For other job queries the existing params are unchanged.
injected = (
    indent + '# ' + MARK + '\n'
    + indent + "if 'экскаватор' in str(params.get('text', '')).casefold():\n"
    + indent + "    params['search_field'] = 'name'\n"
)
new_source = ''.join(lines[:i]) + injected + ''.join(lines[i:])
if new_source.count(MARK) != 1:
    sys.exit('STOP: invalid marker insertion')
try:
    parsed = ast.parse(new_source)
    compile(parsed, str(SRC), 'exec')
except SyntaxError as exc:
    sys.exit('STOP: patched Python syntax failed: ' + str(exc))

# Local semantic test of the injected expression.
for query, expected in [
    ('машинист экскаватора', True),
    ('машинист экскаватора-погрузчика', True),
    ('Экскаваторщик', True),
    ('машинист бульдозера', False),
    ('водитель погрузчика', False),
]:
    params = {'text': query}
    if 'экскаватор' in str(params.get('text', '')).casefold():
        params['search_field'] = 'name'
    if ('search_field' in params) != expected:
        sys.exit('STOP: local search logic test failed')
print('PREFLIGHT: TARGET + PYTHON SYNTAX + QUERY QA PASS', flush=True)
if DRY:
    print('DRY RUN PASS — NO CHANGES', flush=True)
    sys.exit(0)
if ROOT != Path('/opt/excavator-pro/current'):
    sys.exit('STOP: non-production root can only be used for dry run')

BASE = 'http://127.0.0.1:18450'
def get_json(path):
    with urlopen(BASE + path, timeout=20) as response:
        if response.status != 200:
            raise RuntimeError('HTTP ' + str(response.status) + ' at ' + path[:40])
        return json.load(response)

platform_before = get_json('/api/public/platform')
if ((platform_before.get('price_rub'), platform_before.get('period_days'))
        != (399, 30) or 'registered_users' in platform_before):
    sys.exit('STOP: subscription/privacy preflight failed')
if get_json('/api/health').get('ok') is not True:
    sys.exit('STOP: service unhealthy before deployment')

backup = Path('/opt/excavator-pro/backups') / ('hh-title-v1551-' + datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True, mode=0o700)
shutil.copy2(SRC, backup / 'integrations.py')

statinfo = SRC.stat()
temp = SRC.with_name(SRC.name + '.v1551tmp')
if temp.exists():
    sys.exit('STOP: temporary file already exists: ' + str(temp))

def restart():
    subprocess.run(['systemctl', 'restart', 'excavator-pro'], check=True, timeout=60)

def ready():
    for _ in range(25):
        try:
            if get_json('/api/health').get('ok') is True:
                return
        except (OSError, ValueError, TimeoutError):
            pass
        time.sleep(1)
    raise RuntimeError('service did not become healthy')

try:
    fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY,
                 stat.S_IMODE(statinfo.st_mode))
    with os.fdopen(fd, 'w', encoding='utf-8') as file:
        file.write(new_source)
    os.chown(temp, statinfo.st_uid, statinfo.st_gid)
    os.replace(temp, SRC)
    restart()
    ready()
    region_query = urlencode({'q': 'машинист экскаватора', 'region': 'Уфа'})
    jobs = get_json('/api/vacancies?' + region_query)
    if jobs.get('external_warning') or not jobs.get('external_available'):
        raise RuntimeError('hh.ru search unavailable or warning: ' + str(jobs.get('external_warning'))[:180])
    titles = [str(v.get('title') or '') for v in jobs.get('items', [])
              if v.get('source') == 'hh.ru']
    if not titles:
        raise RuntimeError('No hh.ru jobs after title restriction')
    unrelated = [t for t in titles if 'экскаватор' not in t.casefold()]
    if unrelated:
        raise RuntimeError('Unrelated job titles after patch: ' + repr(unrelated[:3]))
    platform_after = get_json('/api/public/platform')
    if platform_after != platform_before:
        raise RuntimeError('Subscription or privacy API changed')
except Exception as exc:
    try:
        if temp.exists():
            temp.unlink()
        shutil.copy2(backup / 'integrations.py', SRC)
        restart()
        ready()
        sys.exit('ROLLBACK DONE: ' + str(exc))
    except SystemExit:
        raise
    except Exception as secondary:
        sys.exit('ROLLBACK FAILED — inspect service immediately: ' + str(exc) + ' / ' + str(secondary))

print('=== EXPRO HH TITLE V155.1 PASS ===', flush=True)
print('UFA RELEVANT HH JOBS:', len(titles))
print('UFA HH FOUND:', jobs.get('found_external'))
print('UNRELATED JOB TITLES: 0 ON FIRST PAGE')
print('PRICE: 399 RUB / 30 DAYS')
print('DB / HH TOKEN / USERS / AI / PAYMENTS: UNCHANGED')
print('BACKUP:', backup)
