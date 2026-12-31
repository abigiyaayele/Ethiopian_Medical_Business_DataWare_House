select 'row counts differ' as problem
where (select count(*) from {{ source('raw', 'telegram_posts') }})
    <> (select count(*) from {{ ref('fct_posts') }})
