-- Pre-aggregated daily stats per pickup zone and cab type.
-- One row per (trip_date, pickup zone, cab_type). Prefer this table for
-- daily / per-zone questions instead of scanning the raw trip tables.

with trips as (
    select * from {{ ref('stg_yellow_trips') }}
    union all
    select * from {{ ref('stg_green_trips') }}
)

select
    cast(t.pickup_datetime as date)  as trip_date,
    t.pickup_location_id,
    z.Borough                        as borough,
    z.Zone                           as zone,
    t.cab_type,
    count(*)                         as trips,
    sum(t.total_amount)              as total_revenue,
    avg(t.trip_distance)             as avg_distance
from trips t
left join {{ source('raw', 'taxi_zones') }} z
    on t.pickup_location_id = z.LocationID
group by 1, 2, 3, 4, 5
