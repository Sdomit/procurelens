with eligible as (
    select n.publication_number, n.publication_date, n.buyer_identifier, w.winner_siren
    from {{ ref('stg_ted__notices') }} n
    inner join {{ ref('stg_ted__winners') }} w using (publication_number)
    where n.buyer_country = 'FRA' and w.pairing_status = 'single'
        and w.winner_siren is not null
        and {{ regex_matches('n.buyer_identifier', '^[0-9]{14}$') }}
), matches as (
    select e.publication_number, d.award_line_id,
        case when d.award_line_id is null then 'no_match'
            when d.is_current_version and d.buyer_id = e.buyer_identifier then 'siret_current'
            else 'siren_any_version' end as match_level,
        {{ days_between('e.publication_date', 'd.notification_date') }} as days_diff,
        row_number() over (
            partition by e.publication_number order by
                case when d.is_current_version and d.buyer_id = e.buyer_identifier
                    then 0 else 1 end, d.award_line_id
        ) as match_rank
    from eligible e
    left join {{ ref('stg_decp__award_lines') }} d
        on left(d.buyer_id, 9) = left(e.buyer_identifier, 9)
        and d.supplier_siren = e.winner_siren
        and d.notification_date between {{ date_offset('e.publication_date', -120) }}
            and {{ date_offset('e.publication_date', 120) }}
)
select publication_number, match_level, match_level <> 'no_match' as matched,
    award_line_id as matched_award_line_id, days_diff
from matches
where match_rank = 1
