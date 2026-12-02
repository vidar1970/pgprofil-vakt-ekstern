# -*- coding: utf-8 -*-
"""PGProfilVakt-ekstern: liten ekstern oppetidssjekk (Render cron, Frankfurt).

Bare lesende GET-forespørsler. Aldri innlogging, aldri POST.
Hver kjøring skriver ett resultat per sjekk til tabellen ekstern_helsesjekk i Neon.
DATABASE_URL leses fra miljøvariabel og skrives aldri ut.
"""
import html
import json
import os
import sys
import time
import urllib.error
import urllib.request
import uuid

UA = "PGProfilVakt-ekstern/1.0"
TIMEOUT = 20
RETRY_WAIT = 30
MAX_BODY = 2_000_000

ASSIST = "https://pgprofil-assistent-test.onrender.com"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def get(url, follow=True):
    """Returnerer dict med status, ms, body (tekst), location, feil."""
    handlers = [] if follow else [NoRedirect()]
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, method="GET", headers={
        "User-Agent": UA, "Accept": "*/*", "Accept-Language": "nb-NO,nb;q=0.9"})
    t0 = time.monotonic()
    out = {"status": 0, "location": "", "body": "", "size": 0, "feil": None}
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            raw = r.read(MAX_BODY)
            out["status"] = r.status
            out["location"] = r.headers.get("Location", "") or ""
            out["ctype"] = r.headers.get("Content-Type", "") or ""
            out["size"] = len(raw)
            out["body"] = raw.decode("utf-8", "replace")
    except urllib.error.HTTPError as e:
        out["status"] = e.code
        out["location"] = e.headers.get("Location", "") or ""
        try:
            raw = e.read(MAX_BODY)
            out["size"] = len(raw)
            out["body"] = raw.decode("utf-8", "replace")
        except Exception:
            pass
    except Exception as e:  # timeout, TLS, DNS
        out["feil"] = "%s: %s" % (type(e).__name__, str(e)[:150])
    out["ms"] = int((time.monotonic() - t0) * 1000)
    return out


def har_logg_pa(body):
    t = html.unescape(body or "").lower()
    return "logg på" in t or "logg pa" in t


def c_forside():
    r = get("https://www.pgprofil.no/")
    ok = r["status"] == 200 and r["size"] > 2000
    return ok, r, "forventet 200"


def c_webshop_rot():
    r = get("https://www.pgprofilwebshop.no/", follow=False)
    if r["status"] in (301, 302, 303, 307, 308):
        ok = "locked_index" in r["location"]
    else:
        ok = r["status"] == 200 and har_logg_pa(r["body"])
    return ok, r, "forventet 302 til /locked_index eller 200 med Logg på"


def c_locked_index():
    r = get("https://www.pgprofilwebshop.no/locked_index")
    ok = r["status"] == 200 and har_logg_pa(r["body"])
    return ok, r, "forventet 200 med Logg på"


def c_assistent_helse():
    r = get(ASSIST + "/helse")
    ok = False
    if r["status"] == 200:
        try:
            ok = json.loads(r["body"]).get("ok") is True
        except Exception:
            ok = False
    return ok, r, "forventet 200 og ok:true"


def c_assistent_widget():
    r = get(ASSIST + "/widget.js")
    ok = r["status"] == 200 and r["size"] > 500 and "#pgai-knapp" in r["body"]
    return ok, r, "forventet 200, JavaScript, #pgai-knapp"


CHECKS = [
    ("forside", "https://www.pgprofil.no/", c_forside),
    ("webshop-rot", "https://www.pgprofilwebshop.no/", c_webshop_rot),
    ("webshop-login", "https://www.pgprofilwebshop.no/locked_index", c_locked_index),
    ("assistent-helse", ASSIST + "/helse", c_assistent_helse),
    ("assistent-widget", ASSIST + "/widget.js", c_assistent_widget),
]


def run_check(fn):
    ok, r, note = fn()
    forsok = 1
    if not ok:
        time.sleep(RETRY_WAIT)
        ok, r, note = fn()
        forsok = 2
    return ok, r, note, forsok


def main():
    run_id = uuid.uuid4().hex[:12]
    rows = []
    for cid, url, fn in CHECKS:
        ok, r, note, forsok = run_check(fn)
        detalj = r["feil"] or ("%s%s" % (
            "" if ok else note + "; ",
            ("-> " + r["location"][:120]) if r.get("location") else "")).strip("; ")
        rows.append((run_id, cid, url, bool(ok), int(r["status"]), int(r["ms"]), forsok, detalj[:300]))
        print("%s %s status=%s ms=%s forsok=%s" % ("OK " if ok else "FEIL", cid, r["status"], r["ms"], forsok), flush=True)

    import psycopg
    dsn = os.environ["DATABASE_URL"]
    with psycopg.connect(dsn, connect_timeout=15, prepare_threshold=None) as con:
        with con.cursor() as cur:
            cur.executemany(
                "insert into ekstern_helsesjekk (run_id, sjekk, url, ok, status, ms, forsok, detalj) "
                "values (%s,%s,%s,%s,%s,%s,%s,%s)", rows)
            cur.execute("delete from ekstern_helsesjekk where tidspunkt < now() - interval '30 days'")
        con.commit()
    print("skrev %d rader, run_id=%s" % (len(rows), run_id))
    # Selv om en side er nede er kjøringen vellykket: resultatet er lagret. Feil i DB gir exit != 0.
    return 0


if __name__ == "__main__":
    sys.exit(main())
