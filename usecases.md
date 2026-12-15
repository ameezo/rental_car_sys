# RoadReady use cases

| Who | Action | Expected result |
| --- | --- | --- |
| Visitor | Register and log in | The new account has the customer role. Browsing cars requires login. |
| Customer | Filter the fleet and choose rental dates | The estimate includes both dates. Only an available vehicle can be reserved. |
| Customer | Reserve a car | The car becomes reserved and the amount appears on the personal dashboard. |
| Customer | Record a demo payment | The booking balance reaches zero and recorded revenue increases once. |
| Customer | Cancel an active booking | The car becomes available. The booking and any payment remain in history. |
| Administrator | Review the control center | Counts, gross demo payments and recent bookings reflect the current records. |
| Administrator | Suspend or reactivate another user | A suspended user loses access on the next protected request. |
| Administrator | Change another user's role | Their admin access changes on the next request. |
| Administrator | Add a vehicle and change its maintenance status | Availability updates in the fleet and on the dashboard. Reserved vehicles cannot enter maintenance. |
| Administrator | Delete a vehicle | Deletion succeeds only when no booking references it. |

Administrators also have the customer features for their own accounts. See the [walkthrough](README.md#customer-walkthrough) for a manual test sequence.
