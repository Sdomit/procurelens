{% macro ted_first(field) -%}
case
    when json_type(raw_json, '$."{{ field }}"') = 'ARRAY'
        then json_extract_string(raw_json, '$."{{ field }}"[0]')
    else json_extract_string(raw_json, '$."{{ field }}"')
end
{%- endmacro %}
