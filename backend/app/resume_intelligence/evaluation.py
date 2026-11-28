"""Phase 8 Resume Evidence and Parsing Quality Evaluation Engine.

Evaluates resume extraction against the labeled synthetic dataset, measuring:
- Skill extraction precision, recall, and F1 score.
- Section identification accuracy.
- Evidence-category classification accuracy.
- False positive and false negative examples.
- Document-type extraction breakdown.
- Before-and-after comparison against baseline parser.
"""

from __future__ import annotations

import json
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

try:
    from .catalog import ResumeIntelligenceCatalog, load_catalog
    from .normalization import SkillNormalizer
    from .parser import (
        ResumeParseError,
        analyze_extracted_document,
        extract_document,
    )
except ImportError:
    from app.resume_intelligence.catalog import ResumeIntelligenceCatalog, load_catalog
    from app.resume_intelligence.normalization import SkillNormalizer
    from app.resume_intelligence.parser import (
        ResumeParseError,
        analyze_extracted_document,
        extract_document,
    )


EVALUATION_DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "evaluation"


@dataclass
class DocumentEvaluation:
    file_id: str
    filename: str
    format: str
    expected_status: str
    actual_status: str
    status_match: bool
    true_positives: list[str] = field(default_factory=list)
    false_positives: list[str] = field(default_factory=list)
    false_negatives: list[str] = field(default_factory=list)
    detected_sections: list[str] = field(default_factory=list)
    expected_sections: list[str] = field(default_factory=list)
    section_accuracy: float = 0.0
    evidence_category_correct: int = 0
    evidence_category_total: int = 0
    error_message: str | None = None


