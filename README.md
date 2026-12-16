# AI Animation Generator

A React app that turns maths, beginner coding, and algorithm questions into Manim teaching animations, renders them in a restricted disposable Docker container, and stores the MP4 in S3-compatible object storage.

## Architecture

- Caddy serves the frontend and reverse-proxies `/api` to FastAPI. With a real `APP_DOMAIN`, Caddy obtains and renews HTTPS certificates.
- FastAPI authenticates users with an app password and signed HttpOnly session cookie.
- Redis stores job state and queues work for an RQ worker.
- The worker uses built-in Manim scenes for insertion-sort and merge-sort requests so their operations and results are explicit. Other maths, coding, and algorithm prompts are sent to Groq with instructions to show a worked example and explain its steps. It validates the Python and starts an isolated renderer container.
- Renderer containers have no network, a read-only root filesystem, a non-root user, dropped Linux capabilities, process/memory/CPU limits, and only temporary input/output volumes. They receive no application or cloud credentials.
- Completed videos are uploaded to S3-compatible object storage. The API returns short-lived presigned download URLs.
- Prometheus scrapes API metrics; Grafana is available locally for monitoring.

The worker needs access to the Docker Engine to create renderer containers. Treat the worker host and its Docker socket as privileged infrastructure. For a public service, run the worker on a dedicated VM or isolated node, not alongside sensitive workloads.

## Run locally on Windows with Docker Desktop

Install and start Docker Desktop with Linux containers enabled. From the project root in PowerShell:

```powershell
Copy-Item .env.example .env
notepad .env
```

In `.env`, set `GROQ_API_KEY` and replace `APP_PASSWORD`, `SESSION_SECRET`, `S3_SECRET_ACCESS_KEY`, and `GRAFANA_ADMIN_PASSWORD` with strong random values. Generate a random secret with:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

For local use, leave `APP_DOMAIN=:80`, `COOKIE_SECURE=false`, and the default S3Mock endpoints in place. S3Mock is a local integration-test service, not production object storage. Build the application and renderer images, then start the services:

```powershell
docker compose -f docker-compose.yml -f docker-compose.local.yml --profile build build renderer
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.local.yml ps
```

Open:

- App: `http://localhost`
- Grafana: `http://localhost:3000` (credentials from `.env`)
- Prometheus: `http://localhost:9090`
- Local S3-compatible endpoint: `http://localhost:9000`

Stop the services with:

```powershell
docker compose -f docker-compose.yml -f docker-compose.local.yml down
```

To also delete Redis jobs, videos, monitoring data, and Caddy state:

```powershell
docker compose -f docker-compose.yml -f docker-compose.local.yml down --volumes
```

That command permanently removes the named data volumes.

## Deploy on a public Linux server

Use an Ubuntu server with Docker Engine and the Docker Compose plugin. Point a DNS `A`/`AAAA` record for your chosen domain to the server, and allow inbound TCP ports 80 and 443 (and UDP 443 for HTTP/3).

On the server, copy the project and create the environment file:

```bash
cp .env.example .env
```

Set at least:

```dotenv
APP_DOMAIN=animations.example.com
COOKIE_SECURE=true
APP_PASSWORD=<strong private app password>
SESSION_SECRET=<random secret from: python3 -c 'import secrets; print(secrets.token_urlsafe(48))'>
GROQ_API_KEY=<Groq API key>
```

For production, configure an S3 bucket and set `S3_ENDPOINT_URL` and `S3_PUBLIC_ENDPOINT` to the storage provider's S3 endpoint (leave both empty for AWS S3). Set `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY`, `S3_BUCKET`, and `AWS_REGION` to an IAM identity restricted to that bucket. Production uses the base Compose file and does not start the local S3Mock service.

Build and launch:

```bash
docker compose --profile build build renderer
docker compose up -d --build
docker compose ps
docker compose logs -f api worker caddy
```

Caddy will serve HTTPS after DNS resolves and the server is reachable on ports 80/443. Use the domain rather than the server's IP. Keep Redis, Prometheus, and Grafana ports private; Compose only binds their management ports to loopback.

For production operations:

- Back up Redis and object storage; named Docker volumes alone are not backups.
- Change secrets using a secret manager and rotate them periodically.
- Add an identity provider for multiple users; the configured app password is a single shared login.
- Use a dedicated renderer VM/node or a stronger runtime such as gVisor/Kata before accepting untrusted public traffic. The worker's Docker socket is powerful.
- Consider separate development and production Compose overrides, alerting, log aggregation, retention policies, and a managed queue/object store as usage grows.

## Useful commands

```powershell
docker compose -f docker-compose.yml -f docker-compose.local.yml logs -f worker
docker compose -f docker-compose.yml -f docker-compose.local.yml restart api worker
docker compose -f docker-compose.yml -f docker-compose.local.yml pull
docker compose -f docker-compose.yml -f docker-compose.local.yml up -d --build
```

Run backend validation tests outside Docker:

```powershell
Set-Location backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m unittest test_render_service.py test_api.py test_llm_service.py
```
