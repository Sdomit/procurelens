{% macro normalize_company_name(col) -%}
    {{ return(adapter.dispatch('normalize_company_name', 'procurelens')(col)) }}
{%- endmacro %}

{% macro company_name_words(expression, global_flag=false) -%}
{% set flags = ", 'g'" if global_flag else '' %}
trim(regexp_replace(
    regexp_replace(
        regexp_replace({{ expression }}, '[^A-Z0-9 ]', ' '{{ flags }}),
        '\b(SA|SAS|SASU|SARL|EURL|SNC|NV|BV|BVBA|SRL|SPRL|GMBH|LTD|LIMITED|INC)\b', ''{{ flags }}
    ), '\s+', ' '{{ flags }}
))
{%- endmacro %}

{% macro default__normalize_company_name(col) -%}
    {% set expression %}translate(upper({{ col }}),
        'ÀÁÂÃÄÅĀĂĄÇĆČĎÈÉÊËĒĖĘĚÌÍÎÏĪĮŁÑŃŇÒÓÔÕÖØŌŐŔŘŚŠŞŤÙÚÛÜŪŮŰŲÝŸŽŹŻ',
        'AAAAAAAAACCCDEEEEEEEEIIIIIILNNNOOOOOOOORRSSSTUUUUUUUUYYZZZ'){% endset %}
    {{ company_name_words(expression) }}
{%- endmacro %}

{% macro duckdb__normalize_company_name(col) -%}
    {% set expression %}upper(strip_accents({{ col }})){% endset %}
    {{ company_name_words(expression, true) }}
{%- endmacro %}

{% macro databricks__normalize_company_name(col) -%}
trim(regexp_replace(
    regexp_replace(
        regexp_replace({{ upper_unaccent(col) }}, r'[^A-Z0-9 ]', ' '),
        r'\b(SA|SAS|SASU|SARL|EURL|SNC|NV|BV|BVBA|SRL|SPRL|GMBH|LTD|LIMITED|INC)\b', ''
    ), r'\s+', ' '
))
{%- endmacro %}
