# Deploying BitStock to one server

BitStock runs on one Linux server (an AWS EC2 instance) as three Docker containers, set out in
[`docker-compose.prod.yml`](../docker-compose.prod.yml):

| Container | What it does | Reachable from |
|---|---|---|
| `web` | Nginx: serves the React store, proxies `/api/` and `/admin/` to the API, handles HTTPS | the internet (ports 80, 443) |
| `api` | Django under Gunicorn; runs migrations and `collectstatic` each time it starts | inside Docker only |
| `db` | MySQL 8, data kept in the `mysql-data` volume | inside Docker only |

After the one-time setup below, every push to `main` that passes CI is deployed automatically by the
`deploy` job in [`.github/workflows/ci.yml`](../.github/workflows/ci.yml).

## 1. One-time server setup

These steps assume Ubuntu 24.04 or 26.04 with Docker and git already installed, ports 22, 80 and 443 open in
the security group, and your domain's A record pointing at the server's Elastic IP.

### Get the code

```bash
cd ~
git clone https://github.com/izzulhbz/BitStock.git
cd BitStock
```

If the repository is private, first add a read-only deploy key: run `ssh-keygen -t ed25519 -f ~/.ssh/github_deploy -N ""`
on the server, add `~/.ssh/github_deploy.pub` under the repository's **Settings → Deploy keys**,
and clone with `GIT_SSH_COMMAND="ssh -i ~/.ssh/github_deploy" git clone git@github.com:izzulhbz/BitStock.git`.

### Write the settings

```bash
cp .env.production.example .env
chmod 600 .env
openssl rand -hex 32     # run once for each secret below
nano .env
```

Fill in `DOMAIN`, `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS`, `DJANGO_SECRET_KEY`,
`DB_PASSWORD`, `DB_ROOT_PASSWORD` and, if you will load demo data, `DEMO_PASSWORD`. Leave
`DJANGO_SECURE_COOKIES=false` for now.

`ANTHROPIC_API_KEY` is optional: it turns on the [staff assistant](../README.md#staff-assistant). To add it later, edit
`.env` and run `docker compose -f docker-compose.prod.yml up -d`.

### Start it over HTTP

```bash
sudo mkdir -p /var/www/certbot
docker compose -f docker-compose.prod.yml up -d --build
docker compose -f docker-compose.prod.yml logs -f api      # Ctrl+C once Gunicorn says "Booting worker"
```

The first build takes a few minutes. Open `http://<your domain>/` and you should see the store, and
`http://<your domain>/api/health/` should answer `{"status": "ok"}`.

Optionally load the demo data (users, stock and orders):

```bash
docker compose -f docker-compose.prod.yml exec api python manage.py seed_demo
```

### Turn on HTTPS

Install certbot on the server and get a certificate. Nginx is already serving the folder certbot writes to.

```bash
sudo apt install -y certbot
sudo certbot certonly --webroot -w /var/www/certbot -d <your domain> \
  --email <your email> --agree-tos --no-eff-email
```

Restart Nginx so it picks up the certificate. Its log line changes to "serving HTTPS":

```bash
docker compose -f docker-compose.prod.yml restart web
docker compose -f docker-compose.prod.yml logs web | grep choose-site
```

Now set `DJANGO_SECURE_COOKIES=true` in `.env` and run
`docker compose -f docker-compose.prod.yml up -d` to apply it.

Certificates last 90 days. certbot's timer renews them; this hook reloads Nginx after each renewal:

```bash
echo 'cd /home/ubuntu/BitStock && docker compose -f docker-compose.prod.yml exec -T web nginx -s reload' \
  | sudo tee /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
sudo chmod +x /etc/letsencrypt/renewal-hooks/deploy/reload-nginx.sh
sudo certbot renew --dry-run
```

## 2. Automatic deploys from GitHub

The `deploy` job runs after the backend and frontend jobs pass on a push to `main`. It connects to the
server over SSH, runs `git pull` and `docker compose ... up -d --build`, then calls `/api/health/`.

**Give GitHub its own SSH key.** On your own computer (not the server):

```powershell
ssh-keygen -t ed25519 -f "$env:USERPROFILE\.ssh\bitstock-deploy" -N '""' -C "github-actions-deploy"
```

Copy the contents of `bitstock-deploy.pub` and append it as one line to `~/.ssh/authorized_keys` on the
server. Check that it works with `ssh -i "$env:USERPROFILE\.ssh\bitstock-deploy" ubuntu@<your domain>`.

**Tell GitHub where to deploy.** Under the repository's **Settings → Secrets and variables → Actions**:

| Kind | Name | Value |
|---|---|---|
| Secret | `DEPLOY_SSH_KEY` | the whole private key file `bitstock-deploy` (not the `.pub`) |
| Variable | `DEPLOY_HOST` | your domain or the Elastic IP |
| Variable | `DEPLOY_USER` | `ubuntu` (the default, so this one is optional) |
| Variable | `DEPLOY_URL` | `https://<your domain>`, used for the health check after each deploy |

The deploy job stays switched off until `DEPLOY_HOST` is set. Once it is, re-run the latest CI run on
`main` (or push a commit) to deploy.

The server runs whatever is on `main`. Don't edit tracked files on the server: `git pull --ff-only`
stops the deploy if the server's copy has changed. `.env` is not tracked, so it is never touched.

## 3. Everyday commands

Run these on the server from `~/BitStock`. `dc` is short for `docker compose -f docker-compose.prod.yml`;
add it with `echo "alias dc='docker compose -f docker-compose.prod.yml'" >> ~/.bashrc`.

| Task | Command |
|---|---|
| See what is running | `dc ps` |
| Follow the logs | `dc logs -f api` (or `web`, `db`) |
| Django shell or a management command | `dc exec api python manage.py <command>` |
| Back up the database | `dc exec -T db sh -c 'mysqldump -uroot -p"$MYSQL_ROOT_PASSWORD" --single-transaction "$MYSQL_DATABASE"' > backup-$(date +%F).sql` |
| Restore a backup | `dc exec -T db sh -c 'mysql -uroot -p"$MYSQL_ROOT_PASSWORD" "$MYSQL_DATABASE"' < backup.sql` |
| Deploy by hand | `git pull && dc up -d --build` |
| Free disk space | `docker image prune -f` |

Copy backups off the server, for example with `scp ubuntu@<your domain>:~/BitStock/backup-*.sql .`
from your computer. Stopping or rebooting the instance keeps the data; terminating it deletes the disk
and everything on it.
