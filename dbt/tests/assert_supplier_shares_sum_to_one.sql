with supplier_values as (
    select country, region, cpv_division, year, supplier_key, sum(amount_eur) as supplier_value
    from {{ ref('int_market_award_lines') }} where is_value_eligible
    group by country, region, cpv_division, year, supplier_key
), shares as (
    select *, supplier_value / nullif(sum(supplier_value) over (
        partition by country, region, cpv_division, year
    ), 0) as supplier_share
    from supplier_values
)
select country, region, cpv_division, year, sum(supplier_share) as total_share
from shares group by country, region, cpv_division, year
having abs(sum(supplier_share) - 1.0) >= 0.000001
