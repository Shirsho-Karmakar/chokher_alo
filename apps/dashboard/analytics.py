"""Business analytics from saved retail records; no visitor estimates."""
from datetime import datetime, time, timedelta

from django.db.models import Count, Sum
from django.utils import timezone

from apps.prescriptions.models import Prescription
from apps.retail_orders.models import RetailOrder


PERIODS = (
    ('30', 'Last 30 days'),
    ('7', 'Last 7 days'),
    ('today', 'Today'),
    ('all', 'All time'),
)
COLORS = (
    '#176b5b', '#467bb4', '#c68027', '#8e63ad', '#c45664',
    '#4b8c96', '#768b3c', '#a3754a', '#576c85', '#a24e88', '#596761',
)


def pie_chart(key, title, rows, choices, noun):
    counts = {row['category']: row['count'] for row in rows}
    total = sum(counts.values())
    segments, stops = [], []
    cumulative = 0
    # Choice order keeps colours stable when a category has no records.
    for index, (value, label) in enumerate(choices):
        count = counts.get(value, 0)
        if not count:
            continue
        color = COLORS[index % len(COLORS)]
        start = cumulative / total * 100
        cumulative += count
        end = cumulative / total * 100
        stops.append(f'{color} {start:.6f}% {end:.6f}%')
        segments.append({'label': label, 'count': count, 'percent': f'{count / total * 100:.1f}', 'color': color})
    return {
        'key': key, 'title': title, 'total': total, 'noun': noun,
        'segments': segments, 'gradient': ', '.join(stops),
        'description': title + ': ' + (', '.join(f"{s['label']}: {s['count']} ({s['percent']}%)" for s in segments) if segments else 'No data in this period.'),
    }


def breakdown(queryset, field):
    return [
        {'category': row[field], 'count': row['count']}
        for row in queryset.values(field).order_by(field).annotate(count=Count('pk'))
    ]


def business_analytics(period):
    now = timezone.now()
    orders = RetailOrder.objects.filter(created_at__lte=now)
    prescriptions = Prescription.objects.filter(created_at__lte=now)
    if period != 'all':
        days = 1 if period == 'today' else int(period)
        start_day = timezone.localdate(now) - timedelta(days=days - 1)
        start = timezone.make_aware(datetime.combine(start_day, time.min))
        orders = orders.filter(created_at__gte=start)
        prescriptions = prescriptions.filter(created_at__gte=start)
    paid_total = orders.filter(payment_status=RetailOrder.PaymentStatus.PAID).aggregate(
        total=Sum('grand_total_including_gst'),
    )['total'] or 0
    return {
        'charts': [
            pie_chart('order-status', 'Order status', breakdown(orders, 'status'), RetailOrder.Status.choices, 'orders'),
            pie_chart('payment-methods', 'Payment methods', breakdown(orders, 'payment_method'), RetailOrder.PaymentMethod.choices, 'orders'),
            pie_chart('prescription-status', 'Prescription reviews', breakdown(prescriptions, 'status'), Prescription.Status.choices, 'uploads'),
        ],
        'paid_total': paid_total,
        'customer_count': orders.values('user_id').distinct().count(),
        'period_label': dict(PERIODS)[period],
    }
