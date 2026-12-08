import os,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
os.environ['DJANGO_SETTINGS_MODULE']='presentation_work.capture_settings'
import django
django.setup()
import asyncio
asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
from django.test import Client
from django.contrib.auth import get_user_model
from playwright.sync_api import sync_playwright
p=Path(__file__).parent/'assets'/'current';p.mkdir(exist_ok=True)
u=get_user_model().objects.filter(is_superuser=True).first()
c=Client();c.force_login(u,backend='django.contrib.auth.backends.ModelBackend')
cookie=c.cookies['sessionid'].value
routes={'activities':'/activities/','agenda':'/agenda/','goals':'/configuration/metas/','evidence':'/activities/evidencias/','semaforo':'/dashboard/semaforo/','users':'/personal/functionaries/','attention':'/atenciones/','login':'/accounts/login/'}
with sync_playwright() as pw:
    browser=pw.chromium.launch(executable_path=r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',headless=True)
    ctx=browser.new_context(viewport={'width':1600,'height':1000},device_scale_factor=1)
    ctx.add_cookies([{'name':'sessionid','value':cookie,'domain':'127.0.0.1','path':'/'}])
    page=ctx.new_page()
    for name,url in routes.items():
        if name=='login':ctx.clear_cookies()
        res=page.goto('http://127.0.0.1:8765'+url,wait_until='networkidle')
        page.screenshot(path=str(p/(name+'.png')))
        print(name,res.status,page.title())
    browser.close()
