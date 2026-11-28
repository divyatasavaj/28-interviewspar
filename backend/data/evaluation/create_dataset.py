"""Generate the Phase 8 synthetic resume evaluation dataset and ground truth labels.

All resumes in this dataset are 100% synthetic and de-identified.
No private, proprietary, or personal candidate data is used or stored.
"""

from __future__ import annotations

import io
import json
from pathlib import Path

import docx


DATA_DIR = Path(__file__).resolve().parent
RESUMES_DIR = DATA_DIR / "resumes"


def make_pdf_stream(operations: list[str]) -> bytes:
    stream = "\n".join(operations).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    output = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for idx, val in enumerate(objects, start=1):
        offsets.append(len(output))
        output.extend(f"{idx} 0 obj\n".encode())
        output.extend(val)
        output.extend(b"\nendobj\n")
    xref_offset = len(output)
    output.extend(f"xref\n0 {len(objects) + 1}\n".encode())
    output.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        output.extend(f"{off:010d} 00000 n \n".encode())
    output.extend(
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\nstartxref\n{xref_offset}\n%%EOF\n".encode()
    )
    return bytes(output)


def make_single_col_pdf(lines: list[str]) -> bytes:
    def escape(val: str) -> str:
        return val.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    ops = ["BT", "/F1 11 Tf", "72 720 Td"]
    for idx, line in enumerate(lines):
        if idx:
            ops.append("0 -16 Td")
        ops.append(f"({escape(line)}) Tj")
    ops.append("ET")
    return make_pdf_stream(ops)


def make_two_col_pdf(left_lines: list[str], right_lines: list[str]) -> bytes:
    def escape(val: str) -> str:
        return val.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")

    ops = ["BT", "/F1 10 Tf"]
    # Left column at x=72, y=720
    ops.append("1 0 0 1 72 720 Tm")
    for idx, line in enumerate(left_lines):
        if idx:
            ops.append("0 -15 Td")
        ops.append(f"({escape(line)}) Tj")

    # Right column at x=310, y=720
    ops.append("1 0 0 1 310 720 Tm")
    for idx, line in enumerate(right_lines):
        if idx:
            ops.append("0 -15 Td")
        ops.append(f"({escape(line)}) Tj")
    ops.append("ET")
    return make_pdf_stream(ops)


def make_docx(
    items: list[str | list[list[str]]],
) -> bytes:
    doc = docx.Document()
    for item in items:
        if isinstance(item, str):
            doc.add_paragraph(item)
        elif isinstance(item, list) and item:
            table = doc.add_table(rows=len(item), cols=len(item[0]))
            for r_idx, row in enumerate(item):
                for c_idx, cell_value in enumerate(row):
                    table.cell(r_idx, c_idx).text = cell_value
    buffer = io.BytesIO()
    doc.save(buffer)
    return buffer.getvalue()


