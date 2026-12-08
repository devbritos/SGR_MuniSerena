from datetime import timedelta
from io import BytesIO
from unittest.mock import patch
from urllib.parse import parse_qs

from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from openpyxl import load_workbook

from configuration.models import Measuring
from personal.models import Delegation, Functionary, Position
from .models import Activity, Evidence


class EvidenceWorkspaceFixtures:
    def setUp(self):
        self.staff = User.objects.create_user(username='evidence-reviewer', is_staff=True)
        self.owner = User.objects.create_user(username='evidence-owner')
        self.functionary = Functionary.objects.create(
            user=self.owner, names='Ana', lastnames='Pérez',
            position=Position.objects.create(name='Gestora territorial'),
            delegation=Delegation.objects.create(name='La Serena', field='URBANO'),
        )
        self.measuring = Measuring.objects.create(service='Comunidad', measurable_item='Gestiones')
        self.entries = []
        for state in ('PENDING', 'APPROVED'):
            for index in range(12):
                evidence = self.make_evidence(
                    ('Registro de infraestructura' if index % 2 else 'Documentación vecinal'), state,
                )
                Evidence.objects.filter(pk=evidence.pk).update(
                    created_at=timezone.now().replace(hour=10, minute=0, second=0, microsecond=0)
                    - timedelta(days=index // 2),
                )
                self.entries.append(evidence)
        self.old = self.make_evidence('Versión reemplazada', 'APPROVED')
        self.rejected = self.make_evidence('Documento rechazado', 'REJECTED', activity=self.old.activity)
        self.client.force_login(self.staff)
        self.url = reverse('activities:evidence_list')

    def make_evidence(self, name, state='PENDING', activity=None, functionary=None):
        functionary = functionary or self.functionary
        activity = activity or Activity.objects.create(
            date=timezone.localdate(), application='Mejoramiento de sede vecinal',
            taken_action='Visita a terreno', name_contact='Organización vecinal',
            telephone_contact='123456789', functionary=functionary, measuring=self.measuring,
            state_validity='VALIDATED' if state == 'APPROVED' else 'PENDING',
        )
        return Evidence.objects.create(
            name=name, author='Ana Pérez', date_evidence=timezone.localdate(),
            metadata='', file='evidences/prueba.pdf', activity=activity,
            functionary=functionary, validity_state=state,
        )


class EvidenceWorkspaceTests(EvidenceWorkspaceFixtures, TestCase):
    def test_two_columns_independent_pagination_and_history(self):
        first = self.client.get(self.url)
        columns = first.context['evidence_columns']
        self.assertEqual([c['count'] for c in columns], [12, 12])
        self.assertEqual([len(c['page']) for c in columns], [10, 10])
        self.assertEqual(first.context['history_count'], 2)
        self.assertNotContains(first, 'id="evidence-state"')
        second = self.client.get(self.url, {'pending_page': 2})
        self.assertEqual([c['page'].number for c in second.context['evidence_columns']], [2, 1])
        self.assertEqual([len(c['page']) for c in second.context['evidence_columns']], [2, 10])
        self.assertEqual(list(columns[1]['page']), list(second.context['evidence_columns'][1]['page']))
        table = self.client.get(self.url, {'view': 'table', 'per_page': 50})
        self.assertContains(table, self.old.name)
        self.assertContains(table, 'Reemplazada')
        self.assertContains(table, 'Rechazada · actividad en pausa')
        for state in ('PENDING', 'APPROVED'):
            filtered = self.client.get(self.url, {'view': 'table', 'state': state})
            self.assertEqual(filtered.context['paginator'].count, 12)
            self.assertTrue(all(e.validity_state == state and e.is_latest for e in filtered.context['evidences']))
        # A preserved table filter must not hide either Kanban column.
        board = self.client.get(self.url, {'state': 'APPROVED'})
        self.assertEqual([c['count'] for c in board.context['evidence_columns']], [12, 12])

    def test_all_combined_orders_in_table_and_each_column(self):
        for date_order in ('recientes', 'antiguas'):
            for name_order in ('', 'az', 'za'):
                with self.subTest(date=date_order, name=name_order):
                    fields = [] if not name_order else ['name' if name_order == 'az' else '-name']
                    fields += ['created_at', 'pk'] if date_order == 'antiguas' else ['-created_at', '-pk']
                    params = dict(orden_fecha=date_order, orden_nombre=name_order, per_page=50)
                    table = self.client.get(self.url, dict(params, view='table'))
                    self.assertEqual(
                        [e.pk for e in table.context['evidences']],
                        list(Evidence.objects.order_by(*fields).values_list('pk', flat=True)),
                    )
                    board = self.client.get(self.url, params)
                    for column, state in zip(board.context['evidence_columns'], ('PENDING', 'APPROVED')):
                        expected = Evidence.objects.filter(validity_state=state).exclude(pk=self.old.pk).order_by(*fields)[:10]
                        self.assertEqual([e.pk for e in column['page']], [e.pk for e in expected])

    def test_sort_controls_toggle_only_their_own_group(self):
        response = self.client.get(self.url, {'orden_fecha': 'antiguas', 'orden_nombre': 'az', 'q': 'vecinal'})
        controls = response.context['evidence_order_controls']
        self.assertEqual([c['active'] for c in controls], [False, True, True, False])
        recent = parse_qs(controls[0]['query'], keep_blank_values=True)
        self.assertEqual(recent['orden_nombre'], ['az'])
        alphabetical = parse_qs(controls[2]['query'], keep_blank_values=True)
        self.assertEqual(alphabetical['orden_nombre'], [''])
        self.assertEqual(alphabetical['orden_fecha'], ['antiguas'])
        self.assertEqual(alphabetical['q'], ['vecinal'])
        self.assertContains(response, 'orden_nombre=az')
        invalid = self.client.get(self.url, {'orden_fecha': '-name', 'orden_nombre': 'DROP', 'state': 'invalid'})
        self.assertEqual(invalid.context['date_order'], 'recientes')
        self.assertEqual(invalid.context['name_order'], '')
        self.assertEqual(invalid.context['selected_state'], '')

    def test_stable_ties_use_primary_key(self):
        stamp = timezone.now()
        Evidence.objects.all().update(name='Mismo nombre', created_at=stamp)
        for date_order, descending in (('recientes', True), ('antiguas', False)):
            response = self.client.get(self.url, dict(view='table', per_page=50, orden_fecha=date_order, orden_nombre='az'))
            ids = [e.pk for e in response.context['evidences']]
            self.assertEqual(ids, sorted(ids, reverse=descending))

    def test_search_export_and_permission_scope(self):
        unrelated_user = User.objects.create_user(username='another-evidence-owner')
        unrelated = Functionary.objects.create(
            user=unrelated_user, names='Otro', lastnames='Funcionario',
            position=self.functionary.position,
            delegation=Delegation.objects.create(name='Otra delegación', field='RURAL'),
        )
        self.make_evidence('Archivo privado', functionary=unrelated)
        self.client.force_login(self.owner)
        response = self.client.get(self.url)
        self.assertNotContains(response, 'Archivo privado')
        self.assertNotContains(response, 'class="btn-evidence-validate"')
        with patch('django.db.models.fields.files.FieldFile.open') as open_file:
            self.client.get(self.url, {'q': 'Ana'})
            open_file.assert_not_called()
        export = self.client.get(self.url, dict(export='xlsx', q='Documentación', orden_nombre='az', orden_fecha='antiguas'))
        workbook = load_workbook(BytesIO(export.content))
        names = [row[0] for row in list(workbook.active.values)[1:]]
        self.assertEqual(len(names), 12)
        self.assertTrue(all(name == 'Documentación vecinal' for name in names))

    def test_related_objects_do_not_add_queries_per_card(self):
        with CaptureQueriesContext(connection) as small:
            self.client.get(self.url, {'view': 'table', 'per_page': 20})
        with CaptureQueriesContext(connection) as large:
            self.client.get(self.url, {'view': 'table', 'per_page': 50})
        self.assertLessEqual(len(large), len(small) + 1)
