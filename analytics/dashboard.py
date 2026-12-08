"""Compact dashboard data, using the same scopes as the destination listings."""
from datetime import timedelta
from urllib.parse import urlencode

from django.db.models import Count, Q
from django.urls import reverse
from django.utils import timezone

from activities.views import get_activity_scope
from agenda.models import Commitment, Meeting
from agenda.views import get_commitment_scope
from agenda.meeting_views import meeting_scope
from correspondence.models import OfficeLetter
from correspondence.views import get_office_letter_scope
from events.models import CommunityEvent
from events.views import _event_scope
from core.mixins import _active_functionary
from core.navigation import navigation_context
from core.role_access import can_access


def operational_context(request):
    user, today, now = request.user, timezone.localdate(), timezone.now()
    fn = _active_functionary(user)
    routes = {item['route'] for item in navigation_context(request)['navigation_index']}
    metrics, priority, upcoming = [], [], []
    context = {}

    def metric(label, value, icon, route, tone='neutral', query=None, note=''):
        url = reverse(route)
        if query:
            url += '?' + urlencode(query)
        metrics.append(dict(label=label, value=value, icon=icon, url=url, tone=tone, note=note))

    if 'agenda:commitment_list' in routes:
        commitments = get_commitment_scope(user).filter(deleted_at__isnull=True).exclude(state=Commitment.State.DONE)
        counts = commitments.aggregate(total=Count('pk', distinct=True), overdue=Count('pk', distinct=True, filter=Q(commitment_date__lt=today)))
        context.update(compromisos_vencidos=counts['overdue'], compromisos_abiertos=counts['total'])
        metric('Compromisos vencidos', counts['overdue'], 'calendar-x', 'agenda:commitment_list',
               'critical' if counts['overdue'] else 'neutral', {'overdue': '1'}, 'Requieren revisión' if counts['overdue'] else 'Sin vencidos')
        for obj in commitments.filter(commitment_date__lte=today + timedelta(days=7)).order_by('commitment_date', 'pk').distinct()[:4]:
            overdue = obj.commitment_date < today
            url = reverse('agenda:commitment_update', args=[obj.pk]) if can_access(user, 'agenda:commitment_update') else reverse('agenda:commitment_list') + '?' + urlencode({'q': obj.origin})
            priority.append(dict(label=obj.origin, detail=obj.applic_name, date=obj.commitment_date,
                                 status=obj.get_state_display(), urgency='Vencido' if overdue else ('Vence hoy' if obj.commitment_date == today else 'Por vencer'), date_label='Límite',
                                 tone='critical' if overdue else 'warning', rank=0 if overdue else 2, url=url, kind='Compromiso'))
    if 'activities:activity_list' in routes:
        activities = get_activity_scope(user).filter(deleted_at__isnull=True, state_validity='PENDING')
        count = activities.count()
        context['actividades_por_validar'] = count
        metric('Actividades por validar', count, 'clipboard2-check', 'activities:activity_list', 'warning' if count else 'neutral', query={'validity': 'PENDING'}, note='Validación pendiente' if count else 'Sin pendientes')
        for obj in activities.order_by('date', 'pk')[:3]:
            priority.append(dict(label=obj.application, detail='Actividad pendiente de validación', date=obj.date,
                                 status='Pendiente', urgency='Por validar', date_label='Registro', tone='warning', rank=1,
                                 url=reverse('activities:activity_list') + '?' + urlencode({'q': obj.application}), kind='Actividad'))
    if 'correspondence:letter_list' in routes:
        letters = get_office_letter_scope(user).filter(state=OfficeLetter.State.IN_PROGRESS)
        metric('Cartas pendientes', letters.count(), 'envelope-paper', 'correspondence:letter_list',
               query={'state': OfficeLetter.State.IN_PROGRESS}, note='En proceso')
    if 'events:management_list' in routes:
        events = _event_scope(user).filter(status=CommunityEvent.Status.PUBLISHED, starts_at__gte=now)
        metric('Próximos eventos', events.count(), 'calendar-event', 'events:management_list', note='Publicados · desde hoy')
        for obj in events.order_by('starts_at', 'pk')[:4]:
            upcoming.append(dict(label=obj.title, location=obj.location, date=obj.starts_at,
                                 url=reverse('events:management_list') + '#' + f'event-{obj.pk}', kind='Evento'))
    if fn and 'agenda:meeting_list' in routes:
        meetings = meeting_scope(user).filter(status=Meeting.Status.SCHEDULED, starts_at__gte=now).order_by('starts_at', 'pk')[:4]
        for obj in meetings:
            upcoming.append(dict(label=obj.title, location=obj.location, date=obj.starts_at,
                                 url=reverse('agenda:meeting_detail', args=[obj.pk]), kind='Reunión'))
    if user.is_staff or user.is_superuser or (fn and fn.has_global_scope):
        scope_label = 'Vista general · según tus permisos'
    elif fn and fn.is_delegate:
        scope_label = f'Delegación {fn.delegation.name}'
    else:
        scope_label = 'Tus tareas y registros autorizados'
    context.update(operational_metrics=metrics,
                   priority_items=sorted(priority, key=lambda item: (item['rank'], item['date']))[:6],
                   upcoming_items=sorted(upcoming, key=lambda item: item['date'])[:4],
                   dashboard_scope_label=scope_label)
    return context
