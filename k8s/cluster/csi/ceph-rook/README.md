<!-- AI agent don't edit this file, unless explicitly instructed -->
# TODO

- malinka1 root fs TRIM
- reclaim space on Ceph .. discard mountOption etc
- migrate to block storage where possible


# Ceph

![ceph-cluster](../../../../docs/pics/ceph-cluster.svg)

## Rook-Ceph

**Rook Ceph** - ceph operator for Kubernetes


**Installation**

**1. Add the Rook Helm Repository**
```bash
helm repo add rook-release https://charts.rook.io/release
helm repo update

```
**2. Install the Rook Operator**
```bash
helm upgrade --install rook-ceph rook-release/rook-ceph \
  --namespace rook-ceph \
  --create-namespace \
  -f k8s/cluster/csi/ceph-rook/values-rook-ceph.yaml
```

**3. Deploy a Ceph Cluster with the Rook Operator**

```bash
kubectl apply -f k8s/cluster/csi/ceph-rook/ceph-cluster.yaml
```


## CSI Driver

A **CSI driver** is a storage plugin for Kubernetes (CSI = Container Storage Interface). When a pod asks for storage with a PVC, the driver creates the volume in Ceph and mounts it into the pod.

The drivers are managed by the CSI operator (installed by ceph-rook).

![ceph-csi](../../../../docs/pics/ceph-csi-driver.svg)

The commands below add the CSI driver configuration. The CSI operator then uses it to start the RBD and CephFS drivers.

**1. Add the Ceph CSI Helm Repository**
```bash
helm repo add ceph-csi https://ceph.github.io/ceph-csi-operator
helm repo update
```

**2. Install the CSI Driver Configuration**
```bash
helm upgrade --install ceph-csi-drivers ceph-csi/ceph-csi-drivers \
  --namespace rook-ceph \
  -f k8s/cluster/csi/ceph-rook/values-ceph-csi-drivers.yaml
```

# StorageClass and CephBlockPool

```bash
kubectl apply -f k8s/cluster/csi/ceph-rook/ceph-pools.yaml
kubectl apply -f k8s/cluster/csi/ceph-rook/ceph-storage-classes.yaml
```

![ceph-csi](../../../../docs/pics/ceph-storageclass-pools.svg)

## Debugging

Deploy the Toolbox for debugging
```bash
kubectl apply -f k8s/cluster/csi/ceph-rook/debug-toolbox.yaml
```

Check the Ceph cluster health from the toolbox:
```bash
kubectl -n rook-ceph exec -it deploy/rook-ceph-tools -- ceph status
kubectl -n rook-ceph exec -it deploy/rook-ceph-tools -- ceph osd tree
```

Verify each node shows a ~180 GiB OSD.

If `ceph status` still fails, inspect the toolbox pod and operator logs:
```bash
kubectl -n rook-ceph exec -it deploy/rook-ceph-tools -- sh -c 'env | grep ROOK && ls -R /etc/ceph /etc/rook /var/lib/rook-ceph-mon'
kubectl -n rook-ceph logs deploy/rook-ceph-operator
```

## Uninstallation

```bash
# Remove StorageClass & CephBlockPool
kubectl delete -f k8s/cluster/csi/ceph-rook/ceph-storage-classes.yaml
kubectl delete -f k8s/cluster/csi/ceph-rook/ceph-pools.yaml

# Remove the Ceph Cluster
kubectl delete -f k8s/cluster/csi/ceph-rook/ceph-cluster.yaml

# Remove the Operator
helm uninstall rook-ceph -n rook-ceph

# Clean up host data (run on each node)
sudo rm -rf /var/lib/rook /var/lib/rook-osd
```