@dataclass
class EvaluationReport:
    timestamp: str
    dataset_version: str
    documents_total: int
    successful_extractions: int
    expected_errors_handled: int
    skill_precision: float
    skill_recall: float
    skill_f1: float
    total_true_positives: int
    total_false_positives: int
    total_false_negatives: int
    section_accuracy: float
    evidence_category_accuracy: float
    document_type_metrics: dict[str, dict[str, Any]]
    false_positive_examples: list[dict[str, str]]
    false_negative_examples: list[dict[str, str]]
    document_results: list[DocumentEvaluation]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def run_evaluation(
    data_dir: str | Path | None = None,
    catalog: ResumeIntelligenceCatalog | None = None,
    normalizer: SkillNormalizer | None = None,
    *,
    legacy_mode: bool = False,
) -> EvaluationReport:
    """Run extraction on all evaluation resumes and compare with ground truth."""

    root = Path(data_dir) if data_dir is not None else EVALUATION_DATA_DIR
    resumes_dir = root / "resumes"
    ground_truth_path = root / "ground_truth.json"

    if not ground_truth_path.is_file():
        raise FileNotFoundError(f"Evaluation ground truth file not found: {ground_truth_path}")

    ground_truth = json.loads(ground_truth_path.read_text(encoding="utf-8"))
    active_catalog = catalog or load_catalog()
    active_normalizer = normalizer or SkillNormalizer(active_catalog.skills.values())

    doc_evals: list[DocumentEvaluation] = []
    total_tp = 0
    total_fp = 0
    total_fn = 0
    total_sec_acc: list[float] = []
    cat_correct = 0
    cat_total = 0
    fp_examples: list[dict[str, str]] = []
    fn_examples: list[dict[str, str]] = []
    by_type: dict[str, dict[str, int]] = {}

    for item in ground_truth:
        file_id = item["file_id"]
        filename = item["filename"]
        file_path = resumes_dir / filename
        expected_status = item["expected_status"]
        expected_skills = {s["skill_id"]: s for s in item.get("expected_skills", [])}
        expected_sec_types = set(item.get("expected_sections", []))
        negative_skills = set(item.get("negative_skills", []))
        file_bytes = file_path.read_bytes()

        doc_format = filename.split(".")[-1]
        type_entry = by_type.setdefault(
            doc_format,
            {"total": 0, "success": 0, "expected_error": 0, "unexpected_failure": 0},
        )
        type_entry["total"] += 1

        actual_status = "success"
        error_msg = None
        analysis = None

        try:
            if legacy_mode and filename.endswith(".pdf"):
                # Simulate baseline un-column-aware extraction
                import io
                import pdfplumber
                with pdfplumber.open(io.BytesIO(file_bytes)) as pdf:
                    parts = [p.extract_text() or "" for p in pdf.pages]
                    raw_text = "\n\n".join(parts).strip()
                if sum(c.isalnum() for c in raw_text) < 20:
                    raise ResumeParseError("OCR required", 422, "ocr_required")
                from .parser import ExtractedDocument
                doc = ExtractedDocument(
                    text=raw_text,
                    extension=".pdf",
                    media_type="application/pdf",
                    size_bytes=len(file_bytes),
                    sha256="fake_sha",
                    page_count=len(pdf.pages),
                    page_spans=(),
                )
                analysis = analyze_extracted_document(doc, catalog=active_catalog, normalizer=active_normalizer)
            else:
                doc = extract_document(filename, None, file_bytes)
                analysis = analyze_extracted_document(doc, catalog=active_catalog, normalizer=active_normalizer)
        except ResumeParseError as exc:
            actual_status = exc.code
            error_msg = exc.message
        except Exception as exc:
            actual_status = "unhandled_exception"
            error_msg = str(exc)

        status_match = actual_status == expected_status
        if status_match:
            if expected_status == "success":
                type_entry["success"] += 1
            else:
                type_entry["expected_error"] += 1
        else:
            type_entry["unexpected_failure"] += 1

        doc_eval = DocumentEvaluation(
            file_id=file_id,
            filename=filename,
            format=doc_format,
            expected_status=expected_status,
            actual_status=actual_status,
            status_match=status_match,
            error_message=error_msg,
        )

        if analysis is not None:
            detected_skills = {s.skill_id: s for s in analysis.skills}
            detected_sec_types = {s.section_type for s in analysis.sections}
            doc_eval.detected_sections = sorted(detected_sec_types)
            doc_eval.expected_sections = sorted(expected_sec_types)

            # Section accuracy (Jaccard similarity of section types)
            if expected_sec_types:
                intersection = len(detected_sec_types & expected_sec_types)
                union = len(detected_sec_types | expected_sec_types)
                sec_acc = round(intersection / union, 4) if union else 1.0
            else:
                sec_acc = 1.0 if not detected_sec_types else 0.0
            doc_eval.section_accuracy = sec_acc
            total_sec_acc.append(sec_acc)

            # Skill TP, FP, FN
            for skill_id, exp_item in expected_skills.items():
                if skill_id in detected_skills:
                    doc_eval.true_positives.append(skill_id)
                    total_tp += 1
                    # Evidence category check
                    detected_evidence = detected_skills[skill_id]
                    doc_eval.evidence_category_total += 1
                    cat_total += 1
                    if detected_evidence.evidence_strength == exp_item["expected_evidence_strength"]:
                        doc_eval.evidence_category_correct += 1
                        cat_correct += 1
                else:
                    doc_eval.false_negatives.append(skill_id)
                    total_fn += 1
                    fn_examples.append({
                        "file_id": file_id,
                        "skill_id": skill_id,
                        "canonical_name": exp_item["canonical_name"],
                    })

            for skill_id in detected_skills:
                if skill_id not in expected_skills:
                    doc_eval.false_positives.append(skill_id)
                    total_fp += 1
                    fp_examples.append({
                        "file_id": file_id,
                        "skill_id": skill_id,
                        "canonical_name": detected_skills[skill_id].canonical_name,
                    })

        doc_evals.append(doc_eval)

    # Calculate overall metrics
    precision = round(total_tp / (total_tp + total_fp), 4) if (total_tp + total_fp) else 1.0
    recall = round(total_tp / (total_tp + total_fn), 4) if (total_tp + total_fn) else 1.0
    f1 = round(2 * (precision * recall) / (precision + recall), 4) if (precision + recall) else 0.0
    mean_sec_acc = round(sum(total_sec_acc) / len(total_sec_acc), 4) if total_sec_acc else 1.0
    cat_acc = round(cat_correct / cat_total, 4) if cat_total else 1.0

    successful_count = sum(1 for d in doc_evals if d.expected_status == "success" and d.status_match)
    handled_errors = sum(1 for d in doc_evals if d.expected_status != "success" and d.status_match)

    return EvaluationReport(
        timestamp=datetime.now(timezone.utc).isoformat(),
        dataset_version="phase8-evaluation-v1",
        documents_total=len(doc_evals),
        successful_extractions=successful_count,
        expected_errors_handled=handled_errors,
        skill_precision=precision,
        skill_recall=recall,
        skill_f1=f1,
        total_true_positives=total_tp,
        total_false_positives=total_fp,
        total_false_negatives=total_fn,
        section_accuracy=mean_sec_acc,
        evidence_category_accuracy=cat_acc,
        document_type_metrics=by_type,
        false_positive_examples=fp_examples,
        false_negative_examples=fn_examples,
        document_results=doc_evals,
    )


