{{ config(severity='warn') }}

select 'decp' as source_system, award_line_id as row_id, amount_eur as amount
from {{ ref('stg_decp__award_lines') }}
where amount_eur < 0

union all

select 'ted' as source_system, publication_number as row_id, tender_value as amount
from {{ ref('stg_ted__winners') }}
where tender_value < 0
