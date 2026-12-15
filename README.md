# RoadReady car rental

RoadReady is a Software Security course project built with Flask, PostgreSQL 16 and Docker Compose. A customer can reserve a vehicle and record a simulated payment. An administrator can manage the fleet and user accounts.

## Start on your computer

Install Docker with Compose, then run these commands from the repository root.

```sh
sh setup-env.sh
docker compose up -d --build
docker compose ps
```

Open [RoadReady](http://127.0.0.1:5001). The default setup binds the website to this computer. It starts only `web` and `db`. The setup script fills missing settings in .env and generates passwords locally.

| Task | Command |
| --- | --- |
| Read startup errors | `docker compose logs --tail=50 web db` |
| Apply changes to Python, templates, CSS, JavaScript or dependencies | `docker compose up -d --build web` |
| Apply new environment values | `docker compose up -d` |
| Stop the services and keep the data | `docker compose down` |
| Start again | `docker compose up -d` |

The Dockerfile copies the application into the image at build time. Restarting an old container runs the old copy. Rebuilding the web image leaves the PostgreSQL volume in place.

## Initial accounts

The web service creates missing accounts on every startup. Open the private `.env` file to see each login.

| Role | Email setting | Password setting |
| --- | --- | --- |
| Administrator | ADMIN_EMAIL | ADMIN_PASSWORD |
| Customer | CUSTOMER1_EMAIL | CUSTOMER1_PASSWORD |
| Customer | CUSTOMER2_EMAIL | CUSTOMER2_PASSWORD |

Existing email addresses retain their database passwords, roles and status. Set the initial values before starting a new database. Five sample cars are added when the fleet table is created.

## Customer walkthrough

1. Register with a name, email and password of at least eight characters, or log in with a demo account.
2. Open **Browse cars**. Filter by category and select **Book this car** on an available vehicle.
3. Pick a start and return date. Both days count. At 28 JD per day, a two-day Corolla rental costs 56 JD.
4. Reserve the car. **Overview** shows the outstanding balance, active bookings, branch availability and rental history.
5. Choose **Make payment**, select a method and record the payment. The site records the outstanding amount in a demo ledger. No money changes hands.
6. Choose **Cancel booking** to release the car. Any payment stays in the history and recorded revenue. It does not reduce the balance on another booking.

A reservation blocks the entire vehicle until cancellation, even for other dates. The app has no automatic return process. The location graphic counts available cars by branch location.

## Administrator walkthrough

Log in and select **Admin**. The control center shows user and car counts, active bookings, recorded revenue and the eight most recent bookings.

- **Activity log** shows the latest 100 successful sign-ins, sign-outs, rental actions, payments, fleet changes and account changes.
- **Users** lets you suspend, reactivate, promote or demote another account. A suspended account loses access on its next protected request. You cannot change your own role or status.
- **Fleet** lets you add a car, send an available car to maintenance and return it to service. A reserved car stays reserved until cancellation.
- **Delete** works on a car with no booking history. To test deletion, add a second car and delete it before anyone books it. A cancelled booking still refers to the original car, so PostgreSQL protects that history.

## Screenshots

### Customer

1. Browse cars and choose rental dates.
2. Compare the outstanding balance before and after payment.
3. Show the cancelled booking in rental history.

<!-- Add customer screenshots here, for example ![Booking dates](docs/images/booking.png) -->

### Administrator

1. Show a new vehicle in Fleet and its maintenance status.
2. Show the control center after a booking and payment.
3. Show the user controls using demo accounts.

<!-- Add administrator screenshots here, for example ![Fleet](docs/images/fleet.png) -->

## Inspect the database

```sh
docker compose exec db sh -c 'psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"'
```

In psql, run the commands below one at a time. The last query shows recent reservations without displaying personal information or password hashes.

```sql
\dt
\d bookings
SELECT id, role, status FROM users ORDER BY id;
SELECT b.id, c.model, c.status AS car, b.status AS booking,
       b.total_amount, COALESCE(SUM(p.amount), 0) AS paid
FROM bookings b
JOIN cars c ON c.id = b.car_id
LEFT JOIN payments p ON p.booking_id = b.id AND p.status = 'paid'
GROUP BY b.id, c.id
ORDER BY b.id DESC LIMIT 5;
\q
```

The database lives in the named volume `postgres_data`, mounted at `/var/lib/postgresql/data`. Compose normally prefixes its name with the project name. Keep the same project name when updating the server. The `-v` option on `docker compose down` deletes the named volume and its data.

## Deploy through Cloudflare Tunnel

Run these commands in the server checkout. For an existing PostgreSQL volume, keep its current database name, username and password in .env. The setup script generates any missing passwords, removes the old COMPOSE_FILE setting, enables the tunnel and sets HTTPS cookies.

```sh
git pull --ff-only
sh setup-env.sh --server
nano .env
```

Set CLOUDFLARE_TUNNEL_TOKEN to the current private token and check the account settings. Configure the public hostname to forward to `http://web:5001`. Then run the single Compose file.

```sh
docker compose up -d --build
docker compose ps
```

Sign in through HTTPS using ADMIN_EMAIL and ADMIN_PASSWORD for a new database. To add another administrator later, run `docker compose exec web flask --app app create-admin`.
