"""SNMP client with full error handling (US08).

snmp_get() NEVER raises: it always returns a dict
    {"ok": True,  "oid": "...", "value": "..."}
 or {"ok": False, "error": "..."}
so a stopped snmpd shows a clean warning instead of crashing Flask.

Works with new pysnmp (6.2+/7.x, async) and old pysnmp 4.4.x (sync).
"""
import asyncio
import socket

_BACKEND = None
try:  # new pysnmp (7.x)
    from pysnmp.hlapi.v3arch.asyncio import (
        get_cmd, SnmpEngine, CommunityData, UdpTransportTarget,
        ContextData, ObjectType, ObjectIdentity)
    _BACKEND = "new"
except Exception:
    try:  # old pysnmp (4.4.x)
        from pysnmp.hlapi import (
            getCmd, SnmpEngine, CommunityData, UdpTransportTarget,
            ContextData, ObjectType, ObjectIdentity)
        _BACKEND = "old"
    except Exception as _import_error:
        _IMPORT_ERROR = _import_error


async def _query_new(host, port, community, oid, timeout, retries):
    engine = SnmpEngine()
    try:
        target = await UdpTransportTarget.create((host, port), timeout=timeout, retries=retries)
        return await get_cmd(engine, CommunityData(community, mpModel=1), target,
                             ContextData(), ObjectType(ObjectIdentity(oid)))
    finally:
        try:
            engine.close_dispatcher()
        except Exception:
            pass


def _query_old(host, port, community, oid, timeout, retries):
    return next(getCmd(SnmpEngine(), CommunityData(community, mpModel=1),
                       UdpTransportTarget((host, port), timeout=timeout, retries=retries),
                       ContextData(), ObjectType(ObjectIdentity(oid))))


def snmp_get(host, port, community, oid, timeout=2, retries=1):
    if _BACKEND is None:
        return {"ok": False, "error": f"pysnmp is not installed or cannot be imported: {_IMPORT_ERROR}"}
    try:
        port = int(port)
        if _BACKEND == "new":
            result = asyncio.run(_query_new(host, port, community, oid, timeout, retries))
        else:
            result = _query_old(host, port, community, oid, timeout, retries)
        err_ind, err_status, err_idx, var_binds = result
    except (socket.timeout, ConnectionRefusedError, socket.gaierror) as e:
        return {"ok": False, "error": f"Network error: {e}"}
    except OSError as e:
        return {"ok": False, "error": f"Network error: {e}"}
    except Exception as e:  # bad OID text, library problems, etc.
        return {"ok": False, "error": f"SNMP error: {e}"}

    if err_ind:  # timeout / agent down / wrong community shows up here
        return {"ok": False, "error": f"SNMP unreachable: {err_ind}"}
    if err_status:
        return {"ok": False, "error": f"SNMP error: {err_status.prettyPrint()}"}

    name, value = var_binds[0]
    text = value.prettyPrint()
    if "No Such" in text:
        return {"ok": False, "error": f"OID {oid} not available on this agent"}
    return {"ok": True, "oid": name.prettyPrint(), "value": text}


def test_connection(cfg):
    """Test every configured OID; returns a list of result dicts."""
    oids = [o.strip() for o in cfg["oids"].split(",") if o.strip()]
    if not oids:
        return [{"ok": False, "error": "No OIDs configured."}]
    return [snmp_get(cfg["host"], cfg["port"], cfg["community"], o) for o in oids]
