"""git 격리 작업. 직원이 git 저장소 폴더에서 일할 때는 별도 worktree·브랜치에서 작업하고, 검토를 통과하면 병합한다.

ai-office의 worktree 흐름을 옮긴 것. 모드: merge(완료 시 병합) | branch(브랜치에 남김) | off(폴더에서 직접).
"""
from __future__ import annotations

import os
import subprocess

ID = ["-c", "user.name=Fairy Office", "-c", "user.email=fairy-office@localhost"]


def _git(cwd, *args, check=True):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if r.returncode != 0:
        if check:
            raise RuntimeError((r.stderr or r.stdout).strip().split("\n")[0][:200])
        return None
    return r.stdout.strip()


def prepare(job: dict, mode: str) -> str | None:
    """작업할 폴더를 돌려준다. 격리했다면 job['wt']에 기록한다. 폴더가 없으면 None."""
    folder = job.get("folder") or ""
    if not folder or not os.path.isdir(folder):
        return None
    wt = job.get("wt")
    if wt and os.path.isdir(wt["path"]):
        return os.path.join(wt["path"], wt["rel"])
    if mode == "off":
        return folder
    try:
        top = _git(folder, "rev-parse", "--show-toplevel", check=False)
        if not top or _git(top, "rev-parse", "--verify", "HEAD", check=False) is None:
            return folder                                        # git 저장소가 아니면 직접 작업
        top = os.path.realpath(top)
        rel = os.path.relpath(os.path.realpath(folder), top)
        path = os.path.join(top, ".fairy-worktrees", job["id"])
        branch = f"fairy/{job['id']}"
        common = _git(top, "rev-parse", "--git-common-dir")
        ex = os.path.join(common if os.path.isabs(common) else os.path.join(top, common), "info", "exclude")
        try:
            cur = open(ex, encoding="utf-8").read() if os.path.exists(ex) else ""
            if ".fairy-worktrees" not in cur:
                os.makedirs(os.path.dirname(ex), exist_ok=True)
                with open(ex, "a", encoding="utf-8") as f:
                    f.write("\n.fairy-worktrees/\n")
        except OSError:
            pass
        _git(top, "worktree", "prune", check=False)
        if _git(top, "rev-parse", "--verify", branch, check=False) is not None:
            _git(top, "worktree", "add", path, branch)
        else:
            _git(top, "worktree", "add", path, "-b", branch, "HEAD")
        job["wt"] = {"top": top, "path": path, "branch": branch, "rel": rel}
        return os.path.join(path, rel)
    except Exception as e:
        job["git_note"] = f"git 격리 실패 — 폴더에서 직접 작업: {e}"
        return folder


def cleanup(job: dict, keep_branch: bool = False) -> None:
    w = job.get("wt")
    if not w:
        return
    _git(w["top"], "worktree", "remove", w["path"], "--force", check=False)
    if not keep_branch:
        _git(w["top"], "branch", "-D", w["branch"], check=False)
    _git(w["top"], "worktree", "prune", check=False)
    job["wt"] = None


def finish(job: dict, mode: str) -> tuple[str, bool]:
    """완료 시: 변경을 커밋하고 원래 브랜치에 병합. (사람이 읽을 결과 문장, 충돌 여부)"""
    w = job.get("wt")
    if not w or not os.path.isdir(w["path"]):
        return "", False
    try:
        _git(w["path"], "add", "-A", "--", ".", ":(exclude,glob)**/.env*", ":(exclude,glob)**/*.pem", ":(exclude,glob)**/*.key", check=False)
        if _git(w["path"], "diff", "--cached", "--quiet", check=False) is None:
            _git(w["path"], *ID, "commit", "-m", f"Fairy 오피스: {job['title']}"[:120])
        stat = _git(w["top"], "diff", "--stat", f"HEAD...{w['branch']}", check=False) or ""
        if not stat:
            cleanup(job)
            return "변경된 파일이 없습니다.", False
        files = stat.split("\n")[-1].strip()
        if mode == "branch":
            cleanup(job, keep_branch=True)
            return f"변경 사항을 브랜치 {w['branch']}에 남겼습니다 ({files}).", False
        try:
            _git(w["top"], *ID, "merge", "--no-ff", w["branch"], "-m", f"Fairy 오피스 병합: {job['title']}"[:120])
            cleanup(job)
            return f"작업 내용을 병합했습니다 ({files}).", False
        except RuntimeError:
            conflicts = _git(w["top"], "diff", "--name-only", "--diff-filter=U", check=False) or ""
            _git(w["top"], "merge", "--abort", check=False)
            cleanup(job, keep_branch=True)
            return (f"자동 병합에 실패했습니다. 작업 내용은 브랜치 {w['branch']}에 그대로 있으니 직접 병합해 주십시오."
                    + (f" 충돌 파일: {', '.join(conflicts.split()[:8])}" if conflicts else "")), True
    except Exception as e:
        return f"git 정리 중 오류: {e}", False
