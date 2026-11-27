# US08 setup (Windows 11 + WSL Ubuntu)

1. PowerShell (Admin): `wsl --install`, restart, open "Ubuntu", create username/password.
2. In Ubuntu:
   sudo apt update && sudo apt install -y snmpd snmp python3 python3-pip python3-venv sqlite3 unzip
3. Copy the zip into Ubuntu. In Windows Explorer type \\wsl$\Ubuntu\home\<yourname> in the address bar and drop us08_snmp.zip there.
4. In Ubuntu:
   cd ~ && unzip us08_snmp.zip && cd us08_snmp
   bash start_snmpd.sh          # must print the sysDescr line
   python3 -m venv venv && source venv/bin/activate
   pip install -r requirements.txt
   python app.py
5. Windows browser: http://127.0.0.1:5000/settings/snmp

If `pip install` complains about "externally-managed-environment", you forgot `source venv/bin/activate`.
If the test shows "pysnmp is not installed or cannot be imported", paste that message to Claude.

Tests for the deliverable (screenshot each):
 a) agent up    -> Test button: green lines
 b) agent down  -> `sudo pkill snmpd` then Test: red message, Flask still alive
 c) bad input   -> port `abc` + Save: clean error
 d) persistence -> Save, restart Flask, reload; then: sqlite3 monitor.db "select * from snmp_config;"
Restart the agent afterwards with: bash start_snmpd.sh
