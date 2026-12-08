"""Explicit optional browser validation with isolated Django test data."""
import asyncio
import os
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from django.urls import reverse
from analytics import tests as fixtures
from personal.models import Delegation, Functionary


@override_settings(ALLOWED_HOSTS=['localhost', '127.0.0.1', 'testserver'])
class SemaphoreBrowserTests(StaticLiveServerTestCase):
    def setUp(self):
        fixtures.DashboardTests.setUp(self)
        for name in ['Álamo', 'Bravo', 'Cerro', 'Delta']:
            delegation = Delegation.objects.create(name=name, code=name[:2], field='URBANO')
            Functionary.objects.create(names='Funcionario', lastnames='Prueba', delegation=delegation, position=self.position)
        Delegation.objects.create(name='Sin metas', code='EMPTY', field='RURAL')

    def test_reference_layout_filters_drawer_and_keyboard(self):
        from playwright.sync_api import sync_playwright
        self.client.force_login(self.staff)
        loops = patch('asyncio.new_event_loop', asyncio.ProactorEventLoop) if sys.platform == 'win32' else nullcontext()
        with loops, sync_playwright() as p:
            browser = p.chromium.launch(channel=os.getenv('SGR_BROWSER_CHANNEL', 'msedge'))
            context = browser.new_context(ignore_https_errors=True, reduced_motion='reduce')
            cache = Path(os.getenv('SGR_BROWSER_CDN_DIR', str(Path(tempfile.gettempdir())/'sgr-browser-cdn')))
            def cached(route):
                file = cache/Path(urlsplit(route.request.url).path).name
                if file.is_file(): route.fulfill(path=str(file))
                else: route.abort()
            context.route('https://cdn.jsdelivr.net/**', cached)
            context.route('https://fonts.googleapis.com/**', lambda route: route.abort())
            context.route('https://fonts.gstatic.com/**', lambda route: route.abort())
            origin = os.getenv('SGR_BROWSER_STATIC_ORIGIN')
            if origin:
                def static(route):
                    response = route.fetch(url=origin+urlsplit(route.request.url).path)
                    self.assertEqual(response.status, 200)
                    route.fulfill(response=response)
                context.route('**/static/**', static)
            context.add_cookies([dict(name=settings.SESSION_COOKIE_NAME,
                                     value=self.client.cookies[settings.SESSION_COOKIE_NAME].value,
                                     url=self.live_server_url)])
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(self.live_server_url+reverse('delegation_dashboard'), wait_until='networkidle')
            page.wait_for_function('Boolean(window.bootstrap)')
            for width, height in [(1920,1080), (1366,768), (1280,720), (768,1024), (390,844)]:
                page.set_viewport_size(dict(width=width,height=height))
                page.wait_for_timeout(100)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                self.assertEqual(page.locator('.semaphore-state-card').count(), 5)
                self.assertEqual(page.locator('.semaphore-table tbody tr').count(), 6)
                self.assertEqual(page.locator('.semaphore-ranking a').count(), 3)
                table = page.locator('.semaphore-list').bounding_box()
                ranking = page.locator('.semaphore-ranking').bounding_box()
                if width < 1400:
                    self.assertGreater(ranking['y'], table['y'])
                else:
                    self.assertAlmostEqual(ranking['y'], table['y'], delta=2)
                page.screenshot(path=str(Path(tempfile.gettempdir())/f'sgr-semaphore-{width}.png'), full_page=True)
            page.set_viewport_size(dict(width=1366,height=768))
            opener = page.locator('.semaphore-table [data-semaphore-drawer]').first
            opener.scroll_into_view_if_needed()
            original_url = page.url
            original_scroll = page.evaluate('window.scrollY')
            opener.click()
            drawer = page.locator('.semaphore-drawer.show')
            drawer.wait_for(state='visible')
            drawer.locator('h2').wait_for(state='visible')
            self.assertEqual(round(drawer.bounding_box()['width']), 560)
            self.assertEqual(page.url, original_url)
            self.assertIn('Compromisos del período', drawer.inner_text())
            self.assertIn('Atenciones resueltas', drawer.inner_text())
            self.assertEqual(page.locator('#page-content').get_attribute('data-has-unsaved-changes'), 'true')
            page.screenshot(path=str(Path(tempfile.gettempdir())/'sgr-semaphore-drawer.png'))
            page.keyboard.press('Escape')
            page.wait_for_function("!document.querySelector('.semaphore-drawer.show')")
            self.assertTrue(opener.evaluate('node => node === document.activeElement'))
            self.assertAlmostEqual(page.evaluate('window.scrollY'), original_scroll, delta=1)
            self.assertNotEqual(page.locator('#page-content').get_attribute('data-has-unsaved-changes'), 'true')
            page.locator('.semaphore-ranking a').first.click()
            page.locator('.semaphore-drawer.show').wait_for(state='visible')
            page.mouse.click(5,100)
            page.wait_for_function("!document.querySelector('.semaphore-drawer.show')")
            opener.click()
            page.locator('.semaphore-drawer.show h2').wait_for(state='visible')
            page.locator('.semaphore-drawer.show [aria-label="Cerrar detalle"]').click()
            page.wait_for_function("!document.querySelector('.semaphore-drawer.show')")
            self.assertEqual(page.url, original_url)
            page.locator('#delegation-search').fill('ALAMO')
            page.locator('.semaphore-filters button[type=submit]').click()
            page.wait_for_url('**/*q=ALAMO*')
            self.assertEqual(page.locator('.semaphore-table tbody tr').count(), 1)
            self.assertIn('Álamo', page.locator('.semaphore-table tbody').inner_text())
            self.assertIn('6', page.locator('.semaphore-state-card').first.inner_text())
            page.locator('.semaphore-state-card').first.click()
            page.wait_for_load_state('networkidle')
            self.assertEqual(page.locator('.semaphore-table tbody tr').count(), 6)
            page.locator('#delegation-state').select_option('no_goal')
            page.wait_for_url('**/*state=no_goal*')
            self.assertIn('Sin metas', page.locator('.semaphore-table tbody').inner_text())
            self.assertEqual(page.locator('.semaphore-table tbody tr').count(), 1)
            page.evaluate("document.documentElement.setAttribute('data-bs-theme','dark')")
            self.assertEqual(page.locator('.semaphore-list').evaluate('n=>getComputedStyle(n).backgroundColor'), 'rgb(33, 38, 45)')
            self.assertEqual(errors, [])
            browser.close()
