import mimetypes
from pathlib import Path

from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import FileResponse, Http404, JsonResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_GET, require_POST

from .forms import (
    ManualPrescriptionForm,
    PrescriptionEyeValueForm,
    PrescriptionUploadForm,
)
from .models import Prescription, PrescriptionEyeValue
from .notifications import (
    queue_prescription_submitted_notifications,
)


def _form_errors(form):
    return form.errors.get_json_data(
        escape_html=True,
    )


def _decimal_value(value):
    if value is None:
        return None

    return str(value)


def _serialize_eye_value(eye_value):
    return {
        "eye": eye_value.eye,
        "eye_label": eye_value.get_eye_display(),
        "sphere": _decimal_value(eye_value.sphere),
        "cylinder": _decimal_value(eye_value.cylinder),
        "axis": eye_value.axis,
        "add_power": _decimal_value(eye_value.add_power),
        "distance_pd_mm": _decimal_value(
            eye_value.distance_pd_mm
        ),
        "near_pd_mm": _decimal_value(
            eye_value.near_pd_mm
        ),
        "prism_diopters": _decimal_value(
            eye_value.prism_diopters
        ),
        "prism_base": eye_value.prism_base or None,
        "prism_base_label": (
            eye_value.get_prism_base_display()
            if eye_value.prism_base
            else None
        ),
    }


def _serialize_prescription(
    prescription,
    *,
    include_eye_values=True,
):
    data = {
        "id": prescription.pk,
        "status": prescription.status,
        "status_label": prescription.get_status_display(),
        "customer_notes": prescription.customer_notes,
        "customer_review_message": (
            prescription.customer_review_message or None
        ),
        "is_approved": prescription.is_approved,
        "created_at": prescription.created_at.isoformat(),
        "updated_at": prescription.updated_at.isoformat(),
        "reviewed_at": (
            prescription.reviewed_at.isoformat()
            if prescription.reviewed_at
            else None
        ),
        "source": prescription.source,
        "file_download_url": reverse(
            "prescriptions:file_download",
            kwargs={"prescription_id": prescription.pk},
        ) if prescription.prescription_file else None,
    }

    if include_eye_values:
        data["eye_values"] = [
            _serialize_eye_value(eye_value)
            for eye_value in prescription.eye_values.all()
        ]

    return data


def _accessible_prescription(*, user, prescription_id):
    queryset = Prescription.objects.prefetch_related(
        "eye_values"
    )

    if (
        user.is_superuser
        or (
            user.is_staff
            and user.has_perm(
                "prescriptions.view_prescription"
            )
        )
    ):
        return get_object_or_404(
            queryset,
            pk=prescription_id,
        )

    return get_object_or_404(
        queryset,
        pk=prescription_id,
        user=user,
        customer_archived_at__isnull=True,
    )


