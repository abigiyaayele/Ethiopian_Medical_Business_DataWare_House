select
    post_key,
    channel_id,
    msg_id,
    posted_date,
    posted_at,
    media_type,
    has_amharic,
    message is not null as has_text,
    is_forward,
    views,
    forwards,
    replies,
    -- Views accumulate, so a comparison between posts needs to know how long each was visible.
    extracted_on - posted_date as days_visible
from {{ ref('stg_telegram__posts') }}
