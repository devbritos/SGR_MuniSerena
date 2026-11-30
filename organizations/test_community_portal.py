import uuid
from io import StringIO
from unittest.mock import patch

from django.contrib.auth import authenticate
from django.contrib.auth.models import Group, User
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from datetime import timedelta

from atenciones.models import Attention
from correspondence.models import OfficeLetter
from personal.models import Delegation, Functionary, Position, Role
from .community_access import ADMIN_ROLE, MEMBER_ROLE, PORTAL_GROUP
from .models import NeighborhoodMember, Organization, OrganizationLeader


class CommunityPortalTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.delegation = Delegation.objects.create(name='Delegacion portal', field='URBANO')
        cls.position = Position.objects.create(name='Responsable municipal')
        cls.municipal_user = User.objects.create_superuser(username='municipal.portal', password='Municipal-Test-721!')
        cls.functionary = Functionary.objects.create(user=cls.municipal_user, names='Municipal', lastnames='Prueba', delegation=cls.delegation, position=cls.position)
        cls.organization = Organization.objects.create(name='Junta principal', delegation=cls.delegation, created_by=cls.functionary)
        cls.other_organization = Organization.objects.create(name='Otra junta de la misma delegacion', delegation=cls.delegation, created_by=cls.functionary)
        cls.legacy_leader = OrganizationLeader.objects.create(organization=cls.organization, name='Julio Rodriguez', position='Presidente Junta de vecinos')
        cls.password = 'Board-Test-873!'
        with patch.dict('os.environ', {'SGR_BOARD_PASSWORD': cls.password}):
            call_command('configurar_junta_vecinos', organization=cls.organization.pk, stdout=StringIO())
        cls.admin = User.objects.get(username='j.vecinos')
        cls.member_role = Role.objects.get(role_name=MEMBER_ROLE)
        cls.admin_role = Role.objects.get(role_name=ADMIN_ROLE)
        cls.president = User.objects.create_user(username='p.vecino', password='Resident-Test-763!')
        cls.president.groups.add(Group.objects.get(name=PORTAL_GROUP))
        cls.president_member = NeighborhoodMember.objects.get(names='Julio', lastnames='Rodriguez', organization=cls.organization)
        cls.president_member.user = cls.president
        cls.president_member.save()
        cls.ordinary = User.objects.create_user(username='v.vecino')
        cls.ordinary.groups.add(Group.objects.get(name=PORTAL_GROUP))
        cls.ordinary_member = NeighborhoodMember.objects.create(user=cls.ordinary, organization=cls.organization, role=cls.member_role, names='Vecina', lastnames='Sin cargo')
        cls.foreign = NeighborhoodMember.objects.create(organization=cls.other_organization, role=cls.member_role, names='OTRO_VECINO_PRIVADO', lastnames='Otra Junta')
        cls.letter = OfficeLetter.objects.create(organization=cls.organization, submitted_by=cls.president, delegation=cls.delegation,
            responsible=cls.functionary, received_at=timezone.localdate(), sender=cls.organization.name, recipient='Delegacion', subject='Solicitud de la propia junta',
            observation='NOTA_INTERNA_PRIVADA', pronouncement='PRONUNCIAMIENTO_INTERNO', public_response='RESPUESTA_PUBLICADA_PARA_LA_JUNTA')
        cls.foreign_letter = OfficeLetter.objects.create(organization=cls.other_organization, delegation=cls.delegation,
            responsible=cls.functionary, received_at=timezone.localdate(), sender=cls.other_organization.name, recipient='Delegacion', subject='CARTA_OTRA_JUNTA_PRIVADA')

    def login(self, user=None):
        self.client.force_login(user or self.admin)

    def test_login_ignores_internal_next_and_redirects_to_own_portal(self):
        response = self.client.post(reverse('login'), {'username': 'j.vecinos', 'password': self.password, 'next': reverse('admin_dashboard')})
        self.assertRedirects(response, reverse('community:home'))
        self.assertFalse(self.admin.is_staff)
        self.assertFalse(self.admin.is_superuser)
        self.assertFalse(Functionary.objects.filter(user=self.admin).exists())
        root = self.client.get('/', follow=True)
        self.assertEqual(root.status_code, 200)
        self.assertEqual(root.request['PATH_INFO'], reverse('community:home'))

    def test_portal_has_no_municipal_navigation_or_foreign_data(self):
        self.login()
        for route in ('community:home', 'community:members', 'community:letters', 'community:profile', 'community:board'):
            with self.subTest(route=route):
                response = self.client.get(reverse(route))
                self.assertEqual(response.status_code, 200)
                self.assertNotContains(response, 'href="/atenciones/')
                self.assertNotContains(response, 'href="/dashboard/')
                self.assertNotContains(response, 'OTRO_VECINO_PRIVADO')
                self.assertNotContains(response, 'CARTA_OTRA_JUNTA_PRIVADA')

    def test_direct_urls_are_blocked_for_all_unrelated_modules_and_admin(self):
        self.login()
        for path in ('/admin/', '/atenciones/', '/atenciones/nueva/', '/agenda/', '/activities/',
                     '/activities/traffic_light/', '/dashboard/admin/', '/dashboard/semaforo/',
                     '/organizaciones/', '/correspondencia/', '/personal/functionaries/',
                     '/personal/roles/', '/personal/chat/', '/eventos/', '/eventos/gestion/', '/configuration/metas/'):
            with self.subTest(path=path):
                self.assertEqual(self.client.get(path).status_code, 403)
                self.assertEqual(self.client.post(path, {}).status_code, 403)

    def test_even_an_accidental_staff_flag_does_not_bypass_the_portal_boundary(self):
        User.objects.filter(pk=self.admin.pk).update(is_staff=True)
        self.login(User.objects.get(pk=self.admin.pk))
        self.assertEqual(self.client.get('/admin/').status_code, 403)

    def test_manager_without_board_seat_cannot_send_letters(self):
        self.login()
        self.assertEqual(self.client.get(reverse('community:letter_create')).status_code, 403)
        self.assertFalse(User.objects.get(pk=self.admin.pk).has_perm('correspondence.add_officeletter'))

    def test_ordinary_neighbor_can_view_members_but_cannot_create_letters_or_assign_roles(self):
        self.login(self.ordinary)
        self.assertEqual(self.client.get(reverse('community:members')).status_code, 200)
        for route in ('community:letter_create', 'community:board', 'community:member_create'):
            self.assertEqual(self.client.post(reverse(route), {}).status_code, 403)

    def test_president_sends_one_letter_even_on_repeated_submission_and_cannot_spoof_fields(self):
        self.login(self.president)
        payload = {'submission_token': uuid.uuid4(), 'subject': 'Carta nueva desde la junta', 'contact_phone': '12345',
                   'organization': self.other_organization.pk, 'submitted_by': self.admin.pk,
                   'state': 'APPROVED', 'public_response': 'RESPUESTA_FALSA', 'attention': 123}
        count = OfficeLetter.objects.count()
        first = self.client.post(reverse('community:letter_create'), payload)
        second = self.client.post(reverse('community:letter_create'), payload)
        self.assertEqual(first.status_code, 302)
        self.assertEqual(second.url, first.url)
        self.assertEqual(OfficeLetter.objects.count(), count + 1)
        letter = OfficeLetter.objects.get(subject=payload['subject'])
        self.assertEqual(letter.organization_id, self.organization.pk)
        self.assertEqual(letter.submitted_by_id, self.president.pk)
        self.assertEqual(letter.responsible_id, self.functionary.pk)
        self.assertEqual(letter.state, 'IN_PROGRESS')
        self.assertEqual(letter.public_response, '')
        self.assertIsNone(letter.attention_id)
        self.assertFalse(Attention.objects.exists())

    def test_only_public_response_and_own_letter_are_visible(self):
        self.login(self.ordinary)
        response = self.client.get(reverse('community:letter_detail', args=[self.letter.pk]))
        self.assertContains(response, 'RESPUESTA_PUBLICADA_PARA_LA_JUNTA')
        self.assertNotContains(response, 'NOTA_INTERNA_PRIVADA')
        self.assertNotContains(response, 'PRONUNCIAMIENTO_INTERNO')
        self.assertEqual(self.client.get(reverse('community:letter_detail', args=[self.foreign_letter.pk])).status_code, 404)

    def test_expired_or_inactive_officer_cannot_send_letters(self):
        self.login(self.president)
        OrganizationLeader.objects.filter(member=self.president_member).update(ends_on=timezone.localdate() - timedelta(days=1))
        self.assertEqual(self.client.get(reverse('community:letter_create')).status_code, 403)
        OrganizationLeader.objects.filter(member=self.president_member).update(ends_on=None)
        NeighborhoodMember.objects.filter(pk=self.president_member.pk).update(is_active=False)
        self.assertEqual(self.client.get(reverse('community:home')).status_code, 403)

    def test_inactive_organization_blocks_its_accounts(self):
        self.login()
        Organization.objects.filter(pk=self.organization.pk).update(status='INACTIVE')
        self.assertEqual(self.client.get(reverse('community:home')).status_code, 403)

    def test_deleting_membership_does_not_turn_user_into_an_unrestricted_account(self):
        self.login(self.ordinary)
        self.ordinary_member.delete()
        self.assertEqual(self.client.get(reverse('community:home')).status_code, 403)
        self.assertEqual(self.client.get('/eventos/').status_code, 403)

    def test_profile_updates_contact_but_never_role_organization_or_user_link(self):
        self.login(self.ordinary)
        response = self.client.post(reverse('community:profile'), {'names': 'Nombre actualizado', 'lastnames': 'Mi apellido',
            'email': 'vecino@example.invalid', 'phone': '111222', 'role': self.admin_role.pk,
            'organization': self.other_organization.pk, 'user': self.admin.pk, 'is_staff': 'on'})
        self.assertRedirects(response, reverse('community:profile'))
        member = NeighborhoodMember.objects.get(pk=self.ordinary_member.pk)
        self.assertEqual(member.names, 'Nombre actualizado')
        self.assertEqual(member.role_id, self.member_role.pk)
        self.assertEqual(member.organization_id, self.organization.pk)
        self.assertEqual(member.user_id, self.ordinary.pk)
        self.assertFalse(User.objects.get(pk=self.ordinary.pk).is_staff)

    def test_manager_cannot_edit_member_from_another_junta(self):
        self.login()
        url = reverse('community:member_update', args=[self.foreign.pk])
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.post(url, {'names': 'Alterado'}).status_code, 404)

    def test_duplicate_member_submit_is_idempotent_and_ignores_admin_role_spoofing(self):
        self.login()
        payload = {'submission_token': uuid.uuid4(), 'names': 'Nuevo', 'lastnames': 'Vecino', 'is_active': 'on', 'role': self.admin_role.pk}
        first = self.client.post(reverse('community:member_create'), payload)
        second = self.client.post(reverse('community:member_create'), payload)
        self.assertRedirects(first, reverse('community:members'))
        self.assertRedirects(second, reverse('community:members'))
        self.assertEqual(NeighborhoodMember.objects.filter(names='Nuevo', lastnames='Vecino').count(), 1)
        self.assertEqual(NeighborhoodMember.objects.get(names='Nuevo').role_id, self.member_role.pk)

    def test_manager_can_create_only_a_restricted_non_staff_account(self):
        self.login()
        response = self.client.post(reverse('community:member_create'), {'submission_token': uuid.uuid4(), 'names': 'Ana', 'lastnames': 'Perez',
            'is_active': 'on', 'create_access': 'on', 'password': 'Resident-Test-583!', 'username': 'a.perez',
            'is_superuser': 'on', 'role': self.admin_role.pk})
        self.assertRedirects(response, reverse('community:members'))
        user = authenticate(username='a.perez', password='Resident-Test-583!')
        self.assertIsNotNone(user)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertEqual(user.neighborhood_member.role_id, self.member_role.pk)
        self.client.force_login(user)
        self.assertEqual(self.client.get('/dashboard/admin/').status_code, 403)

    def test_existing_user_cannot_be_taken_over_by_the_junta_manager(self):
        self.login()
        response = self.client.post(reverse('community:member_create'), {'submission_token': uuid.uuid4(), 'names': 'Usuario', 'lastnames': 'Ajeno',
            'is_active': 'on', 'create_access': 'on', 'password': 'Resident-Test-583!', 'username': self.municipal_user.username})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors.get('username'))
        self.assertFalse(NeighborhoodMember.objects.filter(user=self.municipal_user).exists())

    def test_board_rejects_duplicate_people_and_foreign_members(self):
        self.login()
        duplicate = self.client.post(reverse('community:board'), {'president': self.president_member.pk, 'secretary': self.president_member.pk})
        self.assertContains(duplicate, 'Cada cargo debe asignarse a un vecino distinto')
        foreign = self.client.post(reverse('community:board'), {'president': self.foreign.pk})
        self.assertEqual(foreign.status_code, 200)
        self.assertTrue(foreign.context['form'].errors.get('president'))
        self.assertEqual(OrganizationLeader.objects.filter(organization=self.organization, board_position='PRESIDENT').get().member_id, self.president_member.pk)

    def test_role_reassignment_updates_permissions_and_preserves_leader_history(self):
        self.login()
        response = self.client.post(reverse('community:board'), {'president': self.ordinary_member.pk, 'secretary': self.president_member.pk})
        self.assertRedirects(response, reverse('community:home'))
        self.legacy_leader.refresh_from_db()
        self.assertFalse(self.legacy_leader.is_active)
        self.assertIsNone(self.legacy_leader.board_position)
        self.assertIsNone(self.legacy_leader.member_id)
        self.assertEqual(NeighborhoodMember.objects.get(pk=self.ordinary_member.pk).board_title, 'Presidente')
        self.assertEqual(NeighborhoodMember.objects.get(pk=self.president_member.pk).board_title, 'Secretario')
        self.assertTrue(User.objects.get(pk=self.ordinary.pk).has_perm('correspondence.add_officeletter'))

    def test_manager_cannot_deactivate_own_administration_account(self):
        self.login()
        member = NeighborhoodMember.objects.get(user=self.admin)
        response = self.client.post(reverse('community:member_update', args=[member.pk]), {'names': member.names, 'lastnames': member.lastnames})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.context['form'].errors.get('is_active'))
        self.assertTrue(NeighborhoodMember.objects.get(pk=member.pk).is_active)

    def test_setup_command_is_idempotent_and_does_not_reset_password(self):
        user = User.objects.get(pk=self.admin.pk)
        user.set_password('Changed-Board-Password-467!'); user.save()
        before = NeighborhoodMember.objects.count()
        call_command('configurar_junta_vecinos', organization=self.organization.pk, stdout=StringIO())
        self.assertEqual(NeighborhoodMember.objects.count(), before)
        self.assertTrue(User.objects.get(pk=self.admin.pk).check_password('Changed-Board-Password-467!'))
        self.assertEqual(OrganizationLeader.objects.filter(member=self.president_member, board_position='PRESIDENT').count(), 1)

    def test_municipal_users_cannot_enter_a_junta_without_membership(self):
        self.login(self.municipal_user)
        self.assertEqual(self.client.get(reverse('community:members')).status_code, 403)
