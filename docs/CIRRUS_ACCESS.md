# CIRRUS access: what a machine needs to watch samuel

`scripts/cirrus_access_check.sh` (`--env dev` for samuel-dev) checks each item
below and prints the fix for any that fails. It only reads. Run it on a new
machine, and whenever a watch tick reports something unreachable.

| Need | Used for | How to get it |
|---|---|---|
| UCAR VPN | every internal read | Connect before running any `cirrus_*` script; a down VPN makes the watch print `OFFLINE` and exit 0 |
| nwc1 kubeconfig | pods, logs, Redis, the tasks CronJob | Ask the CIRRUS admins for the nwc1 kubeconfig and read access (pods, pod logs, jobs, cronjobs, deployments) in `sam-queries` and `sam-queries-dev`; it signs in with OIDC through the `kubelogin` plugin (`brew install int128/kubelogin/kubelogin`), which opens a browser |
| `mysql` client | the XRAS, ticket and DB-load reads (prod only) | `brew install mysql-client`; the scripts find Homebrew's keg-only copy without a PATH change |
| Read-only DB credential | the same reads | The `hpc-reader` login (SELECT only). Put it in `~/.my.cnf` (`[client]` with `user=` and `password=`, mode 600), or as `PROD_SAM_DB_USERNAME`/`PROD_SAM_DB_PASSWORD` in `.env`. The check fails a credential that can write |
| ssh to casper or derecho (optional) | the `hosts:` lane line | A non-interactive hop (key or `ControlMaster`); without one the watch prints `hosts: OFFLINE` |
| `gh` signed in | reading the `cirrus` / `cirrus-dev` pins | `gh auth login` |

The scripts take the DB credential in this order: `~/.my.cnf`,
`WATCH_DB_USERNAME`, `PROD_SAM_DB_USERNAME` (environment, then `.env`), then
`SAM_DB_USERNAME`. In `.env`, `SAM_DB_*` is the local database.
