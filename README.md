# Malinka

<img src="docs/pics/malinka-logo.png" width="200" />

This is a homelab project to build a Kubernetes cluster on top of Raspberry Pis and retired laptops.

*Malinka stands for "little raspberry" in Russian*

<img src="docs/pics/pi-rack.jpg" width="400"/>
<img src="docs/pics/pi-rack-1.jpg" width="700"/>

## Setup a control node

### Devcontainer
Use devcontainer to setup a control node with ansible and other dependencies.

## Install K8S cluster with kubespray

```sh
ansible-playbook  playbooks/kubespray/kubespray-playbook.yaml
## if necessary to clean up from previous installation
ansible-playbook  playbooks/kubespray/reset.yaml
```

### Install cluster services

```sh
# rancher
cat k8s/cluster/rancher--local-path-provisioner/README.md

# setup cert-manager Let's Encrypt staging issuer
kubectl apply -f k8s/cluster/cert-manager/.

# install and setup kong gateway
cat k8s/cluster/kong/README.md
```

#### References

```sh
ansible-playbook -i inventory/hosts playbooks/kubespray/kubespray-playbook.yaml --tags metallb
```
## Kubespray and K8S cluster upgrade

### Update Kubespray

1. Choose a Kubespray release supported by the installed Ansible/Python environment.
2. Update the `version` value in `ansible-galaxy-requirements.yaml`.
3. Reinstall the collection:

```sh
ansible-galaxy collection install -r ansible-galaxy-requirements.yaml --force
```
4. if required, update the ansible version
```
 python3.12 -m pip install -r pip-requirements.txt
```


### Upgrade Kubernetes

1. Update `kube_version` in `inventory/group_vars/k8s_cluster/k8s-cluster.yaml`.
2. Upgrade one Kubernetes minor version at a time and test the cluster after each step.
3. Run the Kubespray cluster playbook:

```sh
ansible-playbook playbooks/kubespray/kubespray-playbook.yaml -e '{"upgrade_cluster_setup": true}'
```

