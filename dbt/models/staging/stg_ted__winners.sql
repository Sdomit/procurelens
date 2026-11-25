with bronze as (
    select * from {{ source('bronze', 'ted_winners') }}
), latest as (
    select * from bronze where load_date = (select max(load_date) from bronze)
)
select
    {{ typed_value('publication_number', 'varchar') }} as publication_number,
    {{ typed_value('winner_position', 'integer') }} as winner_position,
    {{ typed_value('winner_name', 'varchar') }} as winner_name,
    {{ typed_value('winner_identifier', 'varchar') }} as winner_identifier,
    {{ typed_value('winner_country', 'varchar') }} as winner_country,
    {{ typed_value('lot_count', 'integer') }} as lot_count,
    {{ typed_value('winner_count', 'integer') }} as winner_count,
    {{ typed_value('value_count', 'integer') }} as value_count,
    {{ typed_value('tender_value', 'double') }} as tender_value,
    {{ typed_value('tender_value_cur', 'varchar') }} as tender_value_cur,
    {{ typed_value('received_submissions', 'integer') }} as received_submissions,
    {{ typed_value('pairing_status', 'varchar') }} as pairing_status,
    case
        when {{ regex_full_match('winner_identifier', '^[0-9]{14}$') }} then left(winner_identifier, 9)
        when {{ regex_full_match('winner_identifier', '^[0-9]{9}$') }} then winner_identifier
    end as winner_siren,
    _load_id
from latest
