"""Optional: manage.py test activities.js_tests.evidence_browser --noinput."""
import asyncio
import sys
import tempfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from django.conf import settings
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings

from activities.test_evidence_workspace import EvidenceWorkspaceFixtures
from personal.models import Functionary


@override_settings(ALLOWED_HOSTS=['localhost', '127.0.0.1', 'testserver'])
class EvidenceBrowserTests(EvidenceWorkspaceFixtures, StaticLiveServerTestCase):
    def test_layout_order_pagination_filters_and_dark_mode(self):
        from playwright.sync_api import sync_playwright
        Functionary.objects.create(
            user=self.staff, names='María', lastnames='Rodríguez',
            position=self.functionary.position, delegation=self.functionary.delegation,
        )
        loops = patch('asyncio.new_event_loop', asyncio.ProactorEventLoop) if sys.platform == 'win32' else nullcontext()
        with loops, sync_playwright() as p:
            browser = p.chromium.launch(channel='msedge')
            context = browser.new_context(viewport=dict(width=1366, height=768), reduced_motion='reduce')
            cache = Path(tempfile.gettempdir()) / 'sgr-browser-cdn'
            def cached(route):
                file = cache / Path(urlsplit(route.request.url).path).name
                if file.is_file():
                    route.fulfill(path=str(file))
                else:
                    route.abort()
            context.route('https://cdn.jsdelivr.net/**', cached)
            context.route('https://fonts.googleapis.com/**', lambda route: route.abort())
            context.route('https://fonts.gstatic.com/**', lambda route: route.abort())
            context.add_cookies([dict(name=settings.SESSION_COOKIE_NAME,
                                     value=self.client.cookies[settings.SESSION_COOKIE_NAME].value,
                                     url=self.live_server_url)])
            page = context.new_page()
            errors, file_requests = [], []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.on('request', lambda request: file_requests.append(request.url) if '/archivo/' in request.url else None)
            page.goto(self.live_server_url + self.url, wait_until='networkidle')
            self.assertEqual(page.locator('.evidence-column').count(), 2)
            self.assertEqual(page.locator('.evidence-order-button').count(), 4)
            self.assertEqual(page.locator('.evidence-state-form').count(), 0)
            self.assertEqual(page.locator('.evidence-card').count(), 20)
            for width, height in [(1366,768), (1920,1080), (1280,720), (768,1024), (390,844)]:
                page.set_viewport_size(dict(width=width, height=height))
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                columns = page.locator('.evidence-column').all()
                if width >= 768:
                    self.assertAlmostEqual(columns[0].bounding_box()['y'], columns[1].bounding_box()['y'], delta=1)
                page.screenshot(path=str(Path(tempfile.gettempdir()) / f'sgr-evidence-{width}.png'), animations='disabled')
            page.set_viewport_size(dict(width=1366, height=768))
            page.locator('[data-order=az]').click()
            page.wait_for_url('**/*orden_nombre=az*')
            page.locator('[data-order=antiguas]').click()
            page.wait_for_url('**/*orden_fecha=antiguas*')
            self.assertEqual(page.locator('[data-order=az]').get_attribute('aria-pressed'), 'true')
            page.locator('[data-order=az]').focus()
            page.keyboard.press('Space')
            page.wait_for_function("document.querySelector('[data-order=az]').getAttribute('aria-pressed') === 'false'")
            self.assertEqual(page.locator('[data-order=antiguas]').get_attribute('aria-pressed'), 'true')
            for key in ('pending', 'approved'):
                column = page.locator(f'[data-evidence-column={key}]')
                column.locator('[data-evidence-load-more]').click()
                page.wait_for_function(f"document.querySelectorAll('[data-evidence-column={key}] .evidence-card').length === 12")
                self.assertEqual(column.locator('[data-evidence-load-more]').count(), 0)
            self.assertEqual(page.locator('.evidence-card').count(), 24)
            page.locator('#evidence-search').fill('Documentación')
            page.locator('#evidence-search').press('Enter')
            page.wait_for_function("document.querySelectorAll('.evidence-card').length === 12")
            self.assertIn('orden_fecha=antiguas', page.url)
            page.locator('.evidence-view-switch a', has_text='Listado').click()
            page.wait_for_selector('.evidence-table')
            self.assertEqual(page.locator('.evidence-table tbody tr').count(), 12)
            page.locator('#evidence-state').select_option('APPROVED')
            page.locator('.evidence-state-form button').click()
            page.wait_for_url('**/*state=APPROVED*')
            self.assertEqual(page.locator('.evidence-table tbody tr').count(), 6)
            page.locator('.evidence-view-switch a', has_text='Kanban').click()
            page.wait_for_selector('.evidence-board')
            self.assertEqual(page.locator('.evidence-card').count(), 12)
            page.wait_for_load_state('networkidle')
            page.evaluate("document.documentElement.dataset.bsTheme = 'dark'")
            page.wait_for_function("getComputedStyle(document.querySelector('.evidence-card')).backgroundColor === 'rgb(33, 38, 45)'")
            background = page.locator('.evidence-card').first.evaluate('node => getComputedStyle(node).backgroundColor')
            self.assertEqual(background, 'rgb(33, 38, 45)')
            page.wait_for_load_state('networkidle')
            page.screenshot(path=str(Path(tempfile.gettempdir()) / 'sgr-evidence-dark.png'), animations='disabled')
            page.evaluate("document.documentElement.dataset.bsTheme = 'light'")
            # Validation continues to open the existing shared form/modal.
            page.locator('.btn-evidence-validate').first.click()
            page.locator('#id_validity_state').wait_for(state='visible')
            self.assertEqual(errors, [])
            self.assertEqual(file_requests, [])
            browser.close()
