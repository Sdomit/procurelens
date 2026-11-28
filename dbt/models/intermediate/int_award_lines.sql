with current_decp as (
    select *,
        row_number() over (
            partition by contract_uid, supplier_id, modification_id order by award_line_id
        ) as duplicate_rank,
        count(*) over (
            partition by contract_uid, supplier_id, modification_id
        ) - 1 as duplicate_rows_dropped
    from {{ ref('stg_decp__award_lines') }}
    where is_current_version
)
select
    d.award_line_id,
    'decp' as source_system,
    'FRA' as country,
    d.notification_date as award_date,
    'FR:' || d.buyer_id as buyer_key,
    d.buyer_name,
    cast(d.buyer_region_code as {{ string_type() }}) as buyer_region_code,
    d.buyer_region_name,
    d.buyer_category,
    s.resolved_supplier_key as supplier_key,
    s.supplier_key as supplier_key_raw,
    d.cpv_code,
    d.cpv_division,
    d.procedure,
    d.is_framework,
    case
        when d.amount_anomaly is null and d.amount_eur between 0 and {{ var('value_outlier_eur') }}
            then d.amount_eur
    end as amount_eur,
    d.amount_eur as amount_eur_raw,
    d.bids_received,
    d.joint_bid_type,
    case
        when d.amount_anomaly is not null then 'anomaly'
        when d.amount_eur < 0 then 'negative'
        when d.amount_eur is null then 'missing'
        when d.amount_eur > {{ var('value_outlier_eur') }} then 'outlier'
        else 'ok'
    end as value_status,
    cast(null as {{ string_type() }}) as pairing_status,
    true as is_primary_source,
    d.duplicate_rows_dropped
from current_decp d
left join {{ ref('int_supplier_mentions') }} s
    on s.source_system = 'decp' and s.source_record_id = d.award_line_id
where d.duplicate_rank = 1

union all

select
    w.publication_number || '-' || cast(coalesce(w.winner_position, 0) as {{ string_type() }}),
    'ted',
    n.buyer_country,
    n.publication_date,
    n.buyer_country || ':' || upper(trim(n.buyer_identifier)),
    n.buyer_name,
    cast(null as {{ string_type() }}),
    cast(null as {{ string_type() }}),
    cast(null as {{ string_type() }}),
    s.resolved_supplier_key,
    s.supplier_key,
    cast(null as {{ string_type() }}),
    n.cpv_division,
    n.procedure_type,
    w.winner_count > 1 and w.pairing_status = 'ambiguous',
    case
        when w.tender_value_cur = 'EUR'
            and w.tender_value between 0 and {{ var('value_outlier_eur') }}
            then w.tender_value
    end,
    w.tender_value,
    w.received_submissions,
    cast(null as {{ string_type() }}),
    case
        when w.tender_value_cur <> 'EUR' then 'anomaly'
        when w.tender_value < 0 then 'negative'
        when w.tender_value is null or w.tender_value_cur is null then 'missing'
        when w.tender_value > {{ var('value_outlier_eur') }} then 'outlier'
        else 'ok'
    end,
    w.pairing_status,
    n.buyer_country = 'BEL',
    0
from {{ ref('stg_ted__winners') }} w
inner join {{ ref('stg_ted__notices') }} n using (publication_number)
left join {{ ref('int_supplier_mentions') }} s
    on s.source_system = 'ted'
    and s.source_record_id = w.publication_number || '-' || cast(w.winner_position as {{ string_type() }})
