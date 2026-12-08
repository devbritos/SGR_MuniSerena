from datetime import timedelta

from django.contrib.auth.models import Permission, User
from django.test import RequestFactory, TestCase
from django.urls import resolve, reverse
from django.utils import timezone

from activities.models import Activity
from agenda.models import Commitment, Meeting
from configuration.models import Measuring
from correspondence.models import OfficeLetter
from events.models import CommunityEvent
from personal.models import Delegation, Functionary, FunctionaryRole, Position, Role


class WorkspaceTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.today = timezone.localdate()
        cls.delegation = Delegation.objects.create(name='Delegación propia', code='OWN', field='URBANO')
        other = Delegation.objects.create(name='Delegación ajena', code='OTHER', field='RURAL')
        position = Position.objects.create(name='Cargo')
        cls.user = User.objects.create_user(username='workspace')
        cls.fn = Functionary.objects.create(user=cls.user, delegation=cls.delegation, position=position, names='Ana', lastnames='Pérez')
        cls.peer = Functionary.objects.create(delegation=cls.delegation, position=position, names='Pedro', lastnames='Pérez')
        cls.outside = Functionary.objects.create(delegation=other, position=position, names='Otra', lastnames='Persona')
        measuring = Measuring.objects.create(service='Servicio', measurable_item='Registros')
        for fn, prefix in [(cls.fn, 'Propio'), (cls.peer, 'Colega'), (cls.outside, 'Ajeno')]:
            Commitment.objects.create(functionary=fn, origin=prefix + ' vencido', applic_name='Solicitante', territory='Sector', commitment_date=cls.today - timedelta(days=1))
            Activity.objects.create(functionary=fn, measuring=measuring, date=cls.today, application=prefix + ' pendiente', quantity=1, state_validity='PENDING')
            OfficeLetter.objects.create(delegation=fn.delegation, responsible=fn, received_at=cls.today, recipient='Oficina', sender='Vecino', subject=prefix + ' carta')
        for delegation in [cls.delegation, other]:
            CommunityEvent.objects.create(delegation=delegation, title=delegation.name, description='Encuentro', starts_at=timezone.now() + timedelta(days=2), location='Sede', status='PUBLISHED')
        Meeting.objects.create(delegation=cls.delegation, created_by=cls.fn, title='Reunión propia', starts_at=timezone.now() + timedelta(days=1), location='Oficina')

    def response(self):
        self.client.force_login(self.user)
        return self.client.get(reverse('user_dashboard'))

    def test_functionary_metrics_and_priorities_follow_existing_scopes(self):
        response = self.response()
        self.assertEqual([item['value'] for item in response.context['operational_metrics']], [1, 1, 1, 1])
        labels = [item['label'] for item in response.context['priority_items']]
        self.assertEqual(labels, ['Propio vencido', 'Propio pendiente'])
        self.assertNotContains(response, 'Ajeno pendiente')
        self.assertNotContains(response, 'Colega vencido')
        self.assertEqual(response.context['upcoming_items'][0]['label'], 'Reunión propia')

    def test_delegate_sees_delegation_but_not_other_delegations(self):
        role = Role.objects.create(role_name=Role.DELEGATE)
        FunctionaryRole.objects.create(functionary=self.fn, role=role)
        response = self.response()
        self.assertEqual([item['value'] for item in response.context['operational_metrics']], [2, 2, 2, 1])
        self.assertContains(response, 'Colega vencido')
        self.assertNotContains(response, 'Ajeno vencido')

    def test_document_role_without_permissions_gets_no_module_data_or_actions(self):
        role = Role.objects.create(role_name='DOC_SOCIAL')
        FunctionaryRole.objects.create(functionary=self.fn, role=role)
        response = self.response()
        self.assertEqual(response.context['operational_metrics'], [])
        self.assertEqual(response.context['priority_items'], [])
        routes = {item['route'] for item in response.context['navigation_index']}
        self.assertNotIn('activities:activity_create', routes)
        self.assertNotIn('personal:functionary_list', routes)
        self.assertNotContains(response, 'Propio pendiente')
        self.assertEqual(self.client.get(reverse('activities:activity_list')).status_code, 403)

    def test_read_permission_does_not_add_create_action(self):
        role = Role.objects.create(role_name='DOC_SOCIAL')
        role.permissions.add(Permission.objects.get(content_type__app_label='activities', codename='view_activity'))
        FunctionaryRole.objects.create(functionary=self.fn, role=role)
        response = self.response()
        routes = {item['route'] for item in response.context['navigation_index']}
        self.assertIn('activities:activity_list', routes)
        self.assertNotIn('activities:activity_create', routes)
        self.assertEqual(len(response.context['operational_metrics']), 1)

    def test_filtered_metric_links_exclude_completed_and_out_of_scope_records(self):
        Commitment.objects.create(functionary=self.fn, origin='Ya cumplido', applic_name='Vecino', territory='Sector', commitment_date=self.today - timedelta(days=2), state=Commitment.State.DONE)
        Activity.objects.create(functionary=self.fn, measuring=Measuring.objects.first(), date=self.today, application='Ya validada', quantity=1, state_validity='VALIDATED')
        self.client.force_login(self.user)
        response = self.client.get(reverse('agenda:commitment_list'), {'overdue': '1'})
        self.assertEqual([obj.origin for obj in response.context['commitments']], ['Propio vencido'])
        response = self.client.get(reverse('activities:activity_list'), {'validity': 'PENDING'})
        self.assertEqual([obj.application for obj in response.context['activities']], ['Propio pendiente'])

    def test_agenda_and_commitments_have_distinct_active_navigation(self):
        self.client.force_login(self.user)
        for route in ['agenda:meeting_list', 'agenda:commitment_list']:
            response = self.client.get(reverse(route))
            active = [item['route'] for group in response.context['navigation_groups'] for item in group['items'] if item['active']]
            self.assertEqual(active, [route])

    def test_administration_excludes_plain_staff_and_includes_superuser(self):
        for superuser in [False, True]:
            self.user.is_staff = True
            self.user.is_superuser = superuser
            self.user.save(update_fields=['is_staff', 'is_superuser'])
            self.client.force_login(self.user)
            response = self.client.get(reverse('admin_dashboard'))
            routes = {item['route'] for item in response.context['navigation_index']}
            self.assertEqual('personal:functionary_list' in routes, superuser)

    def test_nested_modules_have_only_one_active_navigation_item(self):
        from core.navigation import navigation_context
        self.user.is_superuser = True
        for current, expected in [
            ('personal:delegation_list', 'personal:delegation_list'),
            ('personal:delegation_chat', 'personal:delegation_chat'),
            ('personal:functionary_role_list', 'personal:functionary_role_list'),
            ('atenciones:attention_type_list', 'atenciones:attention_type_list'),
            ('events:event_create', 'events:management_list'),
        ]:
            request = RequestFactory().get(reverse(current))
            request.user = self.user
            request.resolver_match = resolve(request.path)
            active = [item['route'] for group in navigation_context(request)['navigation_groups'] for item in group['items'] if item['active']]
            self.assertEqual(active, [expected])

    def test_priority_list_is_bounded_and_ordered_by_urgency(self):
        for offset in range(12):
            Commitment.objects.create(functionary=self.fn, origin=f'Vencido {offset}', applic_name='Vecino', territory='Sector', commitment_date=self.today - timedelta(days=offset + 2))
        response = self.response()
        items = response.context['priority_items']
        self.assertLessEqual(len(items), 6)
        self.assertEqual([item['rank'] for item in items], sorted(item['rank'] for item in items))
        self.assertEqual(items[0]['label'], 'Vencido 11')
