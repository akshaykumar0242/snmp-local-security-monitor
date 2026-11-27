#!/bin/bash
# Starts the local SNMP agent inside Ubuntu (WSL). Run:  bash start_snmpd.sh
sudo pkill snmpd 2>/dev/null
sudo snmpd -C -c "$(dirname "$(readlink -f "$0")")/snmpd.conf" -Lsd -Lf /dev/null -p /tmp/snmpd.pid
sleep 1
snmpget -v2c -c public 127.0.0.1 1.3.6.1.2.1.1.1.0 && echo "SNMP agent is working."
