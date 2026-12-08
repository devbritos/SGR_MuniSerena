from django import forms
from django.db.models import Q
from django.utils import timezone
from django.urls import reverse

from personal.models import Position

from .models import Goal, Measuring, Period
from .periods import default_period


class MeasuringChoiceSelect(forms.Select):
    def create_option(self, name, value, label, selected, index, subindex=None, attrs=None):
        option = super().create_option(name, value, label, selected, index, subindex, attrs)
        item = getattr(value, 'instance', None)
        if item:
            option['attrs']['data-source'] = item.calculation_method
            option['attrs']['data-counts-weight'] = '1' if item.validity and not item.deleted_at else '0'
        return option


class MeasuringForm(forms.ModelForm):
    class Meta:
        model = Measuring
        fields = ['code', 'service', 'measurable_item', 'calculation_method', 'validity']
        widgets = {
            'calculation_method': forms.Select(attrs={'class': 'form-select'}),
            'code': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Ej.: MED-001',
                    'autocomplete': 'off',
                }
            ),
            'service': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Ej.: Atención de solicitudes vecinales',
                }
            ),
            'measurable_item': forms.Textarea(
                attrs={
                    'class': 'form-control',
                    'rows': 4,
                    'placeholder': 'Describe qué se contará o evaluará con este ítem.',
                }
            ),
            'validity': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
        }
        labels = {
            'code': 'Código del ítem',
            'service': 'Nombre del ítem de medición',
            'measurable_item': 'Descripción',
            'validity': 'Ítem activo',
        }
        help_texts = {
            'calculation_method': 'Los porcentajes de compromisos se actualizan desde la agenda. No requieren registrar otra actividad.',
            'code': 'Identificador único para reconocer este ítem en reportes y metas.',
            'service': 'Nombre breve que verán los funcionarios al registrar actividades.',
            'measurable_item': 'Indica qué resultado o actividad se medirá.',
            'validity': 'Solo los ítems activos estarán disponibles para nuevos registros.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['calculation_method'].required = False

    def clean_calculation_method(self):
        return self.cleaned_data.get('calculation_method') or self.instance.calculation_method or Measuring.Calculation.ACTIVITIES

    def clean(self):
        data = super().clean()
        method = data.get('calculation_method')
        if self.instance.pk and method != self.instance.calculation_method and Goal.objects.filter(measuring=self.instance, deleted_at__isnull=True).exists():
            self.add_error('calculation_method', 'Este indicador ya tiene metas. Crea otro indicador para cambiar el origen del cálculo sin alterar los períodos existentes.')
        if self.instance.pk and method in (Measuring.Calculation.COMMITMENTS_DONE, Measuring.Calculation.COMMITMENTS_PENDING):
            targets = Goal.objects.filter(measuring=self.instance, deleted_at__isnull=True).values_list('target_value', flat=True)
            if any(target <= 0 or target > 100 or (method == Measuring.Calculation.COMMITMENTS_PENDING and target >= 50) for target in targets):
                self.add_error('calculation_method', 'Revisa primero las metas asociadas: deben expresar un porcentaje válido (por ejemplo, 80 para cumplidos o 10 para pendientes).')
        return data

    def clean_code(self):
        code = (self.cleaned_data.get('code') or '').strip()
        if not code:
            raise forms.ValidationError('Debe ingresar el código del ítem.')
        return code

    def clean_service(self):
        service = (self.cleaned_data.get('service') or '').strip()
        if not service:
            raise forms.ValidationError('Debe ingresar el nombre del ítem.')
        return service


class GoalForm(forms.ModelForm):
    positions = forms.ModelMultipleChoiceField(
        queryset=Position.objects.none(),
        label='Cargos responsables',
        help_text=(
            'Los cargos marcados comparten esta meta. En edición se cargan '
            'automáticamente los cargos asociados.'
        ),
        widget=forms.CheckboxSelectMultiple(
            attrs={
                'class': 'form-check-input',
                'aria-describedby': 'id_positions_helptext',
            }
        ),
        error_messages={
            'required': 'Selecciona al menos un cargo responsable.',
        },
    )

    class Meta:
        model = Goal
        fields = [
            'measuring',
            'period',
            'weight',
            'validity',
            'target_value',
            'unity',
        ]
        widgets = {
            'measuring': MeasuringChoiceSelect(
                attrs={
                    'class': 'form-select',
                    'aria-describedby': 'id_measuring_helptext',
                }
            ),
            'period': forms.Select(
                attrs={
                    'class': 'form-select',
                    'aria-describedby': 'id_period_helptext',
                }
            ),
            'weight': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'min': '0',
                    'max': '100',
                    'step': '0.01',
                    'placeholder': 'Ej.: 25',
                }
            ),
            'validity': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'target_value': forms.NumberInput(
                attrs={
                    'class': 'form-control',
                    'min': '0.01',
                    'step': '0.01',
                    'placeholder': 'Ej.: 120',
                }
            ),
            'unity': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Ej.: atenciones',
                }
            ),
        }
        labels = {
            'measuring': 'Ítem de medición',
            'period': 'Período de medición',
            'weight': 'Ponderación (%)',
            'validity': 'Meta activa',
            'target_value': 'Valor de la meta',
            'unity': 'Unidad de medida',
        }
        help_texts = {
            'measuring': 'Ítem cuyo avance se calculará para cada cargo seleccionado.',
            'period': 'Período en el que se evaluará el cumplimiento.',
            'weight': 'Parte del resultado total que corresponde a esta meta. Por ejemplo, 25% equivale a una cuarta parte. La suma por cargo y período no puede superar 100%.',
            'validity': 'Las metas inactivas se conservan en el historial, pero no se consideran en el cálculo.',
            'target_value': 'Cantidad o porcentaje objetivo. Para compromisos: 80 significa 80% de cumplidos; 10 significa máximo 10% de pendientes.',
            'unity': 'Unidad usada para interpretar el valor objetivo, por ejemplo: atenciones o actividades.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        position_ids = []
        self.fields['unity'].required = False
        self.fields['unity'].help_text = 'Para los porcentajes de compromisos se completa automáticamente como %. Para cantidades, indica la unidad (por ejemplo, visitas).'
        if self.instance.pk:
            grouped_goals = (
                Goal.objects.filter(group_id=self.instance.group_id)
                if self.instance.group_id
                else Goal.objects.filter(pk=self.instance.pk)
            )
            position_ids = list(grouped_goals.values_list('position_id', flat=True))
            self.fields['positions'].initial = position_ids
        self.fields['positions'].queryset = Position.objects.filter(
            Q(validity=True, deleted_at__isnull=True) | Q(pk__in=position_ids)
        ).order_by('name')
        active_measuring = Measuring.objects.filter(
            validity=True,
            deleted_at__isnull=True,
        )
        if self.instance.pk:
            active_measuring = active_measuring | Measuring.objects.filter(
                pk=self.instance.measuring_id
            )
        self.fields['measuring'].queryset = active_measuring.distinct()
        self.fields['period'].queryset = self.fields['period'].queryset.filter(
            deleted_at__isnull=True,
        ).order_by('-start_date', '-pk')
        self.fields['period'].label_from_instance = lambda period: period.display_label
        self.fields['measuring'].label_from_instance = lambda measuring: measuring.service
        if self.instance.pk:
            self.fields['period'].disabled = True
            self.fields['period'].help_text = 'La meta conserva su período. Para otro trimestre, crea una meta nueva.'
        elif not self.initial.get('period'):
            current = default_period(Period.objects.all())
            if current:
                self.initial['period'] = current.pk

    @property
    def weight_allocation_data(self):
        goals = Goal.objects.filter(
            deleted_at__isnull=True, validity=True,
            measuring__validity=True, measuring__deleted_at__isnull=True,
            position__in=self.fields['positions'].queryset,
            period__in=self.fields['period'].queryset,
        )
        if self.instance.pk:
            if self.instance.group_id:
                goals = goals.exclude(group_id=self.instance.group_id)
            else:
                goals = goals.exclude(pk=self.instance.pk)
        return [
            {'position': goal.position_id, 'period': goal.period_id,
             'weight': str(goal.weight), 'name': goal.measuring.service,
             'url': reverse('configuration:goal_update', args=[goal.pk])}
            for goal in goals.select_related('measuring').order_by('measuring__service', 'pk')
        ]

    def clean(self):
        cleaned_data = super().clean()
        positions = cleaned_data.get('positions')
        measuring = cleaned_data.get('measuring')
        period = cleaned_data.get('period')
        weight = cleaned_data.get('weight')
        target = cleaned_data.get('target_value')
        if measuring and measuring.is_commitment_percentage:
            if target is not None and not 0 < target <= 100:
                self.add_error('target_value', 'Para compromisos, ingresa un porcentaje mayor a 0 y hasta 100. Ejemplo: 80 para un 80%.')
            if measuring.calculation_method == Measuring.Calculation.COMMITMENTS_PENDING and target is not None and target >= 50:
                self.add_error('target_value', 'El límite de pendientes debe ser menor al 50%; en el Excel es 10%.')
            cleaned_data['unity'] = '%'

        if not positions or not measuring or not period or weight is None:
            return cleaned_data

        if self.instance.pk:
            grouped_goals = (
                Goal.objects.filter(group_id=self.instance.group_id)
                if self.instance.group_id
                else Goal.objects.filter(pk=self.instance.pk)
            )
        else:
            grouped_goals = Goal.objects.none()

        for position in positions:
            if measuring.calculation_method == Measuring.Calculation.ATTENTIONS_DONE and cleaned_data.get('validity') and Goal.objects.filter(
                position=position, period=period, validity=True, deleted_at__isnull=True,
                measuring__calculation_method=Measuring.Calculation.ATTENTIONS_DONE, measuring__validity=True, measuring__deleted_at__isnull=True,
            ).exclude(pk__in=grouped_goals.values('pk')).exists():
                self.add_error('measuring', f'El cargo "{position.name}" ya tiene una meta de atenciones resueltas. Edita la existente para evitar duplicar el aporte.')
            existing_goals = Goal.objects.filter(
                position=position,
                measuring=measuring,
                period=period,
                deleted_at__isnull=True,
            ).exclude(pk__in=grouped_goals.values('pk'))
            if existing_goals.exists():
                self.add_error(
                    'positions',
                    (
                        f'El cargo "{position.name}" ya tiene una meta para '
                        'este ítem y período.'
                    ),
                )
                continue

            existing_weight = sum(
                Goal.objects.filter(
                    position=position,
                    period=period,
                    deleted_at__isnull=True,
                    validity=True, measuring__validity=True, measuring__deleted_at__isnull=True,
                ).exclude(pk__in=grouped_goals.values('pk')).values_list('weight', flat=True)
            )
            if cleaned_data.get('validity') and measuring.validity and not measuring.deleted_at and existing_weight + weight > 100:
                self.add_error(
                    'weight',
                    (
                        f'El cargo "{position.name}" ya tiene {existing_weight:g}% asignado '
                        f'en {period.display_label}. Con esta meta de {weight:g}%, '
                        f'el total sería {existing_weight + weight:g}% '
                        f'(excede el límite en {existing_weight + weight - 100:g} puntos porcentuales). '
                        f'Disponible para esta meta: {max(100 - existing_weight, 0):g}%. '
                        'Reduce este porcentaje o ajusta las otras metas del cargo en este período.'
                    ),
                )

        return cleaned_data

    def clean_weight(self):
        weight = self.cleaned_data.get('weight')
        if weight is None or weight < 0 or weight > 100:
            raise forms.ValidationError('El ponderador debe estar entre 0 y 100%.')
        return weight

    def clean_target_value(self):
        target = self.cleaned_data.get('target_value')
        if target is None or target <= 0:
            raise forms.ValidationError('La meta debe ser mayor que 0.')
        return target

    def clean_unity(self):
        measuring = self.cleaned_data.get('measuring')
        if measuring and measuring.is_commitment_percentage:
            return '%'
        if measuring and measuring.calculation_method == Measuring.Calculation.ATTENTIONS_DONE:
            return 'atenciones'
        unity = (self.cleaned_data.get('unity') or '').strip()
        if not unity:
            raise forms.ValidationError('Debe indicar la unidad de medida.')
        return unity


class PeriodForm(forms.ModelForm):
    kind = forms.ChoiceField(choices=[('quarter', 'Trimestre calendario'), ('custom', 'Fechas personalizadas')], required=False, label='Tipo de período', widget=forms.Select(attrs={'class': 'form-select'}))
    year = forms.IntegerField(required=False, min_value=1000, max_value=9999, label='Año', widget=forms.NumberInput(attrs={'class': 'form-control'}))
    quarter = forms.ChoiceField(choices=[('1', '1.º · Enero a marzo'), ('2', '2.º · Abril a junio'), ('3', '3.º · Julio a septiembre'), ('4', '4.º · Octubre a diciembre')], required=False, label='Trimestre', widget=forms.Select(attrs={'class': 'form-select'}))

    class Meta:
        model = Period
        fields = [
            'name',
            'start_date',
            'end_date',
            'status',
            'minimum_threshold',
            'maximum_computable_days',
            'version_parameter',
            'semaphore',
        ]
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-control', 'placeholder': 'Opcional: por ejemplo, Evaluación del equipo territorial'}),
            'start_date': forms.DateInput(
                attrs={
                    'type': 'date',
                    'class': 'form-control',
                    'autocomplete': 'off',
                }
            ),
            'end_date': forms.DateInput(
                attrs={
                    'type': 'date',
                    'class': 'form-control',
                    'autocomplete': 'off',
                }
            ),
            'status': forms.CheckboxInput(attrs={'class': 'form-check-input'}),
            'minimum_threshold': forms.NumberInput(
                attrs={'class': 'form-control', 'min': 0, 'step': 1}
            ),
            'maximum_computable_days': forms.NumberInput(
                attrs={'class': 'form-control', 'min': 1, 'readonly': True}
            ),
            'version_parameter': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Ej.: 2026',
                }
            ),
            'semaphore': forms.TextInput(
                attrs={
                    'class': 'form-control',
                    'placeholder': 'Ej.: SGR',
                }
            ),
        }
        labels = {
            'start_date': 'Fecha de inicio',
            'end_date': 'Fecha de término',
            'status': 'Habilitado para evaluación',
            'minimum_threshold': 'Umbral mínimo',
            'maximum_computable_days': 'Máximo de días computables',
            'version_parameter': 'Versión del parámetro',
            'semaphore': 'Parámetro del semáforo',
        }
        help_texts = {
            'start_date': 'Primer día incluido en el período de medición.',
            'end_date': 'Último día incluido. No puede ser anterior a la fecha de inicio.',
            'status': 'Permite usar esta configuración. Solo aparece vigente cuando hoy está entre sus fechas de inicio y término.',
            'minimum_threshold': 'Referencia interna heredada; no modifica los colores del semáforo.',
            'maximum_computable_days': 'Se calcula automáticamente contando la fecha de inicio y la de término.',
            'version_parameter': 'Etiqueta para identificar la versión de esta configuración.',
            'semaphore': 'Referencia interna de configuración. No modifica por sí sola los colores.',
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        today = timezone.localdate()
        for key in ('start_date', 'end_date', 'version_parameter', 'semaphore', 'maximum_computable_days', 'minimum_threshold'):
            self.fields[key].required = False
        self.dates_locked = bool(self.instance.pk and self.instance.goals.exists())
        if not self.instance.pk:
            self.initial.update(kind='quarter', year=today.year, quarter=str((today.month - 1) // 3 + 1), status=True)
        else:
            self.initial.update(kind='quarter' if self.instance.quarter_label else 'custom', year=self.instance.start_date.year,
                                quarter=str((self.instance.start_date.month - 1) // 3 + 1))
        if self.dates_locked:
            for key in ('kind', 'year', 'quarter', 'start_date', 'end_date'):
                self.fields[key].disabled = True
        self.order_fields(['kind', 'year', 'quarter', 'name', 'start_date', 'end_date', 'status',
                           'maximum_computable_days', 'version_parameter', 'semaphore', 'minimum_threshold'])

    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get('kind') == 'quarter':
            from calendar import monthrange
            from datetime import date
            year, quarter = cleaned_data.get('year'), cleaned_data.get('quarter')
            if not year:
                self.add_error('year', 'Indica el año del trimestre.')
            if not quarter:
                self.add_error('quarter', 'Selecciona el trimestre.')
            if year and quarter:
                month = int(quarter) * 3
                cleaned_data['start_date'] = date(year, month - 2, 1)
                cleaned_data['end_date'] = date(year, month, monthrange(year, month)[1])
        start_date = cleaned_data.get('start_date')
        end_date = cleaned_data.get('end_date')
        minimum_threshold = cleaned_data.get('minimum_threshold')

        if minimum_threshold is not None and minimum_threshold < 0:
            self.add_error(
                'minimum_threshold',
                'El umbral mínimo no puede ser negativo.',
            )
        if not start_date:
            self.add_error('start_date', 'Indica la fecha de inicio.')
        if not end_date:
            self.add_error('end_date', 'Indica la fecha de término.')
        for field, value in (('start_date', start_date), ('end_date', end_date)):
            if value and value.year < 1000:
                self.add_error(field, 'Usa un año de cuatro dígitos (1000 o posterior).')
        if start_date and end_date and end_date < start_date:
            self.add_error('end_date', 'La fecha de término no puede ser anterior a la de inicio.')
        elif start_date and end_date:
            cleaned_data['maximum_computable_days'] = (end_date - start_date).days + 1
            duplicates = Period.objects.filter(start_date=start_date, end_date=end_date, deleted_at__isnull=True).exclude(pk=self.instance.pk).exclude(semaphore='DEMO')
            if duplicates.exists() and cleaned_data.get('semaphore') != 'DEMO':
                self.add_error(None, 'Ya existe un período con estas fechas. Utiliza el existente para configurar las metas y evitar duplicados.')
        cleaned_data['minimum_threshold'] = minimum_threshold or 0

        return cleaned_data

    def clean_version_parameter(self):
        value = (self.cleaned_data.get('version_parameter') or '').strip()
        return value or str(self.cleaned_data.get('year') or timezone.localdate().year)

    def clean_semaphore(self):
        value = (self.cleaned_data.get('semaphore') or '').strip()
        return value or 'SGR'

    def save(self, commit=True):
        period = super().save(commit=False)
        period_days = (period.end_date - period.start_date).days + 1
        period.computable_days = period_days
        period.maximum_computable_days = period_days
        if commit:
            period.save()
            self.save_m2m()
        return period
