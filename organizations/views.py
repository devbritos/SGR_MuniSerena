import re

from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.models import Group, User
from django.core.exceptions import PermissionDenied
from django.db.models import Q
from django.shortcuts import get_object_or_404, render, redirect
from django.db import IntegrityError, transaction
from django.core.paginator import Paginator
from django.urls import reverse
from django.utils import timezone
from django.views.generic import ListView, DetailView, CreateView, UpdateView, View
from core.mixins import FunctionaryRequiredMixin
from core.lists import ListControlsMixin, search_queryset
from personal.models import Role
from .community_access import ADMIN_ROLE, MEMBER_ROLE, PORTAL_GROUP
from .community_views import send_junta_link
from .models import NeighborhoodMember, Organization, OrganizationLeader
from .forms import (
    AttentionSearchForm, ExistingAttentionForm, InitialLeaderForm, LeaderForm,
    OrganizationForm, OrganizationRegistrationForm,
)

def can_manage(user):
    from core.role_access import can_access
    if not can_access(user, 'organizations:update'):
        return False
    fn = user.functionary
    return user.is_superuser or fn.is_admin or not fn.has_role('READONLY')

def visible_organizations(user):
    qs = Organization.objects.filter(deleted_at__isnull=True, delegation__deleted_at__isnull=True).select_related('delegation', 'created_by')
    return qs if user.is_staff or user.is_superuser or user.functionary.has_global_scope else qs.filter(delegation=user.functionary.delegation)

class AccessMixin(LoginRequiredMixin, FunctionaryRequiredMixin):
    def get_queryset(self):
        return visible_organizations(self.request.user)
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['can_manage'] = can_manage(self.request.user)
        return context

class WriteMixin(AccessMixin):
    def dispatch(self, request, *args, **kwargs):
        # Authentication and active-profile checks run before accessing the profile.
        if request.user.is_authenticated:
            fn = getattr(request.user, 'functionary', None)
            if fn and fn.is_active and fn.deleted_at is None and not can_manage(request.user):
                raise PermissionDenied('Tu rol permite consultar las organizaciones.')
        return super().dispatch(request, *args, **kwargs)

class OrganizationListView(AccessMixin, ListControlsMixin, ListView):
    model = Organization
    template_name = 'organizations/list.html'
    paginate_by = 20
    def get_queryset(self):
        qs = super().get_queryset()
        query = self.request.GET.get('q', '').strip()
        if query:
            search = (
                Q(name__icontains=query)
                | Q(rut__icontains=query)
                | Q(registry_number__icontains=query)
                | Q(territory__icontains=query)
                | Q(organization_type__icontains=query)
            )
            compact_rut = re.sub(r'[.\s-]', '', query).upper()
            if (
                re.fullmatch(r'\d{6,8}[0-9K]', compact_rut)
                and (len(compact_rut) == 9 or '-' in query)
            ):
                normalized_rut = (
                    f'{int(compact_rut[:-1])}-{compact_rut[-1]}'
                )
                search |= Q(rut__iexact=normalized_rut)
            elif re.fullmatch(r'\d{6,8}', compact_rut):
                search |= Q(rut__startswith=f'{int(compact_rut)}-')
            qs = qs.filter(search)
        status = self.request.GET.get('status')
        return qs.filter(status=status) if status in Organization.Status.values else qs
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['status_choices'] = Organization.Status.choices
        context['selected_status'] = self.request.GET.get('status', '')
        query = self.request.GET.copy()
        query.pop('page', None)
        context['query_params'] = query.urlencode()
        return context

class OrganizationDetailView(AccessMixin, DetailView):
    model = Organization
    template_name = 'organizations/detail.html'
    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['leaders'] = self.object.leaders.filter(deleted_at__isnull=True)
        from atenciones.views import visible_attentions
        context['attention_page'] = Paginator(
            visible_attentions(self.request.user).filter(organization=self.object).order_by('-created_at', '-pk'), 10,
        ).get_page(self.request.GET.get('attention_page'))
        context['attentions'] = context['attention_page']
        from events.views import _event_scope
        context['event_page'] = Paginator(
            self.object.event_invitations.filter(event__in=_event_scope(self.request.user)).select_related('event').order_by('-event__starts_at', '-pk'), 10,
        ).get_page(self.request.GET.get('event_page'))
        return context

