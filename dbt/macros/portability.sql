{% macro string_type() -%}
    {{ return(adapter.dispatch('string_type', 'procurelens')()) }}
{%- endmacro %}
{% macro duckdb__string_type() -%}varchar{%- endmacro %}
{% macro databricks__string_type() -%}string{%- endmacro %}

{% macro typed_value(value, kind) -%}
    {{ return(adapter.dispatch('typed_value', 'procurelens')(value, kind)) }}
{%- endmacro %}
{% macro duckdb__typed_value(value, kind) -%}{{ value }}::{{ kind }}{%- endmacro %}
{% macro databricks__typed_value(value, kind) -%}
cast({{ value }} as {{ 'string' if kind == 'varchar' else kind }})
{%- endmacro %}

{% macro exclude_columns(columns) -%}
    {{ return(adapter.dispatch('exclude_columns', 'procurelens')(columns)) }}
{%- endmacro %}
{% macro duckdb__exclude_columns(columns) -%}* exclude ({{ columns }}){%- endmacro %}
{% macro databricks__exclude_columns(columns) -%}* except ({{ columns }}){%- endmacro %}

{% macro regex_full_match(value, pattern) -%}
    {{ return(adapter.dispatch('regex_full_match', 'procurelens')(value, pattern)) }}
{%- endmacro %}
{% macro duckdb__regex_full_match(value, pattern) -%}
regexp_full_match({{ value }}, '{{ pattern }}')
{%- endmacro %}
{% macro databricks__regex_full_match(value, pattern) -%}
({{ value }} rlike r'^(?:{{ pattern }})$')
{%- endmacro %}

{% macro regex_matches(value, pattern) -%}
    {{ return(adapter.dispatch('regex_matches', 'procurelens')(value, pattern)) }}
{%- endmacro %}
{% macro duckdb__regex_matches(value, pattern) -%}
regexp_matches({{ value }}, '{{ pattern }}')
{%- endmacro %}
{% macro databricks__regex_matches(value, pattern) -%}
({{ value }} rlike r'{{ pattern }}')
{%- endmacro %}

{% macro regex_replace_all(value, pattern, replacement) -%}
    {{ return(adapter.dispatch('regex_replace_all', 'procurelens')(value, pattern, replacement)) }}
{%- endmacro %}
{% macro duckdb__regex_replace_all(value, pattern, replacement) -%}
regexp_replace({{ value }}, '{{ pattern }}', '{{ replacement }}', 'g')
{%- endmacro %}
{% macro databricks__regex_replace_all(value, pattern, replacement) -%}
regexp_replace({{ value }}, r'{{ pattern }}', '{{ replacement }}')
{%- endmacro %}

{% macro upper_unaccent(value) -%}
    {{ return(adapter.dispatch('upper_unaccent', 'procurelens')(value)) }}
{%- endmacro %}
{% macro duckdb__upper_unaccent(value) -%}upper(strip_accents({{ value }})){%- endmacro %}
{% macro databricks__upper_unaccent(value) -%}
translate(upper({{ value }}),
    'ÀÁÂÃÄÅĀĂĄÇĆČĎÈÉÊËĒĖĘĚÌÍÎÏĪĮŁÑŃŇÒÓÔÕÖØŌŐŔŘŚŠŞŤÙÚÛÜŪŮŰŲÝŸŽŹŻ',
    'AAAAAAAAACCCDEEEEEEEEIIIIIILNNNOOOOOOOORRSSSTUUUUUUUUYYZZZ')
{%- endmacro %}

{% macro days_between(start_date, end_date) -%}
    {{ return(adapter.dispatch('days_between', 'procurelens')(start_date, end_date)) }}
{%- endmacro %}
{% macro duckdb__days_between(start_date, end_date) -%}
cast({{ end_date }} - {{ start_date }} as integer)
{%- endmacro %}
{% macro databricks__days_between(start_date, end_date) -%}
datediff({{ end_date }}, {{ start_date }})
{%- endmacro %}

{% macro date_offset(value, days) -%}
    {{ return(adapter.dispatch('date_offset', 'procurelens')(value, days)) }}
{%- endmacro %}
{% macro duckdb__date_offset(value, days) -%}
{{ value }} {{ '+' if days >= 0 else '-' }} interval '{{ days | abs }}' day
{%- endmacro %}
{% macro databricks__date_offset(value, days) -%}date_add({{ value }}, {{ days }}){%- endmacro %}

{% macro count_where(predicate) -%}
    {{ return(adapter.dispatch('count_where', 'procurelens')(predicate)) }}
{%- endmacro %}
{% macro duckdb__count_where(predicate) -%}count(*) filter (where {{ predicate }}){%- endmacro %}
{% macro databricks__count_where(predicate) -%}count_if({{ predicate }}){%- endmacro %}
