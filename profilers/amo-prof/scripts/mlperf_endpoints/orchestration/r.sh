#!/bin/bash
# r.sh <host> <remote command> — run a command as root on a test host through the jump host.
# Configure: JUMP_HOST (default testhost804.domain.com), JUMP_USER (default $USER), SSH_KEY (default ~/.ssh/id_ed25519).
J=${JUMP_HOST:-testhost804.domain.com}; U=${JUMP_USER:-$USER}; K=${SSH_KEY:-$HOME/.ssh/id_ed25519}
O="-i $K -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=15 -o ServerAliveInterval=30"
h=$1; shift
ssh -n $O -o ProxyCommand="ssh $O -W %h:%p $U@$J" root@$h "$@" 2>&1 | grep -v '^\*\*'
