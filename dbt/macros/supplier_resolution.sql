{% macro supplier_resolution_with() -%}
    {{ return(adapter.dispatch('supplier_resolution_with', 'procurelens')()) }}
{%- endmacro %}
{% macro duckdb__supplier_resolution_with() -%}with recursive{%- endmacro %}
{% macro databricks__supplier_resolution_with() -%}with{%- endmacro %}

{% macro supplier_resolution_paths() -%}
    {{ return(adapter.dispatch('supplier_resolution_paths', 'procurelens')()) }}
{%- endmacro %}
{% macro duckdb__supplier_resolution_paths() -%}
resolution_paths (source_key, resolved_key) as (
    select source_key, resolved_key from initial_resolutions
    union
    select p.source_key, t.resolved_key
    from resolution_paths p
    inner join initial_resolutions t on p.resolved_key = t.source_key
    where t.resolved_key <> t.source_key
)
{%- endmacro %}

{% macro databricks__supplier_resolution_paths() -%}
-- Square the successor map log2(N) times: terminal targets stabilize; cycles
-- remain nonterminal and retain the original fallback in final_targets below.
resolution_maps as (
    select aggregate(
        sequence(1, greatest(1, cast(ceil(log2(count(*) + 1)) as int))),
        map_from_entries(collect_list(struct(source_key, resolved_key))),
        (edges, step) -> transform_values(edges,
            (edge_key, edge_target) -> coalesce(element_at(edges, edge_target), edge_target))
    ) as edges
    from initial_resolutions
), resolution_paths as (
    select source_key, resolved_key
    from resolution_maps
    lateral view explode(edges) expanded as source_key, resolved_key
)
{%- endmacro %}
