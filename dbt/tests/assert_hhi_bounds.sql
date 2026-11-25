select * from {{ ref('mart_market_concentration') }}
where hhi < -1e-6 or hhi > 10000 + 1e-6
