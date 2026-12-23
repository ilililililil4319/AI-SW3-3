# AI-SW3-3 · 커밋, PR 도우미

### 내가 고친 코드 설명을 AI가 대신 써주는 도우미 만들기

> PR = Pull Request, 내 변경을 합쳐 달라고 보내는 요청

`git status`와 `git diff`를 읽어 커밋 메시지와 PR 초안을 만드는 터미널 프로그램입니다. 초안만 보여 주고, 커밋이나 push는 하지 않습니다.

## 1. 설치

Python 3.10 이상과 Git만 있으면 됩니다. 따로 설치할 패키지는 없습니다.

```bash
mkdir -p ~/codyssey/본과정 && cd ~/codyssey/본과정
```

```bash
git clone https://github.com/ilililililil4319/AI-SW3-3.git
```

## 2. API 키 설정

키는 [Google AI Studio](https://aistudio.google.com/apikey)에서 만듭니다. 첫 줄만 먼저 실행하고 키를 붙여 넣은 뒤 Enter를 누릅니다. 글자가 안 보이는 것이 정상입니다.

```bash
read -rsp 'API 키: ' AI_API_KEY
```

```bash
export AI_API_KEY
```

키를 명령에 직접 적지 않으므로 셸 기록에 남지 않습니다. 터미널을 닫으면 사라집니다.

## 3. 사용법

커밋이나 PR을 만들 프로젝트의 맨 위 폴더에서 실행합니다.

```bash
git add .
```

```bash
python3 ~/codyssey/본과정/AI-SW3-3/main.py commit --why "왜 바꿨는지 한 문장"
```

```bash
python3 ~/codyssey/본과정/AI-SW3-3/main.py pr --why "왜 바꿨는지 한 문장"
```

| 명령 | 읽는 변경 |
| --- | --- |
| `commit` | `git add` 한 변경.<br>없으면 아직 add 하지 않은 변경 |
| `pr` | `main`에서 갈라진 뒤의<br>모든 변경 |

| 옵션 | 기본값 | 뜻 |
| --- | --- | --- |
| `--model` | `gemini-3.1-flash-lite` | AI 모델 |
| `--temperature` | 0.3 | 낮으면 비슷한 답,<br>높으면 다양한 답 |
| `--max-tokens` | 2048 | 답의 최대 길이 |
| `--why` | 없음 | 변경 이유 |
| `--base` | `main` | PR을 합칠 브랜치<br>(`pr`만) |
| `--convention` | `.ai-gitgen.json` | 팀 규칙 파일 |
| `--no-safe-mode` | 안전 모드 켜짐 | 가리기와 제한 끄기 |
| `--max-files` | 10 | 보낼 최대 파일 수 |
| `--max-lines` | 200 | 보낼 최대 줄 수 |
| `--dry-run` | 꺼짐 | 보낼 내용만 보기 |

## 4. 출력 예시

⏳ 내 노트북에서 실제로 실행한 결과로 채웁니다.

## 5. 동작 순서

```mermaid
%%{init: {'flowchart': {'htmlLabels': false, 'padding': 24}}}%%
flowchart LR
    A["git status<br/>git diff"] --> B["비밀 가리기<br/>양 줄이기"] --> C["AI 호출<br/>1번"] --> D["길이와 모양<br/>다듬기"] --> E["초안<br/>출력"]
```

| 파일 | 하는 일 |
| --- | --- |
| `gitgen/git.py` | 변경 사항 모으기 |
| `gitgen/safe.py` | 안전 모드 |
| `gitgen/prompts.py` | AI에게 줄 지시 |
| `gitgen/ai.py` | API 호출, 오류 설명 |
| `gitgen/polish.py` | 제목 길이, 섹션 검사 |
| `gitgen/convention.py` | 팀 규칙 읽기 |
| `gitgen/cli.py` | 옵션, 전체 순서, 출력 |

## 6. 안전 모드

기본으로 켜져 있습니다. 파일 제외 → 가리기 → 자르기 순서로 처리합니다.

| 정책 | 기준 |
| --- | --- |
| 보내지 않는 파일 | `.env`, `*.pem`, `*.key`,<br>잠금 파일(`package-lock.json` 등) |
| 가리는 것 | API 키, 비밀 키, 로그인 토큰,<br>비밀번호 값, 이메일,<br>전화번호, 주민등록번호 |
| 파일 수 | 최대 10개 (`--max-files`) |
| 줄 수 | 최대 200줄 (`--max-lines`) |

규칙에 없는 모양의 비밀은 가리지 못합니다. 보내기 전에 `--dry-run`으로 확인합니다. Gemini 무료 등급에 보낸 내용은 구글의 제품 개선에 쓰일 수 있으므로 회사 코드에는 쓰지 않습니다.

### ON, OFF 비교

⏳

## 7. 팀 규칙

이전 과제 AI-SW2-1의 커밋 기록에서 찾은 규칙을 [.ai-gitgen.json](.ai-gitgen.json)에 적었습니다. 이 파일을 프로젝트 맨 위 폴더에 두면 자동으로 적용됩니다.

| 항목 | 규칙 |
| --- | --- |
| 종류 | `Init`, `Feat`, `Fix`, `Docs`,<br>`Test`, `Chore`, `Merge` |
| 제목 | 첫 글자 대문자, 명사로 끝내기 |
| PR | 끝에 확인 목록 3개 |

### 적용 전, 후 비교

⏳

## 8. 비용과 횟수

- 명령 한 번에 AI를 1번만 부릅니다. 규칙에 어긋난 답은 다시 부르지 않고 다듬습니다.
- 변경이 없거나 `--dry-run`이면 부르지 않습니다.
- 429 오류는 호출 한도를 넘은 것이므로 잠시 뒤 다시 실행합니다.

## 9. 실제 PR에 적용

⏳

## 10. 검사

진짜 키와 인터넷 없이 검사합니다.

```bash
python3 -m unittest discover tests
```
