"""Pass only if a PR does nothing except add or refresh azuredeploy.json files that exactly match a fresh Bicep build."""
import json, os, re, stat, subprocess, sys, tempfile, urllib.request

SOURCE = {"azuredeploy.json": "main.bicep", "prereq.azuredeploy.json": "prereq.main.bicep"}

def git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")

def bicep(version):
    path = os.path.join(tempfile.gettempdir(), f"bicep-{version}")
    if not os.path.exists(path):
        urllib.request.urlretrieve(f"https://github.com/Azure/bicep/releases/download/v{version}/bicep-linux-x64", path)
        os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)
    return path

changed = git("diff", "--name-only", "HEAD^1", "HEAD").stdout.split("\n")
problems, checked = [], 0
for path in filter(None, changed):
    folder, name = os.path.split(path)
    if name == "metadata.json":
        before = git("show", f"HEAD^1:{path}")
        if before.returncode or json.loads(before.stdout) != json.load(open(path, encoding="utf-8-sig")):
            problems.append(f"{path}: metadata changed, so a person should look")
        continue
    if name not in SOURCE:
        problems.append(f"{path}: not a generated file, so a person should look")
        continue
    committed = json.load(open(path, encoding="utf-8-sig"))
    stamp = ((committed.get("metadata") or {}).get("_generator") or {}).get("version", "")
    version = re.match(r"\d+\.\d+\.\d+", stamp)
    if not version:
        problems.append(f"{path}: no Bicep version stamp")
        continue
    built = os.path.join(tempfile.gettempdir(), "built.json")
    run = subprocess.run([bicep(version.group()), "build", os.path.join(folder, SOURCE[name]), "--outfile", built], capture_output=True, text=True)
    if run.returncode:
        problems.append(f"{path}: Bicep doesn't build\n{run.stderr}")
    elif json.load(open(built, encoding="utf-8")) != committed:
        problems.append(f"{path}: doesn't match a fresh build of {SOURCE[name]}")
    else:
        checked += 1
        print(f"OK  {path} matches Bicep {version.group()}")

if problems or not checked:
    print("\n".join("FAIL  " + p for p in problems) or "FAIL  no generated files in this PR")
    sys.exit(1)
