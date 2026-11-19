with recursive days(date_day) as (
    select date '2024-01-01'
    union all
    select cast(date_day + interval '1' day as date)
    from days where date_day < current_date
)
select date_day,
    cast(extract(year from date_day) as integer) as year,
    cast(extract(quarter from date_day) as integer) as quarter,
    cast(extract(month from date_day) as integer) as month,
    cast(extract(week from date_day) as integer) as iso_week
from days
