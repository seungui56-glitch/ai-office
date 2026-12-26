"""``ultron fairy`` -- move Fairy into Ultron, and choose Claude or the local model."""

from __future__ import annotations

import getpass
import os

import click

from ultron import fairy, first_run


@click.group()
def fairy_group() -> None:
    """Fairy inside Ultron: import Fairy's data, choose the brain."""


def _ask_brain(keys: dict[str, str]) -> dict[str, str]:
    click.echo("")
    click.echo(f"지금 두뇌: {fairy.current_brain(keys)}")
    click.echo("어느 두뇌로 생각할까요?")
    click.echo("  1) Claude (유료 API 키 필요, 한국어와 복잡한 일에 강함)")
    click.echo(f"  2) 울트론 로컬 모델 ({fairy.LOCAL_MODEL}, 무료, 인터넷 없이, 가벼운 대화용)")
    pick = click.prompt("번호", type=click.Choice(["1", "2"]), default="2", show_choices=False)
    if pick == "2":
        return fairy.brain_keys("local")
    click.echo("Claude 모델:")
    for i, m in enumerate(fairy.CLAUDE_MODELS, 1):
        click.echo(f"  {i}) {m}")
    m = click.prompt("번호", type=click.Choice(["1", "2", "3"]), default="2", show_choices=False)
    model = fairy.CLAUDE_MODELS[int(m) - 1]
    have = keys.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_API_KEY", "")
    key = ""
    if have:
        click.echo(f"저장된 Claude API 키를 씁니다 ({first_run.mask(have)}).")
    else:
        click.echo("Claude API 키(sk-ant-...)를 붙여 넣어 주십시오. 화면에 보이지 않고, 이 PC에만 저장됩니다.")
        click.echo("키는 https://console.anthropic.com 에서 만듭니다. 비우면 키 없이 저장합니다(로컬 모델이 대신 답함).")
        key = getpass.getpass("키: ").strip()
    return fairy.brain_keys("claude", model, key)


def _save_brain(choice: dict[str, str]) -> None:
    keys = first_run.read_keys()
    keys.update(choice)
    path = first_run.write_keys(keys)
    click.echo(f"저장했습니다: {path}")
    click.echo(f"두뇌: {fairy.current_brain(keys)}. 울트론을 껐다 켜면 적용됩니다.")


@fairy_group.command("brain")
@click.option("--claude", "pick", flag_value="claude", help="Claude로 정하기 (묻지 않음)")
@click.option("--local", "pick", flag_value="local", help="울트론 로컬 모델로 정하기 (묻지 않음)")
@click.option("--model", default="", help="Claude 모델 (기본 claude-sonnet-5-5)")
def brain(pick: str | None, model: str) -> None:
    """Claude를 쓸지, 울트론 로컬 모델을 쓸지 정합니다."""
    keys = first_run.read_keys()
    if pick == "local":
        _save_brain(fairy.brain_keys("local"))
    elif pick == "claude":
        _save_brain(fairy.brain_keys("claude", model))
    else:
        _save_brain(_ask_brain(keys))


@fairy_group.command("import")
@click.option("--vault", default=None, help="Fairy 볼트 폴더 (기본 ~/FairyVault)")
@click.option("--knowledge", default=None, help="Fairy 지식 폴더 (기본 ~/FairyKnowledge)")
@click.option("--office", default=None, help="Fairy 오피스 폴더 (기본 ~/FairyOffice)")
@click.option("--no-brain-question", is_flag=True, help="두뇌 선택 질문을 건너뜁니다")
def import_cmd(vault: str | None, knowledge: str | None, office: str | None, no_brain_question: bool) -> None:
    """Fairy의 성격, 기억, 노트, 분석, 오피스 기록, 등록 프로그램을 울트론으로 옮깁니다."""
    p = fairy.locate(vault, knowledge, office)
    click.echo(f"Fairy 볼트: {p.vault}{'' if p.vault.is_dir() else ' (없음)'}")
    click.echo(f"Fairy 지식: {p.knowledge}{'' if p.knowledge.is_dir() else ' (없음)'}")
    click.echo(f"Fairy 오피스: {p.office}{'' if p.office.is_dir() else ' (없음)'}")
    if not p.found():
        raise click.ClickException("Fairy 폴더를 찾지 못했습니다. --vault 로 위치를 알려 주십시오.")
    rep = fairy.run_import(p)
    click.echo(f"성격: {rep.persona}")
    click.echo(f"기억으로 옮긴 사실: {rep.facts}개")
    click.echo(f"알림으로 옮긴 일정과 할 일: {rep.reminders}개")
    click.echo("등록 프로그램 바로가기: " + (", ".join(rep.shortcuts) if rep.shortcuts else "없음"))
    for f in rep.records:
        click.echo(f"기록: {f}")
    click.echo(f"울트론이 찾아볼 수 있는 노트: {rep.notes}개 (원본은 그대로 둡니다)")
    for s in rep.skipped:
        click.echo(f"건너뜀: {s}")
    keys = first_run.read_keys()
    keys.setdefault("ULTRON_CALL_ME", fairy.build_persona(p)["title"])
    tg = fairy.telegram_link(p, keys)
    if tg:
        click.echo(f"텔레그램: {tg}. Fairy 프로그램과 울트론이 같은 봇을 동시에 쓰면 메시지가 엇갈리니, 하나만 켜 두십시오.")
    first_run.write_keys(keys)
    if no_brain_question:
        if not keys.get("ULTRON_PERSONA"):
            _save_brain(fairy.brain_keys("local"))
        return
    _save_brain(_ask_brain(keys))