class OrganizationFormMixin:
    model = Organization
    form_class = OrganizationForm
    template_name = 'organizations/form.html'
    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), 'user': self.request.user}
    def get_success_url(self):
        return reverse('organizations:detail', args=[self.object.pk])

class OrganizationCreateView(WriteMixin, OrganizationFormMixin, CreateView):
    form_class = OrganizationRegistrationForm

    def get_leader_forms(self):
        if not hasattr(self, 'leader_forms'):
            data = self.request.POST if self.request.method == 'POST' else None
            self.leader_forms = [
                InitialLeaderForm(data, position=position)
                for position in OrganizationLeader.BoardPosition
            ]
        return self.leader_forms

    def get_context_data(self, **kwargs):
        return super().get_context_data(leader_forms=self.get_leader_forms(), **kwargs)

    def form_valid(self, form):
        leaders = self.get_leader_forms()
        for leader in leaders:
            leader.is_valid()
        ruts = set()
        for leader in leaders:
            rut = leader.cleaned_data.get('rut')
            if rut in ruts:
                leader.add_error('rut', 'Este vecino ya tiene otro cargo en la directiva.')
            if rut:
                ruts.add(rut)
        if any(leader.errors for leader in leaders):
            return self.form_invalid(form)

        registered = []
        try:
            with transaction.atomic():
                selected = [leader for leader in leaders if leader.has_changed()]
                admin_role, _ = Role.objects.get_or_create(role_name=ADMIN_ROLE)
                member_role, _ = Role.objects.get_or_create(role_name=MEMBER_ROLE)
                if any(not role.is_active or role.deleted_at for role in (admin_role, member_role)):
                    form.add_error(None, 'Los roles del portal de juntas deben estar activos.')
                    transaction.set_rollback(True)
                    return self.form_invalid(form)
                form.instance.created_by = self.request.user.functionary
                self.object = form.save()
                user = User.objects.create_user(
                    username=form.cleaned_data['portal_username'], password=form.cleaned_data['portal_password'],
                    email=self.object.email, first_name='Administrador', last_name=self.object.name[:100],
                )
                user.groups.add(Group.objects.get_or_create(name=PORTAL_GROUP)[0])
                NeighborhoodMember.objects.create(
                    organization=self.object, user=user, role=admin_role,
                    names=user.first_name, lastnames=user.last_name, email=user.email,
                )
                for leader in selected:
                    neighbor = leader.save(commit=False)
                    neighbor.organization, neighbor.role = self.object, member_role
                    neighbor.save()
                    OrganizationLeader.objects.create(
                        organization=self.object, member=neighbor, board_position=leader.position,
                        name=neighbor.full_name[:150], position=leader.position.label,
                        email=neighbor.email, phone=neighbor.phone, starts_on=timezone.localdate(),
                    )
                    registered.append(neighbor)
        except IntegrityError:
            self.object = None
            form.add_error(None, 'Los datos coinciden con un registro existente. Revisa el usuario y los RUT.')
            return self.form_invalid(form)

        failed = False
        for neighbor in registered:
            if neighbor.portal_active:
                try:
                    delivered = send_junta_link(self.request, neighbor)
                except OSError:
                    delivered = False
                failed = failed or not delivered
        messages.success(self.request, 'Organización registrada con su usuario administrador del portal.')
        if failed:
            messages.warning(self.request, 'Algunos enlaces no pudieron enviarse. Puedes reenviarlos guardando los datos del integrante.')
        return redirect(self.get_success_url())


class OrganizationUpdateView(WriteMixin, OrganizationFormMixin, UpdateView):
    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Organización actualizada.')
        return response

