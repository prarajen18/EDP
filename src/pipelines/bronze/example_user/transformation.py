"""Transformation contract for generated example users."""

from shared.transform.handlers import identity_transform, no_validation
from shared.transform.models import TransformationHandler

from .source import generate

HANDLER = TransformationHandler(
    inputs=frozenset(),
    outputs=frozenset({"users"}),
    transform=identity_transform,
    validate_inputs=no_validation,
    validate_outputs=no_validation,
    generate=generate,
)
