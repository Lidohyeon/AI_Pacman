# Project 3 Agent Guidelines

## 문서 목적

이 문서는 CSE 17182 Artificial Intelligence Spring 2026 Project 3: Pacman Competition을 위해 코딩 에이전트가 따라야 할 작업 지침이다. 목표는 단순히 `baselineTeam`을 통과하는 것이 아니라 Knockout Stage에서 최종 1등을 노릴 수 있는 안정적이고 창의적인 `myTeam.py`를 만드는 것이다.

이 문서의 지침은 프로젝트별 요구사항, Pacman Capture 구현 전략, 그리고 LLM 코딩 실수를 줄이기 위한 행동강령을 합친 것이다.

## 필수 컨텍스트 문서

상대 적응형 agent 개선 작업을 시작할 때는 항상 `ADAPTIVEAGENTPLAN.md`를 먼저 읽고 현재 단계, 완료된 작업, 남은 작업을 확인한다. 이 문서는 장기 작업의 기준 문서이며, `myTeam.py`를 수정할 때 임시 기억이나 이전 대화에만 의존하지 않는다.

작업 시작 시 반드시 확인할 것:

- `ADAPTIVEAGENTPLAN.md`의 목표와 작업 원칙
- 현재 단계별 구현 상태
- 마지막으로 완료된 단계의 검증 결과
- 아직 해결되지 않은 약점과 다음 작업 후보
- baseline 안정성 기준

단계 구현이 끝날 때마다 `ADAPTIVEAGENTPLAN.md`에 진행 상황을 갱신한다. 갱신 없이 코드만 수정하고 끝내지 않는다.

기록해야 할 내용:

- 완료한 단계 이름
- 구현 요약
- 수정한 파일
- 실행한 검증 명령
- 승률, 평균 점수, 주요 실패 원인
- baseline 성능 변화
- 다음 단계에서 이어서 볼 문제

진행 상태는 과장하지 않는다. 일부만 구현했으면 `부분 완료`로 적고, 검증이 부족하면 `검증 부족`으로 남긴다. 실패한 실험도 원인과 함께 기록한다. 이후 작업자가 같은 실패를 반복하지 않게 하는 것이 목적이다.

## 최종 목표

- 1차 목표: `python autograder.py -q`에서 20게임 중 최소 13승 이상으로 Minimum Qualification 통과.
- 실전 목표: `defaultCapture`에서 `baselineTeam` 상대로 17승 이상을 안정적으로 달성.
- 토너먼트 목표: Group Stage 상위 2위 진출 후 Knockout Stage 우승.
- 품질 목표: hidden layout에서도 무너지지 않도록 맵 구조를 일반화해서 판단한다.
- 속도 목표: 평균 action 계산 시간은 낮게 유지하고, 최대 시간도 1초 경고선에 접근하지 않게 한다. 평균 계산 시간은 tie-breaker에도 사용되므로 승률만큼 중요하다.

## 제출 및 환경 제약

- 제출 파일은 루트의 `myTeam.py` 하나뿐이다.
- 파일명은 반드시 `myTeam.py`여야 한다.
- 별도 모델 파일, Q-table 파일, pickle 파일, 캐시 파일, 설정 파일을 사용하면 안 된다.
- 학습된 weight나 table이 필요하면 `myTeam.py` 내부 상수로 직접 포함한다.
- 제출 파일 크기는 10MB를 넘으면 안 된다.
- Python 3.9 기준으로 동작해야 한다.
- 허용 라이브러리는 Python standard library와 `numpy`뿐이다.
- 외부 패키지, 네트워크 호출, 로컬 저장/로드 의존성은 금지한다.
- 표절 위험이 있는 코드를 그대로 복사하지 않는다. 생성된 코드는 반드시 이해하고 프로젝트에 맞게 재작성한다.

## 수정 범위

- 주 구현 파일은 `myTeam.py`이다.
- `createTeam(firstIndex, secondIndex, isRed, ...)` 인터페이스는 유지한다.
- 지원 파일(`capture.py`, `game.py`, `captureAgents.py`, `util.py`, `baselineTeam.py`, layout 파일 등)은 제출 대상이 아니므로 특별한 요청 없이 수정하지 않는다.
- 실험 중 지원 파일을 읽는 것은 허용되지만, 최종 전략은 `myTeam.py` 안에서 완결되어야 한다.

## 반드시 지켜야 할 게임 제약

