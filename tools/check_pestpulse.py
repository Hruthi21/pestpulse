"""PestPulse checker: finds why the ESP32 trap is not showing in the app.

Run from the project folder (the one that has run_pestpulse.py), while the server is running:
    python check_pestpulse.py
Optional: python check_pestpulse.py --test-upload   (sends one fake photo as 'test_trap' to prove the server side works)
"""
import json, os, re, socket, sqlite3, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.abspath(__file__))
OK, BAD, WARN = "[ OK ]", "[FAIL]", "[WARN]"


def say(tag, msg):
    print(f"{tag} {msg}")


def laptop_ips():
    ips = set()
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except Exception:
        pass
    try:
        out = subprocess.run(["ipconfig"], capture_output=True, text=True, timeout=10).stdout
        ips.update(re.findall(r"IPv4[^:]*:\s*([\d.]+)", out))
    except Exception:
        pass
    return sorted(i for i in ips if not i.startswith("127."))


def firmware_settings():
    p = os.path.join(ROOT, "firmware", "pestpulse_cam", "pestpulse_cam.ino")
    if not os.path.exists(p):
        return None, p
    src = open(p, encoding="utf-8", errors="ignore").read()
    def get(name):
        m = re.search(r'%s\s*=\s*"([^"]*)"' % name, src)
        return m.group(1) if m else None
    cfg = {
        "WIFI_SSID": get("WIFI_SSID"),
        "CLOUD_URL": get("CLOUD_URL"),
        "DEVICE_KEY": get("DEVICE_KEY"),
        "NODE_ID": get("NODE_ID"),
    }
    m = re.search(r"#define\s+DHT_TYPE\s+(\w+)", src) or re.search(r"DHT\s+dht\(\s*\w+\s*,\s*(\w+)", src)
    cfg["DHT"] = m.group(1) if m else "?"
    m = re.search(r"USE_DEEP_SLEEP\s*=\s*(\w+)", src)
    cfg["USE_DEEP_SLEEP"] = m.group(1) if m else "?"
    m = re.search(r"FIRST_INTERVAL_S\s*=\s*(\d+)", src)
    cfg["FIRST_INTERVAL_S"] = m.group(1) if m else "?"
    return cfg, p


def get_json(url):
    with urllib.request.urlopen(url, timeout=5) as r:
        return json.loads(r.read().decode())


