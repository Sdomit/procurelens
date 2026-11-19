with eligible as (
    select n.publication_number, n.publication_date, n.buyer_identifier, w.winner_siren
    from {{ ref('stg_ted__notices') }} n
    inner join {{ ref('stg_ted__winners') }} w using (publication_number)
    where n.buyer_country = 'FRA' and w.pairing_status = 'single'
        and w.winner_siren is not null
        and regexp_matches(n.buyer_identifier, '^[0-9]{14}$')
), matches as (
    select e.publication_number, d.award_line_id,
        cast(d.notification_date - e.publication_date as integer) as days_diff,
        row_number() over (
            partition by e.publication_number order by d.award_line_id
        ) as match_rank
    from eligible e
    left join {{ ref('stg_decp__award_lines') }} d
        on d.is_current_version and d.buyer_id = e.buyer_identifier
        and d.supplier_siren = e.winner_siren
        and d.notification_date between e.publication_date - interval '120' day
            and e.publication_date + interval '120' day
)
select publication_number, award_line_id is not null as matched,
    award_line_id as matched_award_line_id, days_diff
from matches
where match_rank = 1
