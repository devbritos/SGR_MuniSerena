from datetime import timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase, RequestFactory
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from configuration.models import Period, Goal, Measuring
from personal.models import Delegation, Functionary, Position
from .delegation_workspace import workspace_context


class DelegationWorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        cls.period = Period.objects.create(start_date=today-timedelta(days=20), end_date=today+timedelta(days=9),
            computable_days=30, status=True, version_parameter='1', minimum_threshold=0,
            maximum_computable_days=30, semaphore='SGR')
        cls.position = Position.objects.create(name='Cargo con meta')
        cls.measuring = Measuring.objects.create(service='Registros', measurable_item='Unidades')
        Goal.objects.create(period=cls.period, position=cls.position, measuring=cls.measuring,
                            target_value=10, weight=100, unity='unidades', validity=True)
        for name in ['Álamo', 'Bravo', 'Cerro', 'Delta']:
            delegation = Delegation.objects.create(name=name, code=name[:2], field='URBANO')
            Functionary.objects.create(names='Funcionario', lastnames=name, delegation=delegation, position=cls.position)
        cls.empty = Delegation.objects.create(name='Sin funcionarios', code='EMPTY', field='RURAL')
        cls.staff = User.objects.create_user(username='semaphore_staff', is_staff=True)

    def context(self, **query):
        request = RequestFactory().get(reverse('delegation_dashboard'), query)
        return workspace_context(request, self.period)

    def test_cards_and_ranking_are_global_before_pagination_or_search(self):
        context = self.context(q='Bravo', per_page='1')
        self.assertEqual([card['count'] for card in context['state_cards']], [5, 0, 0, 4, 1])
        self.assertEqual(context['page_obj'].paginator.count, 1)
        self.assertEqual([item['delegation'].name for item in context['priority_delegations']], ['Álamo', 'Bravo', 'Cerro'])

    def test_search_ignores_case_and_accents(self):
        self.assertEqual(self.context(q='ALAMO')['page_obj'].paginator.count, 1)

    def test_critical_and_no_goal_filters(self):
        self.assertEqual(self.context(critical='1')['page_obj'].paginator.count, 4)
        items = self.context(state='no_goal')['delegation_summaries']
        self.assertEqual([item['delegation'] for item in items], [self.empty])
        self.assertIsNone(items[0]['gap'])

    def test_gap_uses_exact_existing_average_and_calendar_target(self):
        item = self.context()['delegation_summaries'][0]
        self.assertEqual(item['average_percentage'], 0)
        self.assertEqual(item['gap'], -Decimal('70'))
        self.assertEqual(item['progress'], 0)

    def test_measured_zero_is_not_treated_as_missing_and_empty_is_excluded_from_ranking(self):
        items = self.context()['priority_delegations']
        self.assertEqual(len(items), 3)
        self.assertTrue(all(item['gap'] is not None and item['gap'] < 0 for item in items))
        self.assertNotIn(self.empty.pk, [item['delegation'].pk for item in items])

    def test_missing_period_is_explicit_and_has_no_ranking(self):
        context = workspace_context(RequestFactory().get('/'), None)
        self.assertEqual(context['priority_delegations'], [])
        self.assertTrue(all(item['gap'] is None and item['status'] == 'no_period' for item in context['delegation_summaries']))

    def test_database_query_count_does_not_grow_per_delegation(self):
        with CaptureQueriesContext(connection) as before:
            self.context()
        for idx in range(8):
            delegation = Delegation.objects.create(name=f'Extra {idx}', field='RURAL')
            Functionary.objects.create(names='Extra', lastnames='Funcionario', delegation=delegation, position=self.position)
        with CaptureQueriesContext(connection) as after:
            self.context()
        self.assertEqual(len(after), len(before))

    def test_non_administrative_user_still_cannot_open_global_view(self):
        user = User.objects.create_user(username='unauthorized')
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('delegation_dashboard')).status_code, 403)

    def test_historical_period_and_invalid_period_preserve_validation(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse('delegation_dashboard'), {'period': self.period.pk})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['period'], self.period)
        self.assertContains(response, 'data-semaphore-drawer=')
        self.assertEqual(self.client.get(reverse('delegation_dashboard'), {'period': 'bad'}).status_code, 404)

    def test_sorting_and_pagination_are_applied_after_metrics(self):
        context = self.context(sort='name', per_page='1', page='2')
        self.assertEqual(context['delegation_summaries'][0]['delegation'].name, 'Bravo')
        self.assertEqual(context['page_obj'].paginator.count, 5)
