"""Synthetic media only. No storage clients, authenticated accounts or outbound requests."""
import base64
from datetime import date
from io import BytesIO
from struct import pack
from types import SimpleNamespace
from unittest.mock import patch
from zlib import crc32

import png
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from pillow_rs import operations as images
from pypdf import PdfReader
from rest_framework.exceptions import ValidationError

from apps.certificates.services import _generate_qr_base64
from apps.organizations.services import EnterpriseOrganizationService
from apps.profiles.learner_photos import normalized
from apps.profiles.lesson_file_codec import image, pdf_preview
from apps.profiles.still_image import still
from common.print_documents import certificate_pdf, resume_pdf


def sample(kind, size=(32, 32)):
    out = BytesIO()
    images.new("RGB", size, "blue").save(out, kind)
    return out.getvalue()


@pytest.mark.parametrize("kind,mime", [("JPEG", "image/jpeg"), ("PNG", "image/png"), ("WEBP", "image/webp")])
def test_photo_thumbnail(kind, mime):
    upload = SimpleUploadedFile("test", sample(kind, (1024, 512)), content_type=mime)
    result = normalized(upload)
    assert result.startswith(b"\xff\xd8")
    assert images.open(BytesIO(result), formats=("JPEG",)).size == (768, 384)


def test_phone_exif_orientation_applied_once_then_stripped():
    jpeg = sample("JPEG", (480, 320))
    orientation = (b"Exif\0\0MM\0*\0\0\0\x08" + pack(">HHHIH", 1, 274, 3, 1, 6) + bytes(6))
    tagged = jpeg[:2] + b"\xff\xe1" + pack(">H", len(orientation)+2) + orientation + jpeg[2:]
    saved = normalized(SimpleUploadedFile("phone.jpg", tagged, content_type="image/jpeg"))
    assert b"Exif\0\0" not in saved
    assert images.open(BytesIO(saved), formats=("JPEG",)).size == (320, 480)


def test_profile_rejects_mismatched_mime_truncation_and_icons():
    data = sample("JPEG")
    for body, mime in [(data, "image/png"), (data[:-2], "image/jpeg"), (sample("ICO"), "image/x-icon")]:
        with pytest.raises(ValidationError):
            normalized(SimpleUploadedFile("photo.jpg", body, content_type=mime))


@pytest.mark.parametrize("ext,kind,mime", [
    ("PNG", "PNG", "image/png"), ("jpg", "JPEG", "image/jpeg"), ("jpeg", "JPEG", "image/jpeg"),
    ("webp", "WEBP", "image/webp"), ("ico", "ICO", "image/x-icon"), ("ico", "ICO", "image/vnd.microsoft.icon"),
])
def test_branding(ext, kind, mime):
    data = sample(kind)
    upload = SimpleUploadedFile("logo." + ext, data, content_type=mime)
    with patch.object(images, "open", wraps=images.open) as decoder:
        EnterpriseOrganizationService.validate_branding_image(upload)
    assert [call.kwargs["formats"] for call in decoder.call_args_list] == [(kind,), (kind,)]
    assert upload.read() == data


@pytest.mark.parametrize("kind,mime", [("JPEG", "image/png"), ("TIFF", "image/png"), ("PNG", "image/jpeg")])
def test_branding_type_conflict(kind, mime):
    upload = SimpleUploadedFile("logo.png", sample(kind), content_type=mime)
    with pytest.raises(ValidationError):
        EnterpriseOrganizationService.validate_branding_image(upload)


@pytest.mark.parametrize("ext,kind", [("png", "PNG"), ("jpg", "JPEG"), ("jpeg", "JPEG")])
def test_classroom_only_expected_decoder(ext, kind):
    data = sample(kind)
    with patch.object(images, "open", wraps=images.open) as decoder:
        result = image(data, ext)
    assert [call.kwargs["formats"] for call in decoder.call_args_list] == [(kind,), (kind,)]
    from contextlib import closing
    with closing(images.open(BytesIO(result), formats=(kind,))) as encoded:
        assert encoded.format == kind
        encoded.verify()


def chunk(kind, payload):
    return pack(">I", len(payload)) + kind + payload + pack(">I", crc32(kind + payload))


