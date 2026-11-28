{% macro market_concentration(grain) %}
with awards as (
    select * from {{ ref('int_market_award_lines') }}
), coverage as (
    select {{ grain | join(', ') }},
        count(*) as award_count,
        sum(case when is_value_eligible then 1 else 0 end) as valued_award_count,
        sum(case when is_value_eligible then amount_eur end) as total_value_eur,
        count(distinct case when is_value_eligible then supplier_key end) as supplier_count,
        count(supplier_key) as supplier_known_count
    from awards group by {{ grain | join(', ') }}
), supplier_values as (
    select {{ grain | join(', ') }}, supplier_key, sum(amount_eur) as supplier_value
    from awards where is_value_eligible
    group by {{ grain | join(', ') }}, supplier_key
), shares as (
    select *, supplier_value / nullif(sum(supplier_value) over (
        partition by {{ grain | join(', ') }}
    ), 0) as supplier_share,
    row_number() over (
        partition by {{ grain | join(', ') }} order by supplier_value desc, supplier_key
    ) as supplier_rank
    from supplier_values
), concentration as (
    select {{ grain | join(', ') }},
        sum(power(100.0 * supplier_share, 2)) as hhi,
        max(supplier_share) as top1_share,
        case when count(supplier_share) > 0 then
            least(1.0, sum(case when supplier_rank <= 3 then supplier_share end))
        end as top3_share
    from shares group by {{ grain | join(', ') }}
)
select c.*,
    100.0 * c.valued_award_count / nullif(c.award_count, 0) as value_coverage_pct,
    100.0 * c.supplier_known_count / nullif(c.award_count, 0) as supplier_coverage_pct,
    h.hhi, h.top1_share, h.top3_share,
    case when h.hhi < 1500 then 'unconcentrated'
        when h.hhi <= 2500 then 'moderate'
        when h.hhi > 2500 then 'high' end as concentration_band,
    c.award_count < 10 as low_sample
from coverage c
left join concentration h on
    {% for column in grain %}
    c.{{ column }} {{ '=' if column in ['country', 'year'] else 'is not distinct from' }} h.{{ column }}
    {% if not loop.last %}and{% endif %}
    {% endfor %}
{% endmacro %}
