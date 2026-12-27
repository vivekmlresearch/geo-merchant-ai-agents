---
name: isochrone-reachability
description: How to answer travel-time reach questions with the Isochrones API (catchments, delivery zones, inbound coverage).
---
# Reachability
1. Choose the direction: FROM for "what can I reach", TO for "who can reach us".
2. Choose the mode (DRIVE, TWO_WHEELER, WALK, BICYCLE). Limits: 60 minutes driving, 120 walking or cycling.
3. Call `reachability`, then report the area in km2 and the data source.
4. Never describe the shape as a radius. Public transit is not supported.
