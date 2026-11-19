select * from {{ ref('mart_market_concentration') }}
where hhi < 0 or hhi > 10000
