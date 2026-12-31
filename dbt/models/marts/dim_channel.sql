select
    posts.channel_id,
    posts.channel_name,
    coalesce(channels.display_name, posts.channel_name) as display_name,
    coalesce(channels.category, 'unclassified') as category,
    channels.description,
    min(posts.posted_date) as first_post_date,
    max(posts.posted_date) as last_post_date
from {{ ref('stg_telegram__posts') }} as posts
left join {{ ref('channels') }} as channels using (channel_name)
group by 1, 2, 3, 4, 5
