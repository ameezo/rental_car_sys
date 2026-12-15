# RoadReady car rental

RoadReady is a Software Security course project built with Flask, PostgreSQL 16 and Docker Compose. A customer can reserve a vehicle and record a simulated payment. An administrator can manage the fleet and user accounts.

## Start on your computer

Install Docker with Compose, then run these commands from the repository root.

```sh
docker compose up -d --build
docker compose ps
```

Open [RoadReady](http://127.0.0.1:5001). The default setup binds the website to this computer. It starts only `web` and `db`. You can run it without a tunnel or an environment file.

| Task | Command |
| --- | --- |
| Read startup errors | `docker compose logs --tail=50 web db` |
| Apply changes to Python, templates, CSS, JavaScript or dependencies | `docker compose up -d --build web` |
| Apply new environment values | `docker compose up -d` |
| Stop the services and keep the data | `docker compose down` |
| Start again | `docker compose up -d` |

The Dockerfile copies the application into the image at build time. Restarting an old container runs the old copy. Rebuilding the web image leaves the PostgreSQL volume in place.

## Local demo accounts

A new local database starts with five cars and these three accounts. The passwords below are for local demonstrations only.

| Role | Name | Email | Password |
| --- | --- | --- | --- |
| Administrator | System Administrator | `admin@security.com` | `admin123` |
| Customer | Lina Haddad | `lina@security.com` | `lina123` |
| Customer | Rayan Saleh | `rayan@security.com` | `rayan123` |

An existing database keeps its accounts, passwords, bookings and fleet. Restarting the site does not restore deleted vehicles or reset passwords.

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
docker compose exec db psql -U car_rental -d car_rental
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

Use the standalone production Compose file on the server. It requires secrets, enables HTTPS cookies, starts the tunnel and skips demo accounts on new databases. Gunicorn serves the app on port 5001. PostgreSQL has no published host port.

### Prepare the server

1. On a new server, clone the repository and enter its directory. On an existing server, keep the current checkout and volume. Back up the database and stop the old tunnel before updating the app.
2. Pull the reviewed commit with `git pull --ff-only`. For a new configuration, copy `.env.example` to `.env`. Preserve any existing `.env` and edit it in place.
3. Set a private `SECRET_KEY` and `POSTGRES_PASSWORD`. Generate each separately with `openssl rand -hex 32`. For an existing database, use the password of the existing role. To rotate it, run `\password car_rental` inside psql and update `.env` to match. An environment change alone cannot reset an existing database role.
4. [Rotate any previously shared tunnel token and disconnect old replicas](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/remote-tunnel-permissions/#rotate-a-compromised-token). Put the replacement in `CLOUDFLARE_TUNNEL_TOKEN`. Set the Cloudflare public hostname service to `http://web:5001`.
### Start the application before opening the tunnel

```sh
docker compose -f docker-compose.production.yml config --services
docker compose -f docker-compose.production.yml up -d --build db web
docker compose -f docker-compose.production.yml logs --tail=20 web
```

The service list must include `cloudflared`. Once the web workers start, create a private administrator account if needed. The command prompts for an unused email and a password of at least 12 characters.

```sh
docker compose -f docker-compose.production.yml exec web flask --app app create-admin
```

On an existing volume, review the accounts locally with psql before starting the tunnel. Suspend any old demo accounts, including administrators with published passwords. Turning off demo seeding preserves all existing accounts.

```sh
docker compose -f docker-compose.production.yml up -d cloudflared
docker compose -f docker-compose.production.yml ps
docker compose -f docker-compose.production.yml logs --tail=20 cloudflared
```

Log in through the HTTPS hostname. For later code updates use `docker compose -f docker-compose.production.yml up -d --build`.
