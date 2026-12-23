#!/usr/bin/env python3
"""persona-panelist 전용 훅.

PreToolUse: 리뷰어가 볼 수 있는 곳을 허용 목록으로 묶는다.
  1. 페르소나 파일 한 장  (.../persona-review-runs/<회차>/cast/<id>.md 또는 <스킬>/personas/<id>.md)
  2. 이번 리뷰의 자료     (.../persona-review-runs/<회차>/brief/ 아래)
  3. 너무 커서 파일로 옮겨진 자기 도구 결과 (이번 세션의 tool-results/)
다른 리뷰, 지난 회차, 진행자 메모, 대화 기록, 홈 폴더의 나머지는 모두 여기서 걸린다.
허용이면 exit 0, 거부면 이유를 stderr에 쓰고 exit 2.
스크립트가 죽어도 막히도록 에이전트 정의에서 onFailure: block을 함께 쓴다.

SubagentStop: 리뷰어의 마지막 메시지를 회차의 private/reviews/<id>.md에 그대로 남긴다.
"""
import datetime
import json
import os
import re
import sys
import urllib.parse

SKILL = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
RUN = re.compile(r"^(?P<run>.*?/persona-review-runs/[^/]+)(?P<rest>/.*)?$")

CAST = re.compile(r"[^\s\"'`]*/persona-review-runs/[^/\s]+/cast/[0-9a-z-]+\.md")

# 하네스가 스스로 쓰는 도구. 파일을 읽지 않는다.
INTERNAL = {"ToolSearch", "StructuredOutput", "SubagentHandback"}
BROWSER = re.compile(r"^mcp__.*(chrome|browser|playwright|puppeteer|devtools)", re.I)
# 사람이 화면에서 할 수 없거나 리뷰에 필요 없는 조작: 코드 실행, 파일 올리기, 설치, 저장된 단축 작업.
# 여러 조작을 한 번에 부르는 batch는 그 안을 하나씩 검사할 수 없어 함께 막는다.
BROWSER_NO = re.compile(r"(evaluate|javascript|run_code|upload|install|shortcut|batch)", re.I)

HELP = ("이 리뷰어는 자기 페르소나 파일과 brief 폴더만 볼 수 있습니다. "
        "우회하지 말고, 자료가 모자라면 리뷰의 '못 본 것'에 적으세요.")


def norm(path):
    return path.replace("\\", "/")


def resolve(path, cwd):
    """~ 와 상대 경로, 심볼릭 링크, .. 를 모두 푼 실제 경로."""
    path = os.path.expanduser(path)
    if not os.path.isabs(path):
        path = os.path.join(cwd, path)
    return norm(os.path.realpath(path))


def run_of(path):
    """경로가 회차 폴더 안이면 (회차 폴더, 그 아래 경로)."""
    m = RUN.match(path)
    return (m["run"], m["rest"] or "") if m else (None, "")


def in_brief(path):
    run, rest = run_of(path)
    return bool(run) and (rest == "/brief" or rest.startswith("/brief/"))


def is_persona(path):
    if re.fullmatch(r"/cast/[^/]+\.md", run_of(path)[1]):
        return True
    folder, name = os.path.split(path)
    return (os.path.normcase(folder) == os.path.normcase(os.path.join(SKILL, "personas"))
            and name.endswith(".md") and name != "INDEX.md")


def is_own_output(path, session):
    return bool(session) and bool(
        re.search(rf"/projects/[^/]+/{re.escape(session)}/tool-results/[^/]+$", path))


def strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from strings(v)


