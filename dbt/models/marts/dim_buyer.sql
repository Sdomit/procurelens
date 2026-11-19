with attributes as (
    select buyer_key, 'buyer_name' as attribute, buyer_name as value
    from {{ ref('int_award_lines') }}
    union all
    select buyer_key, 'country', country from {{ ref('int_award_lines') }}
    union all
    select buyer_key, 'region_code', buyer_region_code from {{ ref('int_award_lines') }}
    union all
    select buyer_key, 'region_name', buyer_region_name from {{ ref('int_award_lines') }}
    union all
    select buyer_key, 'buyer_category', buyer_category from {{ ref('int_award_lines') }}
), frequencies as (
    select buyer_key, attribute, value, count(*) as frequency
    from attributes where buyer_key is not null
    group by buyer_key, attribute, value
), ranked as (
    select *, row_number() over (
        partition by buyer_key, attribute
        order by case when value is null then 1 else 0 end, frequency desc, value
    ) as attribute_rank
    from frequencies
)
select buyer_key,
    max(case when attribute = 'buyer_name' then value end) as buyer_name,
    max(case when attribute = 'country' then value end) as country,
    max(case when attribute = 'region_code' then value end) as region_code,
    max(case when attribute = 'region_name' then value end) as region_name,
    max(case when attribute = 'buyer_category' then value end) as buyer_category
from ranked where attribute_rank = 1 group by buyer_key
