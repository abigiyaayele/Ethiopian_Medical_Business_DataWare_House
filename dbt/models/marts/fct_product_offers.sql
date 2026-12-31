select
    post_key,
    channel_id,
    product_key,
    posted_date,
    price_etb,
    views
from {{ ref('int_pharmacy_offers') }}
where price_etb is not null
