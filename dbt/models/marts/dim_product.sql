-- One row per product, plus an "unnamed" member for offers whose product is shown only in the
-- photo. Without it those offers would drop out of joins.
with spellings as (

    select product_key, product_name, count(*) as uses
    from {{ ref('int_pharmacy_offers') }}
    where product_name is not null
    group by 1, 2

),

products as (

    select distinct on (product_key) product_key, product_name
    from spellings
    order by product_key, uses desc, product_name

)

select
    products.product_key,
    products.product_name,
    coalesce(
        (
            select rules.category
            from {{ ref('product_category_rules') }} as rules
            where products.product_name ~ rules.pattern
            order by rules.priority
            limit 1
        ),
        'other'
    ) as category
from products
union all
select 'unnamed', 'Not named in the text', 'unknown'
