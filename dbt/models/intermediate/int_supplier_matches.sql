{{ config(materialized='table') }}

with recursive identified_candidates as (
    select source_key, score,
        row_number() over (partition by source_key order by score desc, candidate_key) as identified_rank
    from {{ ref('int_supplier_match_candidates') }}
    where candidate_method in ('siren', 'kbo', 'vat')
), identified_scores as (
    select source_key,
        max(case when identified_rank = 1 then score end) as best_identified_score,
        max(case when identified_rank = 2 then score end) as second_identified_score
    from identified_candidates
    group by source_key
), exact_pairs as (
    select source_key, candidate_key,
        case when source_key not like 'NAME:UNK:%' then source_key
            when candidate_key not like 'NAME:UNK:%' then candidate_key
            else least(source_key, candidate_key) end as exact_target_key
    from {{ ref('int_supplier_match_candidates') }}
    where candidate_method = 'name' and source_name = candidate_name and source_name <> ''
        and (source_key like 'NAME:UNK:%' or candidate_key like 'NAME:UNK:%')
), exact_candidates as (
    select *,
        row_number() over (
            partition by source_key
            order by case when exact_target_key like 'NAME:UNK:%' then 1 else 0 end,
                exact_target_key, candidate_key
        ) as exact_rank
    from exact_pairs
), inputs as (
    select s.supplier_key as source_key,
        case when o.decision = 'accept' then o.target_key
            else coalesce(o.target_key, e.candidate_key, c.candidate_key) end as candidate_key,
        case when e.candidate_key is not null then 1.0 else c.score end as score,
        o.decision as override_decision, c.candidate_method,
        e.exact_target_key,
        e.candidate_key is not null as exact_name_match,
        length(s.normalized_name) < 6
            or (position(' ' in trim(s.normalized_name)) = 0
                and length(s.normalized_name) < 8) as short_name,
        i.second_identified_score is not null
            and i.best_identified_score < i.second_identified_score + 0.02 as ambiguous
    from {{ ref('int_supplier_keys') }} s
    left join {{ ref('int_supplier_match_candidates') }} c
        on c.source_key = s.supplier_key and c.rank = 1
    left join identified_scores i on i.source_key = s.supplier_key
    left join exact_candidates e on e.source_key = s.supplier_key and e.exact_rank = 1
        and (s.supplier_key like 'NAME:UNK:%' or c.candidate_method = 'name')
    left join {{ ref('supplier_match_overrides') }} o on o.source_key = s.supplier_key
    where s.supplier_key_method = 'name'
), reasons as (
    select *,
        case
            when override_decision is not null then null
            when score >= {{ var('match_auto_threshold', 0.97) }}
                and not exact_name_match and candidate_method in ('siren', 'kbo', 'vat')
                and ambiguous then 'ambiguous_identified_candidates'
            when score >= {{ var('match_review_threshold', 0.90) }}
                and short_name then 'short_name'
            when not exact_name_match and score >= {{ var('match_review_threshold', 0.90) }}
                and candidate_method = 'name' then 'name_only_candidate'
            when not exact_name_match and score >= {{ var('match_review_threshold', 0.90) }}
                and score < {{ var('match_auto_threshold', 0.97) }} then 'score_band'
        end as review_reason
    from inputs
), decisions as (
    select source_key, candidate_key, score, review_reason, exact_target_key,
        case
            when override_decision = 'accept' then 'manual_accept'
            when override_decision = 'reject' then 'manual_reject'
            when review_reason is not null then 'review'
            when exact_name_match then 'auto_merge_exact_name'
            when score >= {{ var('match_auto_threshold', 0.97) }}
                and candidate_method in ('siren', 'kbo', 'vat') then 'auto_merge'
            else 'no_match'
        end as decision
    from reasons
), initial_resolutions as (
    select *,
        case when decision = 'auto_merge_exact_name' then exact_target_key
            when decision in ('auto_merge', 'manual_accept')
            then candidate_key else source_key end as resolved_key
    from decisions
), resolution_paths (source_key, resolved_key) as (
    select source_key, resolved_key from initial_resolutions
    union
    select p.source_key, t.resolved_key
    from resolution_paths p
    inner join initial_resolutions t on p.resolved_key = t.source_key
    where t.resolved_key <> t.source_key
), final_targets as (
    select p.source_key, p.resolved_key
    from resolution_paths p
    left join initial_resolutions t on p.resolved_key = t.source_key
    where t.source_key is null or t.resolved_key = t.source_key
)
select d.source_key, d.candidate_key, d.score, d.decision, d.review_reason,
    coalesce(f.resolved_key, d.resolved_key) as resolved_key
from initial_resolutions d
left join final_targets f on d.source_key = f.source_key
