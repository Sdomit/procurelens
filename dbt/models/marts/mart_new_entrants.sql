select a.country, a.region, a.cpv_division, a.year,
    count(*) as award_count,
    count(s.first_award_date) as supplier_known_count,
    100.0 * count(s.first_award_date) / nullif(count(*), 0) as supplier_coverage_pct,
    sum(case when extract(year from s.first_award_date) = a.year then 1 else 0 end)
        as new_supplier_award_count,
    case when a.year <> 2024 then
        1.0 * sum(case when extract(year from s.first_award_date) = a.year then 1 else 0 end)
            / nullif(count(*), 0)
    end as new_supplier_share,
    a.year = 2024 as is_baseline_year,
    count(*) < 10 as low_sample
from {{ ref('int_market_award_lines') }} a
left join {{ ref('dim_supplier') }} s using (supplier_key)
group by a.country, a.region, a.cpv_division, a.year