- 각 action은 legal action 중 하나여야 한다.
- 어떤 상황에서도 exception으로 게임을 터뜨리지 않는다.
- 위치가 보이지 않는 상대는 `getPosition()`이 `None`일 수 있음을 항상 처리한다.
- 매 턴 계산 시간은 1초 이내로 유지한다.
- 3초 초과는 즉시 몰수이며, 1초 초과 경고가 누적되면 몰수된다.
- PDF 기준 초기화 시간은 5초로 보고 보수적으로 설계한다. 로컬 코드의 15초 여유에 기대지 않는다.
- `STOP`은 강하게 벌점 처리한다. 단, 모든 이동이 위험한 극단 상황에서는 예외적으로 허용될 수 있다.
- 불필요한 reverse 반복으로 제자리에서 흔들리는 행동을 방지한다.
- Red와 Blue 양쪽에서 모두 동작해야 한다. 좌우 방향을 하드코딩하지 말고 `self.red`, food/capsule API, 맵 중앙선을 기준으로 일반화한다.

## 핵심 구현 방향

### 1. 안정성이 먼저다

창의적인 전략은 좋지만, 우승권 전략의 기반은 절대 죽지 않는 안정성이다. 먼저 다음을 만족하는 강한 reflex 기반 에이전트를 만든 뒤 필요한 곳에 더 깊은 탐색이나 추론을 추가한다.

- 음식 먹기
- 적 ghost 회피
- 일정량 이상 carrying 시 귀환
- visible invader 추적
- capsule 활용
- scared timer 활용
- 시간 부족 시 귀환
- 막다른 길 위험 회피

### 2. 역할은 고정이 아니라 상황 기반으로 나눈다

기본 구조는 공격/수비 2인 체제로 시작하되, 상황에 따라 동적으로 역할을 바꾼다.

- 한 명은 기본 공격수, 한 명은 기본 수비수로 시작한다.
- 적 invader가 보이면 가장 가까운 아군이 추격한다.
- 우리 팀이 지고 있거나 시간이 부족하면 공격 비중을 높인다.
- 우리가 이기고 있으면 carrying 중인 공격수는 귀환하고 다른 에이전트는 방어한다.
- 한 food 목표에 두 에이전트가 몰리지 않게 목표를 분산한다.
- 둘 다 적진 깊숙이 들어가 동시에 죽는 상황을 피한다.

### 3. 맵 분석을 초기화에서 끝낸다

`registerInitialState`에서 계산 가능한 구조 정보는 미리 계산한다.

- 우리 진영과 적 진영의 경계선
- 안전하게 귀환 가능한 border point 목록
- 중앙 통로와 choke point
- 막다른 길 또는 탈출로가 좁은 위치
- 방어 순찰 후보 지점
- 음식 cluster 또는 우선순위 높은 음식
- capsule 위치
- 시작 위치와 home distance

맵 분석은 `defaultCapture`에만 맞추지 않는다. hidden layout에서도 작동해야 한다.

### 4. 공격 정책의 핵심 feature

공격수는 단순히 가장 가까운 음식만 먹으면 안 된다. 다음 feature를 함께 평가한다.

- 남은 적 food 수 감소
- 가까운 food까지의 maze distance
- carrying food 개수
- 가장 가까운 home border까지의 거리
- visible enemy ghost까지의 거리
- enemy ghost가 scared인지 여부
- capsule까지의 거리와 capsule 접근 가치
- 적진 깊이
- dead-end 진입 위험
- 현재 score와 남은 time
- teammate와 목표 중복 여부

권장 행동:

- 적 ghost가 가까우면 음식보다 생존을 우선한다.
- carrying이 많아질수록 home border 가치를 높인다.
- 이기고 있을 때는 무리하지 않는다.
- 지고 있고 시간이 부족하면 위험 감수를 조금 높인다.
- capsule은 ghost 압박이 있을 때 가장 가치가 높다.
- scared ghost가 충분히 오래 남아 있으면 적극적으로 침투한다.

### 5. 방어 정책의 핵심 feature

수비수는 보이는 invader만 쫓는 baseline 수준을 넘어서야 한다.

- visible invader 수
- 가장 가까운 invader까지의 거리
- 최근 사라진 우리 food 위치
- 우리 capsule 방어 필요성
- 중앙 border 순찰 위치
- teammate 위치와 역할
- scared 상태에서 invader와 충돌 위험
- enemy Pacman이 home으로 돌아갈 가능성이 높은 경로

