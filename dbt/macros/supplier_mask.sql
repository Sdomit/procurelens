{% macro create_supplier_mask() -%}
{%- if target.type == 'databricks' -%}
CREATE OR REPLACE FUNCTION {{ adapter.quote(target.catalog) }}.{{ adapter.quote(target.schema) }}.mask_supplier_name(value STRING)
RETURNS STRING
RETURN CASE WHEN is_account_group_member('procurelens_reviewers') THEN value ELSE '***' END
{%- endif -%}
{%- endmacro %}

{% macro mask_snapshot_column(column) -%}
{%- if target.type == 'databricks' -%}
ALTER TABLE {{ this }} ALTER COLUMN {{ adapter.quote(column) }} SET MASK
{{ adapter.quote(target.catalog) }}.{{ adapter.quote(target.schema) }}.mask_supplier_name
{%- endif -%}
{%- endmacro %}
