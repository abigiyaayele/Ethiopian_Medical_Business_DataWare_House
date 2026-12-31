-- Pharmacy posts follow one template: product name, "Price <n> birr", then contact and delivery
-- details. Only the text before the contact block is parsed, so a delivery fee is never read as
-- a price.
with headers as (

    select
        posts.post_key,
        posts.channel_id,
        posts.posted_date,
        posts.extracted_on,
        posts.views,
        (regexp_split_to_array(posts.message, 'telegram\s*https?', 'i'))[1] as header
    from {{ ref('stg_telegram__posts') }} as posts
    inner join {{ ref('channels') }} as channels using (channel_name)
    where channels.category = 'pharmacy' and posts.message ~* 'price'

),

parsed as (

    select
        *,
        -- The number must follow "price" directly. "Price small 400 big 1300" offers two sizes,
        -- so it has no single price and stays null.
        replace(substring(header from '(?i)price[\s:=-]*([0-9][0-9,]*)'), ',', '')::integer
            as price_etb,
        upper((regexp_split_to_array(header, 'price', 'i'))[1]) as written_name
    from headers

),

normalized as (

    select
        *,
        btrim(
            regexp_replace(
                regexp_replace(
                    -- Punctuation to spaces: "S-26" and "S 26" are one product.
                    regexp_replace(written_name, '[^A-Z0-9.+]+', ' ', 'g'),
                    -- "1.8 KG" and "1.8KG", "NO. 1" and "NO.1", "SOFT GELS" and "SOFTGELS".
                    '([0-9]) (KG|GM|G|MG|MCG|ML|L|IU)\M', '\1\2', 'g'
                ),
                'NO\. ([0-9])', 'NO.\1', 'g'
            ),
            ' .'
        ) as clean_name
    from parsed

),

spelled as (

    select
        normalized.*,
        (
            select string_agg(coalesce(spelling.corrected, word.word), ' ' order by word.position)
            from regexp_split_to_table(
                replace(normalized.clean_name, 'SOFT GEL', 'SOFTGEL'), ' '
            ) with ordinality as word (word, position)
            left join {{ ref('product_spelling') }} as spelling
                on word.word = spelling.written
        ) as product_name
    from normalized

),

named as (

    select
        *,
        -- Some headers hold only a size or a number. Those do not identify a product.
        product_name <> '' and product_name !~ '^[0-9.+ ]+(KG|GM|G|MG|MCG|ML|L|IU|BIRR)?$'
            as is_named
    from spelled

)

select
    post_key,
    channel_id,
    posted_date,
    extracted_on,
    views,
    price_etb,
    case when is_named then product_name end as product_name,
    -- Sorting the words makes "S 26 1.8KG NO.2" and "S 26 NO.2 1.8KG" the same product.
    case
        when is_named then md5(
            array_to_string(
                array(
                    select word
                    from regexp_split_to_table(product_name, ' ') as word
                    order by word collate "C"
                ),
                ' '
            )
        )
        else 'unnamed'
    end as product_key
from named
