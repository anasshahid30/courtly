import json
from types import SimpleNamespace

from app.core.case_pdf import render_case_pdf
from app.core.case_versions import ACTIVE_CASE_SLUG_BY_LEVEL, is_active_case_for_new_hearing
from app.core.rag.models import DocumentChunk, DocumentMetadata
from app.core.rag.store import SQLiteVectorStore
from app.routes.simulations import _case_dossier, _student_case_dossier
from scripts.index_case_bundles import load_case_documents


def test_new_hearing_map_keeps_one_version_per_level():
    assert list(ACTIVE_CASE_SLUG_BY_LEVEL) == [1, 2, 3, 4, 5]
    assert is_active_case_for_new_hearing("contract_breach_demo", 1)
    assert is_active_case_for_new_hearing("level2_shifa_v_mehran_pk_v2", 2)
    assert not is_active_case_for_new_hearing("level2_caldera_medical_supply", 2)


def test_section_based_bundles_are_normalized_for_case_study_and_pdf():
    for slug in (
        "level2_shifa_v_mehran_pk_v2",
        "level4_indus_v_pakgrid_pk_v1",
        "level5_karachi_gateway_v_crescent_pk_v1",
    ):
        case = SimpleNamespace(slug=slug, case_json="{}")
        dossier = _case_dossier(case)
        assert dossier["main_narrative"].strip()
        assert len(render_case_pdf(dossier)) > 1000


def test_student_case_file_filters_private_material_and_document_pdf_is_valid():
    dossier = {
        "title": "Fictional case",
        "instructor_only": {"solution": "private"},
        "documents": [
            {"id": "EX-1", "title": "Student exhibit", "visibility": "student", "content": "Evidence."},
            {"id": "EX-2", "title": "Private note", "visibility": "instructor", "content": "Answer."},
        ],
    }
    student = _student_case_dossier(dossier)
    assert "instructor_only" not in student
    assert [item["id"] for item in student["documents"]] == ["EX-1"]
    pdf = render_case_pdf(student, document_id="EX-1")
    assert pdf.startswith(b"%PDF-")


def test_active_case_index_includes_blank_visibility_student_exhibits_only():
    documents = load_case_documents()
    by_case = {}
    for case, item in documents:
        by_case.setdefault(case["slug"], []).append(item)

    assert len(by_case["level2_shifa_v_mehran_pk_v2"]) == 20
    assert len(by_case["level3_elmwood_partnership_pk_v1"]) == 23
    assert len(by_case["level4_indus_v_pakgrid_pk_v1"]) == 30
    assert len(by_case["level5_karachi_gateway_v_crescent_pk_v1"]) == 34
    assert all(item.get("visibility") in (None, "", "student") for _, item in documents)


def test_case_scoped_rag_keeps_shared_law_and_filters_other_versions(tmp_path):
    store = SQLiteVectorStore(str(tmp_path / "case-scope.db"))
    records = [
        ("pak-contract-act", None, None, "student"),
        ("case-v1", "case-level-3", "v1", "student"),
        ("case-v2", "case-level-3", "v2", "student"),
        ("other-case", "case-level-4", "v2", "student"),
        ("private-key", "case-level-3", "v2", "instructor"),
    ]
    for document_id, case_id, case_version, visibility in records:
        metadata = DocumentMetadata(
            document_id=document_id,
            title=document_id,
            jurisdiction="Pakistan",
            case_id=case_id,
            case_version=case_version,
            visibility=visibility,
            permitted_roles=["student"],
            embedding_model="test-vector",
        )
        store.upsert_document(metadata)
        chunk = DocumentChunk(
            chunk_id=f"{document_id}-0",
            document_id=document_id,
            sequence=0,
            text=f"Text from {document_id}",
            metadata=metadata,
        )
        store.upsert_chunk(chunk, [1.0, 0.0])

    results = store.search(
        [1.0, 0.0],
        top_k=10,
        jurisdiction="Pakistan",
        case_id="case-level-3",
        case_version="v2",
        permitted_role="student",
    )
    assert {item["document_id"] for item in results} == {"pak-contract-act", "case-v2"}
