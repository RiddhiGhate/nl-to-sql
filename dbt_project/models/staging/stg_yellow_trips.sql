-- Cleaned yellow taxi trips. Renames raw columns to friendly, consistent
-- names (shared with green) and drops obviously bad rows.

with source as (
    select * from {{ source('raw', 'yellow_trips') }}
)

select
    'yellow'                       as cab_type,
    tpep_pickup_datetime           as pickup_datetime,
    tpep_dropoff_datetime          as dropoff_datetime,
    passenger_count,
    trip_distance,
    PULocationID                   as pickup_location_id,
    DOLocationID                   as dropoff_location_id,
    payment_type,
    fare_amount,
    tip_amount,
    total_amount
from source
-- Basic sanity filters: positive distance, non-negative fare, and pickup
-- inside the months we actually loaded (TLC files contain stray timestamps).
where trip_distance > 0
  and fare_amount >= 0
  and tpep_pickup_datetime >= '2024-01-01'
  and tpep_pickup_datetime <  '2024-04-01'
