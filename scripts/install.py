"""Copy reviewed extension and optional skills without replacing another installation."""
import argparse, filecmp, os, shutil, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
MCP = ROOT / 'mcp/revit-mcp-server'

def deploy(root, profile=None):
    groups = [(root/'HouseRevitBridge.extension', ROOT/'revit/HouseRevitBridge.extension', ['*.py','extension.json']), (root/'revit-mcp-python.extension', MCP, ['startup.py','extension.json','revit_mcp/**/*.py'])]
    if profile:
        if not profile.is_dir(): raise SystemExit('Create the dedicated profile first; supply its actual home.')
        for s in (ROOT/'agents/revit-engineer/skills').iterdir():
            groups.append((profile/'skills/devops'/s.name, s, ['SKILL.md','scripts/*.py','references/*.md']))
    plans = []
    for target, source, patterns in groups:
        files = {p.relative_to(source):p for pat in patterns for p in source.glob(pat) if p.is_file()}
        if target.exists():
            actual = {p.relative_to(target) for p in target.rglob('*') if p.is_file() and '__pycache__' not in p.parts and p.suffix != '.pyc'}
            if actual != set(files) or not all(filecmp.cmp(target/k,v,shallow=False) for k,v in files.items()):
                raise SystemExit(f'Existing installation differs: {target}. Back it up outside the extension/skills search path before retrying.')
        plans.append((target,files))
    for target,files in plans:
        if target.exists(): continue
        for rel,source in files.items():
            dest = target/rel; dest.parent.mkdir(exist_ok=True,parents=True); shutil.copyfile(source,dest)
    print('Extension and requested skill files installed or already identical.')
if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__); parser.add_argument('--profile-home',type=Path); args=parser.parse_args()
    deploy(Path(os.environ['APPDATA'])/'pyRevit/Extensions',args.profile_home)
