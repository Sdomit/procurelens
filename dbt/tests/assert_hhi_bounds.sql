select 'regional' as grain, country, cpv_division, year, hhi
from {{ ref('mart_market_concentration') }}
where hhi < -1e-6 or hhi > 10000 + 1e-6
union all
select 'country', country, cpv_division, year, hhi
from {{ ref('mart_market_concentration_country') }}
where hhi < -1e-6 or hhi > 10000 + 1e-6
