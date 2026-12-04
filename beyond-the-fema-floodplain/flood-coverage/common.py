import time

import requests

UA = {"User-Agent": "Mozilla/5.0 (rq1-georgia-floods research script)"}


def log(msg=""):
    print(msg, flush=True)


def get(url, params=None, tries=4, timeout=120, **kw):
    last = None
    for k in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=timeout, **kw)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code}: {r.text[:150]}"
        except requests.RequestException as e:
            last = f"{e.__class__.__name__}: {e}"
        time.sleep(2 * (k + 1))
    raise RuntimeError(f"{url} failed after {tries} tries ({last})")


def download(url, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.stat().st_size > 0:
        return path
    log(f"  downloading {url}")
    r = get(url, stream=True, timeout=300)
    tmp = path.with_suffix(path.suffix + ".part")
    with open(tmp, "wb") as f:
        for chunk in r.iter_content(1 << 20):
            f.write(chunk)
    tmp.replace(path)
    return path
