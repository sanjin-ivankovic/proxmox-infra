#!/bin/sh
# Mounted as ~/.vault_pass, the ANSIBLE_VAULT_PASSWORD_FILE of the Semaphore
# environments. Ansible runs an executable password file and reads stdout;
# the password reaches the task through SEMAPHORE_FORWARDED_ENV_VARS.
printf '%s\n' "${ANSIBLE_VAULT_PASSWORD:?not forwarded to the task}"
