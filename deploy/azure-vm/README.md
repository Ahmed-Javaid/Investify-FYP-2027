# Self-hosting option: the research service on a VM

The first deployment runs on Render, with the settings recorded in
[render.yaml](../../render.yaml) at the repository root. The files in this
folder are the self-hosting option, which the image workflow
(`.github/workflows/service-image.yml`) tests by starting their stack on every
pull request. They were written for an Azure for Students VM, which the team
could not activate: Azure for Students did not accept the university email
domain during student verification. Section 1 keeps those Azure steps.

Two containers run from [compose.yaml](compose.yaml). `service` is the FastAPI
research service. It is built on the VM from one Git commit, runs as a non-root
user on a read-only file system and has no internet access. `caddy` serves
HTTPS with a certificate it obtains and renews for the VM's Azure DNS name.
Only ports 80 and 443 are reachable from the internet. Every page and API route
except `/health` and the sign-in page asks for a username and password:
browsers enter them on the sign-in page, and scripts send HTTP Basic
credentials or an API key. The design, threat model
and data licences are in [Engineering: research service and first
deployment](../../docs/ENGINEERING.md#research-service-and-first-deployment).

## 1. Azure (one member, in the portal)

1. **Subscription.** Activate Azure for Students at
   https://azure.microsoft.com/free/students with your university email. You
   confirm that you are 18 or older and a full-time student. No credit card is
   needed. The offer gives US$100 of credit for 12 months, renewable while you
   are a student. When the credit runs out the subscription is disabled, so
   set a budget alert in Cost Management.
2. **SSH key, on your own computer.** Run
   `ssh-keygen -t ed25519 -C investify-vm -f ~/.ssh/investify_vm` and choose a
   passphrase. Only `~/.ssh/investify_vm.pub` goes to Azure. Never commit,
   email or share the private key.
3. **Virtual machine.** Create it from the portal's *Free services* page, so
   that a free size is preselected:
   - Resource group `investify-rg`, VM name `investify-vm`.
   - **Region:** one your subscription allows. Student subscriptions carry an
     *Allowed resource deployment regions* policy, and the list differs between
     subscriptions. Read it under *Azure Policy > Assignments*; a disallowed
     region fails with `RequestDisallowedByAzure`. Pick the allowed region
     closest to Pakistan (for example UAE North or Central India, if listed).
   - **Image:** Ubuntu Server 24.04 LTS, x64 Gen2.
   - **Size:** `Standard_B1s` (1 vCPU, 1 GiB). The student free services include
     750 hours each of B1s, B2pts v2 and B2ats v2 for 12 months; `Standard_B2ats_v2`
     (2 vCPU, 1 GiB) also works.
   - **Administrator account:** SSH public key, username `azureuser`, paste the
     contents of `investify_vm.pub`.
   - **Public inbound ports:** None. The rules are added in step 5.
   - **Public IP:** new, Standard SKU (static).
4. **DNS name label.** Open the VM's public IP, *Configuration*, and set the DNS
   name label to `investify-f26003` (lowercase; it must be unique in the region).
   The name becomes `investify-f26003.<region>.cloudapp.azure.com`; this is
   `INVESTIFY_DOMAIN`.
5. **Inbound rules** (VM, *Networking*, *Add inbound port rule*):

   | Rule | Port | Source |
   | --- | --- | --- |
   | SSH | TCP 22 | *My IP address* only: the deploying member's public IP. Add one rule per member who deploys and update it when the IP changes. |
   | HTTP | TCP 80 | Any. Certificate validation and the redirect to HTTPS. |
   | HTTPS | TCP 443 | Any. |

   Add nothing else; never open 8000. Docker-published ports bypass Ubuntu's
   `ufw`, so this network security group is the firewall that counts.

## 2. Prepare the VM (once, over SSH)

```bash
ssh -i ~/.ssh/investify_vm azureuser@investify-f26003.<region>.cloudapp.azure.com
```

1. Install Docker Engine with its Compose plugin from Docker's apt repository,
   following https://docs.docker.com/engine/install/ubuntu/ (packages
   `docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin`).
   Then run `sudo usermod -aG docker azureuser`, log out and back in. Docker
   group membership is root-equivalent, so only deploying members get SSH access.
2. Clone the team repository: `git clone https://github.com/Schwifty101/investify.git ~/investify`.
   If it is private, add a read-only deploy key for the VM.
3. Create the credentials. The helper needs only Python's standard library, so the
   VM's own `python3` runs it. Give each person their password privately; it is
   printed once and stored nowhere:

   ```bash
   cd ~/investify
   PYTHONPATH=code/src python3 -m investify.service.credentials new-user ahmed
   PYTHONPATH=code/src python3 -m investify.service.credentials new-user supervisor
   PYTHONPATH=code/src python3 -m investify.service.credentials new-api-key scripts   # only if a script needs access
   ```

4. Create the settings file and paste in the printed entries, comma-separated:

   ```bash
   cp deploy/azure-vm/example.env deploy/azure-vm/.env
   chmod 600 deploy/azure-vm/.env
   nano deploy/azure-vm/.env   # INVESTIFY_DOMAIN, INVESTIFY_BASIC_AUTH_USERS, INVESTIFY_API_KEYS
   ```

## 3. Deploy, check and roll back

```bash
bash deploy/azure-vm/deploy.sh <commit-or-tag>   # builds investify-service:git-<12 hex>, starts it, waits for health
bash deploy/azure-vm/rollback.sh                 # returns to the tag that ran before
docker compose -p investify ps                   # state of both containers
docker compose -p investify logs --tail 100 service
```

`deploy.sh` accepts a commit, a tag or an `origin` branch name, and records each
deployment in `deploy/azure-vm/.state/`. If the new service does not become
healthy it switches back to the previous tag. It finishes by fetching
`https://<INVESTIFY_DOMAIN>/health` through Caddy; on the first deployment the
certificate can take a minute. Then open `https://<INVESTIFY_DOMAIN>/` and sign
in on the sign-in page it opens.

To add, remove or rotate a credential, edit `.env` and run `deploy.sh` again with
the same commit; the container restarts with the new settings. Ubuntu installs
security updates automatically. Reboot with `sudo reboot` when it asks; both
containers start again by themselves.

Keep the sign-in in place. The data terms allow private research use of the
recorded values, not public display.
