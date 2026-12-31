-- Like-for-like prices: only products named in both years, so a change in what the pharmacy
-- stocks does not look like a change in price.
with daily as (

    -- The same offer is often posted several times a day. Each product counts once per day.
    select
        offers.channel_id,
        offers.product_key,
        dates.year,
        offers.posted_date,
        min(offers.price_etb) as lowest_price,
        max(offers.price_etb) as highest_price
    from {{ ref('fct_product_offers') }} as offers
    inner join {{ ref('dim_date') }} as dates on offers.posted_date = dates.date_day
    where offers.product_key <> 'unnamed'
    group by 1, 2, 3, 4

),

yearly as (

    select
        channel_id,
        product_key,
        year,
        percentile_cont(0.5) within group (order by (lowest_price + highest_price) / 2.0)
            as median_price,
        count(*) as offer_days,
        -- Two prices on one day usually mean two pack sizes under one name.
        bool_or(lowest_price <> highest_price) as has_conflicting_prices
    from daily
    group by 1, 2, 3

)

select
    base.channel_id,
    base.product_key,
    products.product_name,
    products.category,
    -- "GLUCERNA" was a 380 birr bottle in 2022 and a 3,200 birr can in 2024. Only a name that
    -- states a size or count is known to be the same pack in both years.
    products.product_name ~ '[0-9](KG|GM|G|ML|L)\M|[0-9] (TABLETS|SOFTGELS|GUMMIES|CAPSULES)\M'
        as states_pack_size,
    base.median_price as base_price_etb,
    comparison.median_price as comparison_price_etb,
    comparison.median_price / base.median_price as price_ratio,
    base.offer_days as base_offer_days,
    comparison.offer_days as comparison_offer_days,
    base.has_conflicting_prices or comparison.has_conflicting_prices as has_conflicting_prices
from yearly as base
inner join yearly as comparison using (channel_id, product_key)
inner join {{ ref('dim_product') }} as products using (product_key)
where base.year = {{ var('base_year') }} and comparison.year = {{ var('comparison_year') }}
