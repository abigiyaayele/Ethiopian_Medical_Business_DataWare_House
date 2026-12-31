select
    md5(channel_id::text || '-' || msg_id::text) as post_key,
    channel_id,
    channel_name,
    msg_id,
    posted_at,
    -- The channels serve readers in Ethiopia, so a post belongs to the local calendar day.
    (posted_at at time zone 'Africa/Addis_Ababa')::date as posted_date,
    extracted_on,
    nullif(btrim(message, E' \t\r\n\u00a0'), '') as message,
    coalesce(message ~ '[\u1200-\u137f]', false) as has_amharic,
    views,
    forwards,
    replies,
    is_forward,
    forwarded_from,
    case media_type
        when 'MessageMediaPhoto' then 'photo'
        when 'MessageMediaDocument' then 'document'
        when 'MessageMediaWebPage' then 'web_page'
        when 'MessageMediaPoll' then 'poll'
        else case when media_type is null then 'none' else 'other' end
    end as media_type,
    url
from {{ source('raw', 'telegram_posts') }}
