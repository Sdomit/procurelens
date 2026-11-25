with bronze as (
    select * from {{ source('bronze', 'decp') }}
), latest as (
    select * from bronze where load_date = (select max(load_date) from bronze)
), normalized as (
    select
        _row_hash as award_line_id,
        uid as contract_uid,
        id as contract_id,
        acheteur_id as buyer_id,
        acheteur_nom as buyer_name,
        acheteur_region_code as buyer_region_code,
        acheteur_region_nom as buyer_region_name,
        acheteur_categorie as buyer_category,
        titulaire_id as supplier_id,
        nullif(replace(upper(trim(titulaire_typeIdentifiant)), 'HORS UE', 'HORS-UE'),
               'XXXXXXXXXXXXXXXX') as supplier_id_type,
        titulaire_nom as supplier_name,
        titulaire_categorie as supplier_category,
        titulaire_activite_code as supplier_naf_code,
        codeCPV as cpv_code,
        left(codeCPV, 2) as cpv_division,
        procedure,
        {{ upper_unaccent('nature') }} as nature_normalized,
        idAccordCadre as id_accord_cadre,
        montant as amount_eur,
        montant_rationalise as amount_rationalised_eur,
        montant_anomalie as amount_anomaly,
        offresRecues as bids_received,
        dateNotification as notification_date,
        modification_id,
        donneesActuelles as is_current_version,
        typeGroupementOperateurs as joint_bid_type,
        sourceDataset as source_dataset,
        count(*) over (partition by uid, titulaire_id, modification_id) > 1
            as has_duplicate_natural_key,
        _load_id
    from latest
), validated as (
    select
        {{ exclude_columns('id_accord_cadre') }},
        id_accord_cadre is not null or coalesce(nature_normalized like 'ACCORD-CADRE%', false)
            as is_framework,
        coalesce(supplier_id_type = 'SIRET'
                 and {{ regex_full_match('supplier_id', '^[0-9]{14}$') }}, false) as supplier_siret_valid
    from normalized
)
select
    *,
    case when supplier_id_type = 'SIRET' then 'FRA' end as supplier_country,
    case when supplier_siret_valid then left(supplier_id, 9) end as supplier_siren
from validated
