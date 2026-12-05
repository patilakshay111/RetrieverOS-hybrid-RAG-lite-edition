# Deploy RetrieverOS Lite on an Oracle Always Free VM (native, no Docker)

Single ARM VM, native Python + Caddy. Persistent disk by nature: SQLite,
FAISS generations, and raw uploads live at `/srv/retrieveros/app/data/runtime`.

## 0. What you need before touching the cloud

- An Oracle Cloud account (Always Free tier).
- A hostname pointing at the VM: free options are DuckDNS / No-IP subdomains
  or a Cloudflare-managed domain. Set an **A record → the VM's public IP**
  and wait for DNS to resolve before starting Caddy (ACME needs it).
- Your SSH keypair (`ssh-keygen -t ed25519` if you don't have one).

## 1. Create the instance (OCI console)

1. Compute → Instances → Create instance. Name: `retrieveros-lite`.
2. Placement: any availability domain **with A1 capacity** (if one errors
   with "out of capacity", try another AD — the classic free-tier dance).
3. Image: **Canonical Ubuntu 24.04 Minimal aarch64**.
4. Shape: **VM.Standard.A1.Flex**, 4 OCPUs, 24 GB RAM (all free).
   Do NOT pick E2 Micro (1 GB RAM is too small for Docling).
5. Boot volume: 100 GB (free allowance is 200 GB total).
6. Networking: create a new VCN (defaults fine) + **paste your SSH public key**.
7. Create. Note the **public IP**. Consider reserving it
   (Networking → IP Management → Reserved public IPs — free while attached
   to a running instance) so it survives stop/start cycles.

## 2. Open ports (two firewalls — both required)

**a) OCI security list** (VCN → Security lists → default): add ingress rules
for TCP **80** and **443** from `0.0.0.0/0` (22/SSH is already there).

**b) Ubuntu iptables** (Oracle images drop everything by default):

```bash
ssh ubuntu@<PUBLIC-IP>
sudo iptables -I INPUT -p tcp --dport 80 -j ACCEPT
sudo iptables -I INPUT -p tcp --dport 443 -j ACCEPT
sudo apt update && sudo apt install -y iptables-persistent
# (answer Yes to saving current rules)
```

## 3. Base software

```bash
sudo apt install -y python3.12-venv python3-dev build-essential git curl
# Caddy (official repo, ARM build included):
sudo apt install -y debian-keyring debian-archive-keyring apt-transport-https
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/gpg.key' | sudo gpg --dearmor -o /usr/share/keyrings/caddy-stable-archive-keyring.gpg
curl -1sLf 'https://dl.cloudsmith.io/public/caddy/stable/debian.deb.txt' | sudo tee /etc/apt/sources.list.d/caddy-stable.list
sudo apt update && sudo apt install -y caddy
```

## 4. App user, code, Python env (allow 10–20 min for ARM wheels)

```bash
sudo useradd --create-home --shell /bin/bash retrieveros
sudo mkdir -p /srv/retrieveros && sudo chown retrieveros:retrieveros /srv/retrieveros
sudo -u retrieveros -i
git clone https://github.com/patilakshay111/retrieveros-lite.git /srv/retrieveros/app
cd /srv/retrieveros/app
python3 -m venv .venv
.venv/bin/pip install --upgrade pip
.venv/bin/pip install .
```

## 5. Configure

```bash
cd /srv/retrieveros/app
cp .env.prod.example .env
# Generate the encryption key (BACK IT UP — losing it orphans saved API keys):
.venv/bin/python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
nano .env   # set DOMAIN, USER_KEY_ENCRYPTION_KEY
```

Keep `APP_ENV=development`: `production` without OIDC configured makes every
authenticated call fail closed with 503.

## 6. Frontend (built on your PC, shipped over — no Node on the server)

On your Windows machine (same-origin build works for any domain):

```powershell
$env:VITE_API_BASE_URL=''; $env:VITE_AUTH_MODE='none'; npm --prefix web run build
scp -r web/dist/* ubuntu@<PUBLIC-IP>:/tmp/web-dist/
```

On the server:

```bash
sudo mkdir -p /srv/retrieveros/web && sudo chown retrieveros:retrieveros /srv/retrieveros/web
mv /tmp/web-dist/* /srv/retrieveros/web/
```

## 7. Services

```bash
# API
sudo cp /srv/retrieveros/app/deploy/oracle/retrieveros-api.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now retrieveros-api
curl -s http://127.0.0.1:8000/healthz   # {"status":"ok"}

# Front door: Caddy reads {$DOMAIN} from its process environment, which we
# supply from the same .env via a systemd drop-in (it already has DOMAIN=).
sudo cp /srv/retrieveros/app/deploy/oracle/Caddyfile /etc/caddy/Caddyfile
sudo mkdir -p /etc/systemd/system/caddy.service.d
sudo tee /etc/systemd/system/caddy.service.d/retrieveros.conf >/dev/null <<EOF
[Service]
EnvironmentFile=/srv/retrieveros/app/.env
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now caddy
```

Then open `https://<your-domain>` — Caddy fetches the certificate automatically.

## 8. Warm up + verify

1. Open the site, sign in with your provider key.
2. Upload one PDF (first parse downloads the ~100 MB Docling layout model;
   first scanned PDF downloads the small OCR models — one-time each).
3. Ask a question. Check `sudo journalctl -u retrieveros-api -f` if anything
   looks wrong.

## 9. Backups (do this before you have data you care about)

```bash
# Stop the API so SQLite is quiescent, snapshot, restart:
sudo systemctl stop retrieveros-api
sudo tar czf ~/retrieveros-backup-$(date +%F).tgz -C /srv/retrieveros app/data/runtime
sudo systemctl start retrieveros-api
# Copy the tgz off the VM (scp), and keep USER_KEY_ENCRYPTION_KEY in a vault.
# The key and the backup together restore everything; either alone is useless.
```

## 10. Updates

```bash
sudo -u retrieveros -i
cd /srv/retrieveros/app && git pull
.venv/bin/pip install .
sudo systemctl restart retrieveros-api
# Frontend changed? Rebuild locally, re-scp web/dist, no restart needed.
```
