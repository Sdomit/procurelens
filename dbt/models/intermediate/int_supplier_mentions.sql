select r.*,
    coalesce(m.resolved_key, r.supplier_key) as resolved_supplier_key,
    case when m.decision = 'manual_accept' then 'manual'
        when m.decision in ('auto_merge', 'auto_merge_exact_name') then 'fuzzy_auto'
        else r.supplier_key_method end as resolution_method
from {{ ref('int_supplier_mentions_raw') }} r
left join {{ ref('int_supplier_matches') }} m on r.supplier_key = m.source_key
