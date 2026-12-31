-- Second line of defence: contact details are removed before landing, and must not reappear.
select product_name
from {{ ref('dim_product') }}
where product_name ~ '(0|251)[79][0-9]{8}'
