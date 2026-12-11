import io

import fitz
from PIL import Image, ImageDraw
import pytest

from app.services.ocr import extract_document_text
from app.services.storage import FileValidationError, SupabaseStorageService, validate_upload_file
from tests.conftest import mint_supabase_jwt


def _make_sample_pdf(text: str) -> bytes:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((72, 72), text, fontsize=12)
    return doc.tobytes()


def _make_sample_png(text: str = "BENAZIR INCOME SUPPORT PROGRAMME NOTICE 2026") -> bytes:
    img = Image.new("RGB", (900, 220), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.text((30, 80), text, fill=(0, 0, 0))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_file_validation_rejects_spoofed_and_oversized_files(test_settings) -> None:
    # Spoofed PDF (plain text disguised as .pdf)
    with pytest.raises(FileValidationError):
        validate_upload_file(
            filename="fake.pdf",
            declared_content_type="application/pdf",
            data=b"This is actually plain text not a PDF",
            settings=test_settings,
        )

    # Mismatched extension
    png_bytes = _make_sample_png("VALID PNG")
    with pytest.raises(FileValidationError):
        validate_upload_file(
            filename="actually_png.pdf",
            declared_content_type="image/png",
            data=png_bytes,
            settings=test_settings,
        )

    # Oversized file
    too_big = b"%PDF-" + b"0" * (test_settings.max_upload_bytes + 10)
    with pytest.raises(FileValidationError):
        validate_upload_file(
            filename="huge.pdf",
            declared_content_type="application/pdf",
            data=too_big,
            settings=test_settings,
        )

    # Valid PDF passes
    valid_pdf = _make_sample_pdf("Pakistan Bait-ul-Mal Education Stipend Application Form 2026.")
    validated = validate_upload_file(
        filename="../../notice.pdf",
        declared_content_type="application/pdf",
        data=valid_pdf,
        settings=test_settings,
    )
    assert validated.mime_type == "application/pdf"
    assert validated.page_count == 1
    assert ".." not in validated.original_filename


def test_pdf_embedded_text_extraction_with_pymupdf(test_settings) -> None:
    expected = "Ehsaas Undergraduate Scholarship Scheme — Apply before 30 November 2026."
    pdf_bytes = _make_sample_pdf(expected)
    result = extract_document_text(
        data=pdf_bytes, mime_type="application/pdf", language_hint="en", settings=test_settings
    )
    assert "Ehsaas Undergraduate Scholarship" in result.text
    assert result.ocr_engine == "pymupdf"
    assert result.detected_language == "en"
    assert result.page_count == 1
    assert result.low_confidence is False


def test_image_ocr_processing_pipeline(test_settings) -> None:
    png_bytes = _make_sample_png("GOVERNMENT SCHOLARSHIP NOTICE 2026")
    result = extract_document_text(
        data=png_bytes, mime_type="image/png", language_hint="en", settings=test_settings
    )
    assert result.ocr_engine in ("paddleocr", "tesseract")
    assert result.page_count == 1
    assert "SCHOLARSHIP" in result.text.upper() or "GOVERNMENT" in result.text.upper()


def test_scanned_pdf_falls_back_to_ocr(test_settings) -> None:
    # Build a PDF containing only a raster image (zero embedded text)
    png_bytes = _make_sample_png("BISP TEHSIL VERIFICATION NOTICE 2026")
    pdf_doc = fitz.open()
    page = pdf_doc.new_page(width=900, height=250)
    page.insert_image(fitz.Rect(0, 0, 900, 250), stream=png_bytes)
    scanned_pdf = pdf_doc.tobytes()

    result = extract_document_text(
        data=scanned_pdf, mime_type="application/pdf", language_hint="en", settings=test_settings
    )
    assert result.ocr_engine in ("paddleocr", "tesseract")
    assert result.page_count == 1
    assert result.metadata.get("scanned_ocr_pages") == [1]
    assert "BISP" in result.text.upper() or "VERIFICATION" in result.text.upper()


def test_document_upload_edit_signed_url_isolation_and_delete(client, monkeypatch) -> None:
    test_client, _, rsa_keys, _ = client
    stored_objects: dict[str, bytes] = {}

    def fake_upload(self, storage_path: str, data: bytes, content_type: str) -> None:
        stored_objects[storage_path] = data

    def fake_download(self, storage_path: str) -> bytes:
        return stored_objects[storage_path]

    def fake_signed_url(self, storage_path: str, expires_in_seconds: int | None = None) -> str:
        return f"https://example.supabase.co/storage/v1/object/sign/citizen-documents/{storage_path}?token=signed"

    def fake_delete(self, storage_path: str) -> None:
        stored_objects.pop(storage_path, None)

    monkeypatch.setattr(SupabaseStorageService, "upload_bytes", fake_upload)
    monkeypatch.setattr(SupabaseStorageService, "download_bytes", fake_download)
    monkeypatch.setattr(SupabaseStorageService, "create_signed_url", fake_signed_url)
    monkeypatch.setattr(SupabaseStorageService, "delete_object", fake_delete)

    alice_token = mint_supabase_jwt(rsa_keys["priv1"], sub="00000000-0000-4000-8000-000000000002", email="alice@example.com")
    bob_token = mint_supabase_jwt(rsa_keys["priv1"], sub="00000000-0000-4000-8000-000000000003", email="bob@example.com")

    pdf_bytes = _make_sample_pdf("Punjab Honhaar Scholarship Program eligibility criteria and deadline.")
    upload_res = test_client.post(
        "/api/v1/documents/upload",
        headers={"Authorization": f"Bearer {alice_token}"},
        files={"file": ("honhaar.pdf", pdf_bytes, "application/pdf")},
        data={"language_hint": "en"},
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["document"]["id"]
    assert len(stored_objects) == 1
    assert "Punjab Honhaar Scholarship" in upload_res.json()["extraction"]["raw_text"]

    # Ownership isolation: Bob cannot access, edit, preview, or delete Alice's document
    assert (
        test_client.get(f"/api/v1/documents/{doc_id}", headers={"Authorization": f"Bearer {bob_token}"}).status_code
        == 404
    )
    assert (
        test_client.get(
            f"/api/v1/documents/{doc_id}/extraction",
            headers={"Authorization": f"Bearer {bob_token}"},
        ).status_code
        == 404
    )
    assert (
        test_client.put(
            f"/api/v1/documents/{doc_id}/extraction",
            headers={"Authorization": f"Bearer {bob_token}"},
            json={"reviewed_text": "tampered"},
        ).status_code
        == 404
    )
    assert (
        test_client.delete(
            f"/api/v1/documents/{doc_id}",
            headers={"Authorization": f"Bearer {bob_token}"},
        ).status_code
        == 404
    )

    # Alice edits extracted text
    edit_res = test_client.put(
        f"/api/v1/documents/{doc_id}/extraction",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={"reviewed_text": "Edited: Punjab Honhaar Scholarship Program deadline 15 Oct."},
    )
    assert edit_res.status_code == 200
    assert edit_res.json()["is_user_edited"] is True
    assert "Edited:" in edit_res.json()["effective_text"]

    # Alice gets signed URL and content
    url_res = test_client.get(
        f"/api/v1/documents/{doc_id}/download-url",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert url_res.status_code == 200
    assert "token=signed" in url_res.json()["signed_url"]

    content_res = test_client.get(
        f"/api/v1/documents/{doc_id}/content",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert content_res.status_code == 200
    assert content_res.content == pdf_bytes

    # Alice deletes document -> removed from storage and DB
    del_res = test_client.delete(
        f"/api/v1/documents/{doc_id}",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert del_res.status_code == 204
    assert len(stored_objects) == 0
    assert (
        test_client.get(f"/api/v1/documents/{doc_id}", headers={"Authorization": f"Bearer {alice_token}"}).status_code
        == 404
    )
