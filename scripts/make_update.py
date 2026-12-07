"""update.json 만들기: 저장소 루트에서 실행하면 배포할 파일 목록과 해시를 적는다. (자동 업데이트용)"""
import hashlib, json, re, subprocess, sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
# 예전 버전의 자동 업데이트가 받아 주는 경로만 싣는다 (fairy/updater.py 의 OK_PATH 와 같아야 한다). 그 밖의 파일(android 소스 등)은 PC에 필요 없다
OK = re.compile(r"(run\.py|requirements\.txt|README\.md|[\w.-]+\.(bat|vbs|sh|ico)|(fairy|web|scripts)/[\w.-]+(/[\w.-]+)*)")
ver = re.search(r'__version__ = "([\d.]+)"', (root / "fairy" / "__init__.py").read_text(encoding="utf-8")).group(1)
# 아직 커밋하지 않은 새 파일도 넣는다 (빠지면 새 버전이 그 파일을 찾지 못해 켜지지 않는다). .gitignore 에 걸린 것만 뺀다
names = subprocess.run(["git", "ls-files", "--cached", "--others", "--exclude-standard"], cwd=root, capture_output=True, text=True).stdout.split("\n")
names = [n for n in names if n and (root / n).is_file()]
files = [{"p": n, "h": hashlib.sha256((root / n).read_bytes()).hexdigest(), "n": (root / n).stat().st_size}
         for n in sorted(names) if n and not n.startswith(("tests/", ".")) and n != "update.json" and OK.fullmatch(n)]
(root / "update.json").write_text(json.dumps({"version": ver, "files": files}, indent=1), encoding="utf-8")
# 마지막 확인: 프로그램 코드(fairy/*.py)와 화면(web/)이 하나도 빠지지 않았는지
listed = {f["p"] for f in files}
ignored = set(subprocess.run(["git", "ls-files", "--others", "--ignored", "--exclude-standard"], cwd=root, capture_output=True, text=True).stdout.split("\n"))
missing = [str(f.relative_to(root)).replace("\\", "/") for d in ("fairy", "web") for f in (root / d).rglob("*")
           if f.is_file() and "__pycache__" not in f.parts and str(f.relative_to(root)).replace("\\", "/") not in listed
           and str(f.relative_to(root)).replace("\\", "/") not in ignored]
if missing:
    sys.exit("update.json 에 빠진 파일: " + ", ".join(missing))
print(f"update.json: v{ver}, {len(files)} files")
