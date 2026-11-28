"""Tests for Phase 7: Market evidence aggregation, permitted sources, and quality gates.

All test inputs are synthetic fixtures clearly labeled as test data.
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from datetime import date, timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from app.resume_intelligence.catalog import load_catalog
from app.resume_intelligence.ingest_job_market import main as ingest_main
from app.resume_intelligence.job_market import (
    classify_seniority,
    ingest_file,
    ingest_records,
    resolve_job_role,
)
from app.resume_intelligence.market_aggregation import (
    aggregate_market_evidence,
    aggregate_role_seniority,
    evaluate_quality_gate,
)
from app.resume_intelligence.rubric_builder import (
    build_role_rubric,
    load_thresholds,
)
from job_market_helpers import (
    DATA_DIR,
    SYNTHETIC_SOURCE_A,
    SYNTHETIC_SOURCE_B,
    catalog_with_synthetic_sources,
    numbered_records,
    synthetic_posting,
)


class Phase7PermittedSourcesTests(unittest.TestCase):
    def test_licensed_local_dataset_is_approved_and_permitted(self) -> None:
        catalog = load_catalog(DATA_DIR)
        source = catalog.sources.get("licensed-local-dataset")
        self.assertIsNotNone(source)
        assert source is not None
        self.assertEqual(source.content_kind, "job_postings")
        self.assertTrue(source.job_posting_import_allowed)
        self.assertEqual(source.status, "approved_for_import")
        self.assertIn("attribution", source.license)
        self.assertEqual(source.license.get("redistribution"), "allowed_with_attribution")

    def test_licensed_local_dataset_ingests_without_quarantine(self) -> None:
        catalog = load_catalog(DATA_DIR)
        raw = {
            "source_id": "licensed-local-dataset",
            "source_posting_id": "LIC-LOCAL-001",
            "source_reference_url": "https://example.invalid/lic/001",
            "title": "Backend Developer",
            "employer_name": "Authorized Employer India",
            "location": "Bengaluru, Karnataka, India",
            "required_skills": ["Python", "FastAPI", "PostgreSQL"],
            "preferred_skills": ["Docker", "Redis"],
            "description": "Licensed partner posting for backend engineer.",
            "experience_min_years": 0,
            "experience_max_years": 2,
            "education": "B.Tech",
            "employment_type": "full_time",
            "posted_at": "2026-09-15",
            "collected_at": "2026-10-15",
        }
        result = ingest_records(
            numbered_records([raw]),
            catalog,
            dataset_version="licensed-2026.10.22",
        )
        self.assertEqual(result.summary.accepted_record_count, 1)
        self.assertEqual(result.summary.quarantined_record_count, 0)
        posting = result.postings[0]
        self.assertEqual(posting.normalized_role_id, "backend-developer")
        self.assertEqual(posting.source_id, "licensed-local-dataset")
        self.assertEqual(posting.source_license_status, "approved_for_import")
        self.assertIn("python", posting.required_skill_ids)
        self.assertIn("fastapi", posting.required_skill_ids)
        self.assertIn("postgresql", posting.required_skill_ids)
        self.assertNotIn("description", posting.model_dump())


class Phase7SeniorityClassificationTests(unittest.TestCase):
    def test_classify_seniority_levels(self) -> None:
        # Junior / Intern
        self.assertEqual(classify_seniority("Frontend Developer Intern"), "junior_intern")
        self.assertEqual(classify_seniority("Graduate Software Trainee"), "junior_intern")
        self.assertEqual(
            classify_seniority("Software Engineer", employment_type="internship"),
            "junior_intern",
        )

        # Experienced
        self.assertEqual(classify_seniority("Senior Backend Developer"), "experienced")
        self.assertEqual(classify_seniority("Lead Data Analyst"), "experienced")
        self.assertEqual(classify_seniority("Staff Software Engineer"), "experienced")
        self.assertEqual(
            classify_seniority("Backend Developer", experience_min_years=5.0),
            "experienced",
        )

        # Entry Level
        self.assertEqual(classify_seniority("Junior Frontend Developer"), "entry_level")
        self.assertEqual(classify_seniority("Associate Data Analyst"), "entry_level")
        self.assertEqual(classify_seniority("Entry Level Python Developer"), "entry_level")
        self.assertEqual(
            classify_seniority("Backend Developer", experience_min_years=1.0),
            "entry_level",
        )

        # Unspecified
        self.assertEqual(classify_seniority("Data Analyst"), "unspecified")

    def test_resolve_job_role_with_and_without_allow_seniority(self) -> None:
        catalog = load_catalog(DATA_DIR)

        # Default: entry_level scope rejects out-of-scope seniority
        role_id, error = resolve_job_role(catalog, "Senior Backend Developer")
        self.assertIsNone(role_id)
        self.assertIsNotNone(error)
        assert error is not None
        self.assertEqual(error[0], "out_of_scope_seniority")

        role_id, error = resolve_job_role(catalog, "Frontend Intern")
        self.assertIsNone(role_id)
        self.assertIsNotNone(error)
        assert error is not None
        self.assertEqual(error[0], "out_of_scope_employment")

        # With allow_seniority=True: maps to canonical role
        role_id, error = resolve_job_role(
            catalog, "Senior Backend Developer", allow_seniority=True
        )
        self.assertEqual(role_id, "backend-developer")
        self.assertIsNone(error)

        role_id, error = resolve_job_role(
            catalog, "Frontend Intern", allow_seniority=True
        )
        self.assertEqual(role_id, "frontend-developer")
        self.assertIsNone(error)

        role_id, error = resolve_job_role(
            catalog, "Junior Data Analyst", allow_seniority=True
        )
        self.assertEqual(role_id, "data-analyst")
        self.assertIsNone(error)


class Phase7MarketAggregationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.catalog = catalog_with_synthetic_sources(self.root)
        self.threshold_document, self.thresholds = load_thresholds(
            self.root / "resume_intelligence"
        )
        self.as_of_date = date(2026, 10, 22)

    def test_aggregation_for_target_roles_with_documented_denominators(self) -> None:
        # Create synthetic postings for Backend Developer and Data Analyst
        postings_raw = [
            # 3 Backend Developer entry_level postings
            synthetic_posting(
                source_posting_id="BE-01",
                title="Backend Developer",
                required_skills=["Python", "FastAPI"],
                preferred_skills=["Docker"],
                posted_at="2026-08-01",
            ),
            synthetic_posting(
                source_posting_id="BE-02",
                title="Associate Backend Engineer",
                required_skills=["Python", "PostgreSQL"],
                preferred_skills=["Docker"],
                posted_at="2026-08-10",
            ),
            synthetic_posting(
                source_posting_id="BE-03",
                title="Junior Backend Developer",
                # Note: No skills listed to test denominator retention
                required_skills=[],
                preferred_skills=[],
                posted_at="2026-08-15",
            ),
            # 1 Experienced Backend Developer posting
            synthetic_posting(
                source_posting_id="BE-EXP-01",
                title="Senior Backend Developer",
                required_skills=["Python", "Go", "Kubernetes"],
                preferred_skills=["Docker"],
                posted_at="2026-08-20",
            ),
            # 2 Data Analyst postings
            synthetic_posting(
                source_posting_id="DA-01",
                title="Data Analyst",
                required_skills=["SQL", "Python"],
                preferred_skills=["Power BI"],
                posted_at="2026-09-01",
            ),
            synthetic_posting(
                source_posting_id="DA-02",
                title="Junior Data Analyst",
                required_skills=["SQL"],
                preferred_skills=["Tableau"],
                posted_at="2026-09-05",
            ),
        ]

        result = ingest_records(
            numbered_records(postings_raw),
            self.catalog,
            dataset_version="synth-phase7-v1",
            allow_seniority=True,
        )
        self.assertEqual(result.summary.accepted_record_count, 6)

        report = aggregate_market_evidence(
            result.postings,
            self.catalog,
            self.thresholds,
            dataset_version="synth-phase7-v1",
            as_of_date=self.as_of_date,
            role_ids=["backend-developer", "data-analyst"],
            confidence_policy=self.threshold_document.confidence_policy,
        )

        self.assertEqual(report.total_unique_postings, 6)
        agg_map = {(a.role_id, a.seniority): a for a in report.aggregations}

        # Check Backend Developer entry_level group
        be_entry = agg_map.get(("backend-developer", "entry_level"))
        self.assertIsNotNone(be_entry)
        assert be_entry is not None

        # Denominator N must be 3 (including BE-03 which had zero skills)
        self.assertEqual(be_entry.denominator, 3)
        self.assertIn("Denominator N = 3", be_entry.denominator_definition)
        self.assertIn("zero detected skills are retained", be_entry.denominator_definition)

        # Missing data stats
        self.assertEqual(be_entry.missing_data.missing_skills_count, 1)
        self.assertEqual(be_entry.missing_data.missing_skills_rate, 0.3333)

        # Skill frequency calculations against N=3:
        # Python required in 2 of 3 postings => 2 / 3 = 0.6667
        # Docker preferred in 2 of 3 postings => 2 / 3 = 0.6667
        skill_stats = {s.skill_id: s for s in be_entry.skill_frequencies}
        self.assertIn("python", skill_stats)
        self.assertEqual(skill_stats["python"].required_count, 2)
        self.assertEqual(skill_stats["python"].required_rate, 0.6667)
        self.assertEqual(skill_stats["python"].denominator, 3)

        self.assertIn("docker", skill_stats)
        self.assertEqual(skill_stats["docker"].preferred_count, 2)
        self.assertEqual(skill_stats["docker"].preferred_rate, 0.6667)
        self.assertEqual(skill_stats["docker"].denominator, 3)

        # Check Backend Developer experienced group (N=1)
        be_exp = agg_map.get(("backend-developer", "experienced"))
        self.assertIsNotNone(be_exp)
        assert be_exp is not None
        self.assertEqual(be_exp.denominator, 1)
        exp_skills = {s.skill_id: s for s in be_exp.skill_frequencies}
        self.assertIn("kubernetes", exp_skills)
        self.assertEqual(exp_skills["kubernetes"].required_count, 1)
        self.assertEqual(exp_skills["kubernetes"].required_rate, 1.0)

        # Check Data Analyst group (N=2)
        da_entry = agg_map.get(("data-analyst", "entry_level"))
        self.assertIsNotNone(da_entry)
        assert da_entry is not None
        self.assertEqual(da_entry.denominator, 2)
        da_skills = {s.skill_id: s for s in da_entry.skill_frequencies}
        self.assertIn("sql", da_skills)
        self.assertEqual(da_skills["sql"].required_count, 2)
        self.assertEqual(da_skills["sql"].required_rate, 1.0)

    def test_quality_gates_refuse_to_validate_insufficient_samples(self) -> None:
        # Small sample of 3 postings
        postings = [
            synthetic_posting(source_posting_id="QG-1", employer_name="Emp 1"),
            synthetic_posting(source_posting_id="QG-2", employer_name="Emp 2"),
            synthetic_posting(source_posting_id="QG-3", employer_name="Emp 3"),
        ]
        result = ingest_records(
            numbered_records(postings),
            self.catalog,
            dataset_version="synth-qg-v1",
        )
        report = aggregate_market_evidence(
            result.postings,
            self.catalog,
            self.thresholds,
            dataset_version="synth-qg-v1",
            as_of_date=self.as_of_date,
            role_ids=["software-engineer-sde"],
        )
        agg = report.aggregations[0]
        qg = agg.quality_gate

        # Must explicitly mark insufficient
        self.assertFalse(qg.thresholds_met)
        self.assertEqual(qg.evidence_tier, "insufficient_market_evidence")
        self.assertEqual(qg.confidence, "low")
        self.assertTrue(any("Fewer than" in b for b in qg.blockers))

        # Build rubric and verify it refuses validated status and unsets weights
        rubric = build_role_rubric(
            self.catalog,
            "software-engineer-sde",
            result.postings,
            self.thresholds,
            dataset_version=result.dataset_version,
            threshold_version=self.threshold_document.threshold_version,
            as_of_date=self.as_of_date,
        )
        self.assertIsNotNone(rubric)
        assert rubric is not None
        self.assertEqual(rubric.status, "provisional")
        self.assertEqual(rubric.validation["status"], "not_reviewed")
        self.assertIsNone(rubric.approved_at)
        self.assertTrue(all(req.weight is None for req in rubric.requirements))
        self.assertTrue(
            all(
                req.weight_status == "pending_manual_validation"
                for req in rubric.requirements
            )
        )

    def test_cli_aggregation_flag_and_output(self) -> None:
        input_path = self.root / "cli-input.json"
        input_path.write_text(
            json.dumps(
                {
                    "records": [
                        synthetic_posting(
                            source_posting_id="CLI-01",
                            title="Senior Backend Developer",
                            required_skills=["Python", "PostgreSQL"],
                        ),
                        synthetic_posting(
                            source_posting_id="CLI-02",
                            title="Junior Backend Developer",
                            required_skills=["Python"],
                        ),
                    ]
                }
            ),
            encoding="utf-8",
        )
        report_output = self.root / "market-report.json"
        data_dir = self.root / "resume_intelligence"
        stdout_buf = io.StringIO()

        with patch.dict(os.environ, {"MONGODB_URL": ""}, clear=False):
            with redirect_stdout(stdout_buf):
                exit_code = ingest_main(
                    [
                        "--input",
                        str(input_path),
                        "--dataset-version",
                        "cli-phase7-test",
                        "--data-dir",
                        str(data_dir),
                        "--allow-seniority",
                        "--aggregate",
                        "--aggregation-output",
                        str(report_output),
                    ]
                )

        self.assertEqual(exit_code, 0)
        output_text = stdout_buf.getvalue()
        self.assertIn("Market Evidence Aggregation", output_text)
        self.assertTrue(report_output.is_file())

        saved_data = json.loads(report_output.read_text(encoding="utf-8"))
        self.assertEqual(saved_data["schema_version"], "market-evidence-report-v1")
        self.assertEqual(saved_data["total_unique_postings"], 2)


if __name__ == "__main__":
    unittest.main()
