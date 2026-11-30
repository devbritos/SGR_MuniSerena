import uuid
from datetime import timedelta
from urllib.parse import urlsplit

from django.contrib.auth.models import User
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from personal.models import Delegation, Functionary, Position, Role
from .community_access import ADMIN_ROLE, MEMBER_ROLE
from .models import NeighborhoodMember, Organization, OrganizationLeader


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class CommunityMemberRegistrationTests(TestCase):
    def setUp(self):
        admin = User.objects.create_user(username='junta-admin')
        official = User.objects.create_user(username='municipal')
        delegation = Delegation.objects.create(name='Delegación', field='URBANO', state='ACTIVO')
        functionary = Functionary.objects.create(
            user=official, delegation=delegation, position=Position.objects.create(name='Gestor'),
            names='Gestor', lastnames='Comunitario',
        )
        self.organization = Organization.objects.create(
            name='Junta de prueba', delegation=delegation, created_by=functionary,
        )
        role = Role.objects.create(role_name=ADMIN_ROLE)
        Role.objects.create(role_name=MEMBER_ROLE)
        NeighborhoodMember.objects.create(
            organization=self.organization, role=role, user=admin, names='Ana', lastnames='Pérez',
        )
        self.client.force_login(admin)
        self.url = reverse('community:member_create')

    def test_accountless_registration_and_scoped_link(self):
        form = self.client.get(self.url).context['form']
        self.assertEqual([field.name for field in form.visible_fields()], ['rut', 'names', 'lastnames', 'email', 'phone'])
        payload = {
            'rut': '12.345.678-5', 'names': 'Josefa', 'lastnames': 'Rojas',
            'email': 'josefa@gmail.com', 'phone': '+56 9 1234 5678',
            'submission_token': uuid.uuid4(), 'create_access': 'on', 'username': 'injected-user',
        }
        self.assertIn('email', self.client.post(self.url, {**payload, 'email': ''}).context['form'].errors)
        for _ in range(2):
            response = self.client.post(self.url, payload)
            self.assertRedirects(response, reverse('community:members'))
        neighbor = NeighborhoodMember.objects.get(email=payload['email'])
        self.assertEqual(neighbor.rut, '12345678-5')
        self.assertEqual(neighbor.phone, '+56912345678')
        self.assertIsNone(neighbor.user_id)
        self.assertEqual(User.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [payload['email']])
        path = urlsplit(mail.outbox[0].body.splitlines()[-1]).path

        self.client.logout()
        page = self.client.get(path)
        self.assertContains(page, self.organization.name)
        self.assertNotContains(page, payload['email'])
        self.assertNotContains(page, payload['names'])
        self.assertEqual(self.client.post(path).status_code, 405)
        self.assertEqual(self.client.get(reverse('community:junta_read', args=['invalid'])).status_code, 404)
        neighbor.email = 'actualizado@gmail.com'
        neighbor.save(update_fields=['email'])
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_invalid_fields_and_duplicate_rut(self):
        payload = {
            'rut': '12.345.678-0', 'names': 'Ana123', 'lastnames': 'Rojas!',
            'email': 'sin-arroba', 'phone': '1234', 'submission_token': uuid.uuid4(),
        }
        response = self.client.post(self.url, payload)
        self.assertEqual(set(response.context['form'].errors), {'rut', 'names', 'lastnames', 'email', 'phone'})
        self.assertEqual(NeighborhoodMember.objects.count(), 1)
        self.assertEqual(len(mail.outbox), 0)

        payload.update(rut='12.345.678-5', names='María-José', lastnames="O'Connor",
                       email='vecina@example.com', phone='9 1234 5678')
        self.assertRedirects(self.client.post(self.url, payload), reverse('community:members'))
        response = self.client.post(self.url, {**payload, 'rut': '12345678-5', 'submission_token': uuid.uuid4()})
        self.assertIn('rut', response.context['form'].errors)

    def test_invalid_modal_submission_reopens_on_members_list(self):
        listing = self.client.get(reverse('community:members'))
        self.assertContains(listing, 'data-bs-target="#add-member-modal"')
        self.assertContains(listing, 'name="presentation" value="modal"')
        response = self.client.post(self.url, {
            'presentation': 'modal', 'submission_token': uuid.uuid4(),
            'rut': '12.345.678-0', 'names': 'Josefa', 'lastnames': 'Rojas',
            'email': 'vecina@example.com', 'phone': '912345678',
        })
        self.assertTemplateUsed(response, 'community/members.html')
        self.assertContains(response, 'data-reopen')
        self.assertContains(response, 'value="Josefa"')
        self.assertIn('rut', response.context['form'].errors)
        self.assertEqual(NeighborhoodMember.objects.count(), 1)

    def test_edit_modal_updates_only_contact_fields(self):
        neighbor = NeighborhoodMember.objects.create(
            organization=self.organization, role=Role.objects.get(role_name=MEMBER_ROLE),
            rut='12345678-5', names='Josefa', lastnames='Rojas',
            email='antes@example.com', phone='+56912345678',
        )
        url = reverse('community:member_update', args=[neighbor.pk])
        self.assertContains(self.client.get(reverse('community:members')), 'data-bs-target="#edit-member-modal"')
        response = self.client.get(url)
        self.assertEqual([field.name for field in response.context['edit_form'].visible_fields()], ['email', 'phone'])
        self.assertTemplateUsed(response, 'community/members.html')
        rejected = self.client.post(url, {'edit-email': 'sin-arroba', 'edit-phone': '123'})
        self.assertEqual(set(rejected.context['edit_form'].errors), {'email', 'phone'})
        self.assertContains(rejected, 'data-reopen')

        response = self.client.post(url, {
            'edit-email': 'nuevo@example.com', 'edit-phone': '9 9876 5432',
            'edit-names': 'Cambio', 'edit-lastnames': 'Cambio', 'edit-rut': '11111111-1',
            'edit-is_active': '', 'names': 'Otro cambio',
        })
        self.assertRedirects(response, reverse('community:members'))
        neighbor.refresh_from_db()
        self.assertEqual((neighbor.rut, neighbor.names, neighbor.lastnames), ('12345678-5', 'Josefa', 'Rojas'))
        self.assertTrue(neighbor.is_active)
        self.assertEqual((neighbor.email, neighbor.phone), ('nuevo@example.com', '+56998765432'))

    def test_profile_shows_identity_and_edits_only_contact(self):
        member = self.organization.neighbors.get(user__isnull=False)
        url = reverse('community:profile')
        response = self.client.get(url)
        self.assertTemplateUsed(response, 'community/profile.html')
        self.assertContains(response, member.names)
        self.assertContains(response, member.lastnames)
        self.assertEqual(list(response.context['form'].fields), ['email', 'phone'])

        invalid = self.client.post(url, {'email': 'invalid', 'phone': '123'})
        self.assertEqual(set(invalid.context['form'].errors), {'email', 'phone'})
        response = self.client.post(url, {
            'email': 'contacto@example.com', 'phone': '9 1234 5678',
            'names': 'Otros nombres', 'lastnames': 'Otros apellidos', 'rut': '11111111-1',
        })
        self.assertRedirects(response, url)
        member.refresh_from_db()
        self.assertEqual((member.names, member.lastnames, member.rut), ('Ana', 'Pérez', None))
        self.assertEqual((member.email, member.phone), ('contacto@example.com', '+56912345678'))
        self.assertEqual(member.user.email, member.email)

    def test_profile_shows_current_board_contacts_to_members(self):
        role = Role.objects.get(role_name=MEMBER_ROLE)
        for position, label in OrganizationLeader.BoardPosition.choices:
            contact = NeighborhoodMember.objects.create(
                organization=self.organization, role=role, names='Contacto', lastnames=label,
                email=f'{position.lower()}@example.com', phone='+56912345678',
            )
            OrganizationLeader.objects.create(
                organization=self.organization, member=contact, board_position=position,
                name=contact.full_name, position=label,
                ends_on=timezone.localdate() - timedelta(days=1) if position == 'SECRETARY' else None,
            )
        reader = User.objects.create_user(username='lector-junta')
        NeighborhoodMember.objects.create(
            organization=self.organization, role=role, user=reader, names='Otro', lastnames='Vecino',
        )
        self.client.force_login(reader)
        url = reverse('community:profile')
        response = self.client.get(url)
        self.assertContains(response, 'Contacto Presidente')
        self.assertContains(response, 'president@example.com')
        self.assertContains(response, 'treasurer@example.com')
        self.assertContains(response, '+56912345678')
        self.assertNotContains(response, 'secretary@example.com')
        self.assertEqual(list(response.context['form'].fields), ['email', 'phone'])

        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)
