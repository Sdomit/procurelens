{% macro ted_first(field) -%}
    {{ return(adapter.dispatch('ted_first', 'procurelens')(field)) }}
{%- endmacro %}

{% macro duckdb__ted_first(field) -%}
case
    when json_type(raw_json, '$."{{ field }}"') = 'ARRAY'
        then json_extract_string(raw_json, '$."{{ field }}"[0]')
    else json_extract_string(raw_json, '$."{{ field }}"')
end
{%- endmacro %}

{% macro databricks__ted_first(field) -%}
case
    when from_json(get_json_object(raw_json, '$[\'{{ field }}\']'), 'array<string>') is not null
        then try_element_at(from_json(get_json_object(raw_json, '$[\'{{ field }}\']'), 'array<string>'), 1)
    else get_json_object(raw_json, '$[\'{{ field }}\']')
end
{%- endmacro %}
