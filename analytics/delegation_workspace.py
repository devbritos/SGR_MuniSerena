"""Presentation, filtering and pagination around the existing semaphore engine."""
from collections import defaultdict
from decimal import Decimal
import unicodedata
from urllib.parse import urlencode

from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.urls import reverse

from personal.models import Delegation, Functionary
from .calculations import calcular_porcentaje_esperado, estado_semaforo, obtener_semaforo_funcionarios
from .commitment_metrics import combine_commitment_metrics


def normalize(value):
    return ''.join(char for char in unicodedata.normalize('NFD', value.casefold())
                   if not unicodedata.combining(char))


def workspace_context(request, period):
    # Same authorization scope as delegation_dashboard, whose gate is unchanged.
    delegations = list(Delegation.objects.filter(deleted_at__isnull=True).annotate(
        functionary_count=Count('functionary', filter=Q(functionary__deleted_at__isnull=True)),
    ).order_by('name', 'pk'))
    expected = calcular_porcentaje_esperado(period) if period else None
    grouped = defaultdict(list)
    if period and delegations:
        functionaries = list(Functionary.objects.filter(
            delegation_id__in=[item.pk for item in delegations], deleted_at__isnull=True,
        ).select_related('position', 'delegation').order_by('lastnames', 'names', 'pk'))
        metrics, _ = obtener_semaforo_funcionarios(functionaries, period, expected)
        for metric in metrics:
            grouped[metric['functionary'].delegation_id].append(metric)
    summaries = []
    for delegation in delegations:
        metrics = grouped[delegation.pk]
        measured = [item['unrounded_percentage'] for item in metrics if item['achieved_percentage'] is not None]
        average = sum(measured) / len(measured) if measured else None
        status, label = estado_semaforo(average, expected) if average is not None else (
            ('no_goal', 'Sin metas') if period else ('no_period', 'Sin período'))
        display_label = {'green': 'En línea', 'yellow': 'En atención', 'red': 'Bajo lo esperado'}.get(status, label)
        url = reverse('dashboard_delegation_detail', args=[delegation.pk])
        if period:
            url += '?' + urlencode({'period': period.pk})
        summaries.append(dict(
            delegation=delegation, average_percentage=round(average, 1) if average is not None else None,
            exact_average=average, gap=average - expected if average is not None else None,
            progress=min(max(average, Decimal('0')), Decimal('100')) if average is not None else 0,
            functionary_count=delegation.functionary_count, measured_functionary_count=len(measured),
            status=status, status_label=display_label, detail_url=url,
            commitments=combine_commitment_metrics(item['commitments'] for item in metrics),
            completed_attentions=sum(item['completed_attentions'] for item in metrics) if period else None,
            has_commitment_goals=any(item['has_commitment_goals'] for item in metrics),
            has_attention_goal=any(item['has_attention_goal'] for item in metrics),
        ))
    # Global summaries/ranking stay independent of table filtering and pagination.
    priorities = sorted((item for item in summaries if item['gap'] is not None and item['gap'] < 0),
                        key=lambda item: (item['gap'], normalize(item['delegation'].name), item['delegation'].pk))[:3]
    selected_state = request.GET.get('state', '')
    if selected_state not in ('green', 'yellow', 'red', 'no_goal'):
        selected_state = ''
    cards = []
    for key, label in [('', 'Delegaciones'), ('green', 'En línea'), ('yellow', 'En atención'),
                       ('red', 'Bajo lo esperado'), ('no_goal', 'Sin metas')]:
        params = request.GET.copy()
        for field in ('page', 'q', 'funcionarios', 'critical', 'state'):
            params.pop(field, None)
        if key:
            params['state'] = key
        if period:
            params['period'] = period.pk
        cards.append(dict(key=key, label=label, count=sum(
            not key or item['status'] == key or (key == 'no_goal' and item['status'] == 'no_period') for item in summaries),
            url='?' + params.urlencode(), active=selected_state == key))
    search = request.GET.get('q', '').strip()
    fn_filter = request.GET.get('funcionarios', '')
    critical = request.GET.get('critical') == '1'
    filtered = [item for item in summaries
                if (not search or normalize(search) in normalize(item['delegation'].name + ' ' + (item['delegation'].code or '')))
                and (not selected_state or item['status'] == selected_state or (selected_state == 'no_goal' and item['status'] == 'no_period'))
                and (not critical or item['status'] == 'red')
                and (fn_filter != 'con' or item['functionary_count'] > 0)
                and (fn_filter != 'sin' or item['functionary_count'] == 0)]
    sort = request.GET.get('sort', 'delay')
    if sort not in ('delay', 'least_delay', 'highest', 'lowest', 'name'):
        sort = 'delay'
    def order(item):
        name = normalize(item['delegation'].name)
        if sort == 'name':
            return (name, item['delegation'].pk)
        value = item['gap'] if sort in ('delay', 'least_delay') else item['exact_average']
        return (value is None, (value if sort in ('delay', 'lowest') else -value) if value is not None else 0, name, item['delegation'].pk)
    filtered.sort(key=order)
    try:
        page_size = int(request.GET.get('per_page', '10'))
    except ValueError:
        page_size = 10
    if page_size not in (1, 3, 10, 20, 50):
        page_size = 10
    page = Paginator(filtered, page_size).get_page(request.GET.get('page'))
    params = request.GET.copy()
    params.pop('page', None)
    drawers = {item['delegation'].pk: item for item in [*page.object_list, *priorities]}
    return dict(delegation_summaries=page.object_list, priority_delegations=priorities, state_cards=cards,
                drawer_summaries=list(drawers.values()),
                expected_percentage=round(expected, 1) if expected is not None else None,
                page_obj=page, page_size_options=(1, 3, 10, 20, 50), selected_page_size=page_size,
                selected_state=selected_state, critical_only=critical, selected_sort=sort,
                search_query=search, functionary_filter=fn_filter, query_params=params.urlencode())
