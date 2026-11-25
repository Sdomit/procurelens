with mentions as (
    select
        'decp' as source_system,
        award_line_id as source_record_id,
        nullif(trim(supplier_id), '') as raw_supplier_id,
        nullif(trim(supplier_name), '') as raw_supplier_name,
        supplier_country,
        supplier_siren as siren,
        supplier_id_type
    from {{ ref('stg_decp__award_lines') }}

    union all

    select
        'ted',
        publication_number || '-' || cast(winner_position as {{ string_type() }}),
        nullif(trim(winner_identifier), ''),
        nullif(trim(winner_name), ''),
        winner_country,
        winner_siren,
        cast(null as {{ string_type() }})
    from {{ ref('stg_ted__winners') }}
    where pairing_status <> 'no_winner' and winner_position is not null
), cleaned as (
    select *,
        regexp_replace(upper(raw_supplier_id), '^(BE)', '') as without_be,
        {{ regex_replace_all('upper(raw_supplier_id)', '[^A-Z0-9]', '') }} as alnum_id,
        {{ normalize_company_name('coalesce(raw_supplier_name, raw_supplier_id)') }} as normalized_name
    from mentions
), classified as (
    select *,
        {{ regex_replace_all('without_be', '[ .]', '') }} as enterprise_id,
        case
            when siren is not null then 'siren'
            when {{ regex_matches(regex_replace_all('without_be', '[ .]', ''), '^[01][0-9]{9}') }}
                and (supplier_country = 'BEL' or upper(raw_supplier_id) like 'BE%') then 'kbo'
            when supplier_id_type = 'TVA'
                or {{ regex_matches('upper(raw_supplier_id)', '^[A-Z]{2}[0-9A-Z]{8,12}$') }} then 'vat'
            when raw_supplier_name is null and raw_supplier_id is null then 'unidentified'
            else 'name'
        end as supplier_key_method
    from cleaned
)
select
    source_system, source_record_id, raw_supplier_id, raw_supplier_name, supplier_country,
    case supplier_key_method
        when 'siren' then 'FR:' || siren
        when 'kbo' then 'BE:' || left(enterprise_id, 10)
        when 'vat' then 'VAT:' || alnum_id
        when 'name' then 'NAME:' || coalesce(supplier_country, 'UNK') || ':' || md5(normalized_name)
    end as supplier_key,
    supplier_key_method, normalized_name
from classified
