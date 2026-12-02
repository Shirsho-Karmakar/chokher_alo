import json
import logging
import mimetypes
from functools import wraps
from pathlib import Path
from urllib.parse import urlencode

from django import forms
from django.contrib import messages
from django.contrib.admin.models import ADDITION, CHANGE, DELETION, LogEntry
from django.contrib.contenttypes.models import ContentType
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.core.serializers.json import DjangoJSONEncoder
from django.db import IntegrityError, transaction
from django.db.models.deletion import Collector, ProtectedError, RestrictedError
from django.db.models import Q, Sum
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.utils.cache import patch_cache_control
from django.utils.crypto import constant_time_compare, salted_hmac
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.http import require_http_methods, require_safe

from apps.catalog.models import ProductVariant
from apps.prescriptions.forms import PrescriptionEyeValueForm
from apps.prescriptions.models import Prescription, PrescriptionEyeValue
from apps.prescriptions.notifications import queue_prescription_review_notifications
from apps.retail_orders import services as operations
from apps.retail_orders.forms import StaffOrderNoteForm, StaffPayAtStorePaymentForm, StaffShipmentForm
from apps.retail_orders.models import RetailOrder, RetailStockReservation
from apps.retail_orders.views import _load_staff_order_detail_queryset, _staff_allowed_actions
from apps.wholesale.models import WholesaleAccount
from .forms import AnalyticsPeriodForm, PrescriptionDeleteForm, PrescriptionReviewForm
from .analytics import business_analytics
from .resources import RESOURCES, SECTIONS

logger = logging.getLogger(__name__)


def owner_only(view):
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        user = request.user
        if not user.is_authenticated:
            response = redirect('/admin/login/?' + urlencode({'next': request.get_full_path()}))
        elif not user.is_active or not user.is_superuser or not user.is_staff:
            response = render(request, 'dashboard/denied.html', status=403)
        else:
            response = view(request, *args, **kwargs)
        patch_cache_control(response, private=True, no_store=True, max_age=0)
        response['X-Robots-Tag'] = 'noindex, nofollow'
        return response
    return wrapped


def page(request, template, title, active='overview', **context):
    return render(request, 'dashboard/' + template + '.html', {
        'title': title, 'active': active, **context,
    })


def paginate(request, queryset):
    return Paginator(queryset, 25).get_page(request.GET.get('page'))


def snapshot(instance, fields):
    result = {}
    for name in fields:
        field = instance._meta.get_field(name)
        value = getattr(instance, name)
        if field.many_to_many:
            value = list(value.order_by('pk').values_list('pk', flat=True)) if instance.pk else []
        elif field.is_relation:
            value = getattr(instance, field.attname)
        elif field.get_internal_type() == 'FileField':
            value = value.name
        result[name] = value
    return json.loads(json.dumps(result, cls=DjangoJSONEncoder))


def version(data):
    return salted_hmac('owner-dashboard-record', json.dumps(data, sort_keys=True, cls=DjangoJSONEncoder)).hexdigest()


def log_change(request, obj, summary, before, after, *, added=False):
    LogEntry.objects.log_action(
        user_id=request.user.pk,
        content_type_id=ContentType.objects.get_for_model(obj).pk,
        object_id=str(obj.pk), object_repr=str(obj)[:200],
        action_flag=ADDITION if added else CHANGE,
        change_message=json.dumps({'summary': summary, 'before': before, 'after': after}, cls=DjangoJSONEncoder),
    )


def wholesale_verification_snapshot(account):
    return {
        **snapshot(account, ('status', 'approved_by', 'approved_at', 'updated_at')),
        'phone_number': account.user.phone_number,
        'phone_verified': account.user.phone_verified,
        'user_active': account.user.is_active,
        'user_id': account.user_id,
    }


