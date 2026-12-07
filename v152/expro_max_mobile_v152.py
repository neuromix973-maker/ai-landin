#!/usr/bin/env python3
"""EXCAVATOR PRO: MAX WebView viewport, safe scroll & compact GOLD profile.

Frontend CSS-only adjustment. Fail-closed guard, tested before atomic writes,
original backups and rollback, no backend/DB/keys changes.
"""
from pathlib import Path
from datetime import datetime
from urllib.request import urlopen
import json, os, re, shutil, stat, subprocess, sys

ROOT=Path(os.getenv('EXPRO_FRONTEND','/opt/excavator-pro/current/frontend'))
DRY=os.getenv('EXPRO_DRY_RUN')=='1'
FILES=['style.css','server.html','sw.js']
if not ROOT.is_dir():sys.exit('STOP: frontend missing')
version=json.loads((ROOT/'version.json').read_text(encoding='utf-8')).get('version')
if version!='1.5.0-rc1':sys.exit('STOP: version differs: '+str(version))
s={n:(ROOT/n).read_text(encoding='utf-8') for n in FILES}
CSS=s['style.css']
MARKER='EXPRO_MAX_MOBILE_LAYOUT_V152_20261207'
if MARKER in CSS:sys.exit('ALREADY INSTALLED: MAX V152')
expected=('bottom-nav-v100','reference-mobile','ref-diagnostics-v100','nggold-profile-hero','NG_EXPRO_GOLD_PROFILE_151','EXPRO_STATUS_LED_150')
for k in expected:
 if k not in CSS:sys.exit('STOP: missing expected CSS marker '+k)
if 'expro-shell-v' not in s['sw.js']:sys.exit('STOP: service worker marker missing')

s['style.css']+='''
/* EXPRO_MAX_MOBILE_LAYOUT_V152_20261207
   Leave bottom-navigation fixed; reserve scrollable space after the last content.
   Compact the GOLD hero in MAX without hiding uploader or identity controls. */
@media (max-width:739px) {
  html { scroll-padding-bottom: 150px; }
  body { overflow-x:hidden; }
  .content {
    padding-bottom:calc(162px + env(safe-area-inset-bottom)) !important;
  }
  .content.home-content {
    padding-bottom:calc(185px + env(safe-area-inset-bottom)) !important;
  }
  .reference-mobile, .ref-after {
    overflow:visible;
  }
  .reference-mobile .ref-after {
    padding:0 0 22px !important;
    position:relative;
    z-index:1;
  }
  .reference-mobile .ref-diagnostics-v100 {
    scroll-margin-bottom:145px;
    touch-action:manipulation;
  }
  .bottom-nav-v100 {
    min-height:76px;
    padding:5px 4px max(9px,env(safe-area-inset-bottom));
    z-index:40;
  }
  .bottom-nav-v100 .nav-item {
    min-height:62px;
  }
  .nggold-profile-hero {
    padding:16px 13px 15px !important;
    margin:10px 6px 13px !important;
  }
  .nggold-profile-person {
    margin:13px 0 8px !important;
    gap:12px;
  }
  .nggold-profile-avatar {
    width:76px;
    height:76px;
    flex:0 0 76px;
  }
  .nggold-profile-top {font-size:11px;letter-spacing:1.1px;}
  .nggold-profile-personal h2 {
    font-size:clamp(19px,4.6vw,25px);
  }
  .nggold-profile-badges {margin-top:7px;gap:5px;}
  .nggold-profile-intro {margin:7px 0 12px;line-height:1.4;}
  .nggold-profile-tiles {gap:8px;}
  .nggold-profile-tiles button {
    min-height:89px;
    padding:11px 12px;
  }
  .nggold-profile-tile-icon {font-size:22px;}
  .nggold-profile-photoaction {margin-top:11px;}
  .nggold-profile-hero ~ .form-card,
  .nggold-profile-hero ~ .layout-list {
    scroll-margin-bottom:145px;
  }
}
@media (max-width:360px) {
  .nggold-profile-hero {padding:14px 10px !important;}
  .nggold-profile-avatar {width:68px;height:68px;flex-basis:68px;}
  .nggold-profile-person {gap:9px;}
  .nggold-profile-tiles button {padding:10px 9px;}
}
'''

def cache_change(name,pattern,newvalue):
 matches=list(re.finditer(pattern,s[name]))
 if len(matches)!=1:sys.exit('STOP: cache marker mismatch: '+name)
 m=matches[0]
 s[name]=s[name][:m.start()]+newvalue+s[name][m.end():]
cache_change('server.html',r'style\.css\?v=[\w.\-]+','style.css?v=152max1')
cache_change('sw.js',r'expro-shell-v[\w.\-]+','expro-shell-v152max1')
if not re.search(r'@media\s*\(max-width:739px\)',s['style.css']):sys.exit('STOP: scoped CSS missing')
for k in ('nggold-profile-hero','ref-diagnostics-v100','bottom-nav-v100','NG_EXPRO_GOLD_PROFILE_151'):
 if k not in s['style.css']:sys.exit('STOP: CSS preflight failed')
if subprocess.run(['node','--check','--input-type=module'],input=s['sw.js'],capture_output=True,text=True).returncode:
 sys.exit('STOP: SW JavaScript syntax invalid')
print('=== EXCAVATOR PRO MAX MOBILE V152 ===')
print('VERSION:',version)
print('PREFLIGHT: CSS MARKERS, SW JS, CACHE PASS')
if DRY:sys.exit('DRY RUN PASS: NO CHANGES')
B=Path('/opt/excavator-pro/backups')/('max-mobile-v152-'+datetime.now().strftime('%Y%m%d-%H%M%S'))
B.mkdir(parents=True,mode=0o700)
for n in FILES:shutil.copy2(ROOT/n,B/n)

def put(n,value):
 p=ROOT/n;st=p.stat();tmp=p.with_name(p.name+'.max152tmp')
 if tmp.exists():raise RuntimeError('STOP: temp exists for '+n)
 fd=os.open(tmp,os.O_CREAT|os.O_EXCL|os.O_WRONLY,stat.S_IMODE(st.st_mode))
 with os.fdopen(fd,'w',encoding='utf-8') as f:f.write(value)
 os.chown(tmp,st.st_uid,st.st_gid)
 os.replace(tmp,p)
try:
 for n in FILES:put(n,s[n])
 with urlopen('http://127.0.0.1:18450/static/style.css?v=152max1',timeout=8) as z:
  css=z.read().decode('utf-8')
  if MARKER not in css:raise RuntimeError('Updated CSS not publicly served')
 with urlopen('http://127.0.0.1:18450/api/public/platform',timeout=8) as z:
  j=json.load(z)
  if j.get('price_rub')!=399 or j.get('period_days')!=30 or 'registered_users' in j:
   raise RuntimeError('Tariff/privacy regression')
 with urlopen('http://127.0.0.1:18450/api/health',timeout=8) as z:
  if json.load(z).get('ok') is not True:raise RuntimeError('Health check failed')
except Exception as e:
 for n in FILES:shutil.copy2(B/n,ROOT/n)
 sys.exit('ROLLBACK: '+str(e))
print('=== EXPRO MAX MOBILE V152 PASS ===')
print('HOME: SCROLL ROOM BELOW DIAGNOSTICS CARD')
print('PROFILE: GOLD HERO COMPACT, BOTTOM CONTROLS REACHABLE')
print('NAV: FIXED, SAFE BOTTOM PADDING')
print('PRICE / DB / AI / AUTH: NOT CHANGED')
print('BACKUP:',B)
