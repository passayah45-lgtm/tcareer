"""Use ordinary in-memory samples; no customer content or storage writes."""
from io import BytesIO
from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

from apps.organizations.services import EnterpriseOrganizationService
from apps.profiles.lesson_file_codec import image


def sample(kind):
    out = BytesIO()
    with Image.new("RGB", (32, 32)) as source:
        source.save(out, kind)
    return out.getvalue()


@pytest.mark.parametrize("ext,mime,kind", [
    ("PNG", "image/png", "PNG"),
    ("jpg", "image/jpeg", "JPEG"),
    ("jpeg", "image/jpeg", "JPEG"),
    ("webp", "image/webp", "WEBP"),
    ("ico", "image/x-icon", "ICO"),
    ("ico", "image/vnd.microsoft.icon", "ICO"),
])
def test_branding_supported_types_leave_file_readable(ext, mime, kind):
    data = sample(kind)
    upload = SimpleUploadedFile("logo." + ext, data, content_type=mime)
    EnterpriseOrganizationService.validate_branding_image(upload)
    assert upload.read() == data


@pytest.mark.parametrize("kind,mime", [("TIFF", "image/png"), ("JPEG", "image/png"), ("PNG", "image/jpeg")])
def test_branding_rejects_nonmatching_content(kind, mime):
    upload = SimpleUploadedFile("logo.png", sample(kind), content_type=mime)
    with pytest.raises(ValidationError):
        EnterpriseOrganizationService.validate_branding_image(upload)


@pytest.mark.parametrize("ext,kind", [("png", "PNG"), ("jpg", "JPEG"), ("jpeg", "JPEG")])
def test_lesson_decoder_restricted_on_both_reads(ext, kind):
    data = sample(kind)
    with patch.object(Image, "open", wraps=Image.open) as reader:
        encoded = image(data, ext)
    assert [call.kwargs["formats"] for call in reader.call_args_list] == [(kind,), (kind,)]
    with Image.open(BytesIO(encoded)) as result:
        assert result.format == kind
        result.verify()


def test_lesson_tiff_never_reaches_tiff_decoder():
    data = sample("TIFF")
    with pytest.raises(UnidentifiedImageError):
        image(data, "png")
