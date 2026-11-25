with mentions as (
    select {{ exclude_columns('supplier_key') }}, supplier_key as supplier_key_raw,
        resolved_supplier_key as supplier_key
    from {{ ref('int_supplier_mentions') }} where resolved_supplier_key is not null
), attributes as (
    select m.supplier_key, 'supplier_name' as attribute, m.raw_supplier_name as value
    from mentions m
    union all
    select supplier_key, 'supplier_country', supplier_country from mentions
    union all
    select m.supplier_key, 'sme_category', d.supplier_category
    from mentions m
    inner join {{ ref('stg_decp__award_lines') }} d
        on m.source_system = 'decp' and m.source_record_id = d.award_line_id
    where d.supplier_category in ('PME', 'ETI', 'GE')
    union all
    select m.supplier_key, 'naf_code', d.supplier_naf_code
    from mentions m
    inner join {{ ref('stg_decp__award_lines') }} d
        on m.source_system = 'decp' and m.source_record_id = d.award_line_id
), frequencies as (
    select supplier_key, attribute, value, count(*) as frequency
    from attributes where value is not null
    group by supplier_key, attribute, value
), ranked as (
    select *, row_number() over (
        partition by supplier_key, attribute order by frequency desc, value
    ) as attribute_rank
    from frequencies
), preferred as (
    select supplier_key,
        max(case when attribute = 'supplier_name' then value end) as supplier_name,
        max(case when attribute = 'supplier_country' then value end) as supplier_country,
        max(case when attribute = 'sme_category' then value end) as sme_category,
        max(case when attribute = 'naf_code' then value end) as naf_code
    from ranked where attribute_rank = 1 group by supplier_key
), counts as (
    select supplier_key, count(*) as mention_count,
        count(distinct {{ normalize_company_name('raw_supplier_name') }}) as name_variant_count,
        count(distinct supplier_key_raw) as merged_key_count,
        case when {{ count_where("resolution_method = 'manual'") }} > 0 then 'manual'
            when {{ count_where("resolution_method = 'fuzzy_auto'") }} > 0 then 'fuzzy_auto'
            else max(supplier_key_method) end as resolution_method
    from mentions group by supplier_key
), first_dates as (
    select supplier_key, min(award_date) as first_award_date
    from {{ ref('int_award_lines') }}
    where is_primary_source
    group by supplier_key
)
select c.supplier_key, p.supplier_name, p.supplier_country, k.supplier_key_method,
    p.sme_category, p.naf_code, f.first_award_date, c.mention_count, c.name_variant_count,
    k.supplier_key_method in ('siren', 'kbo', 'vat') as is_identified,
    {{ normalize_company_name('p.supplier_name') }} as normalized_name,
    c.merged_key_count, c.resolution_method
from counts c
inner join {{ ref('int_supplier_keys') }} k using (supplier_key)
left join preferred p using (supplier_key)
left join first_dates f using (supplier_key)
