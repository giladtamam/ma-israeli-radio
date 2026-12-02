import sys, json, urllib.request, ssl, re, concurrent.futures as cf

ctx = ssl.create_default_context()


def probe(name, url):
    r = {"name": name, "url": url}
    try:
        req = urllib.request.Request(
            url, headers={"Icy-MetaData": "1", "User-Agent": "ma-israeli-radio-research/0.1"}
        )
        with urllib.request.urlopen(req, timeout=12, context=ctx) as resp:
            h = resp.headers
            r["final"] = resp.url[:100]
            r["ctype"] = h.get("Content-Type")
            mi = h.get("icy-metaint")
            r["icy_name"] = h.get("icy-name")
            r["metaint"] = mi
            if "mpegurl" in (r["ctype"] or "").lower() or resp.url.endswith(".m3u8"):
                r["hls"] = resp.read(600).decode(errors="replace").splitlines()[:4]
            elif mi:
                mi = int(mi)
                resp.read(mi)
                ln = resp.read(1)[0] * 16
                meta = resp.read(ln).decode("utf-8", errors="replace") if ln else ""
                if ln == 0:
                    # try one more block
                    resp.read(mi)
                    ln = resp.read(1)[0] * 16
                    meta = resp.read(ln).decode("utf-8", "replace") if ln else ""
                r["StreamTitle"] = (re.search(r"StreamTitle='(.*?)';", meta) or [None, meta[:80]])[
                    1
                ]
            else:
                resp.read(2048)
    except Exception as e:
        r["error"] = f"{type(e).__name__}: {str(e)[:80]}"
    return r


stations = [l.split("|", 1) for l in open(sys.argv[1]).read().strip().splitlines()]
with cf.ThreadPoolExecutor(10) as ex:
    for r in ex.map(lambda s: probe(s[0].strip(), s[1].strip()), stations):
        print(json.dumps(r, ensure_ascii=False))
