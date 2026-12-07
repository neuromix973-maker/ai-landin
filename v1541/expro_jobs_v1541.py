#!/usr/bin/env python3
"""EXCAVATOR PRO V154.1: relevant hh.ru job titles and MAX compact listing.

Front-end only; fail closed; no service restart, DB or credential changes.
"""
from pathlib import Path
from datetime import datetime
from urllib.request import urlopen
import json
import os
import re
import shutil
import stat
import subprocess
import sys

ROOT = Path(os.getenv('EXPRO_ROOT', '/opt/excavator-pro/current'))
F = ROOT / 'frontend'
FILES = ['views.js', 'style.css', 'app.js', 'server.html', 'sw.js']
DRY = os.getenv('EXPRO_DRY_RUN') == '1'
MARK = 'EXPRO_MAX_JOBS_V1541_20261207'
print('=== EXPRO JOBS V154.1 ===', flush=True)
if not F.is_dir() or not (F / 'version.json').is_file():
    sys.exit('STOP: frontend directory missing')
if json.loads((F / 'version.json').read_text(encoding='utf-8')).get('version') != '1.5.0-rc1':
    sys.exit('STOP: unexpected project version')
s = {name:(F / name).read_text(encoding='utf-8') for name in FILES}
if MARK in s['views.js'] or MARK in s['style.css']:
    sys.exit('STOP: V154.1 already installed')
if 'EXPRO_HH_SALARY_MODE_V153' not in s['views.js']:
    sys.exit('STOP: salary V153 is missing')

view = s['views.js']
start = view.find('export function renderJobs(){')
end = view.find('\nexport function ',start+1) if start >= 0 else -1
if start < 0 or end < 0:
    sys.exit('STOP: renderJobs function boundaries not found')
section = view[start:end]
COUNT = 'const n=state.vacancies.length;'
LIST = "state.vacancies.map(jobCard).join('')"
if section.count(COUNT) != 1 or section.count(LIST) != 1:
    sys.exit('STOP: renderJobs list/count anchors differ')
helper = '''/* EXPRO_MAX_JOBS_V1541_20261207 */
function exproIsRelevantJob(v) {
  // An exact excavator search should not include an unrelated laborer or bulldozer job.
  if (!v || v.source !== 'hh.ru' || !/экскаватор/i.test(String(state.query || ''))) return true;
  const t = String(v.title || '');
  return /экскаватор/i.test(t) && /(машинист|экскаваторщик|оператор|водитель)/i.test(t);
}
'''
section = section.replace(COUNT, 'const shown=state.vacancies.filter(exproIsRelevantJob);\nconst n=shown.length;')
section = section.replace(LIST, "shown.map(jobCard).join('')")
view = view[:start] + helper + section + view[end:]
if view.count(MARK) != 1:
    sys.exit('STOP: new filter was not placed exactly once')
s['views.js'] = view

css = '''
/* EXPRO_MAX_JOBS_V1541_20261207 */
@media(max-width:739px) {
  .job-card{padding:12px 13px!important;margin:9px 0!important;border-radius:16px!important}
  .job-card .job-title{font-size:19px!important;line-height:1.19!important;overflow-wrap:anywhere}
  .job-card .job-salary{font-size:17px!important;line-height:1.3!important;margin:9px 0 6px!important}
  .job-card .tags{gap:5px!important;margin:7px 0!important}
  .job-card .tag{font-size:11px!important;padding:4px 7px!important}
  .job-card .job-actions{gap:6px!important;margin-top:9px!important}
  .job-card .job-actions button,.job-card .job-actions a{
    font-size:13px!important;padding:9px 11px!important;min-height:42px!important
  }
  .job-card .job-source{font-size:11px!important;margin-top:5px!important}
  .content{padding-bottom:calc(185px + env(safe-area-inset-bottom))!important}
}
'''
if '.job-card{' not in s['style.css']:
    sys.exit('STOP: job card CSS selector absent')
s['style.css'] += css

def bump(name, regex, new):
    found=list(re.finditer(regex,s[name]))
    if len(found) != 1:
        sys.exit('STOP: cache marker mismatch in '+name)
    m=found[0]
    s[name]=s[name][:m.start()]+new+s[name][m.end():]
