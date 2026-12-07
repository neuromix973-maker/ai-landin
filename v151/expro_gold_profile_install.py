#!/usr/bin/env python3
"""EXCAVATOR PRO: premium profile enhancement. Fail closed on unexpected structure."""
from pathlib import Path
from datetime import datetime
from urllib.request import urlopen
import json, os, re, shutil, stat, subprocess, sys

ROOT=Path(os.getenv('EXPRO_ROOT','/opt/excavator-pro/current/frontend'))
DRY=os.getenv('EXPRO_DRY')=='1'
FILES=['views.js','style.css','app.js','server.html','sw.js']
s={n:(ROOT/n).read_text(encoding='utf-8') for n in FILES}
version=json.loads((ROOT/'version.json').read_text())
if not DRY and version.get('version')!='1.5.0-rc1':
    sys.exit('STOP: expected V1.5.0-rc1; found '+str(version.get('version')))
if 'NG_EXPRO_GOLD_PROFILE_151' in s['views.js'] or 'NG_EXPRO_GOLD_PROFILE_151' in s['style.css']:
    sys.exit('ALREADY INSTALLED')
start=s['views.js'].find('export function profile(){')
if start<0:sys.exit('STOP: profile function not found')
end=s['views.js'].find('\nexport function ',start+1)
if end<0:sys.exit('STOP: cannot isolate profile')
section=s['views.js'][start:end]
anchor='<div class="state-card">'
if section.count(anchor)!=1 or "id=\"profile-form\"" not in section:
    sys.exit('STOP: existing profile structure differs, no changes')
if 'avatar_url' not in section or 'avatar-gallery' not in section:
    sys.exit('STOP: existing avatar uploader not verified')
if 'const u=state.user' not in section:
    sys.exit('STOP: user record alias differs')
hero=r'''<!-- NG_EXPRO_GOLD_PROFILE_151 -->
<section class="nggold-profile-hero" aria-label="Личный кабинет EXCAVATOR PRO GOLD">
  <div class="nggold-profile-top"><span>♛ EXCAVATOR <strong>PRO</strong></span><span class="nggold-profile-studio">NEUROGRAF STUDIO</span></div>
  <div class="nggold-profile-person">
    <div class="nggold-profile-avatar">${u.avatar_url?`<img src="${esc(u.avatar_url)}" alt="Моя фотография">`:'<span aria-hidden="true">👷</span>'}</div>
    <div class="nggold-profile-personal">
      <h2>${esc([u.first_name,u.last_name].filter(Boolean).join(' ')||'Пользователь')}</h2>
      <div class="nggold-profile-email">${esc(u.email||'')}</div>
      <div class="nggold-profile-badges">
        <span class="nggold-profile-badge">✓ Подтверждённый аккаунт</span>
        <span class="nggold-profile-badge nggold-profile-role">${u.is_owner?'♛ Владелец · бессрочный PRO':u.role==='employer'?'Работодатель':u.role==='admin'?'Администратор':'Машинист спецтехники'}</span>
      </div>
    </div>
  </div>
  <div class="nggold-profile-intro">${u.is_owner?'Управление платформой и доступом EXCAVATOR AI PRO':'Мой профессиональный аккаунт на платформе EXCAVATOR PRO'}${u.region?' · '+esc(u.region):''}</div>
  <div class="nggold-profile-tiles">
    <button type="button" data-page="ai"><span class="nggold-profile-tile-icon">✦</span><b>ИИ-диагност</b><small>${u.is_owner?'Бессрочный доступ':('AI PRO · '+(state.platform?.price_rub!=null?rub(state.platform.price_rub):state.subscription?.price_rub!=null?rub(state.subscription.price_rub):'Стоимость уточняется')+' / 30 дней')}</small></button>
    <button type="button" data-page="garage"><span class="nggold-profile-tile-icon">🚜</span><b>Моя техника</b><small>Гараж экскаваторов</small></button>
    <button type="button" data-page="saved"><span class="nggold-profile-tile-icon">☆</span><b>Избранное</b><small>Вакансии и отклики</small></button>
    <button type="button" data-page="security"><span class="nggold-profile-tile-icon">◈</span><b>Безопасность</b><small>Пароль и сессии</small></button>
  </div>
  ${u.is_owner&&state.platform?.registered_users!=null?`<div class="nggold-profile-members"><span>Зарегистрированных участников</span><strong>${Number(state.platform.registered_users)||0}</strong></div>`:''}
  ${u.is_owner?'':`<button type="button" class="nggold-profile-subscription" data-page="subscription"><span>♛ EXCAVATOR AI PRO</span><b>${state.platform?.price_rub!=null?rub(state.platform.price_rub):state.subscription?.price_rub!=null?rub(state.subscription.price_rub):'Стоимость уточняется'} / 30 дней</b><small>Проверить доступ и подписку →</small></button>`}
  <button type="button" class="nggold-profile-photoaction" data-action="choose-avatar">✎ Изменить фотографию профиля</button>
</section>
'''
s['views.js']=s['views.js'][:start]+section.replace(anchor,hero+anchor,1)+s['views.js'][end:]

