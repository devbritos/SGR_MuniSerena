from datetime import datetime, time, timedelta
from django.db.models import Count
from django.utils import timezone


def completed_attention_counts(functionaries, period):
    """Cada atención resuelta cuenta una vez, en el período de su cierre."""
    from atenciones.models import Attention
    counts = {fn.pk: 0 for fn in functionaries}
    start = timezone.make_aware(datetime.combine(period.start_date, time.min))
    filters = {'closed_at__gte': start}
    if period.end_date.year < 9999 or period.end_date.month != 12 or period.end_date.day != 31:
        filters['closed_at__lt'] = timezone.make_aware(datetime.combine(period.end_date + timedelta(days=1), time.min))
    rows = Attention.objects.filter(
        status=Attention.Status.CLOSED, closure_outcome=Attention.Outcome.RESOLVED,
        completion_functionary_id__in=counts, deleted_at__isnull=True, **filters,
    ).exclude(closure_details='').order_by().values('completion_functionary_id').annotate(total=Count('pk'))
    for row in rows:
        counts[row['completion_functionary_id']] = row['total']
    return counts
