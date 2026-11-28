"""Market evidence aggregation, statistical calculation, and quality gate evaluation.

Computes reproducible skill frequencies, rates, missing-data statistics, and quality-gate
evaluations across roles and seniority groups with explicitly documented denominators.
"""

from __future__ import annotations

import calendar
from collections import Counter
from datetime import date, datetime, timezone
from typing import Any, Iterable, Mapping, Sequence

from .catalog import ResumeIntelligenceCatalog
from .job_market import TARGET_ROLE_IDS
from .job_market_schemas import (
    AGGREGATION_SCHEMA_VERSION,
    REPORT_SCHEMA_VERSION,
    DeduplicationStats,
    EvidenceThresholds,
    FreshnessStats,
    MarketEvidenceReport,
    MissingDataStats,
    NormalizedJobPosting,
    QualityGateEvaluation,
    RoleSeniorityAggregation,
    RubricConfidencePolicy,
    SeniorityLevel,
    SkillFrequencyStats,
)


def _subtract_months(value: date, months: int) -> date:
    month_index = value.year * 12 + value.month - 1 - months
    year, month = divmod(month_index, 12)
    month += 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _denominator_definition(role_id: str, seniority: str, denominator: int) -> str:
    return (
        f"Denominator N = {denominator} is the total number of unique, non-duplicate eligible "
        f"postings for role '{role_id}' and seniority group '{seniority}'. Postings with zero "
        f"detected skills are retained in N to prevent positive survivorship bias in skill demand rates."
    )