@owner_only
@require_safe
def wholesale_accounts(request):
    query = request.GET.get('q', '').strip()
    selected_status = request.GET.get('status', 'pending')
    accounts = WholesaleAccount.objects.select_related('user', 'approved_by')
    if query:
        accounts = accounts.filter(Q(user__phone_number__icontains=query.replace(' ', '')) | Q(user__first_name__icontains=query) | Q(user__last_name__icontains=query))
    if selected_status == 'pending':
        accounts = accounts.exclude(status=WholesaleAccount.Status.APPROVED)
    elif selected_status in WholesaleAccount.Status.values:
        accounts = accounts.filter(status=selected_status)
    rows = paginate(request, accounts)
    for account in rows:
        account.verification_version = version(wholesale_verification_snapshot(account))
    return page(request, 'wholesale', 'Wholesale accounts', active='wholesale', rows=rows,
                query=query, selected_status=selected_status, statuses=WholesaleAccount.Status.choices)


@owner_only
@require_http_methods(['POST'])
def wholesale_verify(request, pk, *, unverify=False):
    with transaction.atomic():
        account = get_object_or_404(WholesaleAccount.objects.select_for_update().select_related('user'), pk=pk)
        before = wholesale_verification_snapshot(account)
        if not constant_time_compare(request.POST.get('version', ''), version(before)) or request.POST.get('phone_number') != account.user.phone_number:
            return render(request, 'dashboard/wholesale_conflict.html', {'title': 'Account changed', 'active': 'wholesale'}, status=409)
        user = account.user
        if unverify:
            if account.is_approved:
                account.status = WholesaleAccount.Status.UNVERIFIED
                account.approved_by = None
                account.approved_at = None
                account.save(update_fields=['status', 'approved_by', 'approved_at', 'updated_at'])
                log_change(request, account, 'Removed wholesale verification and access', before, wholesale_verification_snapshot(account))
                messages.success(request, f'Wholesale verification removed for {user.phone_number}. Wholesale access is now blocked.')
            else:
                messages.info(request, f'{user.phone_number} is already unverified for wholesale access.')
        elif not user.is_active or not user.phone_verified or not user.phone_number or user.is_staff or user.is_superuser:
            messages.error(request, 'This account cannot be approved. It must have an active customer account with a verified login phone number.')
        elif account.is_approved:
            messages.info(request, f'{user.phone_number} is already verified for wholesale.')
        else:
            account.status = WholesaleAccount.Status.APPROVED
            account.approved_by = request.user
            account.approved_at = timezone.now()
            account.save(update_fields=['status', 'approved_by', 'approved_at', 'updated_at'])
            log_change(request, account, 'Verified registered phone number for wholesale access', before, wholesale_verification_snapshot(account))
            messages.success(request, f'Wholesale access verified for {user.phone_number}. The customer can now check their verification status to enter.')
    return redirect('dashboard:wholesale')


@owner_only
@require_safe
def overview(request):
    analytics_form = AnalyticsPeriodForm({'period': request.GET.get('period', '30')})
    valid_period = analytics_form.is_valid()
    period = analytics_form.cleaned_data['period'] if valid_period else '30'
    pending = Prescription.objects.filter(status__in=['pending', 'under_review'])
    active_orders = RetailOrder.objects.exclude(status__in=['delivered', 'cancelled', 'payment_failed'])
    paid = RetailOrder.objects.filter(payment_status='paid', created_at__date=timezone.localdate()).aggregate(total=Sum('grand_total_including_gst'))['total'] or 0
    response = page(request, 'overview', 'Your business at a glance',
        metrics=[('Active orders', active_orders.count(), '/admin-dashboard/orders/'),
                 ('Prescriptions to review', pending.count(), '/admin-dashboard/prescriptions/'),
                 ('Awaiting dispatch', RetailOrder.objects.filter(status='packed').count(), '/admin-dashboard/orders/?status=packed'),
                 ('Low stock variants', ProductVariant.objects.filter(stock_mode='quantity', is_active=True, stock_quantity__lte=3).count(), '/admin-dashboard/manage/variants/?low_stock=1')],
        paid_today=paid, recent_orders=RetailOrder.objects.select_related('user').order_by('-created_at')[:6],
        pending_prescriptions=pending.select_related('user').order_by('created_at')[:6],
        analytics_form=analytics_form, analytics=business_analytics(period) if valid_period else None)
    if not valid_period:
        response.status_code = 400
    return response


