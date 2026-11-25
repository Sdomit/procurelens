with decp as (
    select count(*) as row_count,
        sum(case when amount_eur is null then 1 else 0 end) as value_missing,
        sum(case when amount_anomaly is not null or amount_eur < 0 then 1 else 0 end) as value_anomaly,
        sum(case when bids_received is null then 1 else 0 end) as bids_missing,
        sum(case when supplier_siret_valid then 1 else 0 end) as siret_valid,
        {{ days_between('max(notification_date)', 'current_date') }} as freshness_days
    from {{ ref('stg_decp__award_lines') }} where is_current_version
), duplicates as (
    select coalesce(sum(duplicate_rows_dropped), 0) as rows_dropped
    from {{ ref('int_award_lines') }} where source_system = 'decp'
), notice_pairing as (
    select publication_number, max(pairing_status) as pairing_status
    from {{ ref('stg_ted__winners') }} group by publication_number
), ted as (
    select count(*) as notice_count,
        sum(case when p.pairing_status in ('single', 'aligned') then 1 else 0 end) as usable,
        sum(case when p.pairing_status <> 'no_winner' then 1 else 0 end) as with_winner,
        sum(case when p.pairing_status = 'no_winner' then 1 else 0 end) as no_winner,
        {{ days_between('max(n.publication_date)', 'current_date') }} as freshness_days
    from {{ ref('stg_ted__notices') }} n
    left join notice_pairing p using (publication_number)
), suppliers as (
    select count(*) as mention_count,
        sum(case when resolved_supplier_key like 'FR:%' or resolved_supplier_key like 'BE:%'
            or resolved_supplier_key like 'VAT:%' then 1 else 0 end) as identified
    from {{ ref('int_supplier_mentions') }}
), fuzzy as (
    select count(*) as name_key_count,
        {{ count_where("decision in ('auto_merge', 'auto_merge_exact_name')") }} as auto_merged,
        {{ count_where("decision = 'auto_merge_exact_name'") }} as exact_name_merged,
        {{ count_where("decision = 'review'") }} as review_count
    from {{ ref('int_supplier_matches') }}
), reconciliation as (
    select count(*) as eligible_count, sum(case when matched then 1 else 0 end) as matched_count,
        {{ count_where("match_level = 'siret_current'") }} as strict_count
    from {{ ref('int_ted_fr_reconciliation') }}
), metrics as (
    select 'decp_current_rows' as check_name, 'decp' as source_system,
        cast(row_count as double) as metric_value, cast(1 as double) as threshold,
        '>=' as comparator, row_count as award_count,
        'Current DECP source rows before deduplication; require at least 1 row.' as description
    from decp
    union all
    select 'decp_natural_key_duplicates', 'decp', cast(x.rows_dropped as double), 0, '<=', d.row_count,
        'Extra current natural-key rows dropped deterministically; require 0 duplicates.'
    from duplicates x cross join decp d
    union all
    select 'decp_value_missing_pct', 'decp', 100.0 * value_missing / nullif(row_count, 0),
        30, '<=', row_count, 'Current rows with null raw value; require at most 30 percent.' from decp
    union all
    select 'decp_value_anomaly_pct', 'decp', 100.0 * value_anomaly / nullif(row_count, 0),
        10, '<=', row_count,
        'Current rows with upstream anomaly or negative raw value; require at most 10 percent.' from decp
    union all
    select 'decp_bids_missing_pct', 'decp', 100.0 * bids_missing / nullif(row_count, 0),
        30, '<=', row_count, 'Current rows with unknown bid count; require at most 30 percent.' from decp
    union all
    select 'decp_siret_valid_pct', 'decp', 100.0 * siret_valid / nullif(row_count, 0),
        80, '>=', row_count, 'Format-valid SIRET among all current rows; require at least 80 percent.'
    from decp
    union all
    select 'ted_pairing_usable_pct', 'ted', 100.0 * usable / nullif(with_winner, 0),
        60, '>=', with_winner,
        'Single or aligned notices divided by notices with winners; require at least 60 percent.' from ted
    union all
    select 'ted_no_winner_pct', 'ted', 100.0 * no_winner / nullif(notice_count, 0),
        15, '<=', notice_count, 'No-winner notices among all notices; require at most 15 percent.' from ted
    union all
    select 'supplier_identified_pct', 'all', 100.0 * identified / nullif(mention_count, 0),
        70, '>=', mention_count,
        'Mentions resolved with SIREN, KBO or VAT among all mentions; require at least 70 percent.'
    from suppliers
    union all
    select 'ted_fr_recon_match_pct', 'ted', 100.0 * matched_count / nullif(eligible_count, 0),
        50, '>=', eligible_count,
        'Buyer SIRET/current or SIREN/any-version and supplier SIREN within 120 days; require 50 percent. Remaining misses reflect the DECP single-CPV scope filter and DECP coverage gaps.'
    from reconciliation
    union all
    select 'ted_fr_recon_strict_match_pct', 'ted',
        100.0 * strict_count / nullif(eligible_count, 0), 0, '>=', eligible_count,
        'Informational current DECP buyer SIRET and supplier SIREN within 120 days; threshold 0, always pass. Remaining misses reflect the DECP single-CPV scope filter and DECP coverage gaps.'
    from reconciliation
    union all
    select 'supplier_fuzzy_auto_merged', 'all', cast(auto_merged as double), 0, '>=',
        name_key_count, 'Name-only keys automatically merged by identified or exact-name rules; threshold 0.'
    from fuzzy
    union all
    select 'supplier_auto_merge_exact_name', 'all', cast(exact_name_merged as double), 0, '>=',
        name_key_count, 'Exact normalized-name decisions involving unknown-country name keys; threshold 0.'
    from fuzzy
    union all
    select 'supplier_review_queue_size', 'all', cast(review_count as double), 2000, '<=',
        name_key_count, 'Name-only keys awaiting review; require at most 2000.'
    from fuzzy
    union all
    select 'freshness_days_decp', 'decp', cast(freshness_days as double), 90, '<=', row_count,
        'Days since latest current DECP notification, not load date; require at most 90 days.' from decp
    union all
    select 'freshness_days_ted', 'ted', cast(freshness_days as double), 30, '<=', notice_count,
        'Days since latest TED publication, not load date; require at most 30 days.' from ted
)
select check_name, source_system, metric_value, threshold, comparator,
    case when check_name = 'ted_fr_recon_strict_match_pct' then 'pass'
        when (comparator = '>=' and metric_value >= threshold)
        or (comparator = '<=' and metric_value <= threshold) then 'pass' else 'warn' end as status,
    description, award_count,
    cast(case when metric_value is not null then 100 else 0 end as double) as metric_coverage_pct,
    award_count < 10 as low_sample
from metrics