def check(tool, args, cwd, session=""):
    """(허용 여부, 이유, 살펴본 경로)"""
    if tool in INTERNAL:
        return True, "", ""

    if tool == "Read":
        path = resolve(args.get("file_path") or "", cwd)
        if in_brief(path) or is_persona(path) or is_own_output(path, session):
            return True, "", path
        return False, f"읽을 수 없는 위치입니다: {path}", path

    if tool in ("Grep", "Glob"):
        base = args.get("path") or ""
        pattern = args.get("pattern") or "" if tool == "Glob" else ""
        if ".." in pattern:
            return False, "검색 패턴에 '..'은 쓸 수 없습니다.", ""
        if pattern and (os.path.isabs(pattern) or pattern.startswith("~")):
            base = re.split(r"[*?\[{]", pattern, maxsplit=1)[0]
            if base != pattern:
                base = base[: norm(base).rfind("/") + 1]
        if not base:
            return False, "path에 brief 폴더의 절대 경로를 적어야 검색할 수 있습니다.", ""
        path = resolve(base, cwd)
        if in_brief(path):
            return True, "", path
        return False, f"검색할 수 없는 위치입니다: {path}", path

    if BROWSER.match(tool):
        name = tool.rsplit("__", 1)[-1]
        # preview_start는 url을 주면 탭을 열고, 안 주면 개발 서버를 띄운다
        if BROWSER_NO.search(name) or (name == "preview_start" and not args.get("url")):
            return False, f"{tool}: 사람이 화면에서 할 수 있는 조작만 쓸 수 있습니다.", ""
        for text in strings(args):
            found = [m[1] for m in re.finditer(r"file:[/\\]*([^\s\"'<>]*)", text, re.I)]
            # navigate는 file: 없이 적은 경로도 연다
            if name in ("navigate", "preview_start") and re.match(r"\s*([A-Za-z]:[\\/]|[\\/~.])", text):
                found.append(text.strip())
            for target in found:
                target = urllib.parse.unquote(target)
                if not re.match(r"[A-Za-z]:|[\\/~.]", target):
                    target = "/" + target
                path = resolve(target, cwd)
                if not in_brief(path):
                    return False, f"브라우저로 열 수 없는 파일입니다: {path}", path
        return True, "", ""

    return False, f"{tool}은(는) 리뷰어가 쓸 수 없는 도구입니다.", ""


def log(data, tool, ok, path):
    """훅이 실제로 걸렸는지 진행자가 나중에 확인할 수 있게 회차 폴더에 한 줄 남긴다."""
    run, rest = run_of(path) if path else (None, "")
    folder = os.path.join(run, "private") if run else ""
    if not folder or not os.path.isdir(folder):
        return
    line = "\t".join([datetime.datetime.now().isoformat(timespec="seconds"),
                      str(data.get("agent_id") or "-"), "allow" if ok else "DENY", tool, rest])
    try:
        with open(os.path.join(folder, "guard.log"), "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except OSError:
        pass


def keep(data):
    """리뷰를 원문 그대로 저장한다. 나중에 더 물어본 답은 <id>-2.md처럼 따로 남긴다."""
    prompt, report = "", ""
    try:
        with open(data.get("agent_transcript_path") or "", encoding="utf-8") as f:
            for line in f:
                message = json.loads(line).get("message") or {}
                content = message.get("content") or ""
                blocks = [b for b in content if isinstance(b, dict)] if isinstance(content, list) else []
                if message.get("role") == "user" and not any(b.get("type") == "tool_result" for b in blocks):
                    prompt = prompt or "\n".join(strings(content))
                    report = ""        # 새 질문을 받았으면 앞에서 낸 답은 이미 저장했다
                for b in blocks:
                    # 데스크톱 앱에서는 마지막 메시지 대신 이 도구로 리뷰를 돌려준다
                    if b.get("type") == "tool_use" and b.get("name") == "SubagentHandback":
                        report = (b.get("input") or {}).get("message") or report
    except (OSError, ValueError):
        return
    text = (report or data.get("last_assistant_message") or "").strip()
    m = CAST.search(norm(prompt))
    if not m or not text:
        return
    cast = resolve(m[0], data.get("cwd") or os.getcwd())
    folder = os.path.join(run_of(cast)[0] or "", "private", "reviews")
    if not os.path.isdir(folder):
        return
    name, n = os.path.basename(cast)[:-3], 1
    while True:
        path = os.path.join(folder, name + (f"-{n}" if n > 1 else "") + ".md")
        try:
            with open(path, "x", encoding="utf-8") as f:
                f.write(text + "\n")
            return
        except FileExistsError:
            n += 1


def main():
    data = json.load(sys.stdin)
    if data.get("hook_event_name") in ("SubagentStop", "Stop"):
        keep(data)
        return 0
    tool = data.get("tool_name") or ""
    args = data.get("tool_input") or {}
    ok, why, path = check(tool, args, data.get("cwd") or os.getcwd(), data.get("session_id"))
    log(data, tool, ok, path)
    if ok:
        return 0
    print(f"{why} {HELP}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    if hasattr(sys.stderr, "reconfigure"):
        sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())
