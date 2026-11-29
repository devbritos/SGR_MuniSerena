from datetime import date, timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase, SimpleTestCase
from django.urls import reverse

from .forms import PeriodForm
from .models import Goal, Measuring, Period
from .periods import default_period
from personal.models import Position


def period(start, end, **kwargs):
    values = dict(start_date=start, end_date=end, status=True, computable_days=(end-start).days+1,
                  maximum_computable_days=(end-start).days+1, minimum_threshold=0,
                  version_parameter='TEST', semaphore='SGR')
    values.update(kwargs)
    return Period.objects.create(**values)


class PeriodStateTests(SimpleTestCase):
    def test_date_state_is_independent_of_the_legacy_enabled_checkbox(self):
        with patch('django.utils.timezone.localdate', return_value=date(2026, 11, 29)):
            for start, end, enabled, state in (
                (date(2026, 10, 1), date(2026, 10, 31), True, 'Finalizado'),
                (date(2026, 11, 1), date(2026, 11, 29), True, 'Vigente'),
                (date(2027, 1, 1), date(2027, 3, 31), True, 'Programado'),
                (date(2026, 11, 1), date(2026, 12, 31), False, 'Deshabilitado'),
            ):
                with self.subTest(state=state):
                    item = Period(start_date=start, end_date=end, status=enabled)
                    self.assertEqual(item.display_state, state)
                    self.assertEqual(item.is_current, state == 'Vigente')
            self.assertEqual(Period(start_date='2026-10-01', end_date='2026-12-31').quarter_label, '4.º trimestre de 2026')


class PeriodWorkflowTests(TestCase):
    def setUp(self):
        self.today = date(2026, 11, 29)

    def test_default_ignores_future_and_demo_even_if_they_are_enabled(self):
        actual = period(date(2026, 11, 1), date(2026, 12, 31))
        period(date(2027, 1, 1), date(2027, 3, 31))
        period(date(2026, 11, 20), date(2026, 12, 31), semaphore='DEMO')
        self.assertEqual(default_period(Period.objects.all(), self.today), actual)

    def test_fallback_is_latest_finished_period_never_a_future_period(self):
        old = period(date(2026, 7, 1), date(2026, 9, 30))
        period(date(2027, 1, 1), date(2027, 3, 31))
        self.assertEqual(default_period(Period.objects.all(), self.today), old)
        old.status = False; old.save()
        self.assertIsNone(default_period(Period.objects.all(), self.today))

    def test_quarter_form_computes_dates_and_defaults_without_technical_fields(self):
        form = PeriodForm(data={'kind': 'quarter', 'year': 2028, 'quarter': '1', 'status': 'on', 'name': 'Primer trimestre'})
        self.assertTrue(form.is_valid(), form.errors)
        item = form.save()
        self.assertEqual(item.start_date, date(2028, 1, 1))
        self.assertEqual(item.end_date, date(2028, 3, 31))
        self.assertEqual(item.computable_days, 91)
        self.assertEqual(item.semaphore, 'SGR')

    def test_duplicate_dates_are_rejected_but_demo_does_not_block_a_real_period(self):
        period(date(2028, 1, 1), date(2028, 3, 31), semaphore='DEMO')
        payload = {'kind': 'quarter', 'year': 2028, 'quarter': '1', 'status': 'on'}
        form = PeriodForm(data=payload)
        self.assertTrue(form.is_valid(), form.errors)
        form.save()
        self.assertFalse(PeriodForm(data=payload).is_valid())

    def test_period_dates_cannot_be_moved_once_it_has_goals(self):
        item = period(date(2026, 10, 1), date(2026, 12, 31))
        Goal.objects.create(period=item, position=Position.objects.create(name='Cargo prueba'),
            measuring=Measuring.objects.create(service='Visitas'), target_value=10, weight=100, unity='visitas')
        form = PeriodForm(instance=item, data={'kind': 'custom', 'year': 2027, 'quarter': '1',
            'start_date': '2027-01-01', 'end_date': '2027-03-31', 'name': 'Nombre actualizado', 'status': 'on'})
        self.assertTrue(form.is_valid(), form.errors)
        saved = form.save()
        self.assertEqual(saved.start_date, date(2026, 10, 1))
        self.assertEqual(saved.end_date, date(2026, 12, 31))
        self.assertEqual(saved.name, 'Nombre actualizado')

    def test_list_filters_and_new_configuration_pages_render_for_administrators(self):
        admin = User.objects.create_superuser(username='admin.config', password='Config-Test-284!')
        self.client.force_login(admin)
        old = period(date(2026, 7, 1), date(2026, 9, 30))
        current = period(date(2026, 10, 1), date(2026, 12, 31))
        with patch('django.utils.timezone.localdate', return_value=self.today):
            response = self.client.get(reverse('configuration:period_list'), {'state': 'past'})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(list(response.context['periods']), [old])
            self.assertContains(response, 'Finalizado')
            for url in (reverse('configuration:period_create'), reverse('configuration:period_update', args=[current.pk]),
                        reverse('configuration:goal_create') + f'?period={current.pk}', reverse('configuration:measuring_create')):
                with self.subTest(url=url):
                    self.assertEqual(self.client.get(url).status_code, 200)