@owner_only
@require_safe
def prescriptions(request):
    rows = Prescription.objects.select_related('user', 'reviewed_by').all()
    status = request.GET.get('status', '')
    if status:
        if status not in Prescription.Status.values:
            raise Http404('Unknown prescription status.')
        rows = rows.filter(status=status)
    query = request.GET.get('q', '').strip()[:150]
    if query:
        match = Q(user__username__icontains=query) | Q(user__first_name__icontains=query) | Q(user__phone_number__icontains=query)
        if query.isascii() and query.isdecimal() and len(query) <= 18:
            match |= Q(pk=int(query))
        rows = rows.filter(match)
    return page(request, 'prescriptions', 'Prescription review', 'prescriptions', rows=paginate(request, rows), choices=Prescription.Status.choices, selected_status=status, query=query)


def prescription_snapshot(prescription):
    data = snapshot(prescription, ('status', 'customer_review_message', 'admin_notes'))
    data['eye_values'] = list(prescription.eye_values.order_by('eye').values(*('eye', *PrescriptionEyeValueForm.base_fields)))
    data['updated_at'] = prescription.updated_at.isoformat()
    return data


@owner_only
@require_http_methods(['GET', 'POST'])
def prescription_review(request, pk):
    # Lock through the complete review, including both eyes and the audit entry.
    with transaction.atomic():
        prescription = get_object_or_404(Prescription.objects.select_for_update(), pk=pk)
        before = prescription_snapshot(prescription)
        current_version = version(before)
        form = PrescriptionReviewForm(request.POST if request.method == 'POST' else None, instance=prescription, initial={'version': current_version})
        eyes = []
        for eye, label in PrescriptionEyeValue.Eye.choices:
            values = prescription.eye_values.filter(eye=eye).first()
            eye_form = PrescriptionEyeValueForm(request.POST if request.method == 'POST' else None, prefix=eye,
                initial={name: getattr(values, name) for name in PrescriptionEyeValueForm.base_fields} if values else {})
            eyes.append((eye, label, eye_form))
        response_status = 200
        if request.method == 'POST':
            valid = form.is_valid()
            for _, _, eye_form in eyes:
                valid = eye_form.is_valid() and valid
            if not constant_time_compare(request.POST.get('version', ''), current_version):
                form.add_error(None, 'This prescription changed in another tab. Reload it before saving again.')
                valid = False
                response_status = 409
            if valid:
                if form.cleaned_data['status'] == Prescription.Status.APPROVED and not any(f.has_written_values for _, _, f in eyes):
                    form.add_error(None, 'Enter the prescription values before approving this review.')
                    valid = False
            if valid:
                prescription = form.save(commit=False)
                prescription.reviewed_by = request.user
                prescription.reviewed_at = timezone.now()
                prescription.save()
                for eye, _, eye_form in eyes:
                    if eye_form.has_written_values:
                        value, _ = PrescriptionEyeValue.objects.get_or_create(prescription=prescription, eye=eye)
                        for name, field_value in eye_form.cleaned_data.items():
                            setattr(value, name, field_value)
                        value.save()
                    else:
                        prescription.eye_values.filter(eye=eye).delete()
                log_change(request, prescription, 'Reviewed prescription', before, prescription_snapshot(prescription))
                if before['status'] != prescription.status:
                    queue_prescription_review_notifications(prescription=prescription, previous_status=before['status'])
                messages.success(request, 'Prescription review saved.')
                return redirect('dashboard:prescription', pk=pk)
        response = page(request, 'prescription', f'Prescription #{pk}', 'prescriptions', prescription=prescription, form=form, eyes=eyes,
            linked_items=prescription.retail_order_items.select_related('order'),
            review_history=LogEntry.objects.filter(content_type=ContentType.objects.get_for_model(Prescription), object_id=str(pk)).select_related('user').order_by('-action_time')[:10])
        response.status_code = response_status
        return response


