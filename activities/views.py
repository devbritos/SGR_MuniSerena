import mimetypes

from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError, transaction
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy, reverse
from django.views.generic import ListView, CreateView, UpdateView, DeleteView, View
from django.utils import timezone
from configuration.models import Period
from configuration.periods import default_period
from .models import Activity, Evidence, approved_activity_queryset
from .forms import (
    ActivityForm,
    EvidenceForm,
    EvidenceValidationForm,
)
from django.views.generic import TemplateView
from django.db.models import Exists, OuterRef, Sum
from core.exports import excel_response
from core.lists import ListControlsMixin, apply_list_sort, search_queryset
from personal.models import Delegation, Functionary
from core.mixins import (
    FunctionaryRequiredMixin,
    FunctionaryOrStaffRequiredMixin,
    VerifierRequiredMixin,
)
from analytics.calculations import (
    calcular_porcentaje_esperado,
    obtener_semaforo_funcionarios,
)


def get_activity_scope(user):
    activities = Activity.objects.all()
    functionary = getattr(user, 'functionary', None)
    if user.is_staff or user.is_superuser or (
        functionary is not None and functionary.has_global_scope
    ):
        return activities
    if functionary is None:
        return activities.none()
    if functionary.is_delegate or functionary.is_verifier:
        return activities.filter(functionary__delegation=functionary.delegation)
    return activities.filter(functionary=functionary)


# ---------- Activity ----------

class ActivityListView(ListControlsMixin, LoginRequiredMixin, FunctionaryOrStaffRequiredMixin, ListView):
    model = Activity
    template_name = 'activities/activity_list.html'
    context_object_name = 'activities'
    ordering = ['-date']
    paginate_by = 20
    sort_fields = {
        'recent': '-date',
        'oldest': 'date',
        'az': ('application', 'pk'),
        'za': ('-application', '-pk'),
    }

    def get_queryset(self):
        queryset = get_activity_scope(self.request.user).select_related(
            'functionary',
            'functionary__delegation',
            'measuring',
        )
        self.periods = Period.objects.filter(
            deleted_at__isnull=True,
        ).order_by('-start_date', '-pk')
        period_id = self.request.GET.get('period', '').strip()
        self.selected_period = None
        if period_id:
            if not period_id.isdecimal():
                raise Http404
            self.selected_period = self.periods.filter(
                pk=int(period_id),
            ).first()
            if self.selected_period is None:
                raise Http404
            queryset = queryset.filter(
                date__range=(
                    self.selected_period.start_date,
                    self.selected_period.end_date,
                )
            )

        date_from = self.request.GET.get('date_from')
        date_to = self.request.GET.get('date_to')
        if date_from:
            queryset = queryset.filter(date__gte=date_from)
        if date_to:
            queryset = queryset.filter(date__lte=date_to)

        queryset = search_queryset(
            queryset,
            self.request.GET.get('q'),
            'application',
            'taken_action',
            'name_contact',
            'telephone_contact',
            'measuring__service',
            'measuring__measurable_item',
            'functionary__names',
            'functionary__lastnames',
        )
        queryset = queryset.order_by(*self.ordering)
        return apply_list_sort(queryset, self.request, self.sort_fields)

    def render_to_response(self, context, **response_kwargs):
        if self.request.GET.get('export') == 'xlsx':
            return excel_response(
                'actividades.xlsx',
                ['Fecha', 'Solicitud', 'Acción realizada', 'Contacto',
                 'Teléfono', 'Ítem', 'Cantidad', 'Delegación', 'Responsable',
                 'Estado'],
                (
                    [
                        item.date,
                        item.application,
                        item.taken_action,
                        item.name_contact,
                        item.telephone_contact,
                        item.measuring.service,
                        item.quantity,
                        item.functionary.delegation.name,
                        item.functionary.full_name,
                        item.get_state_validity_display(),
                    ]
                    for item in self.get_queryset()
                ),
            )
        add_pagination_context(self.request, context)
        return super().render_to_response(context, **response_kwargs)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        functionary = getattr(self.request.user, 'functionary', None)
        context['current_functionary_id'] = (
            functionary.pk if functionary is not None else None
        )
        context['periods'] = getattr(
            self,
            'periods',
            Period.objects.filter(deleted_at__isnull=True).order_by(
                '-start_date',
                '-pk',
            ),
        )
        context['selected_period'] = getattr(self, 'selected_period', None)
        context['selected_period_id'] = (
            str(context['selected_period'].pk)
            if context['selected_period']
            else ''
        )
        context['selected_date_from'] = self.request.GET.get('date_from', '')
        context['selected_date_to'] = self.request.GET.get('date_to', '')
        context['view_mode'] = (
            'kanban'
            if self.request.GET.get('view') == 'kanban'
            else 'table'
        )
        view_params = self.request.GET.copy()
        for key in ('page', 'view', 'export'):
            view_params.pop(key, None)
        context['view_switch_params'] = view_params.urlencode()
        if context['view_mode'] == 'kanban':
            activities = list(context['activities'])
            colors = {
                'PENDING': 'warning',
                'VALIDATED': 'success',
                'REJECTED': 'danger',
            }
            context['kanban_columns'] = [
                {
                    'value': value,
                    'label': label,
                    'color': colors[value],
                    'items': [
                        activity
                        for activity in activities
                        if (
                            activity.state_validity == value
                            or (
                                value == 'VALIDATED'
                                and activity.state_validity == 'APPROVED'
                            )
                        )
                    ],
                }
                for value, label in Activity.STATE_CHOICES
            ]
        return context


