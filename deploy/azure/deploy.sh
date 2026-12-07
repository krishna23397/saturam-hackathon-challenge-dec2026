#!/usr/bin/env bash
# CH15: one-command deploy of Desk to an Ubuntu 24.04 VM in YOUR Azure resource group, behind release gates.
#   AZ_RG=<existing resource group> AZ_LOCATION=<region> DESK_TAG=ch15 bash deploy/azure/deploy.sh
# Needs: az CLI logged in (az login) with Contributor on AZ_RG (resource-group creation is NOT attempted),
# and the public key ~/.ssh/desk_azure.pub. Secrets are NOT copied by this script: use Key Vault or scp .env.
set -euo pipefail
: "${AZ_RG:?set AZ_RG to an existing resource group you have Contributor on}"
AZ_LOCATION="${AZ_LOCATION:-centralindia}"; DESK_TAG="${DESK_TAG:-ch15}"; VM="${AZ_VM:-desk-vm}"
KEY="${AZ_SSH_KEY:-$HOME/.ssh/desk_azure.pub}"

echo "== release gates (a failing gate blocks the deploy)"
.venv/bin/python -m desk.evals --threshold 0.95 --out /tmp/desk_gate.json > /dev/null || { echo "EVAL GATE FAILED"; exit 1; }
.venv/bin/python -m desk.redteam > /tmp/desk_redteam.json || { echo "RED-TEAM GATE FAILED"; exit 1; }
git rev-parse -q --verify "refs/tags/$DESK_TAG" > /dev/null || { echo "unknown tag $DESK_TAG"; exit 1; }

echo "== deploy $DESK_TAG to $AZ_RG/$VM"
sed "s/__DESK_TAG__/$DESK_TAG/" deploy/azure/cloud-init.yaml > /tmp/desk-cloud-init.yaml
az vm create --resource-group "$AZ_RG" --name "$VM" --location "$AZ_LOCATION" \
  --image Canonical:ubuntu-24_04-lts:server:latest --size Standard_B2ms --admin-username azureuser \
  --ssh-key-values "$KEY" --public-ip-sku Standard --nsg-rule SSH --custom-data /tmp/desk-cloud-init.yaml \
  --tags app=desk release="$DESK_TAG" -o table
IP=$(az vm show -d -g "$AZ_RG" -n "$VM" --query publicIps -o tsv)
echo "Next: scp -i ~/.ssh/desk_azure .env azureuser@$IP:/tmp/desk.env && ssh -i ~/.ssh/desk_azure azureuser@$IP 'install -m 600 /tmp/desk.env ~/desk-state/.env && shred -u /tmp/desk.env && sudo systemctl start desk-worker'"
echo "Rollback (one step, scripted releases): ssh ... 'ln -sfn ~/desk-releases/<previous-commit> ~/desk && sudo systemctl restart desk-worker'"