@owner_only
@require_safe
@xframe_options_sameorigin
def prescription_file(request, pk):
    prescription = get_object_or_404(Prescription, pk=pk)
    if not prescription.prescription_file:
        raise Http404('No file uploaded.')
    filename = f'prescription-{pk}' + Path(prescription.prescription_file.name).suffix.lower()
    try:
        file = prescription.prescription_file.open('rb')
    except FileNotFoundError:
        raise Http404('Prescription file not found.')
    response = FileResponse(file, as_attachment=request.GET.get('download') == '1', filename=filename,
        content_type=mimetypes.guess_type(filename)[0] or 'application/octet-stream')
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@owner_only
@require_http_methods(['GET', 'POST'])
def prescription_delete(request, pk):
    with transaction.atomic():
        prescription = get_object_or_404(Prescription.objects.select_for_update(), pk=pk)
        current_version = version({
            'id': pk, 'file': prescription.prescription_file.name,
            'review': prescription_snapshot(prescription),
        })
        form = PrescriptionDeleteForm(
            request.POST if request.method == 'POST' else None,
            initial={'version': current_version},
        )
        blocked = False
        try:
            Collector(using=prescription._state.db).collect([prescription])
        except (ProtectedError, RestrictedError):
            blocked = True
        response_status = 200
        if request.method == 'POST':
            if blocked:
                response_status = 409
            elif form.is_valid():
                if not constant_time_compare(form.cleaned_data['version'], current_version):
                    form.add_error(None, 'This prescription changed after you opened this page. Reload and check it before deleting.')
                    response_status = 409
                else:
                    storage = prescription.prescription_file.storage
                    filename = prescription.prescription_file.name
                    try:
                        with transaction.atomic():
                            # Keep a minimal audit entry, without copying the
                            # deleted prescription values or customer notes.
                            entry = LogEntry.objects.create(
                                user_id=request.user.pk,
                                content_type=ContentType.objects.get_for_model(Prescription),
                                object_id=str(pk), object_repr=f'Prescription #{pk}',
                                action_flag=DELETION,
                                change_message=json.dumps({
                                    'summary': f'Deleted prescription #{pk}',
                                    'before': {'prescription_id': pk, 'file_name': filename},
                                    'after': {'deleted': True, 'file_removed': False},
                                }),
                            )
                            prescription.delete()
                    except (ProtectedError, RestrictedError, IntegrityError):
                        # A cart/order may have acquired a reference after the
                        # confirmation page was opened. Preserve the file too.
                        blocked = True
                        response_status = 409
                    else:
                        def remove_uploaded_file():
                            audit = json.loads(entry.change_message)
                            try:
                                if filename:
                                    storage.delete(filename)
                            except Exception:
                                logger.exception('Storage cleanup failed for deleted prescription %s', pk)
                                messages.warning(request, 'The prescription was deleted, but its uploaded file could not be removed. File cleanup still needs attention.')
                            else:
                                audit['after']['file_removed'] = True
                                messages.success(request, f'Prescription #{pk} and its uploaded file were deleted.')
                            LogEntry.objects.filter(pk=entry.pk).update(change_message=json.dumps(audit))
                        # Files cannot be rolled back. Delete only after the
                        # record and audit entry have committed successfully.
                        transaction.on_commit(remove_uploaded_file)
                        return redirect('dashboard:prescriptions')
            else:
                response_status = 400
        response = page(request, 'prescription_delete', f'Delete prescription #{pk}', 'prescriptions',
            prescription=prescription, form=form, blocked=blocked)
        response.status_code = response_status
        return response


