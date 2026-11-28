# InterviewSpar Resume Intelligence Evaluation Dataset (Phase 8)

## Purpose and Scope
This dataset is a documented benchmark for validating Resume Intelligence parsing quality, evidence category classification, section identification accuracy, and edge-case handling.

## Dataset Integrity and Ethical Governance
- **100% Synthetic and De-identified:** All resumes in this dataset were synthetically created for testing purposes.
- **No Private Candidate Data:** No real personal identification numbers, contact information, private employer records, or copyrighted text were used.
- **Separation:** Evaluation documents and ground truth labels are kept strictly separate from production candidate records in `backend/data/evaluation/`.
- **Offline / Local Execution:** Evaluation runs entirely in the local environment and does not upload data to any third-party APIs.

## Dataset Composition (10 Documents)

| ID | Filename | Format | Description / Edge Cases | Expected Status |
|---|---|---|---|---|
| `eval_01` | `eval_01_sde_clean.docx` | DOCX | Single-column clean SDE resume with clear sections, action verbs, and outcome metrics | `success` |
| `eval_02` | `eval_02_frontend_twocolumn.pdf` | PDF (2-column) | Two-column layout testing column-aware extraction and page numbering | `success` |
| `eval_03` | `eval_03_data_analyst_tables.docx` | DOCX (table) | Table-based skills layout and time-savings outcome metrics | `success` |
| `eval_04` | `eval_04_backend_singlecol.pdf` | PDF (single-col) | Distributed systems backend resume with event throughput metrics | `success` |
| `eval_05` | `eval_05_scanned_raster.pdf` | PDF (scanned) | Zero extractable text layer simulating a flat image scan; tests OCR gating | `ocr_required` |
| `eval_06` | `eval_06_corrupted_file.pdf` | PDF (corrupt) | Corrupted PDF binary payload testing graceful parser failure | `pdf_read_error` |
| `eval_07` | `eval_07_empty_doc.docx` | DOCX (empty) | Empty document archive testing graceful empty document rejection | `empty_document` |
| `eval_08` | `eval_08_ml_engineer_mixed.docx` | DOCX | ML resume testing all 4 evidence categories (`demonstrated_outcome`, `demonstrated_use`, `contextual_mention`, `listed`) | `success` |
| `eval_09` | `eval_09_devops_formatting.pdf` | PDF (varied) | Non-standard headings ("Core Competencies", "Professional Experience History", "Certifications & Credentials") | `success` |
| `eval_10` | `eval_10_minimal_header_only.docx` | DOCX (minimal) | Minimal resume with header and career objective only; verifies zero false positives | `success` |

## Evaluation Metrics Measured
1. **Skill Extraction Precision & Recall:** Canonical skills detected vs labeled ground truth.
2. **Section Identification Accuracy:** Detected section types vs labeled sections.
3. **Evidence Category Classification Accuracy:** Correctly extracted skills classified as `listed`, `contextual_mention`, `demonstrated_use`, or `demonstrated_outcome`.
4. **False Positive & False Negative Analysis:** Documented discrepancy logging.
5. **Document Type Breakdown:** Success and error handling across PDF, DOCX, multi-column, table, and malformed files.