class ActivityCreateView(LoginRequiredMixin, FunctionaryRequiredMixin, CreateView):
    model = Activity
    form_class = ActivityForm
    template_name = 'activities/activity_form.html'
    success_url = reverse_lazy('activities:activity_list')

    def form_valid(self, form):
        # 1. Asigna el funcionario si existe en el usuario logueado
        if hasattr(self.request.user, 'functionary'):
            form.instance.functionary = self.request.user.functionary
        else:
            messages.error(
                self.request,
                'Tu usuario no tiene un perfil de Funcionario asociado.',
            )
            return self.form_invalid(form)

        # 2. Guarda la actividad en la BD y genera self.object
        submission_key = form.cleaned_data['submission_key']
        form.instance.submission_token = submission_key
        try:
            with transaction.atomic():
                response = super().form_valid(form)
        except IntegrityError:
            if not Activity.objects.filter(
                submission_token=submission_key
            ).exists():
                raise
            messages.info(
                self.request,
                'Esta actividad ya se registró; se evitó duplicar el envío.',
            )
            return redirect(self.success_url)
        messages.success(self.request, 'Actividad registrada correctamente.')

        if form.cleaned_data.get('upload_evidence'):
            evidence_url = reverse('activities:evidence_create')
            query = f'?activity_id={self.object.pk}'
            if self.object.enters_pipe:
                query += '&continue_commitment=1'
            return redirect(f'{evidence_url}{query}')

        if getattr(self.object, 'enters_pipe', False):
            url_compromiso = reverse('agenda:commitment_create')
            return redirect(f'{url_compromiso}?activity_id={self.object.id}')

        return response

class ActivityUpdateView(LoginRequiredMixin, FunctionaryOrStaffRequiredMixin, UpdateView):
    model = Activity
    form_class = ActivityForm
    template_name = 'activities/activity_form.html'
    success_url = reverse_lazy('activities:activity_list')

    def get_queryset(self):
        return get_activity_scope(self.request.user)

    @transaction.atomic
    def form_valid(self, form):
        latest_evidence = self.object.evidences.order_by(
            '-created_at',
            '-pk',
        ).first()
        if (
            latest_evidence is not None
            and latest_evidence.validity_state == Evidence.Validity.APPROVED
        ):
            latest_evidence.validity_state = Evidence.Validity.PENDING
            latest_evidence.date_validity = None
            latest_evidence.verificator = None
            latest_evidence.observations_validity = ''
            latest_evidence.save(update_fields=[
                'validity_state',
                'date_validity',
                'verificator',
                'observations_validity',
                'updated_at',
            ])
            form.instance.state_validity = 'PENDING'
        response = super().form_valid(form)
        messages.success(self.request, 'Actividad actualizada correctamente.')
        return response


class ActivityDeleteView(LoginRequiredMixin, FunctionaryOrStaffRequiredMixin, DeleteView):
    model = Activity
    template_name = 'activities/activity_confirm_delete.html'
    success_url = reverse_lazy('activities:activity_list')

    def get_queryset(self):
        return get_activity_scope(self.request.user)

    def form_valid(self, form):
        response = super().form_valid(form)
        messages.success(self.request, 'Actividad eliminada correctamente.')
        return response


# ---------- Evidence ----------

