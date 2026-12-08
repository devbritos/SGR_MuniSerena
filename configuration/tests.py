import uuid
from io import BytesIO

from openpyxl import load_workbook

from django.test import TestCase
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone

from personal.models import Delegation, Functionary, FunctionaryRole, Position, Role

from .forms import GoalForm, PeriodForm
from .models import Goal, Measuring, Period

# Create your tests here.


class MeasuringCatalogViewTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='admin_items',
            email='items@example.com',
            password='test-password',
        )
        self.client.force_login(self.admin)

    def test_measuring_list_searches_and_exports(self):
        Measuring.objects.create(
            code='IT-01',
            service='Atención vecinal',
            measurable_item='Descripción de prueba',
        )
        response = self.client.get(
            reverse('configuration:measuring_list'),
            {'q': 'VECINAL'},
        )
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Atención vecinal')
        self.assertContains(response, 'Ítems de medición')

        export = self.client.get(
            reverse('configuration:measuring_list'),
            {'export': 'xlsx', 'q': 'vecinal'},
        )
        self.assertEqual(export.status_code, 200)
        self.assertEqual(
            export['Content-Type'],
            'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
        )

    def test_measuring_list_sorts_and_supports_requested_page_size(self):
        alpha = Measuring.objects.create(
            code='IT-ALPHA',
            service='Alfa',
            measurable_item='Primero',
        )
        zulu = Measuring.objects.create(
            code='IT-ZULU',
            service='Zulu',
            measurable_item='Último',
        )

        response = self.client.get(
            reverse('configuration:measuring_list'),
            {'sort': 'za', 'per_page': '50'},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context['selected_page_size'], 50)
        self.assertEqual(response.context['page_obj'].paginator.per_page, 50)
        results = list(response.context['items'])
        self.assertEqual(results[0].pk, zulu.pk)
        self.assertEqual(results[-1].pk, alpha.pk)
        self.assertContains(response, 'Ordenar resultados')
        self.assertContains(response, 'data-scroll-anchor="list-sort"')
        self.assertContains(response, 'data-preserve-scroll')
        self.assertContains(response, 'name="sort"')
        self.assertContains(response, 'value="za"')

    def test_measuring_create_reports_success_only_after_save(self):
        response = self.client.post(
            reverse('configuration:measuring_create'),
            {
                'code': 'IT-02',
                'service': 'Nuevo ítem',
                'measurable_item': 'Descripción',
                'validity': 'on',
            },
        )
        self.assertRedirects(response, reverse('configuration:measuring_list'))
        self.assertTrue(Measuring.objects.filter(code='IT-02').exists())

    def test_measuring_create_modal_returns_created_item_as_json(self):
        response = self.client.post(
            f"{reverse('configuration:measuring_create')}?modal=1",
            {
                'code': 'IT-MODAL',
                'service': 'Ítem creado en modal',
                'measurable_item': 'Descripción de prueba',
                'validity': 'on',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            HTTP_ACCEPT='application/json',
        )

        self.assertEqual(response.status_code, 201)
        item = Measuring.objects.get(code='IT-MODAL')
        self.assertEqual(
            response.json(),
            {'id': item.pk, 'label': str(item)},
        )

    def test_measuring_create_modal_returns_validation_errors(self):
        response = self.client.post(
            f"{reverse('configuration:measuring_create')}?modal=1",
            {
                'code': '',
                'service': '',
                'measurable_item': 'Descripción de prueba',
            },
            HTTP_X_REQUESTED_WITH='XMLHttpRequest',
            HTTP_ACCEPT='application/json',
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn('errors', response.json())
        self.assertFalse(Measuring.objects.exists())

    def test_measuring_form_uses_clear_spanish_labels_and_guidance(self):
        response = self.client.get(reverse('configuration:measuring_create'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Código del ítem')
        self.assertContains(response, 'Nombre del ítem de medición')
        self.assertContains(response, 'Identificador único')
        self.assertContains(response, 'Crear ítem de medición')


class GoalFormTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username='admin_goals',
            email='goals@example.com',
            password='test-password',
        )
        self.client.force_login(self.admin)
        self.position_one = Position.objects.create(name='Cargo uno')
        self.position_two = Position.objects.create(name='Cargo dos')
        self.position_three = Position.objects.create(name='Cargo tres')
        self.measuring = Measuring.objects.create(
            code='META-01',
            service='Atención vecinal',
            measurable_item='Atenciones realizadas',
        )
        self.period = Period.objects.create(
            start_date='2026-01-01',
            end_date='2026-12-31',
            computable_days=365,
            status=True,
            version_parameter='2026',
            minimum_threshold=0,
            maximum_computable_days=365,
            semaphore='SGR',
        )

    def test_goal_list_distinguishes_target_value_from_weight(self):
        Goal.objects.create(
            position=self.position_one,
            measuring=self.measuring,
            period=self.period,
            weight=50,
            validity=True,
            target_value=120,
            unity='atenciones',
        )
        response = self.client.get(reverse('configuration:goal_list'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Metas y ponderaciones por cargo')
        self.assertContains(response, 'Ítem de medición')
        self.assertContains(response, 'Meta a alcanzar')
        self.assertContains(response, 'Ponderación de la meta')
        self.assertContains(response, 'Aporte al total del cargo')

    def test_position_filter_preserves_shared_goal_warning_and_export_scope(self):
        group_id = uuid.uuid4()
        for position in (self.position_one, self.position_two):
            Goal.objects.create(position=position, measuring=self.measuring, period=self.period,
                                weight=30, target_value=120, unity='atenciones', group_id=group_id)
        response = self.client.get(reverse('configuration:goal_list'), {'position': self.position_one.pk})
        sections = response.context['position_sections']
        self.assertEqual(len(sections), 1)
        self.assertEqual(sections[0]['position'], self.position_one)
        self.assertEqual(len(sections[0]['rows'][0]['positions']), 2)
        self.assertContains(response, 'Editar o desactivar esta meta afecta a todos estos cargos')
        export = self.client.get(reverse('configuration:goal_list'), {
            'position': self.position_one.pk, 'export': 'xlsx',
        })
        self.assertEqual(export.status_code, 200)
        workbook = load_workbook(BytesIO(export.content), read_only=True)
        rows = list(workbook.active.iter_rows(values_only=True))
        workbook.close()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][0], self.position_one.name)

    def test_showing_inactive_goals_does_not_inflate_active_weight_summary(self):
        other = Measuring.objects.create(service='Informe de prueba')
        Goal.objects.create(position=self.position_one, measuring=self.measuring, period=self.period,
                            weight=40, target_value=120, unity='atenciones')
        Goal.objects.create(position=self.position_one, measuring=other, period=self.period,
                            weight=60, target_value=3, unity='informes', validity=False)
        response = self.client.get(reverse('configuration:goal_list'), {'all': 1})
        section = response.context['position_sections'][0]
        self.assertEqual(len(section['rows']), 2)
        self.assertEqual(section['total_weight'], 40)
        self.assertEqual(section['status'], 'pending')
        self.assertEqual(section['remaining_weight'], 60)

    def test_search_shows_full_active_total_even_when_only_one_goal_matches(self):
        other = Measuring.objects.create(service='Informe de prueba')
        Goal.objects.create(position=self.position_one, measuring=self.measuring, period=self.period,
                            weight=40, target_value=120, unity='atenciones')
        Goal.objects.create(position=self.position_one, measuring=other, period=self.period,
                            weight=60, target_value=3, unity='informes')
        response = self.client.get(reverse('configuration:goal_list'), {'q': self.measuring.code})
        section = response.context['position_sections'][0]
        self.assertEqual(len(section['rows']), 1)
        self.assertEqual(section['total_weight'], 100)
        self.assertEqual(section['status'], 'complete')

    def test_pagination_does_not_split_a_positions_goals(self):
        for index in range(21):
            measuring = Measuring.objects.create(service=f'Meta de prueba {index}')
            Goal.objects.create(position=self.position_one, measuring=measuring, period=self.period,
                                weight=1, target_value=1, unity='gestiones')
        response = self.client.get(reverse('configuration:goal_list'))
        self.assertEqual(response.context['paginator'].count, 1)
        self.assertEqual(len(response.context['position_sections'][0]['rows']), 21)

    def test_goal_card_groups_related_positions_and_keeps_them_when_searching(self):
        group_id = uuid.uuid4()
        for position in (self.position_one, self.position_two):
            Goal.objects.create(
                position=position,
                measuring=self.measuring,
                period=self.period,
                weight=30,
                validity=True,
                target_value=120,
                unity='atenciones',
                group_id=group_id,
            )

        response = self.client.get(reverse('configuration:goal_list'))

        self.assertEqual(response.status_code, 200)
        cards = response.context['resumen']
        self.assertEqual(len(cards), 1)
        self.assertEqual(cards[0]['measuring'], self.measuring)
        self.assertEqual(cards[0]['period'], self.period)
        self.assertSetEqual(
            {cargo['position'].pk for cargo in cards[0]['positions']},
            {self.position_one.pk, self.position_two.pk},
        )
        self.assertContains(response, 'Cargos vinculados')

        response = self.client.get(
            reverse('configuration:goal_list'),
            {'q': self.position_one.name},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.context['resumen']), 1)
        self.assertSetEqual(
            {
                cargo['position'].pk
                for cargo in response.context['resumen'][0]['positions']
            },
            {self.position_one.pk, self.position_two.pk},
        )

    def test_goal_deactivation_applies_to_all_grouped_positions(self):
        group_id = uuid.uuid4()
        goals = [
            Goal.objects.create(
                position=position,
                measuring=self.measuring,
                period=self.period,
                weight=30,
                validity=True,
                target_value=120,
                unity='atenciones',
                group_id=group_id,
            )
            for position in (self.position_one, self.position_two)
        ]

        response = self.client.post(
            reverse('configuration:goal_deactivate', args=[goals[0].pk])
        )

        self.assertRedirects(response, reverse('configuration:goal_list'))
        self.assertFalse(
            Goal.objects.filter(group_id=group_id, validity=True).exists()
        )

    def test_goal_form_renders_spanish_labels_and_updated_layout(self):
        response = self.client.get(reverse('configuration:goal_create'))

        self.assertEqual(response.status_code, 200)
        for label in (
            'Cargos responsables',
            'Ítem de medición',
            'Período de medición',
            'Ponderación (%)',
            'Meta activa',
            'Valor de la meta',
            'Unidad de medida',
        ):
            self.assertContains(response, label)
        self.assertContains(response, 'Crear meta')
        self.assertContains(response, 'Cargo uno')
        self.assertContains(response, 'Cargo dos')
        self.assertContains(response, 'La suma por cargo y período')
        self.assertNotContains(response, '>Position<')
        self.assertNotContains(response, '>Target value<')

    def test_goal_create_saves_one_goal_per_selected_position(self):
        response = self.client.post(
            reverse('configuration:goal_create'),
            {
                'positions': [self.position_one.pk, self.position_two.pk],
                'measuring': self.measuring.pk,
                'period': self.period.pk,
                'weight': '30',
                'validity': 'on',
                'target_value': '120',
                'unity': 'atenciones',
            },
        )

        self.assertRedirects(response, reverse('configuration:goal_list'))
        self.assertEqual(
            Goal.objects.filter(
                measuring=self.measuring,
                period=self.period,
            ).count(),
            2,
        )
        self.assertSetEqual(
            set(
                Goal.objects.filter(
                    measuring=self.measuring,
                    period=self.period,
                ).values_list('position_id', flat=True)
            ),
            {self.position_one.pk, self.position_two.pk},
        )
        group_ids = set(
            Goal.objects.filter(
                measuring=self.measuring,
                period=self.period,
            ).values_list('group_id', flat=True)
        )
        self.assertEqual(len(group_ids), 1)
        self.assertIsNotNone(next(iter(group_ids)))

    def test_goal_edit_restores_and_updates_all_grouped_positions(self):
        group_id = uuid.uuid4()
        goal_one = Goal.objects.create(
            position=self.position_one,
            measuring=self.measuring,
            period=self.period,
            weight=30,
            validity=True,
            target_value=120,
            unity='atenciones',
            group_id=group_id,
        )
        Goal.objects.create(
            position=self.position_two,
            measuring=self.measuring,
            period=self.period,
            weight=30,
            validity=True,
            target_value=120,
            unity='atenciones',
            group_id=group_id,
        )

        edit_url = reverse('configuration:goal_update', args=[goal_one.pk])
        response = self.client.get(edit_url)

        self.assertEqual(response.status_code, 200)
        self.assertSetEqual(
            {int(position_id) for position_id in response.context['form']['positions'].value()},
            {self.position_one.pk, self.position_two.pk},
        )

        response = self.client.post(
            edit_url,
            {
                'positions': [self.position_two.pk, self.position_three.pk],
                'measuring': self.measuring.pk,
                'period': self.period.pk,
                'weight': '40',
                'validity': 'on',
                'target_value': '150',
                'unity': 'atenciones',
            },
        )

        self.assertRedirects(response, reverse('configuration:goal_list'))
        grouped_goals = Goal.objects.filter(group_id=group_id)
        self.assertSetEqual(
            set(grouped_goals.values_list('position_id', flat=True)),
            {self.position_two.pk, self.position_three.pk},
        )
        self.assertEqual(grouped_goals.count(), 2)
        self.assertTrue(
            all(
                goal.weight == 40 and goal.target_value == 150
                for goal in grouped_goals
            )
        )
        goal_one.refresh_from_db()
        self.assertFalse(goal_one.validity)
        self.assertIsNotNone(goal_one.deleted_at)
        self.assertIsNone(goal_one.group_id)

        response = self.client.post(
            reverse(
                'configuration:goal_update',
                args=[grouped_goals.get(position=self.position_two).pk],
            ),
            {
                'positions': [self.position_one.pk, self.position_two.pk],
                'measuring': self.measuring.pk,
                'period': self.period.pk,
                'weight': '40',
                'validity': 'on',
                'target_value': '150',
                'unity': 'atenciones',
            },
        )

        self.assertRedirects(response, reverse('configuration:goal_list'))
        grouped_goals = Goal.objects.filter(group_id=group_id)
        self.assertSetEqual(
            set(grouped_goals.values_list('position_id', flat=True)),
            {self.position_one.pk, self.position_two.pk},
        )
        goal_one.refresh_from_db()
        self.assertIsNone(goal_one.deleted_at)
        self.assertTrue(goal_one.validity)

    def test_goal_form_requires_at_least_one_position(self):
        response = self.client.post(
            reverse('configuration:goal_create'),
            {
                'positions': [],
                'measuring': self.measuring.pk,
                'period': self.period.pk,
                'weight': '30',
                'target_value': '120',
                'unity': 'atenciones',
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Selecciona al menos un cargo responsable.')
        self.assertFalse(Goal.objects.exists())

    def test_weight_error_explains_available_total_and_correction(self):
        Goal.objects.create(position=self.position_one, measuring=self.measuring,
                            period=self.period, weight='85.50', target_value=10, unity='visitas')
        other = Measuring.objects.create(service='Otra meta')
        response = self.client.post(reverse('configuration:goal_create'), {
            'positions': [self.position_one.pk], 'measuring': other.pk,
            'period': self.period.pk, 'weight': '20', 'validity': 'on',
            'target_value': '10', 'unity': 'visitas',
        })
        self.assertEqual(response.status_code, 200)
        error = response.context['form'].errors['weight'][0]
        for text in ('Cargo uno', '85.50%', '105.50%', '5.50 puntos porcentuales',
                     'Disponible para esta meta: 14.50%', 'ajusta las otras metas'):
            self.assertIn(text, error)
        self.assertEqual(Goal.objects.count(), 1)

    def test_weight_summary_excludes_group_inactive_and_deleted_goals(self):
        group_id = uuid.uuid4()
        grouped = [Goal.objects.create(
            position=position, measuring=self.measuring, period=self.period,
            weight=30, target_value=10, unity='visitas', group_id=group_id,
        ) for position in (self.position_one, self.position_two)]
        other = Measuring.objects.create(service='Otra meta')
        remaining = Goal.objects.create(position=self.position_one, measuring=other,
                                        period=self.period, weight=70, target_value=10, unity='visitas')
        inactive = Measuring.objects.create(service='Indicador inactivo', validity=False)
        Goal.objects.create(position=self.position_one, measuring=inactive,
                            period=self.period, weight=100, target_value=10, unity='visitas')
        Goal.objects.create(position=self.position_two, measuring=other,
                            period=self.period, weight=100, target_value=10, unity='visitas', validity=False)
        deleted = Measuring.objects.create(service='Indicador eliminado')
        deleted.deleted_at = timezone.now()
        deleted.save(update_fields=['deleted_at'])
        Goal.objects.create(position=self.position_two, measuring=deleted,
                            period=self.period, weight=100, target_value=10, unity='visitas')
        response = self.client.get(reverse('configuration:goal_update', args=[grouped[0].pk]))
        data = response.context['form'].weight_allocation_data
        self.assertEqual(len(data), 1)
        self.assertEqual(data[0]['weight'], '70.00')
        self.assertEqual(data[0]['url'], reverse('configuration:goal_update', args=[remaining.pk]))
        self.assertContains(response, 'data-weight-allocation')
        self.assertContains(response, 'goal-weight-data')

        form = GoalForm(data={
            'positions': [self.position_one.pk, self.position_two.pk],
            'measuring': self.measuring.pk, 'period': self.period.pk,
            'weight': '30', 'validity': 'on', 'target_value': '10', 'unity': 'visitas',
        }, instance=grouped[0])
        self.assertTrue(form.is_valid(), form.errors)


class PeriodCreateEntryPointTests(TestCase):
    def test_admin_role_can_find_period_creation_from_configuration(self):
        user = User.objects.create_user(
            username='admin_periods',
            password='test-password',
        )
        role = Role.objects.create(role_name=Role.ADMIN)
        functionary = Functionary.objects.create(
            user=user,
            delegation=Delegation.objects.create(
                name='Delegación períodos',
                field='URBANO',
            ),
            position=Position.objects.create(name='Cargo períodos'),
            names='Admin',
            lastnames='Períodos',
        )
        FunctionaryRole.objects.create(functionary=functionary, role=role)
        self.client.force_login(user)

        goals_response = self.client.get(reverse('configuration:goal_list'))
        period_response = self.client.get(
            reverse('configuration:period_create')
        )

        self.assertEqual(goals_response.status_code, 200)
        self.assertContains(goals_response, 'Crear período')
        self.assertContains(goals_response, 'Configurar semáforo')
        self.assertEqual(period_response.status_code, 200)
        self.assertContains(period_response, 'Fecha de inicio')
        self.assertContains(period_response, 'Fecha de término')
        self.assertContains(period_response, 'Máximo de días computables')
        self.assertContains(period_response, 'Habilitado para evaluación')


class PeriodFormTests(TestCase):
    def test_computes_maximum_days_inclusively_from_period_dates(self):
        form = PeriodForm(
            data={
                'start_date': '2026-02-01',
                'end_date': '2026-02-28',
                'status': 'on',
                'minimum_threshold': '0',
                'maximum_computable_days': '1',
                'version_parameter': '2026',
                'semaphore': 'SGR',
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['maximum_computable_days'], 28)

        period = form.save()
        self.assertEqual(period.maximum_computable_days, 28)
        self.assertEqual(period.computable_days, 28)

    def test_one_day_period_has_one_computable_day(self):
        form = PeriodForm(
            data={
                'start_date': '2026-02-01',
                'end_date': '2026-02-01',
                'status': 'on',
                'minimum_threshold': '0',
                'maximum_computable_days': '20',
                'version_parameter': '2026',
                'semaphore': 'SGR',
            }
        )

        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().maximum_computable_days, 1)
