select division as cpv_division, label as cpv_division_name
from {{ ref('cpv_divisions') }}
