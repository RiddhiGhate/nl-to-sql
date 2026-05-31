-- Cleaned green taxi trips. Same output columns as stg_yellow_trips so the two
-- can be UNIONed in the mart. Green uses lpep_ datetime prefixes.

with source as (
    select * from {{ source('raw', 'green_trips') }}
)

select
    'green'                        as cab_type,
    lpep_pickup_datetime           as pickup_datetime,
    lpep_dropoff_datetime          as dropoff_datetime,
    passenger_count,
    trip_distance,
    PULocationID                   as pickup_location_id,
    DOLocationID                   as dropoff_location_id,
    payment_type,
    fare_amount,
    tip_amount,
    total_amount
from source
where trip_distance > 0
  and fare_amount >= 0
  and lpep_pickup_datetime >= '2024-01-01'
  and lpep_pickup_datetime <  '2024-04-01'
