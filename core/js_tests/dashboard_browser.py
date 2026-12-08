"""Optional real-browser checks using the existing Playwright installation.

SGR_BROWSER_CHANNEL=msedge python manage.py test core.js_tests.dashboard_browser
Uses Django's isolated test database; never logs into or changes the working DB.
"""
import os
import asyncio
import sys
import tempfile
from datetime import timedelta
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.auth.models import User
from django.contrib.staticfiles.testing import StaticLiveServerTestCase
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from personal.models import Delegation, Functionary, Position


@override_settings(ALLOWED_HOSTS=['localhost', '127.0.0.1', 'testserver'])
class DashboardBrowserTests(StaticLiveServerTestCase):
    def test_responsive_navigation_palette_and_preferences(self):
        from playwright.sync_api import sync_playwright
        user = User.objects.create_user(username='browser-test', is_superuser=True, is_staff=True)
        delegation = Delegation.objects.create(name='Delegación de prueba de interfaz', code='TEST-UI', field='URBANO')
        functionary = Functionary.objects.create(user=user, delegation=delegation, position=Position.objects.create(name='Prueba'), names='Usuario', lastnames='Prueba')
        # Isolated fixtures also exercise warning/critical styles and populated rows.
        from agenda.models import Commitment
        from activities.models import Activity
        from configuration.models import Measuring
        Commitment.objects.create(functionary=functionary, origin='Seguimiento territorial de prueba',
                                  applic_name='Solicitante de prueba', territory='Sector de prueba',
                                  commitment_date=timezone.localdate() - timedelta(days=2))
        Activity.objects.create(functionary=functionary, date=timezone.localdate(),
                                application='Actividad de prueba pendiente de validación', quantity=1,
                                measuring=Measuring.objects.create(service='Servicio de prueba', measurable_item='Registros'))
        self.client.force_login(user)
        errors = []
        # Django's test runner selects a Windows loop without subprocess support.
        loop_context = patch('asyncio.new_event_loop', asyncio.ProactorEventLoop) if sys.platform == 'win32' else nullcontext()
        with loop_context, sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel=os.getenv('SGR_BROWSER_CHANNEL', 'msedge'))
            context = browser.new_context(ignore_https_errors=True, reduced_motion='reduce')
            static_origin = os.getenv('SGR_BROWSER_STATIC_ORIGIN')
            if static_origin:
                def live_static(route):
                    # Verify the deployed static middleware, independently of
                    # StaticLiveServerTestCase's development file handler.
                    response = route.fetch(url=static_origin.rstrip('/') + urlsplit(route.request.url).path)
                    self.assertEqual(response.status, 200, route.request.url)
                    route.fulfill(response=response)
                context.route('**/static/**', live_static)
            cache = os.getenv('SGR_BROWSER_CDN_DIR')
            if cache:
                def cached_resource(route):
                    resource = Path(cache) / Path(urlsplit(route.request.url).path).name
                    if resource.is_file():
                        route.fulfill(path=str(resource))
                    else:
                        route.abort()
                context.route('https://cdn.jsdelivr.net/**', cached_resource)
                context.route('https://fonts.googleapis.com/**', lambda route: route.abort())
                context.route('https://fonts.gstatic.com/**', lambda route: route.abort())
            context.add_cookies([{'name': settings.SESSION_COOKIE_NAME,
                                 'value': self.client.cookies[settings.SESSION_COOKIE_NAME].value,
                                 'url': self.live_server_url}])
            page = context.new_page()
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.set_viewport_size({'width': 1366, 'height': 768})
            response = page.goto(self.live_server_url + reverse('admin_dashboard'), wait_until='networkidle')
            self.assertEqual(response.status, 200)
            page.wait_for_function('Boolean(window.bootstrap)')
            self.assertNotEqual(page.evaluate('document.activeElement.id'), 'navigationSearchInput')
            self.assertFalse(page.locator('[data-navigation-search]').evaluate('n => n === document.activeElement'))
            for width, height in [(1920, 1080), (1366, 768), (1024, 768), (768, 1024), (390, 844), (320, 720)]:
                page.set_viewport_size({'width': width, 'height': height})
                page.wait_for_timeout(150)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width, f'Horizontal overflow at {width}')
                page.screenshot(path=str(Path(tempfile.gettempdir()) / f'sgr-dashboard-{width}.png'), full_page=True)
                if width >= 992:
                    self.assertGreaterEqual(page.locator('.dashboard-welcome').bounding_box()['height'], 190)
                    self.assertLessEqual(page.locator('.dashboard-welcome').bounding_box()['height'], 210, f'Banner at {width}')
                    self.assertEqual(page.locator('.dashboard-metric').count(), 4)
                    self.assertAlmostEqual(page.locator('.dashboard-shortcut').first.bounding_box()['height'], 70, delta=2)
            page.evaluate("document.documentElement.setAttribute('data-bs-theme', 'dark')")
            self.assertEqual(page.locator('.dashboard-metric').first.evaluate('n => getComputedStyle(n).backgroundColor'), 'rgb(33, 38, 45)')
            page.evaluate("document.documentElement.removeAttribute('data-bs-theme')")
            page.set_viewport_size({'width': 1366, 'height': 768})
            page.wait_for_timeout(150)
            page.locator('#sidebarMenuToggle').click()
            self.assertTrue(page.locator('body').evaluate("node => node.classList.contains('sidebar-collapsed')"))
            self.assertLess(page.locator('#sidebarMenu').bounding_box()['width'], 70)
            self.assertEqual(page.locator('.sidebar-link:visible').count(), page.locator('.sidebar-link').count())
            # All rail links retain accessible names and red icons, including the active link.
            self.assertTrue(page.locator('.sidebar-link').evaluate_all("nodes => nodes.every(n => n.getAttribute('aria-label'))"))
            self.assertEqual(page.locator('.sidebar-link.active i').evaluate('node => getComputedStyle(node).color'), 'rgb(173, 0, 0)')
            page.reload(wait_until='networkidle')
            self.assertTrue(page.locator('body').evaluate("node => node.classList.contains('sidebar-collapsed')"))
            page.locator('#sidebarMenuToggle').click()
            self.assertEqual(round(page.locator('#sidebarMenu').bounding_box()['width']), 250)
            group = page.locator('[data-navigation-group="administration"]')
            group.locator('summary').click()
            page.reload(wait_until='networkidle')
            self.assertTrue(page.locator('[data-navigation-group="administration"]').evaluate('node => node.open'))
            page.locator('[data-navigation-search]').click()
            page.locator('#navigationSearchInput').fill('ATENCION')
            self.assertGreater(page.locator('#navigationSearchResults li').count(), 0)
            page.keyboard.press('ArrowDown')
            self.assertEqual(page.locator('#navigationSearchInput').get_attribute('aria-activedescendant'), 'navigation-result-1')
            page.keyboard.press('Escape')
            self.assertFalse(page.locator('#navigationSearch').evaluate('node => node.open'))
            page.keyboard.press('Control+k')
            page.locator('#navigationSearchInput').fill('compromisos')
            page.keyboard.press('Enter')
            page.wait_for_url('**/agenda/')
            self.assertTrue(page.locator('[data-navigation-group="operations"]').evaluate('node => node.open'))
            page.goto(self.live_server_url + reverse('admin_dashboard'), wait_until='networkidle')
            page.locator('.user-menu-trigger').click()
            page.locator('#navbarThemeToggle').click()
            self.assertFalse(page.locator('body').evaluate("node => node.classList.contains('navbar-inverted')"))
            screenshot = Path(tempfile.gettempdir()) / 'sgr-dashboard-desktop.png'
            page.screenshot(path=str(screenshot), full_page=True)
            print(f'Dashboard screenshot: {screenshot}')
            page.set_viewport_size({'width': 390, 'height': 844})
            page.locator('#sidebarMenuToggle').click()
            page.wait_for_timeout(150)
            self.assertTrue(page.locator('#sidebarMenu').is_visible())
            page.locator('#sidebarMenu .btn-close').click()
            page.screenshot(path=str(Path(tempfile.gettempdir()) / 'sgr-dashboard-mobile.png'), full_page=True)
            self.assertEqual(errors, [])
            browser.close()
