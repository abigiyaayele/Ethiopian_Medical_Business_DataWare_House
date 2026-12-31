-- Only photos that belong to a loaded post, one row per object class in a photo.
select
    posts.post_key,
    posts.channel_id,
    posts.posted_date,
    coalesce(detections.object_class, 'none') as object_class,
    count(detections.object_class) as objects,
    max(detections.confidence) as best_confidence,
    detections.model
from {{ source('raw', 'photo_detections') }} as detections
inner join {{ ref('stg_telegram__posts') }} as posts using (channel_name, msg_id)
group by 1, 2, 3, 4, 7
