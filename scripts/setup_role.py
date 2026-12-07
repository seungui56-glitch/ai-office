"""설치할 때 묻는 질문: 이 PC가 본체인지, 본체에 명령만 보내는 보조 기기인지."""
from __future__ import annotations

import os
import socket
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from fairy import config, remote  # noqa: E402


def ask(q: str) -> str:
    try:
        return input(q).strip()
    except EOFError:
        return ""


def lan_ip() -> str:
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1)); return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"


def show_main():
    s = config.settings()
    print("\n  이 PC가 본체입니다. 다른 PC에 설치할 때 아래 두 가지를 넣으십시오.")
    print(f"    본체 주소 (같은 와이파이): http://{lan_ip()}:{s['link_port']}")
    if s["remote_id"]:
        print(f"    밖에서 연결할 때는 주소 대신 연동 아이디: {s['remote_id']}")
    print(f"    접속 키: {config.access_key()}\n")


def main():
    s = config.settings()
    saved = "role" in config.load_json("settings.json", {})
    if saved:
        now = "보조 기기 (본체: " + s["main_url"] + ")" if s["role"] == "satellite" else "본체"
        if ask(f"\n  이 PC는 지금 '{now}'로 설정되어 있습니다. 바꾸시겠습니까? (y/N) ").lower() != "y":
            if s["role"] != "satellite":
                show_main()
            return
    print("\n  이 PC를 어떻게 쓰시겠습니까?")
    print("    1) 본체 — Fairy가 실제로 일하는 PC (노트북). 일정·오피스·앱 조종이 모두 여기서 실행됩니다")
    print("    2) 보조 기기 — 여기서 말하면 본체로 보내 본체에서 실행합니다 (Claude 로그인 필요 없음)")
    if ask("  번호를 고르십시오 (1/2, 기본 1): ") != "2":
        config.update_settings({"role": "main"}); show_main(); return
    print("\n  본체 Fairy의 설정 → '기기 연결'에 나오는 정보를 넣으십시오.")
    while True:
        url = ask("  본체 주소 (예: http://192.168.0.12:8765) 또는 연동 아이디: ")
        key = ask("  접속 키: ")
        if not url:
            print("  주소를 넣지 않아 본체로 설치합니다. 나중에 설정에서 바꿀 수 있습니다.")
            config.update_settings({"role": "main"}); return
        if "://" not in url and not url.replace(".", "").replace(":", "").isalpha() and ":" in url:
            url = "http://" + url                                   # 192.168.0.12:8765 처럼 적은 경우
        config.update_settings({"role": "satellite", "main_url": url, "main_key": key})
        print("  본체에 연결해 보는 중…")
        try:
            remote.call("/api/state", timeout=15)
            print(f"  연결 성공 ({remote.base(True)}). 이 PC는 보조 기기로 설치됩니다.")
            return
        except RuntimeError as e:
            print(f"  연결 실패: {e}")
            if ask("  다시 입력하시겠습니까? (Y/n) ").lower() == "n":
                print("  보조 기기로 저장해 두었습니다. 본체를 켠 뒤 Fairy 설정 → '연결 확인'으로 다시 확인하실 수 있습니다.")
                return


if __name__ == "__main__":
    main()