def generate_dataset() -> tuple[list[dict], list[dict]]:
    RESUMES_DIR.mkdir(parents=True, exist_ok=True)
    manifest = []
    ground_truth = []

    # 1. eval_01_sde_clean.docx
    doc_1_name = "eval_01_sde_clean.docx"
    doc_1_paragraphs = [
        "Alex Chen",
        "alex.chen@example.com | +91 91234 56789",
        "TECHNICAL SKILLS",
        "Python, FastAPI, Docker, PostgreSQL, Git, Linux",
        "PROJECTS",
        "E-Commerce Microservices",
        "Developed FastAPI microservices in Python, handling 15k requests/min with sub-50ms latency.",
        "EXPERIENCE",
        "Software Engineer at CloudScale Technologies",
        "Jan 2023 - Present",
        "Configured Docker containers and deployment workflows for scalable backend microservices.",
        "Maintained PostgreSQL database schemas and query performance.",
        "EDUCATION",
        "B.Tech in Computer Science",
        "National Institute of Technology",
        "2019 - 2023",
        "CERTIFICATIONS",
        "AWS Certified Cloud Practitioner - Amazon",
    ]
    (RESUMES_DIR / doc_1_name).write_bytes(make_docx(doc_1_paragraphs))
    manifest.append({
        "file_id": "eval_01",
        "filename": doc_1_name,
        "format": "clean_docx",
        "description": "Clean single-column standard SDE resume with clear sections, action verbs, and outcome metrics.",
        "expected_status": "success",
    })
    ground_truth.append({
        "file_id": "eval_01",
        "filename": doc_1_name,
        "expected_status": "success",
        "expected_sections": ["header", "skills", "projects", "experience", "education", "certifications"],
        "expected_skills": [
            {"skill_id": "python", "canonical_name": "Python", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "fastapi", "canonical_name": "FastAPI", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "microservices", "canonical_name": "Microservices", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "docker", "canonical_name": "Docker", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "postgresql", "canonical_name": "PostgreSQL", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "git", "canonical_name": "Git", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "linux", "canonical_name": "Linux", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "aws", "canonical_name": "Amazon Web Services", "expected_section": "certifications", "expected_evidence_strength": "contextual_mention"},
        ],
        "negative_skills": ["react", "java", "kubernetes", "go"],
    })

    # 2. eval_02_frontend_twocolumn.pdf
    doc_2_name = "eval_02_frontend_twocolumn.pdf"
    left_2 = [
        "Jane Smith",
        "jane.smith@example.com",
        "TECHNICAL SKILLS",
        "HTML, CSS, JavaScript, TypeScript, React, Tailwind CSS",
        "EDUCATION",
        "B.Tech in Computer Science",
        "ABC University",
        "2020 - 2024",
    ]
    right_2 = [
        "PROFESSIONAL SUMMARY",
        "Frontend engineer specializing in component architecture and web design.",
        "PROJECTS",
        "Component Design System",
        "Engineered reusable React and TypeScript components, improving page load time by 35%.",
        "WORK EXPERIENCE",
        "Frontend Developer at WebCorp Ltd",
        "Jan 2024 - Present",
        "Implemented responsive web applications using Next.js and Redux.",
        "CERTIFICATIONS",
        "AWS Certified Cloud Practitioner - Amazon",
    ]
    (RESUMES_DIR / doc_2_name).write_bytes(make_two_col_pdf(left_2, right_2))
    manifest.append({
        "file_id": "eval_02",
        "filename": doc_2_name,
        "format": "multi_column_pdf",
        "description": "Two-column PDF layout with skills/education in left column and summary/projects/experience in right column.",
        "expected_status": "success",
    })
    ground_truth.append({
        "file_id": "eval_02",
        "filename": doc_2_name,
        "expected_status": "success",
        "expected_sections": ["header", "skills", "education", "summary", "projects", "experience", "certifications"],
        "expected_skills": [
            {"skill_id": "react", "canonical_name": "React", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "typescript", "canonical_name": "TypeScript", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "nextjs", "canonical_name": "Next.js", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "redux", "canonical_name": "Redux", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "html", "canonical_name": "HTML", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "css", "canonical_name": "CSS", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "javascript", "canonical_name": "JavaScript", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "tailwind-css", "canonical_name": "Tailwind CSS", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "aws", "canonical_name": "Amazon Web Services", "expected_section": "certifications", "expected_evidence_strength": "contextual_mention"},
        ],
        "negative_skills": ["python", "docker", "c-plus-plus"],
    })

    # 3. eval_03_data_analyst_tables.docx
    doc_3_name = "eval_03_data_analyst_tables.docx"
    skills_table = [
        ["Category", "Skills"],
        ["Languages", "Python, SQL"],
        ["BI Tools", "Tableau, Power BI, Excel"],
        ["Data Libraries", "Pandas, NumPy"],
    ]
    doc_3_items = [
        "Priya Patel",
        "priya.p@example.com | +91 98111 22233",
        "TECHNICAL SKILLS",
        skills_table,
        "PROJECTS",
        "Automated Sales Pipeline",
        "Automated data ETL workflows using Python and Pandas, saving 15 hours/week for the reporting team.",
        "Customer Analytics Dashboard",
        "Built interactive Tableau dashboards tracking retention metrics across 50k users.",
        "WORK EXPERIENCE",
        "Data Analyst at Analytics Pro",
        "Jul 2023 - Present",
        "Constructed SQL queries and Power BI reports for monthly leadership briefings.",
        "EDUCATION",
        "B.Sc in Statistics",
        "Mumbai University",
        "2020 - 2023",
    ]
    (RESUMES_DIR / doc_3_name).write_bytes(make_docx(doc_3_items))
    manifest.append({
        "file_id": "eval_03",
        "filename": doc_3_name,
        "format": "table_docx",
        "description": "DOCX resume with table-based technical skills, projects with verified time savings, and experience.",
        "expected_status": "success",
    })
    ground_truth.append({
        "file_id": "eval_03",
        "filename": doc_3_name,
        "expected_status": "success",
        "expected_sections": ["header", "skills", "projects", "experience", "education"],
        "expected_skills": [
            {"skill_id": "python", "canonical_name": "Python", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "pandas", "canonical_name": "pandas", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "tableau", "canonical_name": "Tableau", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "etl", "canonical_name": "ETL", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "sql", "canonical_name": "SQL", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "power-bi", "canonical_name": "Power BI", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "excel", "canonical_name": "Microsoft Excel", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "numpy", "canonical_name": "NumPy", "expected_section": "skills", "expected_evidence_strength": "listed"},
        ],
        "negative_skills": ["java", "react", "c-sharp"],
    })

    # 4. eval_04_backend_singlecol.pdf
    doc_4_name = "eval_04_backend_singlecol.pdf"
    doc_4_lines = [
        "Rahul Sharma",
        "rahul.s@example.com | Bangalore, India",
        "PROFESSIONAL SUMMARY",
        "Backend engineer building high-throughput distributed systems.",
        "TECHNICAL SKILLS",
        "Go, Java, Spring Boot, Redis, Kubernetes, Apache Kafka, Microservices",
        "PROJECTS",
        "Distributed Order Engine",
        "Architected distributed microservices in Go, achieving 99.99% uptime and handling 50k events/sec.",
        "Event Streaming Gateway",
        "Integrated Kafka message queues for asynchronous payment processing.",
        "EXPERIENCE",
        "Software Engineer at Enterprise Labs",
        "Jan 2023 - Present",
        "Deployed Redis caching layers to optimize read throughput across database clusters.",
        "Maintained Kubernetes configurations for production deployments.",
    ]
    (RESUMES_DIR / doc_4_name).write_bytes(make_single_col_pdf(doc_4_lines))
    manifest.append({
        "file_id": "eval_04",
        "filename": doc_4_name,
        "format": "clean_pdf",
        "description": "Single-column PDF with distributed systems project metrics, cloud infrastructure, and caching evidence.",
        "expected_status": "success",
    })
    ground_truth.append({
        "file_id": "eval_04",
        "filename": doc_4_name,
        "expected_status": "success",
        "expected_sections": ["header", "summary", "skills", "projects", "experience"],
        "expected_skills": [
            {"skill_id": "go", "canonical_name": "Go", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "microservices", "canonical_name": "Microservices", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "apache-kafka", "canonical_name": "Apache Kafka", "expected_section": "projects", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "redis", "canonical_name": "Redis", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "kubernetes", "canonical_name": "Kubernetes", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "java", "canonical_name": "Java", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "spring-boot", "canonical_name": "Spring Boot", "expected_section": "skills", "expected_evidence_strength": "listed"},
        ],
        "negative_skills": ["python", "react", "flutter"],
    })

    # 5. eval_05_scanned_raster.pdf
    doc_5_name = "eval_05_scanned_raster.pdf"
    (RESUMES_DIR / doc_5_name).write_bytes(make_pdf_stream([]))
    manifest.append({
        "file_id": "eval_05",
        "filename": doc_5_name,
        "format": "scanned_pdf",
        "description": "Image-only/scanned PDF without extractable text layer, requiring OCR.",
        "expected_status": "ocr_required",
    })
    ground_truth.append({
        "file_id": "eval_05",
        "filename": doc_5_name,
        "expected_status": "ocr_required",
        "expected_sections": [],
        "expected_skills": [],
        "negative_skills": [],
    })

    # 6. eval_06_corrupted_file.pdf
    doc_6_name = "eval_06_corrupted_file.pdf"
    (RESUMES_DIR / doc_6_name).write_bytes(b"%PDF-1.4\nCorrupted binary payload\x00\xffwithout valid xref or root trailer.")
    manifest.append({
        "file_id": "eval_06",
        "filename": doc_6_name,
        "format": "corrupt_pdf",
        "description": "Malformed PDF binary missing object dictionary and trailer.",
        "expected_status": "pdf_read_error",
    })
    ground_truth.append({
        "file_id": "eval_06",
        "filename": doc_6_name,
        "expected_status": "pdf_read_error",
        "expected_sections": [],
        "expected_skills": [],
        "negative_skills": [],
    })

    # 7. eval_07_empty_doc.docx
    doc_7_name = "eval_07_empty_doc.docx"
    (RESUMES_DIR / doc_7_name).write_bytes(make_docx([]))
    manifest.append({
        "file_id": "eval_07",
        "filename": doc_7_name,
        "format": "empty_docx",
        "description": "Empty DOCX file containing no text paragraphs or tables.",
        "expected_status": "empty_document",
    })
    ground_truth.append({
        "file_id": "eval_07",
        "filename": doc_7_name,
        "expected_status": "empty_document",
        "expected_sections": [],
        "expected_skills": [],
        "negative_skills": [],
    })

    # 8. eval_08_ml_engineer_mixed.docx
    doc_8_name = "eval_08_ml_engineer_mixed.docx"
    doc_8_paragraphs = [
        "Maya Iyer",
        "maya.iyer@example.com",
        "PROFESSIONAL SUMMARY",
        "Machine learning practitioner with experience applying scikit-learn for exploratory modeling and data analysis.",
        "CORE SKILLS",
        "PyTorch, TensorFlow, Scikit-learn, Docker, Python",
        "KEY PROJECTS",
        "Transformer Benchmark",
        "Trained transformer models using PyTorch, achieving a 94.2% F1 score on benchmark classification tasks.",
        "WORK EXPERIENCE",
        "ML Intern at Neural Systems",
        "May 2024 - Sep 2024",
        "Containerized model serving using Docker for scalable inference endpoints.",
    ]
    (RESUMES_DIR / doc_8_name).write_bytes(make_docx(doc_8_paragraphs))
    manifest.append({
        "file_id": "eval_08",
        "filename": doc_8_name,
        "format": "mixed_docx",
        "description": "ML resume testing all four evidence strength levels: demonstrated_outcome, demonstrated_use, contextual_mention, and listed.",
        "expected_status": "success",
    })
    ground_truth.append({
        "file_id": "eval_08",
        "filename": doc_8_name,
        "expected_status": "success",
        "expected_sections": ["header", "summary", "skills", "projects", "experience"],
        "expected_skills": [
            {"skill_id": "pytorch", "canonical_name": "PyTorch", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "python", "canonical_name": "Python", "expected_section": "projects", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "docker", "canonical_name": "Docker", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "scikit-learn", "canonical_name": "scikit-learn", "expected_section": "summary", "expected_evidence_strength": "contextual_mention"},
            {"skill_id": "tensorflow", "canonical_name": "TensorFlow", "expected_section": "skills", "expected_evidence_strength": "listed"},
        ],
        "negative_skills": ["java", "kubernetes", "sql"],
    })

    # 9. eval_09_devops_formatting.pdf
    doc_9_name = "eval_09_devops_formatting.pdf"
    doc_9_lines = [
        "Suresh Kumar",
        "suresh.k@example.com | Hyderabad, India",
        "CORE COMPETENCIES",
        "Linux, Terraform, AWS, CI/CD, Jenkins, Docker",
        "KEY PROJECTS",
        "Infrastructure Automation",
        "Automated multi-cloud infrastructure provisioning using Terraform across production clusters.",
        "PROFESSIONAL EXPERIENCE HISTORY",
        "DevOps Engineer at CloudWorks",
        "Feb 2023 - Present",
        "Configured CI/CD deployment pipelines, cutting release cycle time by 60%.",
        "Administered Linux servers and Jenkins build pipelines.",
        "CERTIFICATIONS & CREDENTIALS",
        "AWS Certified Solutions Architect - Amazon",
    ]
    (RESUMES_DIR / doc_9_name).write_bytes(make_single_col_pdf(doc_9_lines))
    manifest.append({
        "file_id": "eval_09",
        "filename": doc_9_name,
        "format": "varied_pdf",
        "description": "DevOps resume with non-standard section titles (Core Competencies, Professional Experience History, Certifications & Credentials).",
        "expected_status": "success",
    })
    ground_truth.append({
        "file_id": "eval_09",
        "filename": doc_9_name,
        "expected_status": "success",
        "expected_sections": ["header", "skills", "projects", "experience", "certifications"],
        "expected_skills": [
            {"skill_id": "ci-cd", "canonical_name": "CI/CD", "expected_section": "experience", "expected_evidence_strength": "demonstrated_outcome"},
            {"skill_id": "terraform", "canonical_name": "Terraform", "expected_section": "projects", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "linux", "canonical_name": "Linux", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "jenkins", "canonical_name": "Jenkins", "expected_section": "experience", "expected_evidence_strength": "demonstrated_use"},
            {"skill_id": "docker", "canonical_name": "Docker", "expected_section": "skills", "expected_evidence_strength": "listed"},
            {"skill_id": "aws", "canonical_name": "Amazon Web Services", "expected_section": "certifications", "expected_evidence_strength": "contextual_mention"},
        ],
        "negative_skills": ["react", "c-plus-plus", "php"],
    })

    # 10. eval_10_minimal_header_only.docx
    doc_10_name = "eval_10_minimal_header_only.docx"
    doc_10_paragraphs = [
        "Jonathan Student",
        "CAREER OBJECTIVE",
        "Motivated engineering graduate seeking entry-level opportunities in technical teams.",
    ]
    (RESUMES_DIR / doc_10_name).write_bytes(make_docx(doc_10_paragraphs))
    manifest.append({
        "file_id": "eval_10",
        "filename": doc_10_name,
        "format": "minimal_docx",
        "description": "Minimal resume with header and career objective only; verifies zero false-positive extractions.",
        "expected_status": "success",
    })
    ground_truth.append({
        "file_id": "eval_10",
        "filename": doc_10_name,
        "expected_status": "success",
        "expected_sections": ["header", "summary"],
        "expected_skills": [],
        "negative_skills": ["python", "react", "docker", "java"],
    })

    (DATA_DIR / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    (DATA_DIR / "ground_truth.json").write_text(json.dumps(ground_truth, indent=2) + "\n", encoding="utf-8")
    print(f"Generated {len(manifest)} evaluation documents and labels in {DATA_DIR}.")
    return manifest, ground_truth


if __name__ == "__main__":
    generate_dataset()