def compare_evaluations(
    baseline: EvaluationReport, improved: EvaluationReport
) -> dict[str, Any]:
    """Generate side-by-side before-and-after comparison metrics."""

    return {
        "skill_precision": {
            "before": baseline.skill_precision,
            "after": improved.skill_precision,
            "delta": round(improved.skill_precision - baseline.skill_precision, 4),
        },
        "skill_recall": {
            "before": baseline.skill_recall,
            "after": improved.skill_recall,
            "delta": round(improved.skill_recall - baseline.skill_recall, 4),
        },
        "skill_f1": {
            "before": baseline.skill_f1,
            "after": improved.skill_f1,
            "delta": round(improved.skill_f1 - baseline.skill_f1, 4),
        },
        "section_accuracy": {
            "before": baseline.section_accuracy,
            "after": improved.section_accuracy,
            "delta": round(improved.section_accuracy - baseline.section_accuracy, 4),
        },
        "evidence_category_accuracy": {
            "before": baseline.evidence_category_accuracy,
            "after": improved.evidence_category_accuracy,
            "delta": round(improved.evidence_category_accuracy - baseline.evidence_category_accuracy, 4),
        },
        "successful_extractions": {
            "before": baseline.successful_extractions,
            "after": improved.successful_extractions,
            "delta": improved.successful_extractions - baseline.successful_extractions,
        },
        "expected_errors_handled": {
            "before": baseline.expected_errors_handled,
            "after": improved.expected_errors_handled,
            "delta": improved.expected_errors_handled - baseline.expected_errors_handled,
        },
    }


def format_evaluation_summary(report: EvaluationReport, comparison: dict[str, Any] | None = None) -> str:
    """Format evaluation metrics as a markdown summary."""

    lines = [
        "# Resume Intelligence Evaluation Report",
        "",
        f"- **Dataset Version:** {report.dataset_version}",
        f"- **Timestamp:** {report.timestamp}",
        f"- **Documents Evaluated:** {report.documents_total}",
        f"- **Successful Extractions:** {report.successful_extractions}",
        f"- **Edge Cases / Expected Errors Handled:** {report.expected_errors_handled}",
        "",
        "## Overall Metrics",
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Skill Extraction Precision | {report.skill_precision * 100:.1f}% |",
        f"| Skill Extraction Recall | {report.skill_recall * 100:.1f}% |",
        f"| Skill Extraction F1 Score | {report.skill_f1 * 100:.1f}% |",
        f"| Section Identification Accuracy | {report.section_accuracy * 100:.1f}% |",
        f"| Evidence Classification Accuracy | {report.evidence_category_accuracy * 100:.1f}% |",
    ]

    if comparison:
        lines.extend([
            "",
            "## Before-and-After Comparison (Baseline vs Phase 8 Improved)",
            "",
            "| Metric | Baseline (Pre-Phase 8) | Improved (Phase 8) | Delta |",
            "|---|---|---|---|",
            f"| Skill Extraction Precision | {comparison['skill_precision']['before'] * 100:.1f}% | {comparison['skill_precision']['after'] * 100:.1f}% | {comparison['skill_precision']['delta'] * 100:+.1f}% |",
            f"| Skill Extraction Recall | {comparison['skill_recall']['before'] * 100:.1f}% | {comparison['skill_recall']['after'] * 100:.1f}% | {comparison['skill_recall']['delta'] * 100:+.1f}% |",
            f"| Skill Extraction F1 | {comparison['skill_f1']['before'] * 100:.1f}% | {comparison['skill_f1']['after'] * 100:.1f}% | {comparison['skill_f1']['delta'] * 100:+.1f}% |",
            f"| Section Accuracy | {comparison['section_accuracy']['before'] * 100:.1f}% | {comparison['section_accuracy']['after'] * 100:.1f}% | {comparison['section_accuracy']['delta'] * 100:+.1f}% |",
            f"| Evidence Category Accuracy | {comparison['evidence_category_accuracy']['before'] * 100:.1f}% | {comparison['evidence_category_accuracy']['after'] * 100:.1f}% | {comparison['evidence_category_accuracy']['delta'] * 100:+.1f}% |",
        ])

    lines.extend([
        "",
        "## Document Breakdown",
        "",
        "| Document ID | Filename | Status | Skill TP | Section Acc | Evidence Acc |",
        "|---|---|---|---|---|---|",
    ])
    for doc in report.document_results:
        status_sym = "Passed" if doc.status_match else "Failed"
        ev_rate = f"{doc.evidence_category_correct}/{doc.evidence_category_total}" if doc.evidence_category_total else "N/A"
        lines.append(
            f"| `{doc.file_id}` | `{doc.filename}` | {status_sym} ({doc.actual_status}) | {len(doc.true_positives)} | {doc.section_accuracy * 100:.0f}% | {ev_rate} |"
        )

    return "\n".join(lines)


if __name__ == "__main__":
    baseline_rep = run_evaluation(legacy_mode=True)
    improved_rep = run_evaluation(legacy_mode=False)
    delta = compare_evaluations(baseline_rep, improved_rep)
    print(format_evaluation_summary(improved_rep, delta))
