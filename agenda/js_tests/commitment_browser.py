"""Optional browser checks: manage.py test agenda.js_tests.commitment_browser."""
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

from agenda.test_commitment_workspace import WorkspaceFixtures


@override_settings(ALLOWED_HOSTS=['localhost', '127.0.0.1', 'testserver'])
class CommitmentBrowserTests(WorkspaceFixtures, StaticLiveServerTestCase):
    def test_layout_filters_and_views(self):
        from playwright.sync_api import sync_playwright
        loops = patch('asyncio.new_event_loop', asyncio.ProactorEventLoop) if sys.platform == 'win32' else nullcontext()
        with loops, sync_playwright() as p:
            browser = p.chromium.launch(channel='msedge')
            context = browser.new_context(viewport={'width': 1366, 'height': 768})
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
            context.add_cookies([dict(
                name=settings.SESSION_COOKIE_NAME,
                value=self.client.cookies[settings.SESSION_COOKIE_NAME].value,
                url=self.live_server_url,
            )])
            page = context.new_page()
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.goto(self.live_server_url + reverse('agenda:commitment_list'), wait_until='networkidle')
            self.assertEqual(page.locator('.commitment-kpi').count(), 3)
            self.assertEqual(page.locator('.commitment-column').count(), 3)
            self.assertNotIn('Respuesta a solicitud vecinal', page.locator('.commitment-board').inner_text())
            page.locator('.commitment-kpi-link').click()
            page.wait_for_selector('[data-list-modal-table]')
            self.assertIn('overdue=1', page.url)
            self.assertIn('Respuesta a solicitud vecinal', page.locator('table').inner_text())
            self.assertNotIn('Entrega de materiales', page.locator('table').inner_text())
            page.get_by_role('link', name='Ver todos', exact=True).click()
            page.wait_for_selector('.commitment-board')
            for width, height in [(1366, 768), (1280, 720), (768, 1024), (390, 844)]:
                page.set_viewport_size(dict(width=width, height=height))
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                if width >= 1280:
                    columns = page.locator('.commitment-column').all()
                    self.assertAlmostEqual(columns[0].bounding_box()['y'], columns[2].bounding_box()['y'], delta=1)
                page.screenshot(path=str(Path(tempfile.gettempdir()) / f'sgr-commitments-{width}.png'), full_page=True)
            page.set_viewport_size(dict(width=1366, height=768))
            page.locator('#commitment-search').fill('luminarias')
            page.locator('#commitment-search').press('Enter')
            page.wait_for_url('**/*q=luminarias*')
            self.assertEqual(page.locator('.commitment-item').count(), 1)
            page.locator('.commitment-view-switch a', has_text='Listado').click()
            page.wait_for_selector('[data-list-modal-table]')
            self.assertIn('q=luminarias', page.url)
            page.locator('.commitment-view-switch a', has_text='Kanban').click()
            page.wait_for_selector('.commitment-board')
            page.locator('#commitment-search').fill('')
            page.locator('#commitment-state').select_option('DONE')
            page.wait_for_url('**/*state=DONE*')
            self.assertEqual(page.locator('.commitment-item').count(), 1)
            self.assertIn('Entrega de materiales', page.locator('.commitment-item').inner_text())
            page.locator('.commitment-date-filter summary').click()
            page.locator('#commitment-date-from').focus()
            page.keyboard.press('Escape')
            self.assertFalse(page.locator('.commitment-date-filter').evaluate('node => node.open'))
            self.assertEqual(errors, [])
            browser.close()
