from django.core.exceptions import ValidationError
from django.db import models
from core.models import BaseModel
from django.utils import timezone


class Period(BaseModel):
    name = models.CharField(max_length=100, blank=True, verbose_name='Nombre del período')
    start_date = models.DateField()
    end_date = models.DateField()
    computable_days = models.IntegerField()
    status = models.BooleanField(default=True)
    version_parameter = models.CharField(max_length=10)
    minimum_threshold = models.IntegerField()
    maximum_computable_days = models.IntegerField()
    semaphore = models.CharField(max_length=10)

    def clean(self):
        super().clean()
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValidationError(
                {"end_date": "La fecha de término no puede ser anterior a la de inicio."}
            )

    def __str__(self):
        return self.name or self.quarter_label or f"{self.start_date} al {self.end_date}"

    def _dates(self):
        return (self._meta.get_field('start_date').to_python(self.start_date),
                self._meta.get_field('end_date').to_python(self.end_date))

    @property
    def is_current(self):
        today = timezone.localdate()
        start, end = self._dates()
        return bool(self.status and not self.deleted_at and start and end and start <= today <= end)

    @property
    def display_state(self):
        if self.deleted_at:
            return 'Archivado'
        if self.semaphore == 'DEMO':
            return 'Demostración'
        today = timezone.localdate()
        start, end = self._dates()
        if not start or not end:
            return 'Sin fechas'
        if end < today:
            return 'Finalizado'
        if not self.status:
            return 'Deshabilitado'
        if start > today:
            return 'Programado'
        return 'Vigente'

    @property
    def display_label(self):
        title = self.name or self.quarter_label
        start, end = self._dates()
        if not start or not end:
            return title or 'Período sin fechas'
        dates = f'{start:%d/%m/%Y} al {end:%d/%m/%Y}'
        return f'{title + " · " if title else ""}{dates} · {self.display_state}'

    @property
    def quarter_label(self):
        from calendar import monthrange
        from datetime import date
        first, last = self._dates()
        if not first or not last:
            return ''
        quarter = (first.month - 1) // 3 + 1
        start = date(first.year, (quarter - 1) * 3 + 1, 1)
        end_month = quarter * 3
        end = date(start.year, end_month, monthrange(start.year, end_month)[1])
        return f'{quarter}.º trimestre de {start.year}' if first == start and last == end else ''


class Measuring(BaseModel):
    class Calculation(models.TextChoices):
        ACTIVITIES = 'ACTIVITIES', 'Cantidad de actividades validadas'
        COMMITMENTS_DONE = 'COMMITMENTS_DONE', 'Porcentaje de compromisos cumplidos'
        COMMITMENTS_PENDING = 'COMMITMENTS_PENDING', 'Porcentaje de compromisos pendientes'
        ATTENTIONS_DONE = 'ATTENTIONS_DONE', 'Cantidad de atenciones resueltas'

    calculation_method = models.CharField(
        max_length=24, choices=Calculation.choices, default=Calculation.ACTIVITIES,
        verbose_name='Cómo se obtiene el avance',
    )
    code = models.CharField(
        max_length=30,
        unique=True,
        null=True,
        blank=True,
        verbose_name='Código',
    )
    service = models.CharField(max_length=100, verbose_name='Nombre')
    measurable_item = models.CharField(
        max_length=500,
        blank=True,
        verbose_name='Descripción',
    )
    validity = models.BooleanField(default=True, verbose_name='Activo')

    @property
    def is_commitment_percentage(self):
        return self.calculation_method in (self.Calculation.COMMITMENTS_DONE, self.Calculation.COMMITMENTS_PENDING)

    class Meta:
        verbose_name = 'Ítem de medición'
        verbose_name_plural = 'Ítems de medición'

    def __str__(self):
        return f"{self.service} – {self.measurable_item}"


from decimal import Decimal

class Goal(BaseModel):
    #meta
    target_value = models.DecimalField(max_digits=10, decimal_places=2)
    #ponderator
    weight = models.DecimalField(max_digits=5, decimal_places=2)
    unity = models.CharField(max_length=50)
    validity = models.BooleanField(default=True)

    position = models.ForeignKey('personal.Position', on_delete=models.PROTECT, related_name='goals')
    period = models.ForeignKey('Period', on_delete=models.PROTECT, related_name='goals')
    measuring = models.ForeignKey('Measuring', on_delete=models.PROTECT, related_name='goals')
    group_id = models.UUIDField(null=True, blank=True, db_index=True, editable=False)

    class Meta:
        verbose_name = 'Meta'
        verbose_name_plural = 'Metas'
        constraints = [
            models.UniqueConstraint(
                fields=['position', 'measuring', 'period'],
                name='unique_goal_per_position_measuring_period',
            )
        ]

    def clean(self):
        super().clean()
        if self.position_id and self.period_id and self.measuring_id and self.validity and self.measuring.validity and not self.measuring.deleted_at:
            otras_metas = Goal.objects.filter(
                position=self.position,
                period=self.period,
                deleted_at__isnull=True,
                validity=True, measuring__validity=True, measuring__deleted_at__isnull=True,
            ).exclude(pk=self.pk)
            if self.group_id:
                otras_metas = otras_metas.exclude(group_id=self.group_id)
            if self.measuring.calculation_method == Measuring.Calculation.ATTENTIONS_DONE and otras_metas.filter(measuring__calculation_method=Measuring.Calculation.ATTENTIONS_DONE).exists():
                raise ValidationError({'measuring': 'Este cargo y período ya tienen una meta activa de atenciones resueltas. Edita esa meta para evitar contarlas dos veces.'})
            suma_actual = sum(g.weight for g in otras_metas) + (self.weight or Decimal('0'))
            if suma_actual > Decimal('100'):
                raise ValidationError(
                    {'weight': f'La suma de ponderadores para este cargo y período supera 100% (actual: {suma_actual}%).'}
                )

    def __str__(self):
        return f"{self.position} · {self.measuring} · {self.period}"