@login_required
@require_POST
def upload_prescription(request, manual=False):
    if manual:
        prescription_form = ManualPrescriptionForm(
            request.POST, instance=Prescription(source=Prescription.Source.MANUAL),
        )
    else:
        prescription_form = PrescriptionUploadForm(request.POST, request.FILES)
    right_eye_form = PrescriptionEyeValueForm(
        request.POST,
        prefix="right",
    )
    left_eye_form = PrescriptionEyeValueForm(
        request.POST,
        prefix="left",
    )

    forms = {
        "prescription": prescription_form,
        "right_eye": right_eye_form,
        "left_eye": left_eye_form,
    }

    forms_are_valid = all([form.is_valid() for form in forms.values()])
    if manual:
        for eye_form in (right_eye_form, left_eye_form):
            if eye_form.cleaned_data.get("sphere") is None:
                eye_form.add_error("sphere", "Enter sphere for this eye, including 0 if there is no spherical power.")
            if not eye_form.errors and eye_form.cleaned_data.get("cylinder") is None:
                eye_form.cleaned_data["cylinder"] = 0
            if request.POST.get("lens_type") == "multifocal" and eye_form.cleaned_data.get("add_power") is None:
                eye_form.add_error("add_power", "Enter ADD power for bifocal or progressive lenses.")
            elif request.POST.get("lens_type") == "multifocal" and eye_form.cleaned_data.get("add_power", 0) <= 0:
                eye_form.add_error("add_power", "ADD power must be positive.")
        forms_are_valid = forms_are_valid and not right_eye_form.errors and not left_eye_form.errors

    if not forms_are_valid:
        return JsonResponse(
            {
                "ok": False,
                "error": {
                    "code": "invalid_prescription",
                    "message": (
                        "Correct the prescription information "
                        "and try again."
                    ),
                    "fields": {
                        name: _form_errors(form)
                        for name, form in forms.items()
                        if form.errors
                    },
                },
            },
            status=400,
        )

    with transaction.atomic():
        prescription = prescription_form.save(commit=False)
        prescription.user = request.user
        prescription.status = Prescription.Status.PENDING
        prescription.save()

        eye_forms = (
            (
                PrescriptionEyeValue.Eye.RIGHT,
                right_eye_form,
            ),
            (
                PrescriptionEyeValue.Eye.LEFT,
                left_eye_form,
            ),
        )

        for eye, eye_form in eye_forms:
            if not eye_form.has_written_values:
                continue

            PrescriptionEyeValue.objects.create(
                prescription=prescription,
                eye=eye,
                **eye_form.cleaned_data,
            )

        queue_prescription_submitted_notifications(
            prescription
        )

    prescription = (
        Prescription.objects
        .prefetch_related("eye_values")
        .get(pk=prescription.pk)
    )

    return JsonResponse(
        {
            "ok": True,
            "prescription": _serialize_prescription(
                prescription
            ),
        },
        status=201,
    )


@login_required
@require_GET
def prescription_list(request):
    prescriptions = (
        Prescription.objects
        .filter(
            user=request.user,
            customer_archived_at__isnull=True,
        )
        .prefetch_related("eye_values")
        .order_by("-created_at")
    )

    return JsonResponse(
        {
            "ok": True,
            "prescriptions": [
                _serialize_prescription(prescription)
                for prescription in prescriptions
            ],
        }
    )


@login_required
@require_GET
def prescription_detail(request, prescription_id):
    prescription = _accessible_prescription(
        user=request.user,
        prescription_id=prescription_id,
    )

    return JsonResponse(
        {
            "ok": True,
            "prescription": _serialize_prescription(
                prescription
            ),
        }
    )


@login_required
@require_POST
def remove_prescription(request, prescription_id):
    prescription = get_object_or_404(
        Prescription,
        pk=prescription_id,
        user=request.user,
        customer_archived_at__isnull=True,
    )

    # If this prescription is attached to an OPEN retail cart, remove
    # those unfinished cart items too. Historical orders are retained.
    for configuration in prescription.powered_cart_configurations.filter(
        cart_item__cart__user=request.user,
        cart_item__cart__status="open",
    ).select_related("cart_item"):
        configuration.cart_item.delete()

    if hasattr(prescription, "owned_frame_cart_services"):
        for service in prescription.owned_frame_cart_services.filter(
            cart_item__cart__user=request.user,
            cart_item__cart__status="open",
        ).select_related("cart_item"):
            service.cart_item.delete()

    prescription.customer_archived_at = timezone.now()
    prescription.save(update_fields=["customer_archived_at"])

    return JsonResponse({
        "ok": True,
        "prescription_id": prescription.pk,
        "removed_from_account": True,
    })


@login_required
@require_GET
def prescription_file_download(
    request,
    prescription_id,
):
    prescription = _accessible_prescription(
        user=request.user,
        prescription_id=prescription_id,
    )

    if not prescription.prescription_file:
        raise Http404("Prescription file not found.")

    original_extension = Path(
        prescription.prescription_file.name
    ).suffix.lower()

    download_name = (
        f"prescription-{prescription.pk}"
        f"{original_extension}"
    )

    content_type, _ = mimetypes.guess_type(download_name)


    inline_preview = request.GET.get("inline") == "1"

    response = FileResponse(
        prescription.prescription_file.open("rb"),
        as_attachment=not inline_preview,
        filename=download_name,
        content_type=(
            content_type or "application/octet-stream"
        ),
    )

    response["X-Content-Type-Options"] = "nosniff"
    response["Cache-Control"] = (
        "private, no-store, max-age=0"
    )

    return response
