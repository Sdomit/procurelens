select * from {{ ref('fct_award_line') }}
where source_system = 'ted' and country = 'FRA'
