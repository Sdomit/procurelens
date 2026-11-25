{{ config(materialized='table') }}

with scored as (
    select s.supplier_key as source_key, c.supplier_key as candidate_key,
        s.normalized_name as source_name, c.normalized_name as candidate_name,
        c.supplier_key_method as candidate_method,
        {{ name_similarity('s.normalized_name', 'c.normalized_name') }} as score
    from {{ ref('int_supplier_keys') }} s
    inner join {{ ref('int_supplier_keys') }} c
        on s.supplier_key <> c.supplier_key
        and (s.supplier_country = c.supplier_country
            or s.supplier_country = 'UNK' or c.supplier_country = 'UNK')
        and left(s.normalized_name, 4) = left(c.normalized_name, 4)
        and 1.0 * least(length(s.normalized_name), length(c.normalized_name))
            / nullif(greatest(length(s.normalized_name), length(c.normalized_name)), 0) >= 0.6
    where s.supplier_key_method = 'name'
        and s.normalized_name <> '' and c.normalized_name <> ''
), ranked as (
    select *, row_number() over (
        partition by source_key order by score desc,
            case when candidate_method in ('siren', 'kbo', 'vat') then 0 else 1 end,
            candidate_key
    ) as rank,
        case when candidate_method in ('siren', 'kbo', 'vat') then row_number() over (
            partition by source_key, candidate_method in ('siren', 'kbo', 'vat')
            order by score desc, candidate_key
        ) end as identified_rank
    from scored
)
select source_key, candidate_key, source_name, candidate_name, candidate_method, score, rank
from ranked
where score >= 0.80 and (
    rank <= 3 or identified_rank <= 2
    or (candidate_method = 'name' and source_name = candidate_name
        and (source_key like 'NAME:UNK:%' or candidate_key like 'NAME:UNK:%'))
)