class LeaderFormMixin:
    model = OrganizationLeader
    form_class = LeaderForm
    template_name = 'organizations/leader_form.html'

    def get_form_kwargs(self):
        self.organization = get_object_or_404(visible_organizations(self.request.user), pk=self.kwargs['organization_pk'])
        return {**super().get_form_kwargs(), 'organization': self.organization}

    def get_context_data(self, **kwargs):
        return {**super().get_context_data(**kwargs), 'organization': self.organization}

    def get_success_url(self):
        return reverse('organizations:detail', args=[self.organization.pk])

    def form_valid(self, form):
        data = form.cleaned_data
        leader = form.save(commit=False)
        today = timezone.localdate()
        role = OrganizationLeader.BoardPosition(data['cargo'])
        occupies_seat = leader.is_active and (not leader.ends_on or leader.ends_on >= today)
        created_neighbor = None

        try:
            with transaction.atomic():
                Organization.objects.select_for_update().get(pk=self.organization.pk)
                peers = self.organization.leaders.exclude(pk=leader.pk)
                live = peers.filter(is_active=True, deleted_at__isnull=True).filter(
                    Q(ends_on__isnull=True) | Q(ends_on__gte=today),
                )
                legacy_role = OrganizationLeader.legacy_position_filter(role)
                member = self.organization.neighbors.filter(rut=data['rut']).first()
                if leader.member_id and member and member.pk != leader.member_id:
                    form.add_error('rut', 'Este RUT ya está registrado a nombre de otro integrante.')
                    return self.form_invalid(form)
                if member is None and leader.member_id:
                    member = leader.member
                    if member.rut and member.rut != data['rut']:
                        form.add_error('rut', 'El RUT del integrante vinculado se conserva.')
                        return self.form_invalid(form)
                linked = peers.filter(member=member).first() if member else None
                if not leader.pk and linked and linked.position == role.label and all(
                    getattr(linked, name) == getattr(leader, name)
                    for name in ('phone', 'email', 'starts_on', 'ends_on', 'is_active', 'observations')
                ):
                    messages.info(self.request, 'Este período ya está registrado.')
                    return redirect(self.get_success_url())

                if occupies_seat and live.filter(Q(board_position=role) | legacy_role).exists():
                    form.add_error('cargo', f'Ya hay un {role.label.lower()} en funciones o programado. Cierra su período para asignar el cargo.')
                    return self.form_invalid(form)
                if member and (member.deleted_at or (occupies_seat and not member.is_active)):
                    form.add_error('rut', 'El integrante con este RUT debe estar activo en la junta.')
                    return self.form_invalid(form)
                if member and member.rut and (
                    member.names.casefold() != data['names'].casefold()
                    or member.lastnames.casefold() != data['lastnames'].casefold()
                ):
                    form.add_error('rut', 'Este RUT ya corresponde a un integrante con otro nombre o apellido.')
                    return self.form_invalid(form)
                if occupies_seat and linked and live.filter(pk=linked.pk).exists():
                    form.add_error('rut', 'Este integrante ya tiene otro cargo en la directiva.')
                    return self.form_invalid(form)

                if member is None:
                    member_role, _ = Role.objects.get_or_create(role_name=MEMBER_ROLE)
                    if not member_role.is_active or member_role.deleted_at:
                        form.add_error(None, 'El rol de integrante de junta debe estar activo.')
                        return self.form_invalid(form)
                    member = self.organization.neighbors.create(
                        role=member_role, rut=data['rut'], names=data['names'], lastnames=data['lastnames'],
                        email=leader.email, phone=leader.phone,
                    )
                    created_neighbor = member
                else:
                    fields = []
                    if not member.rut:
                        member.rut = data['rut']
                        fields.append('rut')
                    if not member.user_id:
                        for field in ('phone', 'email'):
                            value = getattr(leader, field)
                            if getattr(member, field) != value and (leader.member_id or value):
                                setattr(member, field, value)
                                fields.append(field)
                    if fields:
                        member.save(update_fields=[*fields, 'updated_at'])
                    if not leader.member_id:
                        leader.phone = leader.phone or member.phone
                        leader.email = leader.email or member.email

                if occupies_seat:
                    peers.filter(board_position=role).exclude(pk__in=live.values('pk')).update(board_position=None)
                    if linked:
                        # The previous term keeps its recorded name and contact details.
                        linked.member = None
                        linked.board_position = None
                        linked.save(update_fields=['member', 'board_position', 'updated_at'])
                leader.name = member.full_name[:150]
                leader.position = role.label
                leader.board_position = role if occupies_seat else None
                leader.member = member if not linked or occupies_seat else None
                leader.save()
                self.object = leader
        except IntegrityError:
            form.add_error(None, 'El cargo o el RUT ya está registrado. Revisa los dirigentes de la organización.')
            return self.form_invalid(form)

        messages.success(self.request, 'Dirigente guardado. Los períodos anteriores se conservan en la ficha.')
        if created_neighbor and created_neighbor.email and created_neighbor.portal_active:
            try:
                delivered = send_junta_link(self.request, created_neighbor)
            except OSError:
                delivered = False
            if not delivered:
                messages.warning(self.request, 'El correo no pudo enviarse. Puedes reenviarlo desde Integrantes de Mi junta.')
        return redirect(self.get_success_url())


