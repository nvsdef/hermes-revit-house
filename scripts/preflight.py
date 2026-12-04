"""Read-only route checks. Run with exactly one Revit instance and a blank project open."""
import json, sys
from urllib.request import urlopen

def check():
    tests = [('/house-revit/house/app_status', lambda d: d.get('ok') and d.get('bridge')=='HouseRevitBridge' and d.get('state')=='document_open'),('/revit_mcp/status/',lambda d: d.get('status')=='active' and d.get('failed_modules')==[])]
    failed=False
    for path,ok in tests:
        try:
            with urlopen('http://127.0.0.1:48884'+path,timeout=12) as response: data=json.load(response)
            if not ok(data): raise ValueError('unexpected state or registration failures; open a blank project and inspect pyRevit output')
            print('PASS',path)
        except Exception as e: print('FAIL',path,str(e)); failed=True
    return int(failed)
if __name__=='__main__':sys.exit(check())
