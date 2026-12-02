# AlgoX-Ray V4 — private Dokploy demo (deployment candidate)

This configuration is for a dedicated Linux VPS and trusted, reviewed code only. It is not a public student service. There is no user/role isolation: any authorized tunnel user is effectively a trusted local operator. Do not deploy it alongside production systems or share SSH access with untrusted users. The original compose.yaml remains the restricted classic deployment.

## Prerequisites

- Ubuntu 24.04 or compatible Linux, Dokploy installed and GitHub source authorized.
- A separate, non-sudo, non-docker-group Linux account for a rootless Docker daemon. Keep the rootful daemon used by Dokploy running; never mount /var/run/docker.sock into AlgoX-Ray.
- cgroup v2 with systemd and delegated CPU, memory, swap and PID limits. Follow https://docs.docker.com/engine/security/rootless/ and https://docs.docker.com/engine/security/rootless/tips/. Rootless mode and resource controls reduce risk, not guarantee hostile-code isolation.
- Private Ollama on the VPS listening on 127.0.0.1:11434; qwen2.5-coder:7b for deep preparation. No external API keys are needed. Do not put unrelated secrets or production data on the demo host.
- Port 8014 must be free. Do not expose it in the VPS firewall.

## Build the worker

As the dedicated rootless user (not as root), set DOCKER_HOST to unix:///run/user/$(id -u)/docker.sock. Confirm docker info reports rootless, cgroup v2 and systemd. Build from the branch's docker/v4-worker/Dockerfile:

    docker build --pull -t algoxray-v4-worker:local ./docker/v4-worker
    docker image inspect algoxray-v4-worker:local --format '{{.Id}}'
    id -u
    id -g

The worker must be available to the rootless daemon, not merely Dokploy's rootful daemon. Keep the returned immutable sha256 image ID. Use the same ID on redeploys until intentionally qualifying an update.

## Dokploy

Create a project and Docker Compose service. Use GitHub, Hussam-alwan/AlgoXRay, branch feature/student-experience, compose path ./compose.dokploy-private.yaml, Compose (not Stack). Leave Isolated Deployments off; leave Domains empty. Never enable a public reverse proxy to this private service.

In Environment set ALGOXRAY_WORKER_UID and ALGOXRAY_WORKER_GID from the dedicated user, and ALGOXRAY_V4_IMAGE to the inspected sha256 ID. The rootless socket must be group-accessible to its owning group (normally mode 0660); do not chmod it to 0666. The app runs as UID 10001 and receives only the supplementary worker group. If the rootless daemon is recreated, recreate the app container to remount its socket.

Deploy. The launcher fails before binding the server unless the daemon is rootless with cgroup v2/systemd, the pinned image exists, and a real isolated worker probe observes the expected CPU, RAM, swap and PID limits and confirmed cleanup. It also checks existing published suites against the current engine/image before starting. Check logs; do not bypass the preflight or remove resource limits to get a green deployment.

The rootful app container uses host networking solely to preserve the existing loopback trust boundary and reach the local Ollama server. Uvicorn explicitly binds 127.0.0.1:8014 and disables proxy headers. Do not configure a Dokploy Domain. This is intentionally a single-process demo.

## Connect

From your own workstation:

    ssh -N -L 8014:127.0.0.1:8014 YOUR_SSH_USER@YOUR_VPS_IP

Open http://127.0.0.1:8014/ in your browser. Health: /api/health; teacher: /v4/teacher; student: /v4/catalog. Do not give the tunnel to untrusted users. Verify from a separate network that VPS_IP:8014 is unreachable.

## Verify and preserve

- Check health and the local model list (curl http://127.0.0.1:11434/api/tags on the VPS).
- Run a known reviewed incorrect solution and its correct counterpart through the student experience; verify the witness, trace and recheck.
- Review/publish a problem using the teacher path, then verify it appears in the catalog.
- Restart the app and confirm the published catalog still exists. Results and stores live in the named algoxray-private-results volume; back it up before upgrades.
- Existing development stores are deliberately not copied; prepare/review them again on the pinned worker unless separately validating a migration. No database or cloud AI secrets are required.
- Do not use docker compose down -v. Roll back to the last verified commit and matching worker ID and compatible backup if necessary. Keep auto-deploy off during the first qualification and any live demo.

## Status and limitations

Deployment configuration only; the Docker build, rootless daemon preflight, and V4 browser flow must be verified on the target VPS. The current local trust design does not support a safe public student-facing service. Public deployment requires a separately reviewed authentication/authorization boundary, distinct operator/student permissions, constrained execution broker on an isolated worker, abuse controls, and security testing. Never replace the loopback check with unconditional access.
