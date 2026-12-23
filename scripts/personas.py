#!/usr/bin/env python3
"""페르소나 목록과 리뷰 회차 폴더를 다루는 도구. 표준 라이브러리만 쓴다.

  personas.py check                       파일을 검사하고 연령대별 인원을 센다
  personas.py index                       검사한 뒤 INDEX.md를 다시 만든다
  personas.py pick [조건] [--random N]     조건에 맞는 사람을 찾거나 무작위로 뽑는다
  personas.py run <이름> --cast id,id      회차 폴더를 만들고 뽑힌 페르소나를 복사한다
  personas.py status <회차 폴더>           리뷰어마다 격리 훅이 걸렸는지, 리뷰가 남았는지 본다
  personas.py save <회차 폴더>             보고서와 리뷰를 오래 남을 곳에 복사한다
  personas.py install                     리뷰어 정의를 ~/.claude/agents에 등록한다 (처음 한 번)
"""
import argparse
import collections
import datetime
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile

SKILL = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
PERSONAS = os.path.join(SKILL, "personas")
INDEX = os.path.join(PERSONAS, "INDEX.md")
RUNS = "persona-review-runs"          # guard.py가 이 폴더 이름으로 회차를 알아본다
MAX_CAST = 8

KEYS = ["id", "name", "age", "gender", "job", "digital", "device", "screen", "fits", "tags"]
FITS = ["PR", "의견", "디자인", "앱"]
SCREENS = {"mobile", "tablet", "desktop"}
SECTIONS = ["어떤 사람인가", "앱을 쓰는 순간", "기기와 환경", "평소 쓰는 앱", "먼저 보는 것",
            "PR을 볼 때", "성향", "바로 그만두는 순간", "잘하는 것과 모르는 것", "말투"]


def load(path):
    """(머리말 dict, 본문). 머리말은 'key: value'와 'key: [a, b]'만 쓴다."""
    text = open(path, encoding="utf-8").read()
    m = re.match(r"---\n(.*?)\n---\n(.*)", text, re.S)
    if not m:
        raise ValueError("머리말(---)이 없습니다")
    meta = {}
    for line in m[1].splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            raise ValueError(f"머리말을 읽을 수 없습니다: {line}")
        value = value.strip()
        if value.startswith("[") and value.endswith("]"):
            value = [v.strip() for v in value[1:-1].split(",") if v.strip()]
        meta[key.strip()] = value
    return meta, m[2]


def problems(fname, meta, body):
    missing = [k for k in KEYS if not meta.get(k)]
    if missing:
        return [f"빠진 항목: {', '.join(missing)}"]
    out = []
    if meta["id"] != fname[:-3]:
        out.append(f"id와 파일 이름이 다릅니다: {meta['id']}")
    if not re.fullmatch(r"\d\d-[a-z0-9-]+", meta["id"]):
        out.append("id는 <나이>-<영문 별명>이어야 합니다")
    if not meta["age"].isdigit() or not meta["id"].startswith(meta["age"] + "-"):
        out.append("나이와 id 앞자리가 다릅니다")
    if meta["digital"] not in {"1", "2", "3", "4", "5"}:
        out.append("digital은 1~5입니다")
    if meta["screen"] not in SCREENS:
        out.append("screen은 mobile, tablet, desktop 중 하나입니다")
    if not isinstance(meta["fits"], list) or set(meta["fits"]) - set(FITS):
        out.append(f"fits는 {FITS} 안에서 고릅니다")
    if not isinstance(meta["tags"], list) or not 4 <= len(meta["tags"]) <= 8:
        out.append("tags는 4~8개입니다")
    want = [s for s in SECTIONS if s != "PR을 볼 때" or "PR" in meta["fits"]]
    have = re.findall(r"^## (.+)$", body, re.M)
    if have != want:
        out.append(f"본문 제목이 다릅니다. 있어야 할 것: {want}, 있는 것: {have}")
    if len(re.findall(r"^> ", body, re.M)) != 2:
        out.append("말투 예문은 두 개여야 합니다")
    for item in ("인내심", "돈", "개인정보", "새 앱", "잘하는 것", "모르는 것"):
        if f"- {item}:" not in body:
            out.append(f"'{item}' 항목이 없습니다")
    return out


