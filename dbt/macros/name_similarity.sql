{% macro name_similarity(a, b) -%}
    {{ return(adapter.dispatch('name_similarity', 'procurelens')(a, b)) }}
{%- endmacro %}

{% macro duckdb__name_similarity(a, b) -%}
    jaro_winkler_similarity(
        {{ normalize_company_name(a) }}, {{ normalize_company_name(b) }}
    )
{%- endmacro %}

{% macro databricks__name_similarity(a, b) -%}
    {{ adapter.quote(target.catalog) }}.{{ adapter.quote(target.schema) }}.jaro_winkler_similarity(
        {{ normalize_company_name(a) }}, {{ normalize_company_name(b) }}
    )
{%- endmacro %}

{% macro default__name_similarity(a, b) -%}
    {% set left_name %}{{ normalize_company_name(a) }}{% endset %}
    {% set right_name %}{{ normalize_company_name(b) }}{% endset %}
    case when greatest(length({{ left_name }}), length({{ right_name }})) = 0 then 1.0
        else 1.0 - 1.0 * levenshtein({{ left_name }}, {{ right_name }})
            / greatest(length({{ left_name }}), length({{ right_name }})) end
{%- endmacro %}
