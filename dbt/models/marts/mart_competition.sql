select country, region, cpv_division, year, procedure,
    count(*) as award_count,
    count(bids_received) as bids_known_count,
    100.0 * count(bids_received) / nullif(count(*), 0) as bids_coverage_pct,
    sum(case when bids_received = 1 then 1 else 0 end) as single_bid_count,
    1.0 * sum(case when bids_received = 1 then 1 else 0 end)
        / nullif(count(bids_received), 0) as single_bid_rate,
    median(bids_received) as median_bids,
    count(*) < 10 as low_sample
from {{ ref('int_market_award_lines') }}
group by country, region, cpv_division, year, procedure
