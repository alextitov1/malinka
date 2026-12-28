# 1Password

**1Password Operator** - creates Kubernetes Secrets from 1Password items

![1password-operator](../../../../docs/pics/1password-operator.svg)

You apply a `OnePasswordItem` that points to an item in 1Password. The operator reads the item and creates a Secret with the same name and namespace. Each field label in the item becomes a key in the Secret.

The operator signs in with a 1Password service account, so no Connect server is needed.

## Installation

**1. Create a Vault and a Service Account**

Vault: malinka_r1

Service account: 
```sh
op service-account create op_sa_malinka_op_operator --vault malinka_r1:read_items
```

The token is shown only once. Save it in your Private vault as `op_sa_malinka_op_operator`, in a field named `credential`.

**2. Add the Token to the Cluster**
```bash
kubectl create namespace onepassword

op read -n "op://malinka_r0/op_sa_malinka_op_operator/credential" | \
  kubectl -n onepassword create secret generic onepassword-service-account-token \
  --from-file=token=/dev/stdin
```

**3. Add the 1Password Helm Repository**
```bash
helm repo add 1password https://1password.github.io/connect-helm-charts
helm repo update
```

**4. Install the Operator**
```bash
helm upgrade --install onepassword 1password/connect \
  --namespace onepassword \
  --version 2.4.4 \
  -f k8s/cluster/secret-stores/1password/values-1password.yaml
```

## Notes

- Secrets are stored in etcd unencrypted unless Kubespray's `kube_encrypt_secret_data` is enabled and applied.
- If 1Password is unavailable, pods keep working with the existing Secrets.

## Uninstallation

```bash
# Remove the items. This also deletes their Secrets!
# Do this while the operator is running, otherwise the deletion hangs on a finalizer
kubectl get onepassworditem -A
kubectl -n <namespace> delete onepassworditem <name>

# Remove the Operator
helm uninstall onepassword -n onepassword
kubectl delete namespace onepassword
kubectl delete crd onepassworditems.onepassword.com
```