def evaluate_quality_gate(
    eligible_postings: Sequence[NormalizedJobPosting],
    total_group_postings: Sequence[NormalizedJobPosting],
    catalog: ResumeIntelligenceCatalog,
    thresholds: EvidenceThresholds,
    *,
    as_of_date: date,
    confidence_policy: RubricConfidencePolicy | None = None,
) -> QualityGateEvaluation:
    """Evaluate quality gates against configured evidence thresholds."""

    eligible_count = len(eligible_postings)
    total_count = len(total_group_postings)

    if eligible_count == 0:
        return QualityGateEvaluation(
            thresholds_met=False,
            evidence_tier="taxonomy_only" if total_count == 0 else "insufficient_market_evidence",
            confidence="low",
            checks={
                "eligible_postings": False,
                "unique_employers": False,
                "distinct_sources": False,
                "recency": False,
                "duplicate_rate": True,
                "required_skill_coverage": False,
                "skill_extraction_confidence": False,
                "india_location_coverage": False,
                "temporal_span": False,
                "single_source_share": False,
                "licensed_sources": False,
            },
            blockers=["Zero eligible job postings available for evidence evaluation."],
            limitations=[
                "Evidence tier is unvalidated due to absence of eligible market records.",
                "Frequencies cannot be calculated and no scoring weights can be inferred.",
            ],
        )

    employer_names = {
        p.employer_name.strip().casefold() for p in eligible_postings if p.employer_name.strip()
    }
    source_counts = Counter(p.source_id for p in eligible_postings)
    source_count = len(source_counts)
    max_source_share = round(max(source_counts.values()) / eligible_count, 3)

    posted_dates = [p.posted_at for p in eligible_postings if p.posted_at is not None]
    temporal_start = min(posted_dates) if posted_dates else None
    temporal_end = max(posted_dates) if posted_dates else None
    temporal_span_days = (
        (temporal_end - temporal_start).days if (temporal_start and temporal_end) else 0
    )

    cutoff = _subtract_months(as_of_date, thresholds.recency_window_months)
    recent_count = sum(1 for d in posted_dates if cutoff <= d <= as_of_date)
    recency_ratio = round(recent_count / eligible_count, 3)

    duplicate_count = sum(1 for p in total_group_postings if p.duplicate_of is not None)
    duplicate_rate = (
        round(duplicate_count / total_count, 3) if total_count > 0 else 0.0
    )

    required_coverage = round(
        sum(1 for p in eligible_postings if p.required_skill_ids) / eligible_count, 3
    )
    mean_confidence = round(
        sum(p.skill_extraction_confidence for p in eligible_postings) / eligible_count, 3
    )
    india_ratio = round(
        sum(1 for p in eligible_postings if p.location.india_evidence) / eligible_count, 3
    )

    licensed_sources = all(
        (catalog.sources.get(source_id) is not None)
        and catalog.sources[source_id].status == "approved_for_import"
        for source_id in source_counts
    )

    checks = {
        "eligible_postings": eligible_count >= thresholds.minimum_eligible_postings,
        "unique_employers": len(employer_names) >= thresholds.minimum_unique_employers,
        "distinct_sources": source_count >= thresholds.minimum_distinct_sources,
        "recency": recency_ratio >= thresholds.minimum_recency_ratio,
        "duplicate_rate": duplicate_rate <= thresholds.maximum_duplicate_rate,
        "required_skill_coverage": required_coverage >= thresholds.minimum_required_skill_coverage,
        "skill_extraction_confidence": mean_confidence >= thresholds.minimum_mean_skill_extraction_confidence,
        "india_location_coverage": india_ratio >= thresholds.minimum_india_location_ratio,
        "temporal_span": temporal_span_days >= thresholds.minimum_temporal_span_days,
        "single_source_share": max_source_share <= thresholds.maximum_single_source_share,
        "licensed_sources": licensed_sources,
    }

    thresholds_met = all(checks.values())

    blockers: list[str] = []
    if not checks["eligible_postings"]:
        blockers.append(
            f"Fewer than {thresholds.minimum_eligible_postings} eligible postings ({eligible_count} found)."
        )
    if not checks["unique_employers"]:
        blockers.append(
            f"Fewer than {thresholds.minimum_unique_employers} unique employers ({len(employer_names)} found)."
        )
    if not checks["distinct_sources"]:
        blockers.append(
            f"Fewer than {thresholds.minimum_distinct_sources} distinct sources ({source_count} found)."
        )
    if not checks["recency"]:
        blockers.append(
            f"Recency ratio {recency_ratio:.1%} is below configured minimum {thresholds.minimum_recency_ratio:.1%}."
        )
    if not checks["duplicate_rate"]:
        blockers.append(
            f"Duplicate rate {duplicate_rate:.1%} exceeds configured maximum {thresholds.maximum_duplicate_rate:.1%}."
        )
    if not checks["required_skill_coverage"]:
        blockers.append(
            f"Required skill coverage {required_coverage:.1%} is below configured minimum {thresholds.minimum_required_skill_coverage:.1%}."
        )
    if not checks["skill_extraction_confidence"]:
        blockers.append(
            f"Mean extraction confidence {mean_confidence:.3f} is below minimum {thresholds.minimum_mean_skill_extraction_confidence:.3f}."
        )
    if not checks["india_location_coverage"]:
        blockers.append(
            f"India location coverage {india_ratio:.1%} is below configured minimum {thresholds.minimum_india_location_ratio:.1%}."
        )
    if not checks["temporal_span"]:
        blockers.append(
            f"Temporal span {temporal_span_days} days is below configured minimum {thresholds.minimum_temporal_span_days} days."
        )
    if not checks["single_source_share"]:
        blockers.append(
            f"Maximum single-source share {max_source_share:.1%} exceeds configured maximum {thresholds.maximum_single_source_share:.1%}."
        )
    if not checks["licensed_sources"]:
        blockers.append("One or more contributing sources are not approved and licensed for import.")

    # Confidence calculation
    policy_medium = (
        confidence_policy.minimum_medium_confidence_postings
        if confidence_policy
        else max(1, thresholds.minimum_eligible_postings // 2)
    )
    policy_high = (
        confidence_policy.minimum_high_confidence_postings
        if confidence_policy
        else thresholds.minimum_eligible_postings
    )

    if thresholds_met and eligible_count >= policy_high:
        confidence = "high"
    elif eligible_count >= policy_medium:
        confidence = "medium"
    else:
        confidence = "low"

    evidence_tier = (
        "threshold_met_pending_review" if thresholds_met else "insufficient_market_evidence"
    )

    limitations = [
        "Posting frequency describes observed market demand; it does not represent hiring probability or guarantee interview success.",
        "Rubrics generated from market data remain unvalidated until documented manual human review approves requirement weights.",
        "Sample sizes reflect available permitted records; market dynamics may vary across specific sectors and regions.",
    ]
    if not posted_dates:
        limitations.append("No posting dates were available to verify temporal freshness.")
    if not employer_names:
        limitations.append("Employer names were unpopulated; employer concentration cannot be ruled out.")

    return QualityGateEvaluation(
        thresholds_met=thresholds_met,
        evidence_tier=evidence_tier,
        confidence=confidence,
        checks=checks,
        blockers=blockers,
        limitations=limitations,
    )


def aggregate_role_seniority(
    role_id: str,
    seniority: SeniorityLevel,
    eligible_postings: Sequence[NormalizedJobPosting],
    all_group_postings: Sequence[NormalizedJobPosting],
    catalog: ResumeIntelligenceCatalog,
    thresholds: EvidenceThresholds,
    *,
    as_of_date: date,
    confidence_policy: RubricConfidencePolicy | None = None,
) -> RoleSeniorityAggregation:
    """Calculate reproducible skill statistics and data audits for one role and seniority group."""

    denominator = len(eligible_postings)
    definition = _denominator_definition(role_id, seniority, denominator)

    role_record = catalog.roles.get(role_id)
    canonical_title = role_record.canonical_title if role_record else role_id

    # 1. Missing Data Audits
    if denominator > 0:
        missing_skills_count = sum(
            1
            for p in eligible_postings
            if not p.required_skill_ids and not p.preferred_skill_ids and not p.mentioned_skill_ids
        )
        missing_employer_count = sum(
            1 for p in eligible_postings if not p.employer_name.strip()
        )
        missing_location_count = sum(
            1 for p in eligible_postings if not p.location.city and not p.location.state
        )
        missing_date_count = sum(1 for p in eligible_postings if p.posted_at is None)
        missing_exp_count = sum(
            1 for p in eligible_postings if p.experience_min_years is None and p.experience_max_years is None
        )

        missing_data = MissingDataStats(
            total_postings=denominator,
            missing_skills_count=missing_skills_count,
            missing_skills_rate=round(missing_skills_count / denominator, 4),
            missing_employer_count=missing_employer_count,
            missing_employer_rate=round(missing_employer_count / denominator, 4),
            missing_location_count=missing_location_count,
            missing_location_rate=round(missing_location_count / denominator, 4),
            missing_posted_date_count=missing_date_count,
            missing_posted_date_rate=round(missing_date_count / denominator, 4),
            missing_experience_count=missing_exp_count,
            missing_experience_rate=round(missing_exp_count / denominator, 4),
        )
    else:
        missing_data = MissingDataStats(
            total_postings=0,
            missing_skills_count=0,
            missing_skills_rate=0.0,
            missing_employer_count=0,
            missing_employer_rate=0.0,
            missing_location_count=0,
            missing_location_rate=0.0,
            missing_posted_date_count=0,
            missing_posted_date_rate=0.0,
            missing_experience_count=0,
            missing_experience_rate=0.0,
        )

    # 2. Deduplication Audits
    total_input = len(all_group_postings)
    source_record_dups = sum(
        1 for p in all_group_postings if p.duplicate_kind == "source_record"
    )
    content_dups = sum(1 for p in all_group_postings if p.duplicate_kind == "content")
    total_dups = source_record_dups + content_dups
    dup_rate = round(total_dups / total_input, 4) if total_input > 0 else 0.0

    deduplication = DeduplicationStats(
        total_input_postings=total_input,
        eligible_unique_count=denominator,
        source_record_duplicates=source_record_dups,
        content_duplicates=content_dups,
        duplicate_rate=dup_rate,
    )

    # 3. Freshness Audits
    posted_dates = [p.posted_at for p in eligible_postings if p.posted_at is not None]
    earliest_date = min(posted_dates) if posted_dates else None
    latest_date = max(posted_dates) if posted_dates else None
    temporal_span = (
        (latest_date - earliest_date).days if (earliest_date and latest_date) else 0
    )
    cutoff = _subtract_months(as_of_date, thresholds.recency_window_months)
    recent_count = sum(1 for d in posted_dates if cutoff <= d <= as_of_date)
    recency_ratio = round(recent_count / denominator, 4) if denominator > 0 else 0.0

    freshness = FreshnessStats(
        recency_window_months=thresholds.recency_window_months,
        recent_postings_count=recent_count,
        recency_ratio=recency_ratio,
        earliest_posted_date=earliest_date,
        latest_posted_date=latest_date,
        temporal_span_days=temporal_span,
    )

    # 4. Source Distribution & Location
    source_counts = Counter(p.source_id for p in eligible_postings)
    employer_count = len(
        {p.employer_name.strip().casefold() for p in eligible_postings if p.employer_name.strip()}
    )
    india_ratio = (
        round(
            sum(1 for p in eligible_postings if p.location.india_evidence) / denominator, 4
        )
        if denominator > 0
        else 0.0
    )

    # 5. Skill Frequencies & Rates against Denominator N
    required_counts: Counter[str] = Counter()
    preferred_counts: Counter[str] = Counter()
    mention_counts: Counter[str] = Counter()

    for p in eligible_postings:
        for s_id in p.required_skill_ids:
            required_counts[s_id] += 1
            mention_counts[s_id] += 1
        for s_id in p.preferred_skill_ids:
            preferred_counts[s_id] += 1
            mention_counts[s_id] += 1
        for s_id in p.mentioned_skill_ids:
            mention_counts[s_id] += 1

    all_active_skills = sorted(set(required_counts) | set(preferred_counts) | set(mention_counts))
    skill_frequencies: list[SkillFrequencyStats] = []

    for s_id in all_active_skills:
        skill_rec = catalog.skills.get(s_id)
        canonical_name = skill_rec.canonical_name if skill_rec else s_id

        r_count = required_counts[s_id]
        p_count = preferred_counts[s_id]
        m_count = mention_counts[s_id]

        r_rate = round(r_count / denominator, 4) if denominator > 0 else 0.0
        p_rate = round(p_count / denominator, 4) if denominator > 0 else 0.0
        m_rate = round(m_count / denominator, 4) if denominator > 0 else 0.0

        skill_frequencies.append(
            SkillFrequencyStats(
                skill_id=s_id,
                canonical_name=canonical_name,
                required_count=r_count,
                required_rate=r_rate,
                preferred_count=p_count,
                preferred_rate=p_rate,
                mention_count=m_count,
                mention_rate=m_rate,
                denominator=denominator,
            )
        )

    # Sort skills by descending required_count, then mention_count, then skill_id
    skill_frequencies.sort(key=lambda item: (-item.required_count, -item.mention_count, item.skill_id))

    # 6. Quality Gate Evaluation
    quality_gate = evaluate_quality_gate(
        eligible_postings,
        all_group_postings,
        catalog,
        thresholds,
        as_of_date=as_of_date,
        confidence_policy=confidence_policy,
    )

    return RoleSeniorityAggregation(
        schema_version=AGGREGATION_SCHEMA_VERSION,
        role_id=role_id,
        canonical_title=canonical_title,
        seniority=seniority,
        denominator=denominator,
        denominator_definition=definition,
        skill_frequencies=skill_frequencies,
        missing_data=missing_data,
        deduplication=deduplication,
        freshness=freshness,
        source_distribution=dict(sorted(source_counts.items())),
        unique_employers_count=employer_count,
        india_location_ratio=india_ratio,
        quality_gate=quality_gate,
    )


def aggregate_market_evidence(
    postings: Sequence[NormalizedJobPosting],
    catalog: ResumeIntelligenceCatalog,
    thresholds: EvidenceThresholds,
    *,
    dataset_version: str,
    as_of_date: date,
    role_ids: Sequence[str] = TARGET_ROLE_IDS,
    seniorities: Sequence[SeniorityLevel] | None = None,
    confidence_policy: RubricConfidencePolicy | None = None,
) -> MarketEvidenceReport:
    """Produce a multi-role, seniority-segmented market evidence report."""

    all_postings = list(postings)
    eligible_postings = [p for p in all_postings if p.duplicate_of is None]

    allowed_seniorities: tuple[SeniorityLevel, ...] = (
        tuple(seniorities)
        if seniorities
        else ("entry_level", "junior_intern", "experienced", "unspecified")
    )

    aggregations: list[RoleSeniorityAggregation] = []

    for role_id in role_ids:
        # Determine which seniorities are present for this role
        role_all = [p for p in all_postings if p.normalized_role_id == role_id]
        role_eligible = [p for p in eligible_postings if p.normalized_role_id == role_id]

        present_seniorities = {p.seniority for p in role_all}

        # If specific seniorities requested, use them; otherwise process present ones or default to entry_level
        eval_seniorities = [s for s in allowed_seniorities if s in present_seniorities]
        if not eval_seniorities:
            eval_seniorities = ["entry_level"]

        for seniority in eval_seniorities:
            group_eligible = [p for p in role_eligible if p.seniority == seniority]
            group_all = [p for p in role_all if p.seniority == seniority]

            agg = aggregate_role_seniority(
                role_id=role_id,
                seniority=seniority,
                eligible_postings=group_eligible,
                all_group_postings=group_all,
                catalog=catalog,
                thresholds=thresholds,
                as_of_date=as_of_date,
                confidence_policy=confidence_policy,
            )
            aggregations.append(agg)

    return MarketEvidenceReport(
        schema_version=REPORT_SCHEMA_VERSION,
        dataset_version=dataset_version,
        as_of_date=as_of_date,
        generated_at=datetime.now(timezone.utc).isoformat(),
        total_input_postings=len(all_postings),
        total_accepted_postings=len(all_postings),
        total_unique_postings=len(eligible_postings),
        aggregations=aggregations,
    )
