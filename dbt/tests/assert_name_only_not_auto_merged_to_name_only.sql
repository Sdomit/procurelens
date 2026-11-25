select m.*
from {{ ref('int_supplier_matches') }} m
inner join {{ ref('int_supplier_keys') }} k on m.resolved_key = k.supplier_key
inner join {{ ref('int_supplier_keys') }} s on m.source_key = s.supplier_key
left join {{ ref('int_supplier_keys') }} c on m.candidate_key = c.supplier_key
where m.decision in ('auto_merge', 'auto_merge_exact_name') and k.supplier_key_method = 'name'
    and not coalesce(
        m.decision = 'auto_merge_exact_name'
        and s.normalized_name = k.normalized_name and s.normalized_name <> ''
        and c.supplier_key_method = 'name' and s.normalized_name = c.normalized_name
        and (m.source_key like 'NAME:UNK:%' or m.candidate_key like 'NAME:UNK:%')
        and (
            (m.source_key like 'NAME:UNK:%'
                and (m.resolved_key not like 'NAME:UNK:%'
                    or (m.resolved_key <= m.source_key and m.resolved_key <= m.candidate_key)))
            or (m.source_key not like 'NAME:UNK:%' and m.resolved_key = m.source_key)
        ),
        false
    )