def everyone():
    people, errors = [], []
    for fname in sorted(os.listdir(PERSONAS)):
        if not fname.endswith(".md") or fname == "INDEX.md":
            continue
        try:
            meta, body = load(os.path.join(PERSONAS, fname))
            errors += [f"{fname}: {p}" for p in problems(fname, meta, body)]
            people.append(meta)
        except (OSError, ValueError) as e:
            errors.append(f"{fname}: {e}")
    for name, n in collections.Counter(p.get("name") for p in people).items():
        if n > 1:
            errors.append(f"이름이 겹칩니다: {name}")
    people.sort(key=lambda p: (int(p.get("age") or 0), p.get("id", "")))
    return people, errors


def decade(p):
    return int(p["age"]) // 10 * 10


def row(p):
    fits = " ".join(f for f in FITS if f in p["fits"])
    return (f"| {p['id']} | {p['name']} {p['age']} {p['gender']}, {p['job']} | {p['digital']} "
            f"| {p['screen']}: {p['device']} | {fits} | {' '.join(p['tags'])} |")


def render(people):
    lines = ["# 페르소나 목록", "",
             f"모두 {len(people)}명. 고를 때는 이 파일만 읽고, 뽑힌 사람의 파일만 연다. "
             "`scripts/personas.py index`가 만드는 파일이라 손으로 고치지 않는다.",
             "숙련도: 1 옆에서 도와줘야 함, 2 쓰던 앱만, 3 새 앱도 혼자, 4 문제도 스스로 해결, 5 IT가 직업이거나 그 수준.", ""]
    for d in sorted({decade(p) for p in people}):
        group = [p for p in people if decade(p) == d]
        lines += [f"## {d}대 ({len(group)}명)", "",
                  "| id | 누구 | 숙련 | 화면: 기기 | 대상 | 태그 |", "|---|---|---|---|---|---|"]
        lines += [row(p) for p in group] + [""]
    return "\n".join(lines)


def summary(people):
    ages = collections.Counter(decade(p) for p in people)
    pr = collections.Counter(decade(p) for p in people if "PR" in p["fits"])
    print(f"모두 {len(people)}명")
    print("연령대   " + "  ".join(f"{d}대 {ages[d]}" for d in sorted(ages)))
    print("PR 가능  " + "  ".join(f"{d}대 {pr[d]}" for d in sorted(ages)) + f"  (합 {sum(pr.values())})")
    for label, key in (("숙련도", "digital"), ("화면", "screen"), ("성별", "gender")):
        c = collections.Counter(p[key] for p in people)
        print(f"{label}   " + "  ".join(f"{k} {c[k]}" for k in sorted(c)))
    print("대상     " + "  ".join(f"{f} {sum(f in p['fits'] for p in people)}" for f in FITS))


def cmd_check(args):
    people, errors = everyone()
    if not errors:
        summary(people)
        current = open(INDEX, encoding="utf-8").read() if os.path.exists(INDEX) else ""
        ids = re.findall(r"^\| (\d\d-[a-z0-9-]+) \|", current, re.M)
        if ids != [p["id"] for p in people]:
            errors.append("INDEX.md의 id가 페르소나 파일과 다릅니다. index를 다시 실행하세요")
        elif current != render(people):
            errors.append("INDEX.md 내용이 오래됐습니다. index를 다시 실행하세요")
        else:
            print(f"INDEX.md 일치 ({len(ids)}명)")
    for e in errors:
        print("문제:", e, file=sys.stderr)
    return 1 if errors else 0


def cmd_index(args):
    people, errors = everyone()
    if errors:
        for e in errors:
            print("문제:", e, file=sys.stderr)
        print("고칠 때까지 INDEX.md를 만들지 않습니다.", file=sys.stderr)
        return 1
    with open(INDEX, "w", encoding="utf-8") as f:
        f.write(render(people))
    summary(people)
    print(f"INDEX.md를 만들었습니다: {INDEX}")
    return 0


