select 'concentration' as mart, top1_share as share
from {{ ref('mart_market_concentration') }} where top1_share < -1e-9 or top1_share > 1 + 1e-9
union all
select 'concentration_top3', top3_share
from {{ ref('mart_market_concentration') }} where top3_share < -1e-9 or top3_share > 1 + 1e-9
union all
select 'concentration_country', top1_share
from {{ ref('mart_market_concentration_country') }} where top1_share < -1e-9 or top1_share > 1 + 1e-9
union all
select 'concentration_country_top3', top3_share
from {{ ref('mart_market_concentration_country') }} where top3_share < -1e-9 or top3_share > 1 + 1e-9
union all
select 'competition', single_bid_rate
from {{ ref('mart_competition') }} where single_bid_rate < -1e-9 or single_bid_rate > 1 + 1e-9
union all
select 'entrants', new_supplier_share
from {{ ref('mart_new_entrants') }} where new_supplier_share < -1e-9 or new_supplier_share > 1 + 1e-9
union all
select 'dependency', top_supplier_share
from {{ ref('mart_buyer_dependency') }} where top_supplier_share < -1e-9 or top_supplier_share > 1 + 1e-9
