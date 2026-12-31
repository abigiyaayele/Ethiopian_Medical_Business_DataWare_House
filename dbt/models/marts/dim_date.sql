with bounds as (
    select
        min(date_trunc('year', posted_date)) as first_day,
        max(date_trunc('year', posted_date)) + interval '1 year - 1 day' as last_day
    from {{ ref('stg_telegram__posts') }}
)

select
    day::date as date_day,
    extract(year from day)::integer as year,
    extract(quarter from day)::integer as quarter,
    extract(month from day)::integer as month,
    date_trunc('month', day)::date as month_start,
    extract(isodow from day)::integer as iso_weekday,
    trim(to_char(day, 'Day')) as weekday_name
from bounds, generate_series(bounds.first_day, bounds.last_day, interval '1 day') as day