@fairy_group.command("status")
def status() -> None:
    """합병 상태와 지금 두뇌를 보여 줍니다."""
    keys = first_run.read_keys()
    p = fairy.locate()
    click.echo(f"성격: {keys.get('ULTRON_PERSONA') or '울트론 기본'}")
    click.echo(f"두뇌: {fairy.current_brain(keys)}")
    click.echo(f"성격 파일: {fairy.persona_dir()}{'' if fairy.persona_dir().is_dir() else ' (아직 없음)'}")
    click.echo(f"Fairy 노트 폴더: {', '.join(str(r) for r in fairy.note_roots(p)) or '없음'}")


@fairy_group.command("remote")
@click.option("--port", type=int, default=None, help="Fairy server port on this PC (found by itself).")
def fairy_remote(port: int | None) -> None:
    """메인 PC에서 실행: 서브 PC와 휴대폰 브라우저로 열 주소를 보여 줍니다."""
    import httpx

    from ultron import ultron_desktop

    port = port or ultron_desktop._api_port()
    _ensure_hud_build()
    try:
        r = httpx.get(f"http://127.0.0.1:{port}/v1/fairy/remote-link", timeout=20)
        r.raise_for_status()
        d = r.json()
    except Exception:
        raise click.ClickException(
            "Fairy가 켜져 있지 않습니다. 먼저 Start Fairy.cmd 로 켠 뒤 다시 실행하십시오."
        ) from None
    if not d.get("url"):
        raise click.ClickException(
            "Tailscale이 꺼져 있거나 로그인되지 않았습니다. 메인 PC와 서브 PC 모두 Tailscale을 켜십시오."
        )
    link = d.get("link") or {}
    if link.get("state") == "allow":
        click.echo(f"Tailscale이 허락을 요청합니다. 이 주소를 열어 허락한 뒤 다시 실행하십시오: {link.get('url')}")
        return
    if link.get("state") in ("taken", "manual"):
        click.echo("Tailscale serve 를 자동으로 켜지 못했습니다. 관리자 PowerShell 에서 한 번 실행하십시오:")
        click.echo(f"  tailscale serve --bg {port}")
    click.echo("서브 PC(또는 휴대폰) 브라우저에서 이 주소를 여십시오. 키가 들어 있으니 남에게 보내지 마십시오:")
    click.echo("")
    click.echo(f"  {d['url']}")
    click.echo("")
    click.echo("한 번 열면 그 브라우저가 기억합니다. 키를 바꾸려면 Fairy 설정 > Phone 에서 짝짓기를 끊었다 다시 하십시오.")


def _ensure_hud_build() -> None:
    """The sub PC opens the main PC's own Fairy screen, served by the Fairy server from
    src/ultron/server/static. Build it when it's missing or older than the screen's code."""
    import shutil
    import subprocess
    from pathlib import Path

    import ultron

    root = Path(ultron.__file__).resolve().parents[2]
    front, index = root / "frontend", Path(ultron.__file__).resolve().parent / "server" / "static" / "index.html"
    if not (front / "package.json").exists():
        return
    newest = max((f.stat().st_mtime for f in (front / "src").rglob("*") if f.is_file()), default=0)
    if index.exists() and index.stat().st_mtime >= newest:
        return
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    if not npm:
        raise click.ClickException("Node.js(npm)가 없습니다. install-fairy.ps1 을 다시 실행하십시오.")
    click.echo("서브 PC용 Fairy 화면을 만드는 중입니다 (1~2분, 처음과 업데이트 뒤에만)...")
    if not (front / "node_modules").is_dir():
        subprocess.run([npm, "ci"], cwd=front, check=True)
    subprocess.run([npm, "run", "build"], cwd=front, check=True)
    click.echo("다 만들었습니다. Fairy를 껐다 켜면 서브 PC에 새 화면이 나옵니다.")
