select 'concentration' as mart, top1_share as share
from {{ ref('mart_market_concentration') }} where top1_share < 0 or top1_share > 1
union all
select 'concentration_top3', top3_share
from {{ ref('mart_market_concentration') }} where top3_share < 0 or top3_share > 1
union all
select 'competition', single_bid_rate
from {{ ref('mart_competition') }} where single_bid_rate < 0 or single_bid_rate > 1
union all
select 'entrants', new_supplier_share
from {{ ref('mart_new_entrants') }} where new_supplier_share < 0 or new_supplier_share > 1
union all
select 'dependency', top_supplier_share
from {{ ref('mart_buyer_dependency') }} where top_supplier_share < 0 or top_supplier_share > 1