bump('app.js',r'views\.js\?v=[\w.-]+','views.js?v=1541jobs1')
bump('server.html',r'app\.js\?v=[\w.-]+','app.js?v=1541jobs1')
bump('server.html',r'style\.css\?v=[\w.-]+','style.css?v=1541jobs1')
bump('sw.js',r'expro-shell-v[\w.-]+','expro-shell-v1541jobs1')
for name in ('views.js','app.js','sw.js'):
    result = subprocess.run(['node','--check','--input-type=module'],input=s[name],text=True,capture_output=True)
    if result.returncode:
        sys.exit('STOP: JS syntax error in '+name+': '+result.stderr[:250])
qa=helper+'''
const state={query:'машинист экскаватора'};
const ok=x=>{if(!x)throw Error('Title filter test failed')};
ok(!exproIsRelevantJob({source:'hh.ru',title:'Подсобный рабочий (в ХМАО)'}));
ok(!exproIsRelevantJob({source:'hh.ru',title:'Машинист бульдозера'}));
ok(exproIsRelevantJob({source:'hh.ru',title:'Машинист экскаватора Komatsu 3000'}));
ok(exproIsRelevantJob({source:'hh.ru',title:'Экскаваторщик'}));
ok(exproIsRelevantJob({source:'EX PRO',title:'Местное объявление'}));
state.query='машинист бульдозера';
ok(exproIsRelevantJob({source:'hh.ru',title:'Машинист бульдозера'}));
'''
test=subprocess.run(['node','-'],input=qa,text=True,capture_output=True)
if test.returncode:
    sys.exit('STOP: relevance QA failed: '+test.stderr[:250])
print('PREFLIGHT: JS + RELEVANCE + CACHE PASS',flush=True)
if DRY:
    print('DRY RUN PASS — NO CHANGES',flush=True)
    sys.exit(0)
if ROOT != Path('/opt/excavator-pro/current'):
    sys.exit('STOP: custom root only allowed for dry run')
with urlopen('http://127.0.0.1:18450/api/public/platform',timeout=10) as res:
    before=json.load(res)
if (before.get('price_rub'),before.get('period_days')) != (399,30) or 'registered_users' in before:
    sys.exit('STOP: tariff or privacy preflight')
backup=Path('/opt/excavator-pro/backups') / ('jobs-v1541-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True,mode=0o700)
for name in FILES:
    shutil.copy2(F/name,backup/name)

def safe_write(name,value):
    dest=F/name
    st=dest.stat()
    temp=dest.with_name(dest.name+'.v1541tmp')
    if temp.exists():raise RuntimeError('stale temp file: '+str(temp))
    fd=os.open(temp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,stat.S_IMODE(st.st_mode))
    with os.fdopen(fd,'w',encoding='utf-8') as fp:fp.write(value)
    os.chown(temp,st.st_uid,st.st_gid)
    os.replace(temp,dest)

try:
    for name in FILES:safe_write(name,s[name])
    for name in ('views.js','style.css'):
        with urlopen('http://127.0.0.1:18450/static/'+name+'?v=1541jobs1',timeout=10) as res:
            if MARK not in res.read().decode('utf-8'):
                raise RuntimeError('new '+name+' not publicly served')
    with urlopen('http://127.0.0.1:18450/api/public/platform',timeout=10) as res:
        after=json.load(res)
    if after != before:raise RuntimeError('public platform API changed')
except Exception as exc:
    for name in FILES:shutil.copy2(backup/name,F/name)
    sys.exit('ROLLBACK DONE: '+str(exc))
print('=== EXPRO JOBS V154.1 PASS ===',flush=True)
print('RELEVANCE: EXCAVATOR JOB TITLES ONLY ON EXCAVATOR QUERY')
print('MOBILE: COMPACT JOB CARDS, SAFE BOTTOM PADDING')
print('PRICE: 399 RUB / 30 DAYS')
print('DB / AI / HH TOKEN / PAYMENTS: UNCHANGED')
print('BACKUP:',backup)
