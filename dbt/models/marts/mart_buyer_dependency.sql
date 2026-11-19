with coverage as (
    select buyer_key, year, count(*) as award_count,
        sum(case when is_value_eligible then 1 else 0 end) as valued_award_count,
        sum(case when is_value_eligible then amount_eur end) as total_value_eur,
        count(distinct case when is_value_eligible then supplier_key end) as supplier_count,
        count(supplier_key) as supplier_known_count
    from {{ ref('int_market_award_lines') }} group by buyer_key, year
), supplier_values as (
    select buyer_key, year, supplier_key, sum(amount_eur) as supplier_value
    from {{ ref('int_market_award_lines') }} where is_value_eligible
    group by buyer_key, year, supplier_key
), ranked as (
    select *, row_number() over (
        partition by buyer_key, year order by supplier_value desc, supplier_key
    ) as supplier_rank
    from supplier_values
)
select c.*,
    100.0 * c.valued_award_count / nullif(c.award_count, 0) as value_coverage_pct,
    100.0 * c.supplier_known_count / nullif(c.award_count, 0) as supplier_coverage_pct,
    r.supplier_key as top_supplier_key,
    r.supplier_value / nullif(c.total_value_eur, 0) as top_supplier_share,
    c.award_count < 10 as low_sample
from coverage c
left join ranked r
    on c.buyer_key is not distinct from r.buyer_key and c.year = r.year and r.supplier_rank = 1