권장 행동:

- invader가 보이면 최단거리로 추격한다.
- invader가 안 보이면 최근 먹힌 food 또는 choke point를 순찰한다.
- 우리 capsule 근처를 무방비로 두지 않는다.
- scared 상태일 때는 invader에게 먹히지 않도록 거리를 유지한다.
- 방어 중에도 너무 깊게 적진으로 넘어가 `isPacman`이 되는 행동은 벌점 처리한다.

### 6. 상대 위치 추론은 단순하고 빠르게 시작한다

정교한 belief tracking은 유용하지만 시간과 버그 위험이 있다. 처음에는 아래 수준으로 시작한다.

- visible opponent 위치를 기록한다.
- 이전 관측 대비 사라진 defending food를 감지한다.
- food가 사라졌다면 해당 위치를 invader 후보 위치로 둔다.
- noisy distance는 복잡한 확률 모델이 확실히 필요할 때만 추가한다.
- 추론은 action 평가를 느리게 만들지 않는 범위에서만 사용한다.

### 7. 탐색은 제한적으로 사용한다

깊은 minimax나 MCTS를 무리하게 넣으면 시간 초과와 불안정성이 커진다.

- 기본은 빠른 feature evaluation으로 둔다.
- 1-step successor 평가는 필수로 안정화한다.
- 2-step lookahead는 후보 action을 줄인 뒤 사용할 수 있다.
- 상대 행동까지 깊게 예측하는 코드는 충분한 검증 전에는 넣지 않는다.
- 모든 탐색은 시간 예산 안에서 중단 가능한 구조로 만든다.

## 행동강령: 생각하고 코딩하기

### 1. 구현 전 가정 명시

코드를 쓰기 전 다음을 분명히 한다.

- 어떤 문제를 해결하는지
- 어떤 파일을 수정하는지
- 어떤 전략을 추가하는지
- 성공 기준은 무엇인지
- 불확실한 점은 무엇인지

불명확한 요구가 있으면 조용히 임의 결정하지 않는다. 혼동되는 점을 이름 붙이고 질문한다.

### 2. 단순함 우선

- 요청받지 않은 기능은 넣지 않는다.
- 한 번만 쓰는 추상화는 만들지 않는다.
- 불필요한 설정 가능성이나 과도한 일반화를 만들지 않는다.
- 200줄로 쓴 코드가 50줄로 가능하면 다시 줄인다.
- senior engineer가 보기에도 과하다고 느껴질 구조는 단순화한다.

### 3. 외과적 변경

- 필요한 줄만 수정한다.
- 주변 코드 스타일을 존중한다.
- 관련 없는 리팩터링, 포맷 변경, 주석 정리는 하지 않는다.
- 내가 만든 unused import, unused variable, unused function은 제거한다.
- 기존에 있던 죽은 코드는 요청 없이 삭제하지 않는다. 발견하면 언급만 한다.
- 모든 변경 라인은 사용자의 목표와 직접 연결되어야 한다.

### 4. 목표 기반 실행

작업은 검증 가능한 목표로 바꾼다.

- "공격 강화"는 "baseline 상대로 Red/Blue 각각 승률이 오르는지 확인"으로 바꾼다.
- "버그 수정"은 "재현 명령을 찾고, 수정 후 같은 명령이 통과하는지 확인"으로 바꾼다.
- "속도 개선"은 "autograder 평균/최대 action time 감소 확인"으로 바꾼다.

멀티스텝 작업은 짧은 계획을 세우고 각 단계마다 검증한다.

### 5. 혼란을 숨기지 않기

- API 동작이 불확실하면 해당 파일을 읽는다.
- 규칙이 PDF와 코드에서 다르면 PDF 기준으로 보수적으로 판단하고 차이를 기록한다.
- 여러 해석이 가능하면 선택지를 설명한다.
- 단순한 접근이 가능하면 먼저 말하고 그 접근부터 구현한다.

## Pacman 구현 시 흔한 실수 방지