class EvidenceListView(ListControlsMixin, LoginRequiredMixin, FunctionaryOrStaffRequiredMixin, ListView):
    model = Evidence
    template_name = 'activities/evidence_list.html'
    context_object_name = 'evidences'
    ordering = ['-created_at']
    paginate_by = 20
    sort_fields = {
        'recent': '-created_at',
        'oldest': 'created_at',
        'az': ('name', 'pk'),
        'za': ('-name', '-pk'),
    }

    def get_queryset(self):
        latest_evidence = Evidence.objects.filter(
            activity_id=OuterRef('activity_id'),
        ).order_by('-created_at', '-pk')
        queryset = get_evidence_scope(self.request.user).annotate(
            is_latest=Exists(latest_evidence.filter(pk=OuterRef('pk'))),
        ).select_related(
            'activity',
            'functionary',
            'functionary__delegation',
        )
        queryset = search_queryset(
            queryset,
            self.request.GET.get('q'),
            'name',
            'author',
            'metadata',
            'activity__application',
            'functionary__names',
            'functionary__lastnames',
        )
        queryset = queryset.order_by(*self.ordering)
        return apply_list_sort(queryset, self.request, self.sort_fields)

    def render_to_response(self, context, **response_kwargs):
        if self.request.GET.get('export') == 'xlsx':
            return excel_response(
                'evidencias.xlsx',
                ['Nombre', 'Actividad', 'Autor', 'Fecha', 'Estado',
                 'Funcionario', 'Delegación'],
                (
                    [
                        evidence.name,
                        evidence.activity.application,
                        evidence.author,
                        evidence.date_evidence,
                        evidence.get_validity_state_display(),
                        evidence.functionary.full_name,
                        evidence.functionary.delegation.name,
                    ]
                    for evidence in self.get_queryset()
                ),
            )
        add_pagination_context(self.request, context)
        return super().render_to_response(context, **response_kwargs)


class EvidenceCreateView(LoginRequiredMixin, FunctionaryRequiredMixin, CreateView):
    model = Evidence
    form_class = EvidenceForm
    template_name = 'activities/evidence_form.html'
    success_url = reverse_lazy('activities:evidence_list')

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        user = self.request.user
        functionary = user.functionary
        kwargs['activities'] = get_activity_scope(user).filter(
            functionary=functionary,
        )
        return kwargs

    def get_initial(self):
        initial = super().get_initial()
        activity_id = self.request.GET.get('activity_id')
        functionary = getattr(self.request.user, 'functionary', None)
        if (
            functionary is not None
            and activity_id
            and str(activity_id).isdigit()
            and get_activity_scope(self.request.user).filter(
                pk=activity_id,
                functionary=functionary,
            ).exists()
        ):
            initial['activity'] = activity_id
        return initial

    @transaction.atomic
    def form_valid(self, form):
        form.instance.functionary = self.request.user.functionary
        evidence = form.save(commit=False)
        self.object = evidence
        activity = evidence.activity
        evidence.save()
        activity.state_validity = 'PENDING'
        activity.save(update_fields=['state_validity', 'updated_at'])
        messages.success(self.request, 'Evidencia subida correctamente.')
        if (
            self.request.GET.get('continue_commitment') == '1'
            and activity.enters_pipe
        ):
            commitment_url = reverse('agenda:commitment_create')
            return redirect(f'{commitment_url}?activity_id={activity.pk}')
        return redirect(self.get_success_url())


class EvidenceValidateView(
    LoginRequiredMixin,
    VerifierRequiredMixin,
    UpdateView,
):
    model = Evidence
    form_class = EvidenceValidationForm
    template_name = 'activities/evidence_validate.html'
    success_url = reverse_lazy('activities:evidence_list')

    def get_queryset(self):
        latest_evidence = Evidence.objects.filter(
            activity_id=OuterRef('activity_id'),
        ).order_by('-created_at', '-pk')
        queryset = get_evidence_scope(self.request.user)
        functionary = getattr(self.request.user, 'functionary', None)
        is_admin = (
            self.request.user.is_staff
            or self.request.user.is_superuser
            or (functionary is not None and functionary.is_admin)
        )
        if functionary is not None and not is_admin:
            queryset = queryset.exclude(functionary=functionary)
        return queryset.annotate(
            is_latest=Exists(latest_evidence.filter(pk=OuterRef('pk'))),
        ).filter(
            is_latest=True,
            validity_state=Evidence.Validity.PENDING,
        )

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs['verificator'] = getattr(self.request.user, 'functionary', None)
        return kwargs

    @transaction.atomic
    def form_valid(self, form):
        evidence = form.save(commit=False)
        evidence.date_validity = timezone.localdate()
        evidence.save()
        activity = evidence.activity
        activity.state_validity = (
            'VALIDATED'
            if evidence.validity_state == Evidence.Validity.APPROVED
            else 'REJECTED'
        )
        activity.save(update_fields=['state_validity', 'updated_at'])
        if evidence.validity_state == Evidence.Validity.APPROVED:
            messages.success(
                self.request,
                'Evidencia aprobada; la actividad ahora suma a su avance.',
            )
        else:
            messages.warning(
                self.request,
                'Evidencia rechazada; la actividad queda en pausa hasta que se cargue una corrección aprobada.',
            )
        return redirect(self.get_success_url())


