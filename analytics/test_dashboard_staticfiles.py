"""Exercise collected assets through WhiteNoise, as on the running server."""
from pathlib import Path
from tempfile import TemporaryDirectory

from django.core.management import call_command
from django.http import HttpResponse
from django.test import RequestFactory, SimpleTestCase, override_settings
from whitenoise.middleware import WhiteNoiseMiddleware


class DashboardStaticFilesTests(SimpleTestCase):
    def test_collected_dashboard_assets_are_served_without_debug_finders(self):
        with TemporaryDirectory() as collected:
            with override_settings(DEBUG=False, STATIC_ROOT=collected,
                                   WHITENOISE_AUTOREFRESH=False,
                                   WHITENOISE_USE_FINDERS=False):
                call_command('collectstatic', interactive=False, verbosity=0)
                application = WhiteNoiseMiddleware(lambda request: HttpResponse(status=404))
                for asset, mime in [
                    ('css/municipal-navigation.css', 'text/css'),
                    ('css/municipal-dashboard.css', 'text/css'),
                    ('js/municipal-navigation.js', 'text/javascript'),
                ]:
                    with self.subTest(asset=asset):
                        response = application(RequestFactory().get('/static/' + asset))
                        self.assertEqual(response.status_code, 200)
                        self.assertIn(mime, response['Content-Type'])
                        self.assertEqual(b''.join(response.streaming_content),
                                         (Path(collected) / asset).read_bytes())
                        response.close()