s['style.css']+=r'''
/* NG_EXPRO_GOLD_PROFILE_151 : scoped premium commercial profile */
.nggold-profile-hero{position:relative;isolation:isolate;overflow:hidden;padding:22px 18px 18px;margin:14px 0 18px;border:1px solid #a97b31;border-radius:21px;background:radial-gradient(ellipse at 88% 0%,#75491d66 0%,transparent 37%),linear-gradient(146deg,#22190f 0%,#090909 64%,#1d130b 100%);box-shadow:0 13px 36px #0009,inset 0 1px 1px #ffe19d48;color:#f8f1e3}
.nggold-profile-hero:before{content:'';pointer-events:none;position:absolute;top:-80px;right:-50px;width:210px;height:210px;border:1px solid #d2a35044;border-radius:50%;box-shadow:0 0 0 28px #cb9a2810,0 0 0 58px #cb9a2810;z-index:-1}
.nggold-profile-top{display:flex;justify-content:space-between;align-items:center;gap:12px;color:#eac077;letter-spacing:2px;font-size:12px;font-weight:800}
.nggold-profile-top strong{color:#fff1ca}
.nggold-profile-studio{font-size:10px;color:#c5a46f;letter-spacing:.8px;text-align:right}
.nggold-profile-person{display:flex;align-items:center;gap:16px;margin:23px 0 10px;min-width:0}
.nggold-profile-avatar{width:92px;height:92px;border:3px solid #edc77c;border-radius:50%;flex:0 0 92px;display:grid;place-items:center;background:#2c1c0f;box-shadow:0 0 0 5px #e2ab3721,0 0 24px #e8a43d55;font-size:36px;overflow:hidden}
.nggold-profile-avatar img{width:100%;height:100%;object-fit:cover;display:block}
.nggold-profile-personal{flex:1;min-width:0}
.nggold-profile-personal h2{margin:0 0 5px;font-size:clamp(19px,4.6vw,27px);line-height:1.15;font-weight:800;color:#fff5e5;overflow-wrap:anywhere}
.nggold-profile-email{font-size:13px;color:#d0be9f;overflow-wrap:anywhere}
.nggold-profile-badges{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}
.nggold-profile-badge{font-size:10px;line-height:1.3;padding:5px 8px;border:1px solid #776c4f;border-radius:20px;background:#2c261b;color:#d1e3bb}
.nggold-profile-role{border-color:#bb8733;color:#f8d287;background:#5b3e1b55}
.nggold-profile-intro{font-size:12px;color:#cbbda2;margin:12px 0 16px}
.nggold-profile-tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:9px}
.nggold-profile-tiles button{display:flex;flex-direction:column;align-items:flex-start;text-align:left;gap:5px;min-width:0;min-height:107px;padding:13px;border:1px solid #8e683a;border-radius:15px;color:#f8e9cd;background:linear-gradient(135deg,#2c2216,#12100e);transition:background .15s}
.nggold-profile-tiles button:active{background:#4a341c}
.nggold-profile-tile-icon{font-size:24px;line-height:1.1;color:#f5c76c}
.nggold-profile-tiles b{font-size:14px;font-weight:750}
.nggold-profile-tiles small{font-size:11px;line-height:1.25;color:#b9a98d}
.nggold-profile-members{display:flex;align-items:center;justify-content:space-between;gap:10px;background:#12120f;border:1px solid #6c5731;border-radius:12px;padding:13px;margin-top:13px;font-size:13px}
.nggold-profile-members strong{font-size:23px;color:#f5cf80}
.nggold-profile-photoaction{display:inline-flex;align-items:center;gap:6px;border:1px solid #bb8e4a;border-radius:20px;color:#f0d19b;background:#201b14;padding:9px 13px;margin-top:14px;font-size:12px}
/* Hide only duplicate read-only identity card; uploader/form remain below */
.nggold-profile-hero + .state-card{display:none}
.nggold-profile-subscription{display:flex;flex-direction:column;text-align:left;gap:6px;width:100%;padding:15px;margin-top:14px;border:1px solid #c99748;border-radius:13px;background:linear-gradient(115deg,#493018,#1b140d);color:#fae4bb}
.nggold-profile-subscription span{font-size:12px;letter-spacing:.7px;font-weight:700}
.nggold-profile-subscription b{font-size:22px;color:#fff5dc}
.nggold-profile-subscription small{font-size:12px;color:#d5bb8b}
.nggold-profile-hero ~ .form-card{border:1px solid #6e5432;border-radius:16px;background:linear-gradient(135deg,#1b1712,#0c0c0d);box-shadow:0 6px 22px #0004;margin-bottom:13px}
.nggold-profile-hero ~ .form-card h3{color:#f0c577;font-size:18px}
.nggold-profile-hero ~ .form-card input:not([type=file]):not([type=hidden]),.nggold-profile-hero ~ .form-card textarea{max-width:100%;box-sizing:border-box;border:1px solid #866c46;border-radius:12px;background:#191919;color:#fff2df;min-height:46px}
.nggold-profile-hero ~ .form-card input:focus-visible,.nggold-profile-hero ~ .form-card textarea:focus-visible{outline:2px solid #f2bd65;outline-offset:1px}
.nggold-profile-hero ~ .form-card .primary{border-radius:13px;background:linear-gradient(120deg,#d8a347,#f8d989);color:#181109;font-weight:800;min-height:48px}
.nggold-profile-hero ~ .layout-list .list-item{border-color:#6c5130;border-radius:12px;background:#1b1610;color:#f1dfbc;min-height:53px}

@media(max-width:380px){.nggold-profile-hero{padding:17px 12px}.nggold-profile-person{gap:10px}.nggold-profile-avatar{width:71px;height:71px;flex-basis:71px}.nggold-profile-personal h2{font-size:19px}.nggold-profile-top{font-size:11px}.nggold-profile-studio{font-size:9px}.nggold-profile-tiles button{padding:11px;min-height:100px}}
'''