def test_unsafe_files_never_enter_decoder():
    data = sample("PNG")
    large = data[:8] + chunk(b"IHDR", pack(">II", 5000, 5000) + data[24:29]) + data[33:]
    animated = data[:33] + chunk(b"acTL", pack(">II", 2, 0)) + data[33:]
    webp = b"RIFF" + pack("<I", 22) + b"WEBPVP8X" + pack("<I", 10) + b"\x02" + bytes(9)
    tiff = sample("TIFF")
    with patch.object(images, "open") as decoder:
        for invalid in (animated, large, tiff, data[:-1], data + b"junk"):
            with pytest.raises(ValueError):
                image(invalid, "png")
        with pytest.raises(ValueError):
            still(webp, "WEBP", photo=True)
        decoder.assert_not_called()


def test_png_text_does_not_reach_normalized_assets():
    data = sample("PNG")
    tagged = data[:33] + chunk(b"tEXt", b"Comment\0private-marker") + data[33:]
    assert b"private-marker" not in image(tagged, "png")
    assert b"private-marker" not in normalized(SimpleUploadedFile("a.png", tagged, content_type="image/png"))


def test_certificate_qr_and_classroom_page():
    code = base64.b64decode(_generate_qr_base64("https://example.test/verify/TC-123"), validate=True)
    assert png.Reader(bytes=code).read()[0] > 0
    document = certificate_pdf("Demo Student", "English", "July 1, 2026", "TC-123", code)
    reader = PdfReader(BytesIO(document))
    assert len(reader.pages) == 1 and "TC-123" in reader.pages[0].extract_text()
    qr = reader.pages[0]["/Resources"]["/XObject"]["/QR"]
    width, height, rows, _ = png.Reader(bytes=code).asRGB8()
    assert (qr["/Width"], qr["/Height"]) == (width, height)
    assert qr.get_data() == b"".join(bytes(row) for row in rows)
    preview = pdf_preview(document, 1)
    w, h, _, _ = png.Reader(bytes=preview).read()
    assert 0 < h < w <= 1401


def test_resume_fields_are_data_not_commands():
    user = SimpleNamespace(get_full_name=lambda: "Demo Student", email="demo@example.test")
    resume = SimpleNamespace(user=user, target_role="Teacher", summary='untrusted) Tj /Action (',
                             education=[dict(institution="School")],
                             experience=[dict(title="Instructor", start_date="2025", is_current=True)])
    cert = SimpleNamespace(course=SimpleNamespace(title="English"), cert_number="TC-123", issued_at=date.today())
    doc = PdfReader(BytesIO(resume_pdf(resume, ["French"], [cert])))
    text = " ".join(p.extract_text() for p in doc.pages)
    for field in ("Demo", "untrusted", "Instructor", "School", "French", "TC-123"):
        assert field in text
    assert b"untrusted" not in doc.pages[0].get_contents().get_data()


def test_multi_page_resume_keeps_accents_and_last_entry():
    user = SimpleNamespace(get_full_name=lambda: "Ad\u00e8le Tour\u00e9", email="demo@example.test")
    resume = SimpleNamespace(user=user, target_role="Teacher", summary="Practice lesson.\n" * 100,
                             education=[], experience=[])
    doc = PdfReader(BytesIO(resume_pdf(resume, ["Fran\u00e7ais"], [])))
    assert len(doc.pages) >= 2
    assert user.get_full_name() in doc.pages[0].extract_text()
    assert "Fran\u00e7ais" in doc.pages[-1].extract_text()


def test_certificate_max_fields_and_decomposed_accents():
    code = base64.b64decode(_generate_qr_base64("https://example.test/verify/TC-123"))
    name = "Tour" + "e\u0301" + "W" * 249
    course = "M" * 255
    result = certificate_pdf(name, course, "December 31, 2026", "TC-123", code)
    pages = PdfReader(BytesIO(result)).pages
    assert len(pages) == 1
    text = "".join(pages[0].extract_text().split())
    assert "Tour\u00e9" + "W" * 249 in text and course in text and "TC-123" in text


@pytest.mark.parametrize("name", ["Name\U00020000", "\u0627\u0644\u064a"])
def test_no_invalid_pdf_for_unrenderable_or_unshaped_name(name):
    code = base64.b64decode(_generate_qr_base64("https://example.test/verify/TC-123"))
    with pytest.raises(ValueError, match="Unsupported document text"):
        certificate_pdf(name, "English", "December 31, 2026", "TC-123", code)
