from datetime import datetime, time, timedelta
from decimal import Decimal
from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.contrib.auth.models import User
from django.db import connection
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from atenciones.models import Attention, AttentionFollowUp, AttentionType, SubAttention
from configuration.forms import GoalForm
from configuration.models import Goal, Measuring, Period
from personal.models import Delegation, Functionary, Position
from .calculations import obtener_indicador_funcionario, obtener_semaforo_funcionarios, calcular_porcentaje_esperado


class AttentionCompletionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        today = timezone.localdate()
        cls.period = Period.objects.create(start_date=today - timedelta(days=5), end_date=today + timedelta(days=5),
            computable_days=11, maximum_computable_days=11, minimum_threshold=0, version_parameter='TEST', semaphore='SGR')
        cls.delegation = Delegation.objects.create(name='Delegacion cierres', field='URBANO')
        cls.position = Position.objects.create(name='Gestor de cierres')
        cls.user = User.objects.create_user(username='registro.prueba')
        cls.author = Functionary.objects.create(user=cls.user, names='Registro', lastnames='Original', position=cls.position, delegation=cls.delegation)
        cls.responsible = Functionary.objects.create(names='Seguimiento', lastnames='Responsable', position=cls.position, delegation=cls.delegation)
        cls.kind = AttentionType.objects.create(code='TEST', name='Prueba')
        cls.sub = SubAttention.objects.create(code='SUB', name='Subtipo', attention_type=cls.kind)
        cls.measuring = Measuring.objects.create(code='RESUELTAS', service='Atenciones resueltas', calculation_method='ATTENTIONS_DONE')
        cls.goal = Goal.objects.create(position=cls.position, period=cls.period, measuring=cls.measuring, target_value=10, weight=20, unity='atenciones')

    def attention(self, **kwargs):
        values = dict(functionary=self.author, followup_responsible=self.responsible, delegation=self.delegation,
            requester_name='Persona ficticia', attention_type=self.kind, sub_attention=self.sub, description='Prueba de resolución',
            status='CLOSED', closure_outcome='RESOLVED', closure_details='Solicitud resuelta de prueba.', closed_at=timezone.now())
        values.update(kwargs)
        return Attention.objects.create(**values)

    def test_each_resolution_adds_one_unit_and_weighted_points_to_the_followup_responsible(self):
        for _ in range(5): self.attention()
        data = obtener_indicador_funcionario(self.responsible, self.period)
        self.assertEqual(data['completed_attentions'], 5)
        self.assertEqual(data['items'][0]['avance'], 5)
        self.assertEqual(data['items'][0]['porcentaje_cumplimiento'], 50)
        self.assertEqual(data['total_ponderado'], 10)
        self.assertEqual(obtener_indicador_funcionario(self.author, self.period)['completed_attentions'], 0)

    def test_without_followup_responsible_credit_goes_to_original_author(self):
        item = self.attention(followup_responsible=None)
        self.assertEqual(item.completion_functionary_id, self.author.pk)
        self.assertEqual(obtener_indicador_funcionario(self.author, self.period)['completed_attentions'], 1)

    def test_guidance_referral_other_open_deleted_and_outside_period_do_not_score(self):
        for outcome in ('GUIDANCE', 'REFERRED', 'OTHER'):
            self.attention(closure_outcome=outcome)
        self.attention(status='IN_PROGRESS', closure_outcome='', closed_at=None)
        self.attention(deleted_at=timezone.now())
        self.attention(closed_at=timezone.make_aware(datetime.combine(self.period.start_date - timedelta(days=1), time.min)))
        self.assertEqual(obtener_indicador_funcionario(self.responsible, self.period)['completed_attentions'], 0)

    def test_resolution_belongs_to_closure_period_even_when_registered_earlier(self):
        item = self.attention()
        Attention.objects.filter(pk=item.pk).update(created_at=timezone.now() - timedelta(days=120))
        self.assertEqual(obtener_indicador_funcionario(self.responsible, self.period)['completed_attentions'], 1)

    def test_credit_is_not_moved_by_later_reassignment_or_duplicate_save(self):
        item = self.attention()
        item.followup_responsible = self.author
        item.save(); item.save()
        self.assertEqual(item.completion_functionary_id, self.responsible.pk)
        self.assertEqual(obtener_indicador_funcionario(self.responsible, self.period)['completed_attentions'], 1)
        self.assertEqual(obtener_indicador_funcionario(self.author, self.period)['completed_attentions'], 0)

    def test_closure_endpoint_sets_credit_once_and_records_its_history(self):
        item = self.attention(status='PENDING', closure_outcome='', closed_at=None, closure_details='')
        self.client.force_login(self.user)
        payload = {'version': item.updated_at.isoformat(), 'note': 'Solicitud resuelta.', 'status': 'CLOSED',
            'followup_responsible': self.responsible.pk, 'closure_outcome': 'RESOLVED', 'closure_details': 'Se completó la solicitud.',
            'completion_functionary': self.author.pk}
        url = reverse('atenciones:attention_detail', args=[item.pk])
        self.assertEqual(self.client.post(url, payload).status_code, 302)
        self.assertEqual(self.client.post(url, payload).status_code, 200)
        item.refresh_from_db()
        self.assertEqual(item.completion_functionary_id, self.responsible.pk)
        self.assertEqual(item.followups.count(), 1)
        self.assertEqual(obtener_indicador_funcionario(self.responsible, self.period)['completed_attentions'], 1)

    def test_backfill_prefers_the_recorded_responsible_at_closure(self):
        item = self.attention()
        AttentionFollowUp.objects.create(attention=item, author=self.author, status='CLOSED', note='Resuelta',
            responsible=self.responsible, closure_outcome='RESOLVED', closure_details='Cierre original')
        Attention.objects.filter(pk=item.pk).update(completion_functionary=None, followup_responsible=self.author)
        module = import_module('atenciones.migrations.0004_resolved_attention_measurement')
        module.credit_existing_resolutions(apps, SimpleNamespace(connection=connection))
        item.refresh_from_db()
        self.assertEqual(item.completion_functionary_id, self.responsible.pk)

    def test_duplicate_automatic_goal_cannot_count_the_same_attention_twice(self):
        other = Measuring.objects.create(code='OTRO-CIERRE', service='Otro cierre', calculation_method='ATTENTIONS_DONE')
        form = GoalForm(data={'positions': [self.position.pk], 'period': self.period.pk, 'measuring': other.pk,
            'target_value': 10, 'weight': 10, 'validity': 'on'})
        self.assertFalse(form.is_valid())
        self.assertTrue(form.errors.get('measuring'))

    def test_inactive_goals_release_weight_for_the_new_indicator(self):
        Goal.objects.filter(pk=self.goal.pk).delete()
        old = Measuring.objects.create(service='Meta anterior')
        Goal.objects.create(position=self.position, period=self.period, measuring=old, target_value=10, weight=100, validity=False, unity='gestiones')
        form = GoalForm(data={'positions': [self.position.pk], 'period': self.period.pk, 'measuring': self.measuring.pk,
            'target_value': 10, 'weight': 100, 'validity': 'on'})
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.cleaned_data['unity'], 'atenciones')
