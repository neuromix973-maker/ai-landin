#!/usr/bin/env python3
"""EXCAVATOR PRO hh.ru salary period normalization, patch V153.
Strict anchors, backup, smoke tests and automatic rollback.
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
import time

R = Path('/opt/excavator-pro/current')
F = R / 'frontend'
MARK = 'EXPRO_HH_SALARY_MODE_V153'
dry = os.environ.get('EXPRO_DRY_RUN') == '1'
paths = [
    'backend/integrations.py',
    'frontend/views.js',
    'frontend/app.js',
    'frontend/server.html',
    'frontend/sw.js'
]
print('=== EXPRO HH.RU SALARY V153 ===',flush=True)
if not R.is_dir():
    sys.exit('STOP: project missing')
if json.loads((F/'version.json').read_text()).get('version') != '1.5.0-rc1':
    sys.exit('STOP: unexpected installed base version')
s = {name:(R/name).read_text(encoding='utf-8') for name in paths}
if MARK in s['frontend/views.js'] or "'salary_mode':" in s['backend/integrations.py']:
    sys.exit('ALREADY INSTALLED OR CUSTOM SALARY MAPPING: no changes')

needle = "'salary_from':sfrom,'salary_to':sto,'currency':curr,'gross':salary.get('gross'),"
if s['backend/integrations.py'].count(needle) != 1:
    sys.exit('STOP: salary mapping anchor differs')
replacement = (
    "'salary_mode':((salary.get('mode') or {}).get('id') "
    "if isinstance(salary.get('mode'),dict) else salary.get('mode')),"
    + needle
)
s['backend/integrations.py'] = s['backend/integrations.py'].replace(needle,replacement)
if s['backend/integrations.py'].count("'salary_mode':") != 1:
    sys.exit('STOP: invalid backend mapping')

src = s['frontend/views.js']
head = 'export function jobCard(v){'
a = src.find(head)
b = src.find('\nexport function ',a+len(head))
if a<0 or b<0:
    sys.exit('STOP: job card boundary not found')
card = src[a:b]
if card.count('esc(salary(v))') != 1:
    sys.exit('STOP: salary call anchor differs')

formatter = """
/* EXPRO_HH_SALARY_MODE_V153 */
function exproHhSalaryText(v) {
  const previous = salary(v);
  if (!v || v.source !== 'hh.ru') return previous;
  const num = x => (x === null || x === undefined || x === '' ||
                    !Number.isFinite(Number(x))) ? null : Number(x);
  const lo = num(v.salary_from), hi = num(v.salary_to);
  if (lo === null && hi === null) return previous;
  const unit = String(v.currency || 'RUR').toUpperCase();
  const symbols = {RUR:'₽', RUB:'₽', BYR:'Br', BYN:'Br', USD:'$', EUR:'€', KZT:'₸'};
  const cur = symbols[unit] || unit;
  const money = x => new Intl.NumberFormat('ru-RU',{maximumFractionDigits:2}).format(x) + ' ' + cur;
  let sum;
  if (lo !== null && hi !== null && lo === hi) sum = money(lo);
  else if (lo !== null && hi !== null) sum = 'от ' + money(lo) + ' — ' + money(hi);
  else if (lo !== null) sum = 'от ' + money(lo);
  else sum = 'до ' + money(hi);
  const mode = String(v.salary_mode || '').toUpperCase();
  const periods = {HOUR:'/час',SHIFT:'/смену',MONTH:'/мес.',ROTATION:'/вахту',SERVICE:'/услугу'};
  const period = periods[mode] || '';
  const tax = v.gross === true ? ' · до вычета налогов' :
              v.gross === false ? ' · на руки*' : '';
  return sum + (period ? ' ' + period : '') + tax;
}
"""
card = card.replace('esc(salary(v))','esc(exproHhSalaryText(v))')
s['frontend/views.js'] = src[:a] + formatter + card + src[b:]
if s['frontend/views.js'].count(MARK)!=1:
    sys.exit('STOP: formatter insertion failed')

def bump(name,pattern,newvalue):
    old = s[name]
    matches = list(re.finditer(pattern,old))
    if len(matches)!=1:
        sys.exit('STOP: cache marker mismatched in ' + name + ': ' + str(len(matches)))
    m=matches[0]
    s[name]=old[:m.start()]+newvalue+old[m.end():]
bump('frontend/app.js',r'views\.js\?v=[\w.-]+','views.js?v=153salary1')
bump('frontend/server.html',r'app\.js\?v=[\w.-]+','app.js?v=153salary1')
bump('frontend/sw.js',r'expro-shell-v[\w.-]+','expro-shell-v153salary1')

try:
    compile(s['backend/integrations.py'],'integrations.py','exec')
except SyntaxError as e:
    sys.exit('STOP: backend syntax failed: '+str(e))
for name in ('frontend/views.js','frontend/app.js','frontend/sw.js'):
    result=subprocess.run(
        ['node','--check','--input-type=module'],
        input=s[name],text=True,capture_output=True
    )
    if result.returncode:
        sys.exit('STOP: JS syntax failed '+name+': '+result.stderr[:300])

# Unit checks isolated from actual UI and services.
test_js = formatter + """
function salary(v){return 'old';}
const hourly={source:'hh.ru',salary_from:750,salary_to:750,currency:'RUR',gross:false,salary_mode:'HOUR'};
const monthly={source:'hh.ru',salary_from:54000,salary_to:80000,currency:'RUR',gross:true,salary_mode:'MONTH'};
const legacy={source:'EX PRO',salary_from:1000};
const byn={source:'hh.ru',salary_from:3500,salary_to:null,currency:'BYR',gross:true,salary_mode:'MONTH'};
if (!exproHhSalaryText(hourly).includes('750 ₽ /час')) throw Error('hourly');
if (exproHhSalaryText(hourly).includes('—')) throw Error('duplicate');
if (!exproHhSalaryText(monthly).includes('/мес.')) throw Error('month');
if (exproHhSalaryText(legacy)!=='old') throw Error('local override');
if (!exproHhSalaryText(byn).includes('Br /мес.')) throw Error('currency');
"""
qa=subprocess.run(['node','-'],input=test_js,text=True,capture_output=True)
if qa.returncode:
    sys.exit('STOP: salary test failed: '+qa.stderr[:400])
print('PREFLIGHT: Python JS tests PASS',flush=True)
if dry:
    sys.exit('DRY RUN PASS — no changes')

# Validate API and payment state BEFORE changing files.
base='http://127.0.0.1:18450'
def read_json(url):
    with urlopen(url,timeout=15) as res:
        return json.load(res)
before=read_json(base+'/api/public/platform')
if (before.get('price_rub'),before.get('period_days')) != (399,30):
    sys.exit('STOP: unexpected tariff before deployment')
if 'registered_users' in before:
    sys.exit('STOP: privacy guard failed before deployment')

backup=Path('/opt/excavator-pro/backups') / ('hh-salary-v153-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True,mode=0o700)
for name in paths:
    dest=backup/name
    dest.parent.mkdir(parents=True,exist_ok=True)
    shutil.copy2(R/name,dest)

def write(name,value):
    p=R/name
    st=p.stat()
    tmp=p.with_name(p.name+'.v153tmp')
    if tmp.exists():
        raise RuntimeError('Temporary file already exists: '+str(tmp))
    fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,stat.S_IMODE(st.st_mode))
    with os.fdopen(fd,'w',encoding='utf-8') as fh:
        fh.write(value)
    os.chown(tmp,st.st_uid,st.st_gid)
    os.replace(tmp,p)
def restart():
    subprocess.run(['systemctl','restart','excavator-pro'],check=True,timeout=35)
def wait_ready():
    for _ in range(25):
        try:
            health=read_json(base+'/api/health')
            pub=read_json(base+'/api/public/platform')
            if health.get('ok') is not True:
                raise RuntimeError('Health invalid')
            if pub.get('price_rub')!=399 or pub.get('period_days')!=30 or \
               pub.get('payment_configured')!=before.get('payment_configured'):
                raise RuntimeError('Subscription/payment regression')
            if 'registered_users' in pub:
                raise RuntimeError('Public registered_users leak')
            return
        except (OSError,TimeoutError,ValueError):
            time.sleep(1)
    raise RuntimeError('Service did not become healthy')
try:
    for name in paths:
        write(name,s[name])
    restart()
    wait_ready()
    with urlopen(base+'/static/views.js?v=153salary1',timeout=10) as res:
        if MARK not in res.read().decode('utf-8'):
            raise RuntimeError('New UI code not served')
    jobs=read_json(base+'/api/vacancies?q=%D0%BC%D0%B0%D1%88%D0%B8%D0%BD%D0%B8%D1%81%D1%82%20%D1%8D%D0%BA%D1%81%D0%BA%D0%B0%D0%B2%D0%B0%D1%82%D0%BE%D1%80%D0%B0')
    if jobs.get('external_warning'):
        raise RuntimeError('hh.ru integration warning after update')
    hh=[x for x in jobs.get('items',[]) if x.get('source')=='hh.ru']
    if not hh:
        raise RuntimeError('No hh.ru jobs after update')
    if not any(x.get('salary_mode') for x in hh):
        raise RuntimeError('API did not expose hh salary mode')
except Exception as exc:
    for name in paths:
        shutil.copy2(backup/name,R/name)
    try:
        restart()
    except Exception:
        pass
    sys.exit('ROLLBACK DONE: '+str(exc))

print('=== EXPRO HH SALARY V153 PASS ===',flush=True)
print('HH JOBS RECEIVED:',len(hh))
print('HH SALARY MODE:',next((x.get('salary_mode') for x in hh if x.get('salary_mode')),None))
print('HOURLY: 750 ₽ /час (not 750 ₽ per month)')
print('EQUAL LIMITS: NO DUPLICATE')
print('LOCAL JOBS: EXISTING FORMAT')
print('PRICE: 399 RUB / 30 DAYS')
print('BACKUP:',backup)
print('DB, OWNER, HH TOKEN, AI, PAYMENTS: UNCHANGED')
