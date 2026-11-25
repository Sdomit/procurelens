select o.*
from {{ ref('supplier_match_overrides') }} o
left join {{ ref('int_supplier_keys') }} k on o.source_key = k.supplier_key
where k.supplier_key_method is null or k.supplier_key_method <> 'name'
