with examples as (
    select '  Société, Démo SASU LTD  ' as raw_name, 'SOCIETE DEMO' as expected
    union all
    select 'SAS TECHNICAL INCORPORATED', 'TECHNICAL INCORPORATED'
    union all
    select 'NVIDIA BV', 'NVIDIA'
)
select raw_name, expected, {{ normalize_company_name('raw_name') }} as actual
from examples
where {{ normalize_company_name('raw_name') }} <> expected
