"""Step 1: download NOAA Storm Events files (2008-2025) and Census county boundaries."""
import re

import config as C
from common import download, get, log


def main():
    html = get(C.NCEI_URL).text
    names = re.findall(r'href="(StormEvents_details-ftp_v1\.0_d(\d{4})_c\d{8}\.csv\.gz)"', html)
    newest = {}
    for name, y in names:
        y = int(y)
        if C.YEAR_START <= y <= C.YEAR_END and (y not in newest or name > newest[y]):
            newest[y] = name
    missing = [y for y in range(C.YEAR_START, C.YEAR_END + 1) if y not in newest]
    if missing:
        log(f"WARNING: no NOAA file found for {missing}")
    for y in sorted(newest):
        download(C.NCEI_URL + newest[y], C.NOAA_DIR / newest[y])
    download(C.TIGER_COUNTY_URL, C.DATA / "boundary" / C.TIGER_COUNTY_URL.rsplit("/", 1)[-1])
    log(f"NOAA files: {len(newest)} years in {C.NOAA_DIR}")


if __name__ == "__main__":
    main()