def split(value):
    return [v.strip() for v in (value or "").split(",") if v.strip()]


def cmd_pick(args):
    people, _ = everyone()
    ages = {int(re.sub(r"\D", "", a)) // 10 * 10 for a in split(args.age)}
    lo, _, hi = (args.digital or "1-5").partition("-")
    out = []
    for p in people:
        text = " ".join([p["id"], p["name"], p["job"], *p["tags"]])
        if (ages and decade(p) not in ages
                or args.gender and p["gender"] != args.gender
                or not int(lo) <= int(p["digital"]) <= int(hi or lo)
                or any(f not in p["fits"] for f in split(args.fits))
                or args.any and not any(w in text for w in split(args.any))
                or p["id"] in split(args.exclude)):
            continue
        out.append(p)
    if args.random:
        rng = random.Random(args.seed)
        out = sorted(rng.sample(out, min(args.random, len(out))), key=lambda p: int(p["age"]))
    for p in out:
        print(row(p))
    print(f"{len(out)}명", file=sys.stderr)
    return 0 if out else 1


def recent_commits():
    """지금 폴더가 git 저장소면 최근 커밋 제목. 저장소가 아니거나 git이 없으면 None."""
    try:
        r = subprocess.run(["git", "log", "-5", "--format=%s"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        if r.returncode == 0:
            return r.stdout.splitlines()
        r = subprocess.run(["git", "rev-parse", "--is-inside-work-tree"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5)
        return [] if r.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def cmd_run(args):
    cast = split(args.cast)
    known = {p["id"]: p for p in everyone()[0]}
    unknown = [c for c in cast if c not in known]
    if unknown or not cast:
        print(f"없는 id: {', '.join(unknown) or '(비어 있음)'}", file=sys.stderr)
        return 1
    if len(cast) > MAX_CAST:
        print(f"한 번에 {MAX_CAST}명까지입니다 ({len(cast)}명 요청).", file=sys.stderr)
        return 1
    slug = re.sub(r"[^0-9A-Za-z가-힣]+", "-", args.slug).strip("-")[:40] or "review"
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run = os.path.join(os.path.abspath(os.path.expanduser(args.base)), RUNS, f"{stamp}-{slug}").replace("\\", "/")
    os.makedirs(run, mode=0o700)       # 비공개 코드가 들어갈 수 있다
    for sub in ("brief", "cast", "private/reviews"):
        os.makedirs(os.path.join(run, sub))
    print(f"회차: {run}")
    print(f"리뷰어가 볼 자료: {run}/brief/")
    print(f"진행자만 보는 곳: {run}/private/")
    for c in cast:
        shutil.copy(os.path.join(PERSONAS, c + ".md"), os.path.join(run, "cast"))
        p = known[c]
        print(f"persona: {run}/cast/{c}.md  ({p['name']}, {p['age']}, {p['job']})")
    commits = recent_commits()
    if commits is not None:
        print("\n주의: git 저장소 안이라 리뷰어도 브랜치 이름, 바뀐 파일 이름, 최근 커밋 제목을 받는다.")
        for title in commits:
            print(f"  커밋: {title[:100]}")
    return 0


def cmd_status(args):
    run = os.path.abspath(args.run)
    cast = sorted(f[:-3] for f in os.listdir(os.path.join(run, "cast")))
    guarded, denied = {}, []
    log = os.path.join(run, "private", "guard.log")
    if os.path.exists(log):
        for line in open(log, encoding="utf-8"):
            _, agent, verdict, tool, rest = line.rstrip("\n").split("\t")
            m = re.fullmatch(r"/cast/(.+)\.md", rest)
            if m and verdict == "allow":
                guarded.setdefault(m[1], agent)
            if verdict == "DENY":
                denied.append((agent, tool, rest))
    ok = True
    for c in cast:
        saved = os.path.exists(os.path.join(run, "private", "reviews", c + ".md"))
        ok = ok and saved and c in guarded
        print(f"{c}: 격리 훅 {'걸림' if c in guarded else '안 걸림'}, 리뷰 {'있음' if saved else '없음'}")
    names = {a: c for c, a in guarded.items()}
    for agent, tool, rest in denied:
        print(f"막은 시도: {names.get(agent, agent)} {tool} {rest or '(회차 폴더)'}")
    return 0 if ok else 1


def cmd_save(args):
    run = os.path.abspath(args.run)
    dest = os.path.join(os.path.abspath(os.path.expanduser(args.to)), os.path.basename(run))
    if os.path.exists(dest):
        print(f"이미 저장한 회차입니다. 지우거나 --to로 다른 곳을 주세요: {dest}", file=sys.stderr)
        return 1
    os.makedirs(dest)
    for name in sorted(os.listdir(os.path.join(run, "brief"))):
        if name.endswith(".md"):
            shutil.copy(os.path.join(run, "brief", name), dest)
    for name in ("report.md", "private/intent.md"):
        if os.path.exists(os.path.join(run, name)):
            shutil.copy(os.path.join(run, name), dest)
    shutil.copytree(os.path.join(run, "private", "reviews"), os.path.join(dest, "reviews"))
    print(f"저장했습니다: {dest}")
    return 0


def cmd_install(args):
    slash = lambda p: p.replace("\\", "/")
    guard = slash(os.path.join(SKILL, "scripts", "guard.py"))
    with open(os.path.join(SKILL, "references", "persona-panelist.md"), encoding="utf-8") as f:
        # 스킬이 놓인 자리와 지금 쓰는 파이썬을 그대로 적는다. 작은따옴표는 YAML 문자열용
        text = f.read().replace("{{GUARD}}", f"'\"{slash(sys.executable)}\" \"{guard}\"'")
    dest = os.path.join(os.path.expanduser(args.to), "persona-panelist.md")
    if os.path.exists(dest) and not args.force:
        with open(dest, encoding="utf-8") as f:
            if f.read() == text:
                print(f"이미 등록돼 있습니다: {dest}")
                return 0
        print(f"내용이 다른 파일이 이미 있습니다. 바꾸려면 --force를 붙이세요: {dest}", file=sys.stderr)
        return 1
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"등록했습니다: {dest}\n새 세션부터 쓸 수 있습니다.")
    return 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check").set_defaults(func=cmd_check)
    sub.add_parser("index").set_defaults(func=cmd_index)
    p = sub.add_parser("pick")
    p.add_argument("--age", help="연령대, 쉼표로 여러 개 (예: 60,70)")
    p.add_argument("--any", help="id, 이름, 직업, 태그에 하나라도 들어 있는 말 (예: 접근성,개발)")
    p.add_argument("--fits", help="PR, 의견, 디자인, 앱. 여러 개면 모두 맞는 사람")
    p.add_argument("--digital", help="숙련도 범위 (예: 1-2)")
    p.add_argument("--gender")
    p.add_argument("--exclude", help="뺄 id")
    p.add_argument("--random", type=int, metavar="N")
    p.add_argument("--seed", type=int)
    p.set_defaults(func=cmd_pick)
    p = sub.add_parser("run")
    p.add_argument("slug")
    p.add_argument("--cast", required=True, help="id를 쉼표로")
    p.add_argument("--base", default=tempfile.gettempdir(), help="세션 스크래치패드 경로")
    p.set_defaults(func=cmd_run)
    p = sub.add_parser("status")
    p.add_argument("run")
    p.set_defaults(func=cmd_status)
    p = sub.add_parser("save")
    p.add_argument("run")
    p.add_argument("--to", default="~/persona-reviews")
    p.set_defaults(func=cmd_save)
    p = sub.add_parser("install")
    p.add_argument("--to", default="~/.claude/agents")
    p.add_argument("--force", action="store_true")
    p.set_defaults(func=cmd_install)
    args = ap.parse_args()
    return args.func(args)


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8")
    sys.exit(main())
