customer can do :
1. dash board (usecases : view balance , account information , rental history  , current status , view the map)
2. view available cars
3. book a car
4. cancel booking
5. login / register
6. do payment

admin : (the first admin credentials is predefined by the developer and documented in README.md)
1. view operational dashboard and revenue
2. view, suspend, and reactivate users
3. grant or remove admin permissions from users
4. add / delete / change status to the car
5. view logs and security-lab notes

## Recommended scope decisions

- Enforce login before browsing or booking, keeping authorization easy to demonstrate.
- Keep only two seeded customers and one seeded administrator; registration remains available for testing.
- Treat payment as a demo ledger rather than integrating real financial services.
- Show a simple branch/location map rather than adding a mapping provider dependency.
- Keep the SQL injection weakness behind the `VULNERABLE_LOGIN` environment flag so it can be fixed quickly for the secure demonstration.
