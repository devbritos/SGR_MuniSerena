from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from configuration.models import Measuring


class Command(BaseCommand):
    help = 'Agrega el indicador automático de atenciones resueltas sin asignar metas o ponderaciones a cargos.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true')

    @transaction.atomic
    def handle(self, *args, **options):
        item, created = Measuring.objects.get_or_create(code='ATENCIONES-RESUELTAS', defaults={
            'service': 'Atenciones resueltas',
            'calculation_method': Measuring.Calculation.ATTENTIONS_DONE,
            'measurable_item': 'Cuenta una vez cada atención cerrada como Solicitud resuelta en el período de su cierre. Se acredita al responsable del seguimiento o, si no existe, a quien registró la atención.',
        })
        if item.calculation_method != Measuring.Calculation.ATTENTIONS_DONE:
            raise CommandError('El código ya tiene otro cálculo. No se modifica para proteger sus metas existentes.')
        if item.deleted_at or not item.validity:
            raise CommandError('El indicador existe pero está desactivado. No se reactiva automáticamente.')
        self.stdout.write(f'{"CREADO" if created else "EXISTENTE"}: {item.service} ({item.code}). Configura su meta y ponderación por cargo y período.')
        if options['dry_run']:
            transaction.set_rollback(True)
            self.stdout.write('Simulación: no se guardaron cambios.')
