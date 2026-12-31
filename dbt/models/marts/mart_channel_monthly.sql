select
    posts.channel_id,
    channels.display_name,
    channels.category,
    dates.month_start,
    count(*) as posts,
    count(*) filter (where posts.media_type = 'photo') as photo_posts,
    count(*) filter (where posts.is_forward) as forwarded_posts,
    percentile_cont(0.5) within group (order by posts.views) as median_views,
    sum(posts.forwards) as forwards
from {{ ref('fct_posts') }} as posts
inner join {{ ref('dim_channel') }} as channels using (channel_id)
inner join {{ ref('dim_date') }} as dates on posts.posted_date = dates.date_day
group by 1, 2, 3, 4
