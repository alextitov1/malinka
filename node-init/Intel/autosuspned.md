# Install without the nightly schedule
ansible-playbook node-init/Intel/autosuspend-playbook.yaml -e autosuspend_enabled=false

# On vaio1: one full cycle that wakes after 5 minutes
sudo systemd-run /usr/local/sbin/autosuspend test '+5 minutes'

# If that worked, turn on the schedule
ansible-playbook node-init/Intel/autosuspend-playbook.yaml

# sleep on request
sudo systemctl start --no-block autosuspend
ansible vaio1 -a "systemctl start --no-block autosuspend"

# wake up on request
ansible-playbook node-init/Intel/wake-playbook.yaml
