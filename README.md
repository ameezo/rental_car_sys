# RoadReady car rental security lab

RoadReady is a small car-rental management system designed for the Software Security project. It keeps the business flow simple enough to explain in class while exposing one intentionally isolated weakness for demonstration.

## Stack

- Flask backend with server-rendered Jinja pages
- PostgreSQL database
- Docker Compose with a private `car_rental_network`
- Your named Cloudflare Tunnel connector attached to the same network as the web service

The browser reaches your Cloudflare hostname; `cloudflared` reaches `web:5000` through Docker DNS; the application reaches `db:5432` through the same Compose network.

## Run it

```bash
docker compose up --build
```

Before starting, create `.env` beside `docker-compose.yml`:

```bash
cp .env.example .env
```

Replace `CLOUDFLARE_TUNNEL_TOKEN` with the token from Cloudflare Zero Trust → Networks → Tunnels → your tunnel → Docker connector. Do not commit `.env`.

In the Cloudflare dashboard, configure the tunnel's Public Hostname service as:

```text
http://web:5000
```

The hostname you configured there will be the public URL. To inspect the connector:

```bash
docker compose logs -f cloudflared
```

The database is persisted in the `postgres_data` volume. To stop the services without removing data, use `Ctrl+C` or `docker compose down`.

## Demo accounts

| Role | Email | Password |
| --- | --- | --- |
| Administrator | `admin@roadready.local` | `Admin123!` |
| Customer | `lina@example.com` | `Customer123!` |
| Customer | `omar@example.com` | `Customer123!` |

## Intentional SQL injection lesson

The login route has two branches controlled by `VULNERABLE_LOGIN`.

The default Compose value is `true` so the professor can demonstrate the weakness. In the login form, the classroom payload is:

- Email: `admin' --`
- Password: any value

This works because the vulnerable branch interpolates the email into the SQL string. It is intentionally included only for the local teaching project and should not be exposed as a real production service.

To use the fixed branch, either change this value in `docker-compose.yml`:

```yaml
VULNERABLE_LOGIN: "false"
```

or start with the secure override without editing the base file:

```bash
docker compose -f docker-compose.yml -f docker-compose.secure.yml up --build
```

The fixed branch uses a parameterized query and then verifies the stored password hash with Werkzeug. The `/security-lab` page explains both branches after login.

## Recommended use cases

### Customer

- Register and log in
- View account dashboard, balance, rental history, current booking, and vehicle map
- Browse available cars
- Book a car for a date range
- Cancel an active booking
- Record a demo payment

### Administrator

- View operational dashboard and revenue
- View, suspend, and reactivate users
- Promote or demote a user between customer and administrator roles
- Add, delete, and move cars into or out of maintenance
- Review audit logs
- Demonstrate and explain the SQL injection weakness and its fix

Payments are deliberately a ledger-only classroom feature; no real payment provider is contacted.
