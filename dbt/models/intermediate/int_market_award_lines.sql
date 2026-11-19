select *,
    case when country = 'BEL' then 'Belgium' else buyer_region_name end as region,
    cast(extract(year from award_date) as integer) as year,
    amount_eur is not null and not is_framework as is_value_eligible
from {{ ref('fct_award_line') }}