def main():
    print("\n=== PestPulse checker ===\n")
    sys.path.insert(0, os.path.join(ROOT, "cloud"))
    try:
        import config
        port, key, db_path = config.PORT, config.DEVICE_KEY, config.DB_PATH
    except Exception as e:
        say(BAD, f"Could not load cloud/config.py ({e}). Run this from the project folder.")
        return
    say(OK, f"Server settings: port {port}, device key '{key}'")
    say(OK, f"Database file: {db_path}")

    ips = laptop_ips()
    say(OK if ips else WARN, f"This laptop's IP address(es): {', '.join(ips) or 'not found'}")

    # 1. firmware settings
    print("\n--- Firmware file (what you uploaded to the ESP32 should match this) ---")
    fw, fwp = firmware_settings()
    if not fw:
        say(WARN, f"Firmware not found at {fwp}")
    else:
        url = fw["CLOUD_URL"] or ""
        print(f"     WIFI_SSID  = {fw['WIFI_SSID']}")
        print(f"     CLOUD_URL  = {url}")
        print(f"     DEVICE_KEY = {fw['DEVICE_KEY']}")
        print(f"     DHT type   = {fw['DHT']},  deep sleep = {fw['USE_DEEP_SLEEP']},  interval = {fw['FIRST_INTERVAL_S']} s")
        if fw["WIFI_SSID"] in (None, "", "YOUR_WIFI_NAME"):
            say(BAD, "WIFI_SSID is not filled in.")
        m = re.match(r"https?://([^:/]+)(?::(\d+))?", url)
        if not m or "your-app" in url:
            say(BAD, f"CLOUD_URL must be http://<laptop IP>:{port}  e.g. http://{ips[0] if ips else '192.168.x.x'}:{port}")
        else:
            host, fport = m.group(1), int(m.group(2) or (443 if url.startswith("https") else 80))
            if url.startswith("https"):
                say(BAD, "CLOUD_URL starts with https - the local server is http. Use http://")
            if host not in ips and host not in ("localhost",):
                say(BAD, f"CLOUD_URL points to {host}, but this laptop is {', '.join(ips)}. Change it and re-upload the firmware.")
            elif host == "localhost":
                say(BAD, "CLOUD_URL cannot be localhost - on the ESP32 that means the ESP32 itself. Use the laptop IP.")
            else:
                say(OK, f"CLOUD_URL points to this laptop ({host}).")
            if fport != port:
                say(BAD, f"CLOUD_URL port is {fport} but the server runs on {port}.")
        if fw["DEVICE_KEY"] != key:
            say(BAD, f"DEVICE_KEY in firmware ('{fw['DEVICE_KEY']}') does not match the server ('{key}') -> uploads get HTTP 401.")
        if fw["DHT"] == "DHT22":
            say(WARN, "Firmware is set to DHT22. Your blue 3-pin sensor is a DHT11 -> set #define DHT_TYPE DHT11.")

    # 2. server reachable
    print("\n--- Server ---")
    base = f"http://localhost:{port}"
    try:
        devs = get_json(base + "/api/v1/devices")
        say(OK, f"Server is running at {base} and knows {len(devs)} trap(s).")
    except Exception as e:
        say(BAD, f"Server not reachable at {base} ({e}). Start it with: python run_pestpulse.py")
        devs = None
    for ip in ips:
        try:
            get_json(f"http://{ip}:{port}/api/v1/devices")
            say(OK, f"Server also answers on http://{ip}:{port} (the address the ESP32 must use).")
        except Exception as e:
            say(WARN, f"Server does not answer on http://{ip}:{port} ({e}).")

    # 3. firewall
    try:
        out = subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=all", "dir=in"],
                             capture_output=True, text=True, timeout=20).stdout
        py_rules = [b for b in out.split("\n\n") if "python" in b.lower()]
        allow = [b for b in py_rules if re.search(r"Action:\s*Allow", b)]
        block = [b for b in py_rules if re.search(r"Action:\s*Block", b)]
        if block:
            say(BAD, "Windows Firewall has a BLOCK rule for Python. The ESP32 cannot reach the server.\n"
                     "       Fix: Windows Security > Firewall > Allow an app > tick Python (Private + Public),\n"
                     "       or run as admin:  netsh advfirewall firewall add rule name=PestPulse dir=in action=allow protocol=TCP localport=%d" % port)
        elif allow:
            say(OK, "Windows Firewall allows Python.")
        else:
            say(WARN, "No firewall rule for Python found. If the ESP32 shows HTTP -1, run as admin:\n"
                      "       netsh advfirewall firewall add rule name=PestPulse dir=in action=allow protocol=TCP localport=%d" % port)
    except Exception:
        pass

    # 4. optional test upload
    if "--test-upload" in sys.argv and devs is not None:
        jpg = bytes.fromhex("ffd8ffe000104a46494600010100000100010000ffdb004300080606070605080707070909080a0c140d0c0b0b0c1912130f141d1a1f1e1d1a1c1c20242e2720222c231c1c2837292c30313434341f27393d38323c2e333432ffc0000b080010001001011100ffc4001f0000010501010101010100000000000000000102030405060708090a0bffc400b5100002010303020403050504040000017d01020300041105122131410613516107227114328191a1082342b1c11552d1f02433627282090a161718191a25262728292a3435363738393a434445464748494a535455565758595a636465666768696a737475767778797a838485868788898a92939495969798999aa2a3a4a5a6a7a8a9aab2b3b4b5b6b7b8b9bac2c3c4c5c6c7c8c9cad2d3d4d5d6d7d8d9dae1e2e3e4e5e6e7e8e9eaf1f2f3f4f5f6f7f8f9faffda0008010100003f00fbfcffd9")
        req = urllib.request.Request(base + "/api/v1/ingest?node=test_trap&temp=28.5&hum=70&battery=90",
                                     data=jpg, method="POST",
                                     headers={"X-Device-Key": key, "Content-Type": "image/jpeg"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                say(OK, f"Test upload accepted (HTTP {r.status}). 'test_trap' should now show in My traps.")
        except Exception as e:
            say(BAD, f"Test upload failed: {e}")

    # 5. database contents
    print("\n--- Database ---")
    if not os.path.exists(db_path):
        say(WARN, "No database yet (server never started from this folder).")
    else:
        con = sqlite3.connect(db_path)
        con.row_factory = sqlite3.Row
        now = time.time()
        rows = con.execute("SELECT node, name, field_id, last_seen, interval_s FROM devices ORDER BY last_seen DESC").fetchall()
        if not rows:
            say(BAD, "No trap has EVER uploaded to this server. The problem is between the ESP32 and the laptop:\n"
                     "       check Serial Monitor for 'Cloud HTTP ...', the CLOUD_URL above, and the firewall.")
        for d in rows:
            age = f"{int(now - d['last_seen'])} s ago" if d["last_seen"] else "never"
            say(OK, f"Trap {d['node']} ({d['name']}) on field {d['field_id']} - last upload {age}, interval {d['interval_s']} s")
        for r in con.execute("SELECT ts, node, field_id, temp, hum, image FROM readings ORDER BY ts DESC LIMIT 5"):
            t = "no temp (DHT read failed)" if r["temp"] is None else f"{r['temp']} C / {r['hum']} %"
            print(f"     reading {time.strftime('%H:%M:%S', time.localtime(r['ts']))}  {r['node']}  field={r['field_id']}  {t}  photo={'yes' if r['image'] else 'no'}")
        fields = con.execute("SELECT field_id, name, farmer_id FROM fields WHERE is_active=1").fetchall()
        print("     fields: " + "; ".join(f"{f['field_id']}={f['name']} (farmer {f['farmer_id']})" for f in fields))
    print("\nCopy everything above and send it back if the trap still does not show.\n")


if __name__ == "__main__":
    main()
