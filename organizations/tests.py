from datetime import timedelta
from django.test import TestCase, override_settings
from django.core import mail
from django.contrib.auth.models import User
from django.urls import reverse
from django.utils import timezone
from personal.models import Delegation, Position, Functionary, Role, FunctionaryRole
from .models import NeighborhoodMember, Organization, OrganizationLeader

class OrganizationTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='org_user', password='test-password')
        self.delegation = Delegation.objects.create(name='Delegación organizaciones', field='URBANO')
        self.position = Position.objects.create(name='Gestor comunitario')
        self.fn = Functionary.objects.create(user=self.user, delegation=self.delegation, position=self.position, names='Gestor', lastnames='Comunitario')
        self.org = Organization.objects.create(name='Junta vecinal', delegation=self.delegation, created_by=self.fn)
        self.client.force_login(self.user)
        self.portal_credentials = {'portal_username': 'junta.club', 'portal_password': 'Roble?Cobre#6382'}

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_register_portal_account_and_optional_leader(self):
        url = reverse('organizations:create')
        data = {
            **self.portal_credentials, 'name': 'Junta Los Álamos', 'status': 'ACTIVE',
            'president-rut': '12.345.678-5', 'president-names': 'Ana María',
            'president-lastnames': 'Pérez', 'president-email': 'dirigente@example.com',
            'president-phone': '9 1234 5678',
        }
        rejected = self.client.post(url, {**data, 'president-phone': '123'})
        self.assertIn('phone', rejected.context['leader_forms'][0].errors)
        self.assertFalse(Organization.objects.filter(name=data['name']).exists())
        self.assertFalse(User.objects.filter(username=data['portal_username']).exists())

        organization_count = Organization.objects.count()
        response = self.client.post(url, data)
        organization = Organization.objects.get(name=data['name'])
        self.assertRedirects(response, reverse('organizations:detail', args=[organization.pk]))
        self.assertEqual(Organization.objects.count(), organization_count + 1)
        admin = NeighborhoodMember.objects.get(organization=organization, user__isnull=False)
        self.assertTrue(admin.is_manager)
        self.assertFalse(admin.user.is_staff)
        self.assertTrue(admin.user.check_password(data['portal_password']))
        leader = organization.leaders.get()
        self.assertEqual(leader.board_position, OrganizationLeader.BoardPosition.PRESIDENT)
        self.assertEqual(leader.member.organization, organization)
        self.assertIsNone(leader.member.user_id)
        self.assertEqual(leader.member.rut, '12345678-5')
        self.assertEqual(leader.member.phone, '+56912345678')
        self.assertEqual(len(mail.outbox), 1)
        self.assertTrue(self.client.login(username=data['portal_username'], password=data['portal_password']))
        self.assertContains(self.client.get(reverse('community:home')), organization.name)
    def test_create_with_optional_identifiers_and_open_detail(self):
        response = self.client.post(reverse('organizations:create'), {'name':'Club deportivo', 'status':'FORMING', **self.portal_credentials})
        org = Organization.objects.get(name='Club deportivo')
        self.assertRedirects(response, reverse('organizations:detail',args=[org.pk]))
        self.assertEqual(org.created_by,self.fn)
        self.assertIsNone(org.rut)
    def test_edit_loads_existing_organization_and_keeps_original_author(self):
        url = reverse('organizations:update', args=[self.org.pk])
        self.assertContains(self.client.get(url), 'Junta vecinal')
        self.assertRedirects(self.client.post(url, {'name':'Nombre actualizado','status':'INACTIVE'}), reverse('organizations:detail',args=[self.org.pk]))
        self.org.refresh_from_db()
        self.assertEqual(self.org.name,'Nombre actualizado')
        self.assertEqual(self.org.created_by,self.fn)
    def test_other_delegation_cannot_be_read_or_edited(self):
        other = Delegation.objects.create(name='Otra delegación',field='RURAL')
        org = Organization.objects.create(name='Organización reservada',delegation=other,created_by=self.fn)
        self.assertNotContains(self.client.get(reverse('organizations:list')), org.name)
        for name in ['detail','update']:
            self.assertEqual(self.client.get(reverse('organizations:'+name,args=[org.pk])).status_code,404)
        self.assertEqual(self.client.post(reverse('organizations:leader_create',args=[org.pk]),{'name':'Persona','position':'Presidente'}).status_code,404)
    def test_readonly_cannot_create_or_edit(self):
        role = Role.objects.create(role_name=Role.READONLY)
        FunctionaryRole.objects.create(functionary=self.fn,role=role)
        self.assertEqual(self.client.get(reverse('organizations:list')).status_code,200)
        self.assertEqual(self.client.post(reverse('organizations:create'),{'name':'No autorizado','status':'ACTIVE'}).status_code,403)
    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_leader_create_edit_and_dates(self):
        url = reverse('organizations:leader_create',args=[self.org.pk])
        self.assertEqual(self.client.get(url).status_code,200)
        data = {'names': 'Vecina', 'lastnames': 'Dirigente', 'rut': '12.345.678-5', 'cargo': 'PRESIDENT', 'is_active': 'on'}
        response = self.client.post(url, data)
        self.assertRedirects(response,reverse('organizations:detail',args=[self.org.pk]))
        leader = self.org.leaders.get()
        edit = reverse('organizations:leader_update',args=[self.org.pk,leader.pk])
        self.assertContains(self.client.get(edit), 'value="Vecina"')
        self.assertEqual(leader.member.rut, '12345678-5')
        self.assertIsNone(leader.member.user_id)
        self.assertEqual(leader.board_position, OrganizationLeader.BoardPosition.PRESIDENT)
        self.client.post(edit, {**data, 'cargo': 'SECRETARY', 'rut': '11111111-1'})
        leader.refresh_from_db()
        self.assertEqual(leader.position, 'Secretario')
        self.assertEqual(leader.member.rut, '12345678-5')
        self.assertEqual(leader.validity_label,'Sin término registrado')
        response = self.client.post(edit,{**data, 'cargo': 'SECRETARY', 'starts_on': '2026-12-01', 'ends_on': '2026-11-01'})
        self.assertIn('ends_on',response.context['form'].errors)
    def test_leader_cannot_be_opened_under_another_organization(self):
        leader = OrganizationLeader.objects.create(organization=self.org,name='Nombre',position='Cargo')
        other = Organization.objects.create(name='Otra',delegation=self.delegation,created_by=self.fn)
        self.assertEqual(self.client.get(reverse('organizations:leader_update',args=[other.pk,leader.pk])).status_code,404)

    @override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
    def test_repeated_leader_submission_creates_one_record(self):
        url = reverse('organizations:leader_create', args=[self.org.pk])
        data = {'names': 'Ana', 'lastnames': 'Rojas', 'rut': '12.345.678-5', 'cargo': 'PRESIDENT', 'is_active': 'on', 'email': 'dirigente@example.com'}
        for _ in range(3):
            self.assertRedirects(self.client.post(url, data), reverse('organizations:detail', args=[self.org.pk]))
        self.assertEqual(self.org.leaders.count(), 1)

    def test_distinct_periods_and_organizations_are_not_treated_as_duplicates(self):
        data = {'names': 'Ana', 'lastnames': 'Rojas', 'rut': '12.345.678-5', 'cargo': 'PRESIDENT', 'is_active': 'on'}
        url = reverse('organizations:leader_create', args=[self.org.pk])
        self.client.post(url, {**data, 'starts_on': '2025-01-01', 'ends_on': '2025-12-31'})
        self.client.post(url, {**data, 'starts_on': '2026-01-01', 'ends_on': '2026-12-31'})
        other = Organization.objects.create(name='Otra agrupación', delegation=self.delegation, created_by=self.fn)
        self.client.post(reverse('organizations:leader_create', args=[other.pk]), data)
        self.assertEqual(self.org.leaders.count(), 2)
        self.assertEqual(other.leaders.count(), 1)
    def test_directiva_rejects_invalid_rut_and_occupied_seat(self):
        url = reverse('organizations:leader_create', args=[self.org.pk])
        data = {'names': 'Ana', 'lastnames': 'Rojas', 'rut': '12.345.678-0', 'cargo': 'TREASURER', 'is_active': 'on'}
        self.assertIn('rut', self.client.post(url, data).context['form'].errors)
        self.assertFalse(self.org.neighbors.exists())
        self.assertIn('cargo', self.client.post(url, {**data, 'cargo': 'OTRO'}).context['form'].errors)
        legacy = OrganizationLeader.objects.create(organization=self.org, name='Ana Rojas', position='Tesorera')
        valid = {**data, 'rut': '12.345.678-5'}
        self.assertIn('cargo', self.client.post(url, valid).context['form'].errors)
        self.assertFalse(self.org.neighbors.exists())

        legacy.is_active = False
        legacy.save(update_fields=['is_active'])
        self.assertRedirects(self.client.post(url, valid), reverse('organizations:detail', args=[self.org.pk]))
        self.assertIn('cargo', self.client.post(url, {
            **valid, 'rut': '11.111.111-1', 'names': 'Pedro',
        }).context['form'].errors)
        self.assertEqual(self.org.leaders.filter(board_position='TREASURER').count(), 1)
        self.assertEqual(self.org.neighbors.count(), 1)

    def test_rut_validation_and_duplicate(self):
        data = {'name':'Con RUT','status':'ACTIVE','rut':'12.345.678-5', **self.portal_credentials}
        self.client.post(reverse('organizations:create'),data)
        self.assertTrue(Organization.objects.filter(rut='12345678-5').exists())
        data['portal_username'] = 'junta.otro'
        response = self.client.post(reverse('organizations:create'),data)
        self.assertIn('rut',response.context['form'].errors)
        data['rut']='12345678-0'
        self.assertIn('rut',self.client.post(reverse('organizations:create'),data).context['form'].errors)
    def test_search_and_expired_period(self):
        self.assertContains(self.client.get(reverse('organizations:list'),{'q':'vecinal'}),self.org.name)
        self.assertNotContains(self.client.get(reverse('organizations:list'),{'q':'Sin coincidencias'}),self.org.name)
        leader = OrganizationLeader(organization=self.org,name='Nombre',position='Cargo',ends_on=timezone.localdate()-timedelta(days=1))
        self.assertEqual(leader.validity_label,'Período vencido')

    def test_organization_search_matches_formatted_rut(self):
        organization = Organization.objects.create(
            name='Organización identificada por RUT',
            rut='12345678-5',
            delegation=self.delegation,
            created_by=self.fn,
        )

        for query in ('12.345.678-5', '12.345.678', '12345678'):
            with self.subTest(query=query):
                response = self.client.get(
                    reverse('organizations:list'),
                    {'q': query},
                )

                self.assertEqual(response.status_code, 200)
                self.assertContains(response, organization.name)
