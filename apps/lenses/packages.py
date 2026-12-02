"""Explicit customer package categories backed by the live lens catalogue."""
from .models import LensSpecification


def package_family(lens):
    if lens.package_type in {
        LensSpecification.PackageType.ANTI_GLARE,
        LensSpecification.PackageType.BLUE_CUT,
    }:
        return "power" if lens.is_powered else "zero"
    if lens.is_powered and lens.package_type:
        return "multifocal"
    return None


def package_coatings(lens):
    return tuple(coating for coating in lens.coatings.all() if coating.is_active)
