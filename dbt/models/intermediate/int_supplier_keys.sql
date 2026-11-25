{{ config(materialized='table') }}

with frequencies as (
    select supplier_key, supplier_key_method,
        coalesce(supplier_country, 'UNK') as supplier_country,
        normalized_name, count(*) as frequency
    from {{ ref('int_supplier_mentions_raw') }}
    where supplier_key is not null
    group by supplier_key, supplier_key_method, coalesce(supplier_country, 'UNK'), normalized_name
), ranked as (
    select *, row_number() over (
        partition by supplier_key order by frequency desc, normalized_name, supplier_country
    ) as name_rank,
        sum(frequency) over (partition by supplier_key) as mention_count
    from frequencies
)
select supplier_key, supplier_key_method, supplier_country, normalized_name, mention_count
from ranked where name_rank = 1
