{% macro ted_notices() -%}
    {{ return(adapter.dispatch('ted_notices', 'procurelens')()) }}
{%- endmacro %}

{% macro databricks__ted_notices() -%}
with bronze as (
    select * from {{ source('bronze', 'ted_notices') }}
), latest as (
    select * from bronze where load_date = (select max(load_date) from bronze)
), parsed as (
    select
        publication_number,
        cast(publication_date as date) as publication_date,
        try_cast({{ ted_first('notice-version') }} as integer) as notice_version,
        {{ ted_first('procedure-type') }} as procedure_type,
        {{ ted_first('buyer-country') }} as buyer_country,
        {{ ted_first('buyer-identifier') }} as buyer_identifier,
        get_json_object(raw_json, '$[\'buyer-name\']') as buyer_names,
        try_cast(get_json_object(raw_json, '$[\'total-value\']') as double) as total_value,
        array_distinct(from_json(get_json_object(raw_json, '$[\'classification-cpv\']'),
            'array<string>')) as cpv_codes,
        left(try_element_at(filter(
            from_json(get_json_object(raw_json, '$[\'classification-cpv\']'), 'array<string>'),
            c -> left(c, 2) in ('{{ var("cpv_divisions") | join("', '") }}')
        ), 1), 2) as cpv_division,
        _load_id
    from latest
), languages as (
    select *,
        case
            when array_contains(json_object_keys(buyer_names), 'eng') then 'eng'
            when array_contains(json_object_keys(buyer_names), 'fra') then 'fra'
            when array_contains(json_object_keys(buyer_names), 'nld') then 'nld'
            when array_contains(json_object_keys(buyer_names), 'deu') then 'deu'
            else try_element_at(json_object_keys(buyer_names), 1)
        end as buyer_language
    from parsed
)
select
    publication_number,
    publication_date,
    notice_version,
    procedure_type,
    buyer_country,
    buyer_identifier,
    try_element_at(element_at(from_json(buyer_names, 'map<string,array<string>>'),
        buyer_language), 1) as buyer_name,
    total_value,
    cpv_codes,
    cpv_division,
    _load_id
from languages
{%- endmacro %}

{% macro duckdb__ted_notices() -%}
with bronze as (
    select * from {{ source('bronze', 'ted_notices') }}
), latest as (
    select * from bronze where load_date = (select max(load_date) from bronze)
), parsed as (
    select
        publication_number,
        {{ typed_value('publication_date', 'date') }} as publication_date,
        try_cast({{ ted_first('notice-version') }} as integer) as notice_version,
        {{ ted_first('procedure-type') }} as procedure_type,
        {{ ted_first('buyer-country') }} as buyer_country,
        {{ ted_first('buyer-identifier') }} as buyer_identifier,
        json_extract(raw_json, '$."buyer-name"') as buyer_names,
        try_cast(json_extract_string(raw_json, '$."total-value"') as double) as total_value,
        list_distinct(cast(json_extract(raw_json, '$."classification-cpv"') as varchar[]))
            as cpv_codes,
        -- first CPV may be out of scope (search matched a later code): take first in-scope one
        left(list_filter(
            cast(json_extract(raw_json, '$."classification-cpv"') as varchar[]),
            lambda c: left(c, 2) in ('{{ var("cpv_divisions") | join("', '") }}')
        )[1], 2) as cpv_division,
        _load_id
    from latest
), languages as (
    select *,
        case
            when list_contains(json_keys(buyer_names), 'eng') then 'eng'
            when list_contains(json_keys(buyer_names), 'fra') then 'fra'
            when list_contains(json_keys(buyer_names), 'nld') then 'nld'
            when list_contains(json_keys(buyer_names), 'deu') then 'deu'
            else json_keys(buyer_names)[1]
        end as buyer_language
    from parsed
)
select
    publication_number,
    publication_date,
    notice_version,
    procedure_type,
    buyer_country,
    buyer_identifier,
    json_extract_string(buyer_names, '/' || buyer_language || '/0') as buyer_name,
    total_value,
    cpv_codes,
    cpv_division,
    _load_id
from languages
{%- endmacro %}