class EvidenceFileView(LoginRequiredMixin, View):
    def get(self, request, pk):
        evidence = get_object_or_404(
            get_evidence_scope(request.user).filter(deleted_at__isnull=True),
            pk=pk,
        )
        if not evidence.file or not evidence.file.storage.exists(evidence.file.name):
            raise Http404('El archivo de evidencia no existe.')

        content_type = mimetypes.guess_type(evidence.file.name)[0]
        inline_types = {
            'application/pdf',
            'image/jpeg',
            'image/png',
            'image/gif',
            'image/webp',
        }
        force_download = request.GET.get('download') == '1'
        can_display_inline = content_type in inline_types and not force_download
        response = FileResponse(
            evidence.file.open('rb'),
            as_attachment=not can_display_inline,
            filename=evidence.file.name.rsplit('/', 1)[-1],
            content_type=content_type if can_display_inline else 'application/octet-stream',
        )
        response['X-Content-Type-Options'] = 'nosniff'
        return response


# Create your views here.


class TrafficLightView(
    LoginRequiredMixin,
    FunctionaryOrStaffRequiredMixin,
    TemplateView,
):
    template_name = 'activities/traffic_light.html'

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        today = timezone.localdate()
        user = self.request.user
        delegation_id = self.kwargs.get('delegacion_id')
        delegation = None
        if delegation_id is not None:
            functionary = getattr(user, 'functionary', None)
            if not (
                user.is_superuser
                or user.is_staff
                or (
                    functionary is not None
                    and functionary.is_admin
                    and functionary.is_active
                    and functionary.deleted_at is None
                )
            ):
                raise PermissionDenied
            delegation = get_object_or_404(
                Delegation,
                pk=delegation_id,
                deleted_at__isnull=True,
            )
            context['delegation'] = delegation

        periods = Period.objects.filter(
            deleted_at__isnull=True,
        ).order_by('-start_date', '-pk')
        requested_period = self.request.GET.get('period', '').strip()
        if requested_period:
            if not requested_period.isdecimal():
                raise Http404
            period = get_object_or_404(periods, pk=int(requested_period))
        else:
            period = default_period(periods)
        context['periods'] = periods
        context['selected_period_id'] = period.pk if period else None

        if not period:
            context['error'] = "No hay un período de medición activo configurado."
            return context

        total_days = (period.end_date - period.start_date).days + 1
        expected_percentage = calcular_porcentaje_esperado(period, today)
        if today < period.start_date:
            elapsed_days = 0
        elif today > period.end_date:
            elapsed_days = total_days
        else:
            elapsed_days = (today - period.start_date).days + 1

        functionaries = Functionary.objects.filter(
            deleted_at__isnull=True
        ).select_related('position', 'delegation')
        if delegation is not None:
            functionaries = functionaries.filter(delegation=delegation)
        elif not user.is_superuser and not user.is_staff:
            functionary = user.functionary
            if not functionary.has_global_scope:
                if functionary.is_delegate or functionary.has_role('DOC_PLANNING'):
                    functionaries = functionaries.filter(
                        delegation=functionary.delegation
                    )
                else:
                    functionaries = functionaries.filter(pk=functionary.pk)
        traffic_light_data, unmatched_count = obtener_semaforo_funcionarios(
            functionaries,
            period,
            expected_percentage,
        )

        context['period'] = period
        context['today'] = today
        context['total_days'] = total_days
        context['elapsed_days'] = elapsed_days
        context['expected_percentage'] = round(expected_percentage, 1)
        context['traffic_light_data'] = traffic_light_data
        context['unmatched_validated_activity_count'] = unmatched_count

        return context


def get_evidence_scope(user):
    evidences = Evidence.objects.all()
    functionary = getattr(user, 'functionary', None)
    if user.is_staff or user.is_superuser or (
        functionary is not None and functionary.has_global_scope
    ):
        return evidences
    if functionary is None:
        return evidences.none()
    if functionary.is_delegate or functionary.is_verifier:
        return evidences.filter(functionary__delegation=functionary.delegation)
    return evidences.filter(functionary=functionary)


def add_pagination_context(request, context):
    query_params = request.GET.copy()
    query_params.pop('page', None)
    query_params.pop('export', None)
    context['query_params'] = query_params.urlencode()
    context['search_query'] = request.GET.get('q', '')
    view_params = request.GET.copy()
    for key in ('page', 'view', 'export'):
        view_params.pop(key, None)
    context['view_switch_params'] = view_params.urlencode()
