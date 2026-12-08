from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import User
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from configuration.models import Period
from personal.models import Delegation, Functionary, Position
from .models import Commitment


class WorkspaceFixtures:
    def setUp(self):
        self.user = User.objects.create_user(username='workspace-operator')
        self.functionary = Functionary.objects.create(
            user=self.user, names='Ana', lastnames='Pérez',
            delegation=Delegation.objects.create(name='La Serena', field='URBANO'),
            position=Position.objects.create(name='Gestión territorial'),
        )
        self.today = timezone.localdate()
        for state, offset, origin in [
            ('JOINED', 0, 'Mejoramiento de sede vecinal'),
            ('PENDING', 7, 'Instalación de luminarias'),
            ('IN_PROGRESS', 8, 'Coordinación con obra pública'),
            ('IN_PROGRESS', -1, 'Respuesta a solicitud vecinal'),
            ('DONE', 2, 'Entrega de materiales'),
        ]:
            Commitment.objects.create(
                origin=origin, applic_name='Junta de vecinos El Milagro',
                territory='La Serena', functionary=self.functionary,
                state=state, commitment_date=self.today + timedelta(days=offset),
            )
        other_user = User.objects.create_user(username='other-workspace-operator')
        other = Functionary.objects.create(
            user=other_user, names='Otro', lastnames='Responsable',
            delegation=self.functionary.delegation, position=self.functionary.position,
        )
        Commitment.objects.create(
            origin='Fuera del alcance', applic_name='Otra organización', territory='Centro',
            functionary=other, commitment_date=self.today,
        )
        self.client.force_login(self.user)


class CommitmentWorkspaceTests(WorkspaceFixtures, TestCase):
    def test_expired_work_leaves_main_views_and_remains_in_overdue_list(self):
        url = reverse('agenda:commitment_list')
        for mode in ('kanban', 'table'):
            with self.subTest(mode=mode):
                response = self.client.get(url, {'view': mode})
                self.assertNotContains(response, 'Respuesta a solicitud vecinal')
                self.assertEqual(response.context['paginator'].count, 4)
                self.assertEqual(response.context['expired_count'], 1)
                self.assertContains(response, 'Mejoramiento de sede vecinal')
        # A commitment due today is still current; tomorrow it moves automatically.
        with patch('agenda.views.timezone.localdate', return_value=self.today + timedelta(days=1)):
            response = self.client.get(url)
            self.assertNotContains(response, 'Mejoramiento de sede vecinal')
            self.assertEqual(response.context['expired_count'], 2)
            overdue = self.client.get(url, {'overdue': '1', 'view': 'table'})
            self.assertContains(overdue, 'Mejoramiento de sede vecinal')
            self.assertContains(overdue, 'Respuesta a solicitud vecinal')
            self.assertNotContains(overdue, 'Entrega de materiales')

    def test_overdue_kpi_opens_only_expired_unfinished_commitments(self):
        url = reverse('agenda:commitment_list')
        response = self.client.get(url, {'state': 'DONE', 'q': 'materiales'})
        self.assertContains(response, f'href="{url}?overdue=1&amp;view=table"')
        # Completed work stays out even when its commitment date is past.
        Commitment.objects.filter(state='DONE').update(
            commitment_date=self.today - timedelta(days=2),
        )
        response = self.client.get(url, {'overdue': '1', 'view': 'table'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            list(response.context['commitments'].values_list('origin', flat=True)),
            ['Respuesta a solicitud vecinal'],
        )
        self.assertContains(response, 'Mostrando compromisos vencidos sin cumplir.')
        self.assertEqual(response.context['expired_count'], 1)

    def test_groups_keep_states_and_permission_scope(self):
        response = self.client.get(reverse('agenda:commitment_list'))
        columns = response.context['kanban_columns']
        self.assertEqual([c['label'] for c in columns], ['Por hacer', 'En gestión', 'Cumplido'])
        self.assertEqual([c['count'] for c in columns], [2, 1, 1])
        self.assertEqual({c.state for c in columns[0]['items']}, {'JOINED', 'PENDING'})
        self.assertNotContains(response, 'Fuera del alcance')
        self.assertEqual(response.context['due_soon_count'], 2)
        self.assertEqual(response.context['expired_count'], 1)
        self.assertEqual(response.context['pending_count'], 4)

    def test_kpis_follow_period_but_not_search(self):
        period = Period.objects.create(
            start_date=self.today, end_date=self.today + timedelta(days=7),
            computable_days=7, status=True, version_parameter='0', minimum_threshold=0,
            maximum_computable_days=7, semaphore='SGR',
        )
        response = self.client.get(reverse('agenda:commitment_list'), {
            'period': period.pk, 'q': 'luminarias',
        })
        self.assertEqual(response.context['completion_percentage'], 33.3)
        self.assertEqual(response.context['pending_count'], 2)
        self.assertEqual(response.context['expired_count'], 0)
        self.assertEqual(response.context['due_soon_count'], 2)
        self.assertEqual([c['count'] for c in response.context['kanban_columns']], [1, 0, 0])
        self.assertContains(response, 'period=%s' % period.pk)

    def test_column_totals_cover_all_filtered_pages(self):
        for index in range(22):
            Commitment.objects.create(
                origin=f'Solicitud {index}', applic_name='Comunidad', territory='La Serena',
                functionary=self.functionary, state='PENDING', commitment_date=self.today,
            )
        response = self.client.get(reverse('agenda:commitment_list'), {'state': 'PENDING'})
        column = response.context['kanban_columns'][0]
        self.assertEqual(column['count'], 23)
        self.assertEqual(len(column['items']), 20)
        self.assertEqual(Commitment.objects.filter(state='PENDING').count(), 23)
