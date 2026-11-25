select m.source_key, m.candidate_key,
    s.normalized_name as source_name, c.normalized_name as candidate_name,
    m.score, m.review_reason,
    s.mention_count as source_mention_count, c.mention_count as candidate_mention_count,
    s.supplier_country as country,
    m.source_key || ',' || m.candidate_key || ',accept,,,' as seed_line
from {{ ref('int_supplier_matches') }} m
inner join {{ ref('int_supplier_keys') }} s on m.source_key = s.supplier_key
inner join {{ ref('int_supplier_keys') }} c on m.candidate_key = c.supplier_key
where m.decision = 'review'
order by s.mention_count desc, m.source_key