- `getPosition()`이 `None`인 상대에게 maze distance를 계산하지 않는다.
- successor에서 내 위치가 half-grid인지 확인한다. 필요하면 baseline의 `getSuccessor` 패턴을 따른다.
- 현재 agent가 Pacman인지 ghost인지 항상 `gameState.getAgentState(self.index).isPacman`으로 확인한다.
- scared timer는 내 상태와 적 상태를 구분해서 읽는다.
- Red/Blue 점수 방향을 직접 `gameState.data.score`로 판단하지 말고 가능하면 `self.getScore(gameState)`를 쓴다.
- `self.getFood`, `self.getFoodYouAreDefending`, `self.getCapsules`, `self.getCapsulesYouAreDefending`을 사용해 팀 방향성을 일반화한다.
- `Directions.STOP`과 reverse를 평가 함수에서 별도로 벌점 처리한다.
- 음식 하나를 먹고 죽는 것보다 carrying을 살려 귀환하는 것이 더 중요한 상황을 반영한다.
- 남은 시간이 적으면 먼 음식보다 귀환 또는 방어를 우선한다.
- 경로가 막힌 dead-end 안에서 ghost와 마주치는 위험을 과소평가하지 않는다.

## 검증 명령

빠른 문법 확인:

```bash
python -m py_compile myTeam.py
```

단일 게임 확인:

```bash
python capture.py --red myTeam --blue baselineTeam -q
python capture.py --red baselineTeam --blue myTeam -q
```

여러 게임 확인:

```bash
python capture.py --red myTeam --blue baselineTeam -q -n 5
python capture.py --red baselineTeam --blue myTeam -q -n 5
```

공식 qualification 형식 확인:

```bash
python autograder.py -q
```

다른 공개 layout 안정성 확인:

```bash
python capture.py --red myTeam --blue baselineTeam -q -l alleyCapture -n 3
python capture.py --red myTeam --blue baselineTeam -q -l bloxCapture -n 3
python capture.py --red myTeam --blue baselineTeam -q -l crowdedCapture -n 3
python capture.py --red baselineTeam --blue myTeam -q -l distantCapture -n 3
```

## 성능 판정 기준

코드 변경 후 다음을 확인한다.

- `py_compile` 통과
- Red/Blue 양쪽에서 crash 없음
- `autograder.py -q`에서 최소 13승 이상
- 목표 수준은 17승 이상
- action 평균 시간과 최대 시간이 안정적으로 낮음
- 승리한 게임뿐 아니라 패배한 게임의 replay도 확인해 반복 패턴을 찾음
- 공개 layout 여러 개에서 완전히 망가지지 않음

## 개발 순서 권장안

1. baseline보다 확실히 강한 reflex 공격/수비 agent를 만든다.
2. map boundary, home distance, patrol point 계산을 추가한다.
3. carrying 기반 귀환 판단을 안정화한다.
4. visible ghost 회피와 capsule 활용을 강화한다.
5. visible invader 추격과 eaten food 기반 추론 방어를 넣는다.
6. 두 에이전트의 목표 중복과 역할 충돌을 줄인다.
7. 여러 layout과 Red/Blue 양쪽에서 반복 검증한다.
8. 속도 측정 결과를 보고 비싼 계산을 캐싱하거나 제거한다.
9. 마지막에는 불필요한 로그, 실험 코드, 제출 불가 의존성을 제거한다.

## 우승을 위한 전략 원칙

- 안정적인 승률이 창의성보다 먼저다.
- 창의성은 hidden layout 대응, 역할 전환, capsule timing, invader 추론에서 발휘한다.
- baseline만 이기는 꼼수는 버린다. 다른 학생 팀과 hidden layout을 상정한다.
- 공격수는 "먹고 살아 돌아오는" agent여야 한다.
- 수비수는 "보이면 잡고, 안 보이면 길목을 막는" agent여야 한다.
- 두 agent는 독립적으로 좋아 보이는 행동을 하는 것이 아니라 팀 전체 score를 최대화해야 한다.
- tie-breaker에 computation time이 있으므로 느린 천재보다 빠른 강자가 낫다.

## 작업 종료 체크리스트

- 수정 파일이 `myTeam.py`와 필요한 문서 파일뿐인지 확인한다.
- 제출에 필요 없는 파일 생성이 없는지 확인한다.
- 외부 파일 저장/로드가 없는지 확인한다.
- `createTeam` 기본값이 최종 agent를 반환하는지 확인한다.
- `python -m py_compile myTeam.py`를 실행한다.
- `python autograder.py -q`를 실행하고 승률과 action time을 기록한다.
- Red/Blue 각각 약점이 있는지 결과를 분리해서 본다.
- 패배 replay에서 죽는 원인이 공격 과욕인지, 귀환 실패인지, 방어 실패인지 분류한다.
- 마지막 변경 후 다시 전체 검증을 한다.
