with bronze as (
    select * from {{ source('bronze', 'ted_winners') }}
), latest as (
    select * from bronze where load_date = (select max(load_date) from bronze)
)
select
    publication_number::varchar as publication_number,
    winner_position::integer as winner_position,
    winner_name::varchar as winner_name,
    winner_identifier::varchar as winner_identifier,
    winner_country::varchar as winner_country,
    lot_count::integer as lot_count,
    winner_count::integer as winner_count,
    value_count::integer as value_count,
    tender_value::double as tender_value,
    tender_value_cur::varchar as tender_value_cur,
    received_submissions::integer as received_submissions,
    pairing_status::varchar as pairing_status,
    case
        when regexp_full_match(winner_identifier, '^[0-9]{14}$') then left(winner_identifier, 9)
        when regexp_full_match(winner_identifier, '^[0-9]{9}$') then winner_identifier
    end as winner_siren,
    _load_id
from latest
