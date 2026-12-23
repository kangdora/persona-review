# persona-review

가상 인물 82명 중 대상에 맞는 사람을 골라, 같은 것을 따로 보게 하고 결과를 하나로 모으는 Claude Code 스킬입니다. PR, 의견·기획, 디자인, 앱을 리뷰할 수 있습니다.

인물은 12세부터 86세까지 있고 직업, 디지털 숙련도, 장애, 언어, 형편이 서로 다릅니다. 이 중 21명은 코드를 읽을 수 있습니다. 전체 명단은 [personas/INDEX.md](personas/INDEX.md)에 있습니다.

## 설치

git, Python 3, Claude Code가 필요합니다.

```
git clone https://github.com/kangdora/persona-review "$HOME/.claude/skills/persona-review"
python "$HOME/.claude/skills/persona-review/scripts/personas.py" install
```

`python`이 없으면 `python3`로 실행합니다. `install`은 리뷰어 정의를 `~/.claude/agents/persona-panelist.md`에 등록합니다. 끝나면 Claude Code 세션을 새로 엽니다.

## 쓰는 법

```
/persona-review 12
/persona-review proposal.md
/persona-review https://example.com 60대 두 명이랑 접근성 한 명
/persona-review 시안.png 랜덤 4명
```

- 대상만 주면 어울리는 사람을 3~5명 알아서 고릅니다. 이름, 연령대, 직업, 태그, 인원수로 지정할 수도 있습니다. 한 번에 최대 8명입니다.
- "이 PR 여러 사람 눈으로 봐 줘"처럼 평소 말로 해도 됩니다.
- PR 번호로 부를 때는 그 저장소 폴더에서 세션을 엽니다. PR 글을 가져오는 데 `gh`를 씁니다.
- 앱을 직접 눌러 보려면 세션에 브라우저 도구가 있어야 합니다. 없으면 화면 캡처나 HTML로 대신합니다.
- 보고서와 리뷰 원문은 `~/persona-reviews/`에 남습니다.
- PR에 댓글을 다는 일은 따로 시켰을 때만 합니다.

## 갱신

```
git -C "$HOME/.claude/skills/persona-review" pull
python "$HOME/.claude/skills/persona-review/scripts/personas.py" install --force
```

두 번째 줄은 `references/persona-panelist.md`가 바뀌었을 때만 필요합니다.

## 리뷰어를 떼어 놓는 방법

리뷰어는 한 명씩 별도의 서브에이전트로 돕니다. 훅이 자기 페르소나 파일과 이번 자료만 읽게 하고, 다른 사람의 리뷰, 만든 사람의 의도, 셸 명령은 막습니다.

이 훅은 리뷰어 정의 안에 들어 있습니다. Claude Code는 플러그인에 든 에이전트의 훅을 무시하므로, 플러그인으로 묶지 말고 위 방법으로 설치하세요.

git 저장소 안에서 부르면 리뷰어도 브랜치 이름과 최근 커밋 제목을 받습니다. 훅으로는 막을 수 없습니다.

## 인물 더하기

[references/persona-format.md](references/persona-format.md)의 형식대로 `personas/`에 파일을 만들고 `personas.py index`를 실행합니다.

## 한계

인물은 모두 지어낸 사람이고, 리뷰는 모델이 그 사람을 흉내 낸 결과입니다. 실제 사용자 조사를 대신하지 않습니다. 몇 명이 같은 말을 했는지도 실제 비율이 아닙니다.

## 라이선스

[MIT](LICENSE)