class LeaderCreateView(WriteMixin, LeaderFormMixin, CreateView):
    pass


class LeaderUpdateView(WriteMixin, LeaderFormMixin, UpdateView):
    def get_queryset(self):
        return OrganizationLeader.objects.filter(organization__in=visible_organizations(self.request.user), organization_id=self.kwargs['organization_pk'], deleted_at__isnull=True)


class OrganizationAttentionLinkView(WriteMixin, View):
    template_name = 'organizations/attention_link.html'

    def get_organization(self, pk, lock=False):
        queryset = visible_organizations(self.request.user)
        if lock:
            queryset = Organization.objects.select_for_update().filter(pk__in=queryset.values('pk'))
        return get_object_or_404(queryset, pk=pk)

    def eligible_attentions(self, organization):
        from atenciones.views import visible_attentions
        return visible_attentions(self.request.user).filter(delegation_id=organization.delegation_id)

    def render_form(self, organization, form):
        candidates = self.eligible_attentions(organization).filter(organization__isnull=True)
        query = self.request.GET.get('q', '').strip()
        candidates = search_queryset(candidates, query, 'requester_name', 'requester_contact', 'description')
        if query.isdecimal():
            candidates = self.eligible_attentions(organization).filter(organization__isnull=True, pk=int(query))
        search_form = AttentionSearchForm(self.request.GET)
        if search_form.is_valid():
            for name, lookup in [('date_from', 'created_at__date__gte'), ('date_to', 'created_at__date__lte')]:
                if search_form.cleaned_data[name]:
                    candidates = candidates.filter(**{lookup: search_form.cleaned_data[name]})
        else:
            candidates = candidates.none()
        selected = self.request.POST.get('attention', '')
        params = self.request.GET.copy()
        params.pop('page', None)
        return render(self.request, self.template_name, {
            'organization': organization, 'form': form, 'search_query': query,
            'search_form': search_form,
            'page_obj': Paginator(candidates.order_by('-created_at', '-pk'), 10).get_page(self.request.GET.get('page')),
            'query_params': params.urlencode(),
            'selected_attention': int(selected) if selected.isdecimal() else None,
        })

    def get(self, request, pk):
        organization = self.get_organization(pk)
        return self.render_form(organization, ExistingAttentionForm(queryset=self.eligible_attentions(organization)))

    def post(self, request, pk):
        from atenciones.models import Attention, AttentionFollowUp
        with transaction.atomic():
            organization = self.get_organization(pk, lock=True)
            eligible = self.eligible_attentions(organization)
            form = ExistingAttentionForm(request.POST, queryset=eligible)
            if form.is_valid():
                attention = get_object_or_404(
                    Attention.objects.select_for_update().filter(pk__in=eligible.values('pk')),
                    pk=form.cleaned_data['attention'].pk,
                )
                if attention.organization_id == organization.pk:
                    messages.info(request, 'La atención ya estaba vinculada. No se duplicó el registro.')
                    return redirect('organizations:detail', pk=organization.pk)
                if attention.organization_id:
                    form.add_error('attention', 'Esta atención ya está vinculada a otra organización. No se modificó el vínculo.')
                else:
                    attention.organization = organization
                    attention.full_clean()
                    attention.save(update_fields=['organization', 'updated_at'])
                    AttentionFollowUp.objects.create(
                        attention=attention, author=request.user.functionary,
                        note=f'Se vinculó la atención a la organización #{organization.pk}: {organization.name}.',
                        status=attention.status, responsible=attention.followup_responsible,
                        next_action=attention.next_action, next_contact_date=attention.next_contact_date,
                        closure_outcome=attention.closure_outcome, closure_details=attention.closure_details,
                    )
                    messages.success(request, 'Atención vinculada. Su estado y sus compromisos se mantienen.')
                    return redirect('organizations:detail', pk=organization.pk)
        return self.render_form(organization, form)
