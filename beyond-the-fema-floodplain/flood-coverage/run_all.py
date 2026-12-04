"""Run the whole RQ1 Georgia analysis: python run_all.py"""
import runpy

for s in ["01_download_noaa.py", "02_prepare_floods.py", "03_fema_zones.py", "04_results.py"]:
    print(f"\n################ {s} ################", flush=True)
    runpy.run_path(s, run_name="__main__")
