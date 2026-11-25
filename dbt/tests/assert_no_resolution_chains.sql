select s.*
from {{ ref('int_supplier_matches') }} s
left join {{ ref('int_supplier_matches') }} target on s.resolved_key = target.source_key
left join {{ ref('int_supplier_keys') }} k on s.resolved_key = k.supplier_key
where s.resolved_key is null or k.supplier_key is null
    or (target.source_key is not null and target.resolved_key <> target.source_key)
