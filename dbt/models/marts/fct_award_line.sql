select *
from {{ ref('int_award_lines') }}
where is_primary_source
