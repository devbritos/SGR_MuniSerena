"""One permission-filtered navigation index for the sidebar, shortcuts and search.

These checks mirror the existing view access gates; destination views and the
document-role middleware remain responsible for enforcing every request.
"""
from django.urls import reverse

from core.mixins import _active_functionary
from core.role_access import can_access


def navigation_context(request):
    if hasattr(request, '_municipal_navigation'):
        return request._municipal_navigation
    user = request.user
    empty = {'navigation_groups': [], 'navigation_index': [], 'quick_actions': []}
    if not user.is_authenticated or not user.is_active:
        return empty
    from organizations.community_access import portal_identity
    if portal_identity(user)[0]:
        return empty
    fn = _active_functionary(user)
    staff = user.is_staff or user.is_superuser
    admin = user.is_superuser or bool(fn and fn.is_admin)
    gates = {'operational': bool(staff or fn), 'functionary': bool(fn),
             'admin': admin, 'chat': bool(fn and not fn.delegation.deleted_at)}
    dashboard = 'admin_dashboard' if staff or admin else 'user_dashboard'
    semaphore = 'delegation_dashboard' if staff or admin else 'activities:traffic_light'
    definitions = [
        ('general', 'General', [('Inicio / Dashboard', dashboard, 'speedometer2', 'operational')]),
        ('operations', 'Gestión operativa', [
            ('Semáforo', semaphore, 'stoplights', 'operational'),
            ('Actividades', 'activities:activity_list', 'clipboard2-check', 'operational'),
            ('Compromisos', 'agenda:commitment_list', 'calendar2-check', 'operational'),
            ('Evidencias', 'activities:evidence_list', 'file-earmark-image', 'operational')]),
        ('agenda', 'Agenda y eventos', [
            ('Agenda de reuniones', 'agenda:meeting_list', 'calendar3', 'functionary'),
            ('Control de eventos', 'events:management_list', 'calendar-event', 'operational')]),
        ('citizens', 'Gestión ciudadana', [
            ('Seguimiento de cartas', 'correspondence:letter_list', 'envelope-paper', 'operational'),
            ('Organizaciones comunitarias', 'organizations:list', 'people', 'functionary'),
            ('Atención ciudadana', 'atenciones:attention_list', 'chat-left-text', 'functionary')]),
        ('communication', 'Comunicación', [
            ('Chat de delegación', 'personal:delegation_chat', 'chat-dots', 'chat')]),
        ('administration', 'Administración', [
            ('Funcionarios', 'personal:functionary_list', 'person-badge', 'admin'),
            ('Roles y permisos', 'personal:role_list', 'shield-lock', 'admin'),
            ('Asignaciones de roles', 'personal:functionary_role_list', 'person-lock', 'admin'),
            ('Delegaciones', 'personal:delegation_list', 'geo-alt', 'admin'),
            ('Cargos', 'personal:position_list', 'briefcase', 'admin'),
            ('Configurar semáforo', 'configuration:period_list', 'sliders', 'admin'),
            ('Tipos de atención', 'atenciones:attention_type_list', 'tags', 'admin'),
            ('Subatenciones', 'atenciones:subattention_list', 'diagram-3', 'admin')]),
    ]
    current = request.resolver_match.view_name if request.resolver_match else ''

    def active(route):
        if route == dashboard:
            return current in {'admin_dashboard', 'user_dashboard', 'dashboard_redirect'}
        if route == semaphore:
            return current in {'delegation_dashboard', 'dashboard_delegation_detail', 'activities:traffic_light'}
        if route == 'configuration:period_list':
            return current.startswith('configuration:')
        if route == 'organizations:list':
            return current.startswith('organizations:')
        if route == 'events:management_list':
            return current.startswith('events:') and current not in {
                'events:public_list', 'events:public_register', 'events:verify_email',
            }
        if route == 'agenda:meeting_list':
            return current.startswith(('agenda:meeting_', 'agenda:agreement_'))
        if route == 'personal:delegation_chat':
            return current == route
        if route == 'personal:delegation_list':
            return current.startswith('personal:delegation_') and current != 'personal:delegation_chat'
        if route == 'atenciones:attention_list' and current.startswith('atenciones:attention_type_'):
            return False
        if route == 'personal:functionary_list' and current.startswith('personal:functionary_role_'):
            return False
        # Separate meetings, commitments, activities and evidence within a namespace.
        return current.startswith(route.rsplit('_', 1)[0] + '_') or current == route

    groups, index = [], []
    for key, label, links in definitions:
        items = []
        for title, route, icon, gate in links:
            if gates[gate] and can_access(user, route):
                item = {'label': title, 'url': reverse(route), 'route': route,
                        'icon': icon, 'category': label, 'active': active(route)}
                items.append(item)
                index.append(item)
        if items:
            groups.append({'key': key, 'label': label, 'items': items,
                           'active': any(item['active'] for item in items)})
    action_definitions = [
        ('Registrar actividad', 'activities:activity_create', 'plus-circle', 'functionary'),
        ('Consultar semáforo', semaphore, 'stoplights', 'operational'),
        ('Revisar compromisos', 'agenda:commitment_list', 'calendar2-check', 'operational'),
        ('Registrar atención ciudadana', 'atenciones:attention_create', 'chat-left-text', 'functionary'),
        ('Consultar agenda', 'agenda:meeting_list', 'calendar3', 'functionary'),
        ('Buscar funcionario', 'personal:functionary_list', 'search', 'admin'),
        ('Consultar delegación', 'personal:delegation_list', 'geo-alt', 'admin'),
        ('Registrar carta', 'correspondence:letter_create', 'envelope-plus', 'functionary'),
    ]
    actions = [dict(label=label, route=route, url=reverse(route), icon=icon, category='Acciones rápidas')
               for label, route, icon, gate in action_definitions
               if gates[gate] and can_access(user, route)]
    result = {'navigation_groups': groups, 'navigation_index': index + actions,
              'quick_actions': actions}
    request._municipal_navigation = result
    return result
