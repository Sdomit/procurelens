select *
from {{ ref('int_supplier_matches') }}
where (decision = 'review' and review_reason is null)
    or (decision <> 'review' and review_reason is not null)