@owner_only
@require_safe
def orders(request):
    rows = RetailOrder.objects.select_related('user').order_by('-created_at')
    status = request.GET.get('status', '')
    if status:
        if status not in RetailOrder.Status.values:
            raise Http404('Unknown order status.')
        rows = rows.filter(status=status)
    query = request.GET.get('q', '').strip()[:150]
    if query:
        rows = rows.filter(Q(order_number__icontains=query) | Q(user__phone_number__icontains=query) | Q(user__first_name__icontains=query) | Q(user__username__icontains=query))
    return page(request, 'orders', 'Orders & fulfillment', 'orders', rows=paginate(request, rows), choices=RetailOrder.Status.choices, selected_status=status, query=query)


ORDER_ACTIONS = {
    'start_processing': ('Start processing', operations.start_order_processing),
    'start_production': ('Start lens production', operations.start_order_production),
    'mark_packed': ('Mark as packed', operations.mark_order_packed),
    'mark_ready_for_pickup': ('Ready for pickup', operations.mark_order_ready_for_pickup),
    'mark_shipped': ('Mark as dispatched', operations.mark_order_shipped),
    'mark_delivered': ('Mark as delivered / collected', operations.mark_order_delivered),
    'record_store_payment': ('Record store payment', operations.mark_pay_at_store_paid),
}


@owner_only
@require_http_methods(['GET', 'POST'])
def order_detail(request, number):
    order = get_object_or_404(_load_staff_order_detail_queryset(), order_number=number)
    available = _staff_allowed_actions(order)
    action = request.POST.get('action', '') if request.method == 'POST' else ''
    actions = []
    for key in available['order_actions']:
        label, _ = ORDER_ACTIONS[key]
        if key == 'mark_delivered' and order.fulfillment_method == RetailOrder.FulfillmentMethod.STORE_PICKUP:
            label = 'Mark as collected'
        form_type = StaffShipmentForm if key == 'mark_shipped' else StaffPayAtStorePaymentForm if key == 'record_store_payment' else StaffOrderNoteForm
        form = form_type(request.POST if request.method == 'POST' and key == action else None)
        form.fields['note'].widget.attrs['rows'] = 3
        actions.append({'key': key, 'label': label, 'form': form})
    if request.method == 'POST':
        selected = next((a for a in actions if a['key'] == action), None)
        if selected is None:
            messages.error(request, 'That action is not available for this order. Its status may have changed.')
        elif selected['form'].is_valid():
            try:
                with transaction.atomic():
                    updated = ORDER_ACTIONS[action][1](order=order, actor=request.user, **selected['form'].cleaned_data)
                    log_change(request, updated, selected['label'],
                        snapshot(order, ('status', 'payment_status')),
                        snapshot(updated, ('status', 'payment_status')))
                messages.success(request, 'Order updated. The customer can see the new tracking status.')
                return redirect('dashboard:order', number=number)
            except (operations.RetailOrderOperationError, ValidationError) as exc:
                selected['form'].add_error(None, str(exc))
    return page(request, 'order', order.order_number, 'orders', order=order, actions=actions,
        history=order.status_history.select_related('changed_by').order_by('-created_at'))


@owner_only
@require_safe
def section(request, section):
    if section not in SECTIONS:
        raise Http404('Unknown section.')
    title, description = SECTIONS[section]
    return page(request, 'section', title, section, description=description,
        resources=[(key, value, value.model.objects.count()) for key, value in RESOURCES.items() if value.section == section])


def resource_config(resource):
    if resource not in RESOURCES:
        raise Http404('Unknown management section.')
    return RESOURCES[resource]


def validate_reserved_stock(form, config, pk):
    if config.model is not ProductVariant or not pk:
        return
    reserved = RetailStockReservation.objects.filter(
        product_variant_id=pk, status=RetailStockReservation.Status.ACTIVE,
    ).filter(Q(expires_at__isnull=True) | Q(expires_at__gt=timezone.now())).aggregate(total=Sum('quantity'))['total'] or 0
    if not reserved:
        return
    if form.cleaned_data.get('stock_mode') != ProductVariant.StockMode.QUANTITY:
        form.add_error('stock_mode', 'Keep quantity tracking enabled while stock is reserved for open orders.')
    if form.cleaned_data.get('stock_quantity', 0) < reserved:
        form.add_error('stock_quantity', f'At least {reserved} units are reserved for open orders. Stock cannot be lower than this.')


