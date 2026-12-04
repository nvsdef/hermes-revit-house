"""Rebuild the reference final state in this checkout's outputs folder."""
from pathlib import Path
import argparse, subprocess, sys
ROOT=Path(__file__).resolve().parents[1]
HOUSE=ROOT/'agents/revit-engineer/skills/two-bedroom-house-revit/scripts/house.py'
STEPS=[['build'],['custom','trees count=10'],['custom','walls color=forest_green','shutters','fence'],['custom','garage','fence style=privacy'],['custom','solar_panels count=8','pool'],['custom','house_style style=modern','walls color=forest_green','mailbox'],['custom','fence style=privacy']]
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--replace-demo',action='store_true');args=parser.parse_args()
    if (ROOT/'outputs').exists() and any((ROOT/'outputs').iterdir()) and not args.replace_demo:sys.exit('outputs is not empty; archive it or pass --replace-demo to replace this demo.')
    for step in STEPS: subprocess.run([sys.executable,str(HOUSE),*step],cwd=ROOT,check=True)
    for name in ['Two_Bedroom_House_Revit_BIM.rvt','Two_Bedroom_House_Drawings.pdf']:
        if not (ROOT/'outputs'/name).stat().st_size:sys.exit('Empty deliverable: '+name)
    print('Replay complete: RVT and PDF present.')