def bump(name,pattern,replacement):
    ms=list(re.finditer(pattern,s[name]))
    if len(ms)!=1:sys.exit('STOP: unable to update cache marker in '+name)
    match=ms[0]
    s[name]=s[name][:match.start()]+replacement+s[name][match.end():]
bump('app.js',r'views\.js\?v=[\w.-]+','views.js?v=151gold1')
bump('server.html',r'style\.css\?v=[\w.-]+','style.css?v=151gold1')
bump('server.html',r'app\.js\?v=[\w.-]+','app.js?v=151gold1')
bump('sw.js',r'expro-shell-v[\w.-]+','expro-shell-v151gold1')
for name in ('views.js','app.js','sw.js'):
    r=subprocess.run(['node','--check','--input-type=module'],input=s[name],capture_output=True,text=True)
    if r.returncode:sys.exit('STOP: JS syntax error in '+name+': '+r.stderr[:250])
print('PREFLIGHT PASS: JS, cache markers, account form and avatar controls found')
if DRY:sys.exit(0)
backup=Path('/opt/excavator-pro/backups')/('profile-gold-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
backup.mkdir(parents=True,mode=0o700)
for name in FILES:shutil.copy2(ROOT/name,backup/name)

def write(name,value):
    dest=ROOT/name
    st=dest.stat()
    tmp=dest.with_name(dest.name+'.nggoldtmp')
    if tmp.exists():raise RuntimeError('Temporary file already exists: '+str(tmp))
    fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,stat.S_IMODE(st.st_mode))
    with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(value)
    os.chown(tmp,st.st_uid,st.st_gid)
    os.replace(tmp,dest)
try:
    for name in FILES:write(name,s[name])
    for name,needle in [('views.js','NG_EXPRO_GOLD_PROFILE_151'),('style.css','NG_EXPRO_GOLD_PROFILE_151')]:
        with urlopen('http://127.0.0.1:18450/static/'+name+'?v=151gold1',timeout=8) as z:
            if needle not in z.read().decode('utf-8'):
                raise RuntimeError('public asset check failed: '+name)
    with urlopen('http://127.0.0.1:18450/api/public/platform',timeout=8) as z:
        if json.load(z).get('price_rub')!=399:raise RuntimeError('tariff changed')
except Exception as e:
    for name in FILES:shutil.copy2(backup/name,ROOT/name)
    sys.exit('ROLLBACK: '+str(e))
print('=== EXPRO GOLD PROFILE PASS ===')
print('PROFILE: PREMIUM HEADER + REAL AVATAR + FUNCTIONAL SHORTCUTS')
print('CURRENT FORMS: PRESERVED')
print('PRICE: 399 RUB / 30 DAYS')
print('BACKUP:',backup)
print('DATABASE / OWNER / KEYS / OTHER SITES: NOT CHANGED')