@owner_only
@require_safe
def records(request, resource):
    config = resource_config(resource)
    rows = config.model.objects.all().order_by('-pk')
    relation_fields = [name for name in config.columns if config.model._meta.get_field(name).is_relation]
    if relation_fields:
        rows = rows.select_related(*relation_fields)
    query = request.GET.get('q', '').strip()[:150]
    if query:
        condition = Q()
        for field in config.search:
            condition |= Q(**{field + '__icontains': query})
        rows = rows.filter(condition)
    if resource == 'variants' and request.GET.get('low_stock') == '1':
        rows = rows.filter(stock_mode='quantity', is_active=True, stock_quantity__lte=3)
    result = paginate(request, rows)
    display_rows = []
    for obj in result:
        cells = []
        for field in config.columns:
            value = getattr(obj, 'get_' + field + '_display', lambda: getattr(obj, field))()
            cells.append('Yes' if value is True else 'No' if value is False else '—' if value is None else str(value))
        display_rows.append((obj.pk, cells))
    return page(request, 'records', config.title, config.section, resource=resource, config=config, rows=result, display_rows=display_rows,
        headings=[config.model._meta.get_field(name).verbose_name for name in config.columns], query=query)


@owner_only
@require_http_methods(['GET', 'POST'])
def record_edit(request, resource, pk=None):
    config = resource_config(resource)
    with transaction.atomic():
        instance = get_object_or_404(config.model.objects.select_for_update(), pk=pk) if pk else None
        before = snapshot(instance, config.fields) if instance else {}
        form_type = forms.modelform_factory(config.model, fields=config.fields)
        form = form_type(request.POST if request.method == 'POST' else None, request.FILES if request.method == 'POST' else None, instance=instance)
        for field in form.fields.values():
            if isinstance(field.widget, forms.Textarea):
                field.widget.attrs['rows'] = 4
        response_status = 200
        if request.method == 'POST' and form.is_valid():
            validate_reserved_stock(form, config, pk)
            if pk and not constant_time_compare(request.POST.get('version', ''), version(before)):
                form.add_error(None, 'This record changed in another tab. Reload before saving again.')
                response_status = 409
            elif not form.errors:
                try:
                    with transaction.atomic():
                        obj = form.save()
                        log_change(request, obj, f'{"Updated" if pk else "Created"} {config.title}', before, snapshot(obj, config.fields), added=not pk)
                    messages.success(request, 'Changes saved.')
                    return redirect('dashboard:edit', resource=resource, pk=obj.pk)
                except (ValidationError, IntegrityError) as exc:
                    form.add_error(None, ' '.join(exc.messages) if isinstance(exc, ValidationError) else 'This change conflicts with an existing record. Check the values and try again.')
        response = page(request, 'edit', ('Edit ' if pk else 'Add ') + config.title, config.section,
            config=config, resource=resource, form=form, record=instance, version=version(before))
        response.status_code = response_status
        return response


@owner_only
@require_safe
def activity(request):
    rows = paginate(request, LogEntry.objects.select_related('user', 'content_type').order_by('-action_time'))
    for row in rows:
        try:
            audit = json.loads(row.change_message)
            row.dashboard_summary = audit.get('summary', row.get_change_message()) if isinstance(audit, dict) else row.get_change_message()
            row.dashboard_details = json.dumps(audit, indent=2) if isinstance(audit, dict) else ''
        except (ValueError, TypeError):
            row.dashboard_summary = row.get_change_message()
            row.dashboard_details = ''
    return page(request, 'activity', 'Activity history', 'activity', rows=rows)
