<!--
SPDX-License-Identifier: Apache-2.0
-->

# 원본 업데이트 받기

NVIDIA/auto-ontology의 새 커밋을 이 한국어판에 합치는 절차입니다. 명령은 레포 루트에서 실행합니다.

## 1. 얼마나 밀렸는지 보기

```bash
python3 dev_tools/upstream_sync.py status
```

밀린 커밋 수, 충돌할 파일, 양쪽이 함께 고쳤지만 충돌 없이 합쳐질 파일, 눈으로 봐야 할 변경(마이그레이션, 의존성, 워크플로, 프롬프트)을 보여 줍니다. 아무것도 고치지 않습니다.

## 2. 합치기

```bash
python3 dev_tools/upstream_sync.py merge
```

`origin/main`에서 `sync/upstream-<커밋>` 브랜치를 만들어 합치고, 커밋하지 않은 채 멈춥니다. 한국어판이 지운 파일(NVIDIA 배포용 워크플로)은 지운 채로 둡니다. 충돌이 남으면 파일 이름을 알려 줍니다.

충돌을 풀 때의 기준:

- 원본이 같은 문제를 고쳤으면 원본 코드를 쓰고, 한국어판에만 필요한 부분만 남깁니다.
- 원본 테스트 파일은 원본 그대로 두고, 한국어판 테스트는 별도 파일에 둡니다. 예: `test_visit_enter_korean_edition.py`
- 충돌이 없던 파일도 "양쪽이 함께 고친 파일"은 차이를 읽습니다. 같은 함수를 양쪽에서 추가하면 충돌 없이 두 번 들어갈 수 있습니다.

## 3. 기준 커밋과 파일 목록 고치기

```bash
git add -A
python3 dev_tools/upstream_sync.py notes
git add -A
```

[README.ko.md](../README.ko.md)의 기준 원본과 [korean-edition-changes.md](./korean-edition-changes.md)의 파일 목록을 다시 씁니다. 스테이지에 올라간 파일을 기준으로 합니다.

## 4. 검사

```bash
python3 dev_tools/upstream_sync.py check
dev_tools/run_tests.sh
```

`check`는 남은 충돌 표시, 마이그레이션 갈래, 코드 형식, 커밋된 API 명세, 번역이 빠진 화면 문구를 확인합니다. 빠진 문구는 [ko.json](../frontend/i18n/ko.json)에 채웁니다.

모두 통과하면 커밋합니다. 정확도 비교는 커밋된 코드만 볼 수 있습니다.

```bash
git add -A && git commit -s
```

## 5. 정확도 비교

수집, 용어 만들기, 검색, 프롬프트가 바뀌었으면 실제 모델로 합치기 전후를 비교합니다.

```bash
# 한국어: 지금 main과 비교
python3 -I dev_tools/korean_eval/compare_versions.py origin/main HEAD
# 영어: NVIDIA 원본과 비교 (질문 파일 필요)
python3 -I dev_tools/korean_eval/compare_versions.py upstream/main HEAD --lang en --questions questions.json
```

두 버전을 각각 따로 받아 DB를 새로 만들고, 같은 모델과 같은 질문으로 두 번씩 묻습니다. 준비물과 질문 파일 형식은 스크립트 맨 위에 있습니다.

- 통과 기준: 한국어는 지금 main보다, 영어는 원본보다 나빠졌다는 신호가 없어야 합니다.
- 같은 버전도 돌릴 때마다 몇 문제씩 달라집니다. 차이가 그보다 작으면 "차이를 확인하지 못했다"고 적습니다.
- "덜 맞힌 문제"는 SQL을 직접 읽어 합친 코드 때문인지 봅니다.
- 기본 질문 50개는 한국어판을 만들 때 쓴 문제라서, 나빠진 것은 찾을 수 있어도 좋아졌다는 근거로는 쓰지 않습니다.

## 6. PR

PR 설명에 푼 충돌과 정확도 결과를 적습니다.

**PR을 머지할 때는 반드시 "Create a merge commit"을 씁니다.** Squash나 Rebase로 머지하면 원본 커밋과의 연결이 끊겨, 다음번에 이미 받은 변경이 모두 다시 충돌합니다.

## 충돌을 줄이려면

- 한국어 동작은 새 파일(`korean`, `language`가 들어간 이름)에 쓰고, 원본 파일에는 부르는 줄만 넣습니다.
- 한국어와 관계없는 버그 수정과 성능 개선은 원본에도 제안합니다. 원본에 들어가면 여기서 따로 들고 있을 필요가 없습니다.
