from django.utils import timezone


def default_period(periods, today=None):
    """Preferir un período habilitado en fecha; nunca escoger uno futuro o DEMO."""
    today = today or timezone.localdate()
    available = periods.filter(deleted_at__isnull=True, status=True).exclude(semaphore='DEMO')
    current = available.filter(start_date__lte=today, end_date__gte=today).order_by('-start_date', '-pk').first()
    if current:
        return current
    return available.filter(end_date__lt=today).order_by('-end_date', '-start_date', '-pk').first()
