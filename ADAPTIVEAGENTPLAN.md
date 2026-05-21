# Adaptive Agent Plan

## 목표

현재 `myTeam.py`는 baseline 상대로 매우 강하고 내부 후보전에서도 개선된 상태다. 다음 목표는 단순 feature 기반 reflex agent를 상대 스타일을 읽고 역할, 공격성, 수비 우선순위를 바꾸는 상대 적응형 agent로 끌어올리는 것이다.

최종 목표는 knock-out stage에서 AI 도구로 튜닝된 다양한 팀을 상대로도 안정적으로 이기는 것이다. baseline 승률은 반드시 유지해야 하며, 공격성 강화 때문에 baseline 안정성이 무너지는 변경은 조건부 적용하거나 되돌린다.

## 현재 상태 요약

- 최종 제출 기본 팀은 `AdaptiveAgent` 두 명이다.
- baseline autograder 기준 최근 검증에서 `20/20`, `100%`를 달성했다.
- `myTeam_v1.py`, `myTeam_v2.py`, `myTeam_v3.py`는 완전 독립 상대가 아니다.
  - `v1`은 `BalancedOffense`, `BalancedDefense`를 `myTeam.py`에서 import한다.
  - `v2`는 `PressureNorth`, `PressureSouth`를 `myTeam.py`에서 import한다.
  - `v3`는 `AdaptiveAgent`를 그대로 import하므로 사실상 mirror wrapper다.
- 따라서 내부 후보전만으로 knock-out stage 성능을 확신하면 안 된다.

## 핵심 약점

1. 상대 모델링이 약하다.
   - 현재는 visible state와 최근 먹힌 food 중심으로 반응한다.
   - 상대가 공격형인지, 수비형인지, capsule rush형인지, ambush형인지 분류하지 않는다.

2. 장기 예측이 약하다.
   - 대부분 1-step feature 평가다.
   - ghost가 다음 턴에 입구를 막는 상황, capsule bait, 협공 trap을 깊게 읽지 못한다.

3. 숨은 침입자 추적이 단순하다.
   - 최근 먹힌 food 위치는 기억하지만 noisy distance 기반 가능한 위치 집합 추론은 없다.

4. endgame 정책이 아직 거칠다.
   - 시간, 점수 차, carrying food, 남은 capsule/food에 따라 명시적으로 정책을 전환하는 로직이 더 필요하다.

5. 검증 상대 풀이 부족하다.
   - 현재 후보들은 `myTeam.py`의 공통 base logic을 공유하므로 진짜 독립 상대가 아니다.

## 작업 원칙

- baseline 100% 또는 최소 95% 이상을 우선 유지한다.
- 기능은 한 번에 크게 넣지 않고, 한 종류의 상대 패턴을 잡은 뒤 리그로 검증한다.
- `v1/v2/v3` wrapper를 상대로만 최적화하지 않는다.
- 공통 base class를 수정하면 wrapper 상대도 같이 강해질 수 있다. 내부 비교용 변경은 가능하면 `AdaptiveAgent` 전용 조건으로 넣는다.
- replay와 event 분석으로 원인을 확인한 뒤 수정한다.
- 모든 변경은 `python3 -m py_compile myTeam.py`, baseline, frozen opponent league로 검증한다.

## 1단계: 독립 상대 풀 만들기

현재 `myTeam_v1.py`, `myTeam_v2.py`, `myTeam_v3.py`는 `myTeam.py`를 import하므로 독립 상대가 아니다. 상대 적응형 agent를 만들려면 frozen opponent pool이 먼저 필요하다.

### 구현 항목

- `frozenTeams/` 또는 `opponents/` 디렉터리 생성
- 과거 버전 코드를 완전 복사본으로 저장
- 다음 스타일의 독립 팀을 만든다.
  - baseline
  - balanced offense + defense
  - double pressure offense
  - hard defense
  - capsule rush
  - food rush
  - passive/stall
  - ambush defender

### 성공 기준

- 후보 팀들이 `myTeam.py`를 import하지 않는다.
- `myTeam.py` 수정이 frozen opponent 동작을 바꾸지 않는다.
- red/blue 양방향 자동 리그가 가능하다.

## 2단계: 자동 리그 스크립트 만들기

수동으로 몇 판 보는 방식은 부족하다. 여러 상대와 여러 seed에서 결과를 모아야 한다.

### 구현 항목

- `league.py` 또는 `run_league.py` 작성
- 지원 기능
  - red/blue 양방향 실행
  - 상대별 n판 실행
  - `defaultCapture`와 `RANDOM1`~`RANDOM20` 지원
  - 평균 점수, 승률, 무승부율 기록
  - 결과를 JSONL/CSV로 저장

### 성공 기준

- 한 명령으로 전체 상대 풀과 리그 실행 가능
- 결과에서 상대별 취약 구간을 바로 볼 수 있음

## 3단계: 이벤트 분석기 작성

강한 agent로 만들려면 왜 졌는지를 자동 분류해야 한다.

### 수집할 이벤트

- 우리 Pacman death 횟수
- 상대 Pacman kill 횟수
- 우리가 먹은 food 수
- 상대가 먹은 food 수
- capsule 먹은 횟수
- capsule 이후 scared ghost kill 성공 여부
- dead-end 진입 후 death 여부
- 경계 근처 왕복 횟수
- 최근 먹힌 food 위치와 수비 반응 시간
- STOP 횟수
- carrying food 상태에서 death 횟수

### 패배 원인 label 예시

- `over_aggressive_death`
- `failed_defense_tracking`
- `capsule_bait`
- `low_food_pressure`
- `endgame_bad_return`
- `border_loop`
- `dead_end_trap`
- `enemy_return_ghost_conversion`

### 성공 기준

- replay나 recorded actions로 경기 결과를 재생해 event summary 생성
- 패배 경기마다 주요 원인 후보를 자동 출력

## 4단계: OpponentProfile 추가

상대 적응형 agent의 중심 구조다. 게임 중 상대 행동을 관찰하고 상대 유형을 계속 업데이트한다.

### 저장할 정보

- 상대별 Pacman 상태 유지 시간
- 상대별 ghost 상태 유지 시간
- 상대가 우리 food를 먹은 속도
- 상대가 우리 capsule 근처로 온 횟수
- 상대가 중앙 경계 근처에 머문 시간
- 상대가 dead-end 입구나 choke point에 머문 시간
- 상대 death 횟수
- 상대 kill 횟수
- 상대 capsule 사용 횟수

### 상대 유형

- `DOUBLE_ATTACK`
  - 상대 둘 다 자주 Pacman이 된다.
- `HARD_DEFENSE`
  - 한 명 이상이 계속 중앙/캡슐/입구를 지킨다.
- `CAPSULE_RUSH`
  - capsule으로 빠르게 접근하거나 capsule 쪽 움직임이 잦다.
- `FOOD_RUSH`
  - 깊게 들어가 food를 빠르게 먹는다.
- `AMBUSH`
  - ghost가 우리 Pacman 예상 경로, dead-end 입구, 경계 귀환 칸에 오래 머문다.
- `PASSIVE`
  - 공격 빈도가 낮고 점수 변화가 적다.

### 성공 기준

- 초중반 200~500 tick 안에 상대 스타일을 대략 분류
- 분류가 틀려도 baseline 성능이 깨지지 않도록 conservative default 유지

## 5단계: 스타일별 정책 전환

상대 유형에 따라 `AdaptiveAgent._shouldDefend()`와 공격 평가 weight를 바꾼다.

### DOUBLE_ATTACK 대응

- 수비 담당을 더 오래 유지
- 최근 먹힌 food 추적 강화
- capsule 방어 priority 증가
- 공격수는 2개 먹고 빠지는 짧은 raid 선호

### HARD_DEFENSE 대응

- capsule 실제 거리 가중치 증가
- 같은 입구 반복 진입 금지
- 반대 lane으로 우회
- food cluster가 큰 쪽을 우선 공략

### CAPSULE_RUSH 대응

- 상대가 capsule 3~5칸 안이면 수비 전환
- capsule 주변 자체보다 capsule 접근 경로를 차단
- capsule을 먹힌 직후 scared 상태면 거리 벌리기

### FOOD_RUSH 대응

- 수비 담당 유지 시간 증가
- noisy distance 기반 추적 적용
- 우리 food cluster 쪽 순찰 강화

### AMBUSH 대응

- dead-end trap, 경계 귀환 trap, capsule bait 위험 보상 강화
- carrying food가 있으면 안전 귀환 우선
- 같은 경로 재진입 금지

### PASSIVE 대응

- foodLeft 패널티 증가
- 두 번째 agent도 일정 시간 이후 공격 가담
- 리드 후에는 수비 고정

## 6단계: Tactical Safety Check

모든 행동에 깊은 탐색을 넣으면 느릴 수 있으므로 위험 상황에서만 2~3 ply safety check를 적용한다.

### 발동 조건

- 우리 agent가 Pacman 상태
- ghost 거리 4 이하
- dead-end 또는 choke point 근처
- carrying food >= 2
- capsule 근처
- 경계 근처에서 enemy Pacman이 ghost로 전환 가능

### 체크할 내용

- 이 행동 후 다음 상대 턴에 죽을 수 있는가
- escape route가 하나뿐인가
- ghost가 입구를 막으면 대체 경로가 있는가
- 현재 food 1개 가치보다 death risk가 큰가
- capsule까지 실제 거리로 도달 가능한가

### 성공 기준

- 평균 step time이 안전하게 유지된다.
- carrying food death가 줄어든다.
- dead-end trap과 border conversion death가 줄어든다.

## 7단계: Noisy Distance 기반 수비 추론

보이지 않는 침입자를 최근 먹힌 food 하나로만 추적하는 것은 약하다. 가능한 위치 집합을 유지해야 한다.

### 구현 항목

- 상대별 possible positions set 유지
- noisy distance로 후보 위치 필터링
- 벽과 이동 가능성으로 후보 업데이트
- food가 먹히면 해당 위치 주변 후보 가중치 증가
- capsule 근처 후보 가중치 증가
- 수비 목표를 후보 위치 중심, capsule, food cluster로 선택

### 성공 기준

- 보이지 않는 침입자가 food를 연속으로 먹는 상황 감소
- 수비수가 capsule 주변에만 고정되는 현상 완화
- double attack 상대로 실점 감소

## 8단계: Endgame 정책 강화

마지막 300~500 tick에서는 일반 feature 평가보다 명시 정책이 더 안정적이다.

### 정책 예시

- 우리가 +3 이상이고 timeleft < 300이면 수비 우선
- carrying >= 2이고 timeleft < 400이면 귀환 보상 크게 증가
- 우리가 -3 이하이고 timeleft < 300이면 두 명 모두 공격
- 남은 food가 2개 이하이면 무리한 공격보다 수비/귀환
- 지고 있고 capsule이 남아 있으면 capsule rush 허용

### 성공 기준

- 후반 역전패 감소
- 이기고 있을 때 unnecessary death 감소
- 지고 있을 때 동점으로 끝나는 비율 감소

## 9단계: 검증 기준

각 단계 후 최소 검증은 다음과 같다.

```bash
python3 -m py_compile myTeam.py
python3 autograder.py -q
python3 capture.py -r myTeam -b baselineTeam -q -n 10
python3 capture.py -r baselineTeam -b myTeam -q -n 10
```

frozen opponent pool이 준비되면 다음을 추가한다.

```bash
python3 run_league.py --team myTeam --opponents frozenTeams --games 20
python3 run_league.py --team myTeam --opponents frozenTeams --layouts default,RANDOM1,RANDOM2,RANDOM3,RANDOM4,RANDOM5
```

### 목표 지표

- baseline: 95~100%
- frozen opponent 전체: 65~75% 이상
- 특정 상대 최저 승률: 40% 이하가 없도록 개선
- 평균 death 수 감소
- carrying food death 감소
- capsule 이후 kill/food conversion 증가
- 무승부율 감소

## 추천 구현 순서

1. frozen opponent pool 생성
2. 자동 리그 스크립트 작성
3. replay/event analyzer 작성
4. `OpponentProfile` 구조 추가
5. 상대 유형 분류 로직 추가
6. `_shouldDefend()`를 상대 유형 기반으로 수정
7. Adaptive 공격 평가에 style별 weight modifier 추가
8. tactical safety check 추가
9. noisy invader tracking 추가
10. endgame policy 강화

## 단계별 진행 현황

이 표는 작업이 끝날 때마다 반드시 갱신한다. 완료, 부분 완료, 미시작, 보류 중 하나로 상태를 적고, 검증 명령과 결과를 짧게 남긴다.

| 단계 | 상태 | 구현/검증 기록 |
| --- | --- | --- |
| 1. frozen opponent pool 생성 | 완료 | `frozenTeams/`에 `_frozen_core.py`, baseline copy, adaptive/balanced/pressure/hard defense/capsule rush/food rush/passive stall/ambush defender 팀을 생성했다. `myTeam.py` import 없음, `py_compile` 통과, 각 팀 `capture.py` 로드 확인 완료. |
| 2. 자동 리그 스크립트 작성 | 완료 | `run_league.py`를 추가했다. frozen opponent 자동 발견, red/blue 양방향, 상대별 n판, `defaultCapture` 및 `RANDOMn`, JSONL/CSV 저장, 상대별 summary 출력, replay 자동 정리를 지원한다. |
| 3. replay/event analyzer 작성 | 완료 | `analyze_replays.py`를 추가했다. replay 재생 기반으로 food/capsule/death/carrying death/dead-end/border-loop/STOP/defense response/capsule follow-up을 집계하고, `--team` 관점의 win/loss/tie 및 loss cause label을 출력한다. |
| 4. `OpponentProfile` 구조 추가 | 완료 | `myTeam.py` 공유 메모리에 상대별 visible/Pacman/ghost/capsule 접근/경계 대기/deep invade/ambush/death/kill event 카운터를 추가했다. |
| 5. 상대 유형 분류 로직 추가 | 완료 | `DOUBLE_ATTACK`, `HARD_DEFENSE`, `CAPSULE_RUSH`, `FOOD_RUSH`, `AMBUSH`, `PASSIVE` 점수 기반 분류를 추가했다. 초반에는 `UNKNOWN`으로 두어 오분류 영향을 줄인다. |
| 6. 상대 유형 기반 `_shouldDefend()` 수정 | 완료 | 공격형 상대는 수비 담당을 유지하고, 방어/소극형 상대는 score가 낮거나 동점 정체일 때 두 번째 agent가 공격에 가담하도록 수정했다. food rush/double attack 상황에서는 수비 target도 food cluster 또는 분산 invader 추격을 사용한다. |
| 7. style별 공격 weight modifier 추가 | 완료 | `OFFENSE_ADAPTIVE`에만 style별 weight multiplier와 작은 상황별 공격 보정을 적용했다. 오분류로 baseline이 흔들리지 않도록 strong evidence gate를 둔다. |
| 8. tactical safety check 추가 | 완료 | visible ghost가 가까운 공격 상황에서 escape route, dead-end, capsule 도달성, carrying food 위험을 근사 평가하는 safety check를 추가했다. |
| 9. noisy invader tracking 추가 | 완료 | 상대별 possible position set을 유지하고 noisy distance, food/capsule 소실 이벤트로 후보를 좁혀 수비 target에 반영한다. |
| 10. endgame policy 강화 | 완료 | `timeleft`, score, carrying, foodLeft 기반 귀환/공격 전환 정책을 `AdaptiveAgent`에 추가했다. baseline 20/20은 유지했지만, multi-layout 샘플에서 capsule/food/pressure 계열 약점이 남아 있다. |

## 단계 완료 기록 템플릿

새 단계가 끝나면 아래 형식으로 이 문서에 기록한다.

```text
### YYYY-MM-DD 단계 N 완료 기록

- 상태: 완료 / 부분 완료 / 보류
- 구현 요약:
- 수정 파일:
- 검증 명령:
- 결과:
- baseline 영향:
- 남은 문제:
- 다음 단계:
```

### 2026-05-20 단계 1 완료 기록

- 상태: 완료
- 구현 요약:
  - `frozenTeams/` 디렉터리를 만들고 현재 `myTeam.py`를 `_frozen_core.py`로 복사해 frozen core를 고정했다.
  - `baselineTeam.py`를 `frozen_baseline.py`로 복사했다.
  - `_frozen_core.py`만 import하는 독립 wrapper 팀을 만들었다.
  - 생성 팀: `frozen_adaptive.py`, `frozen_balanced.py`, `frozen_pressure.py`, `frozen_hard_defense.py`, `frozen_capsule_rush.py`, `frozen_food_rush.py`, `frozen_passive_stall.py`, `frozen_ambush_defender.py`.
  - 사용법과 팀 목록을 `frozenTeams/README.md`에 기록했다.
- 수정 파일:
  - `frozenTeams/_frozen_core.py`
  - `frozenTeams/frozen_baseline.py`
  - `frozenTeams/frozen_adaptive.py`
  - `frozenTeams/frozen_balanced.py`
  - `frozenTeams/frozen_pressure.py`
  - `frozenTeams/frozen_hard_defense.py`
  - `frozenTeams/frozen_capsule_rush.py`
  - `frozenTeams/frozen_food_rush.py`
  - `frozenTeams/frozen_passive_stall.py`
  - `frozenTeams/frozen_ambush_defender.py`
  - `frozenTeams/README.md`
- 검증 명령:
  - `rg -n "from myTeam|import myTeam" frozenTeams`
  - `python3 -m py_compile frozenTeams/*.py`
  - `python3 capture.py -r myTeam -b frozenTeams/<team> -q -i 40`
- 결과:
  - `myTeam.py` import 없음.
  - frozen team 전체 문법 검사 통과.
  - 모든 frozen team이 `capture.py`에서 로드됨.
- baseline 영향:
  - `myTeam.py`는 수정하지 않았으므로 baseline 성능 영향 없음.
- 남은 문제:
  - 아직 자동 리그 스크립트는 없다.
  - frozen team별 장기 승률/약점 통계는 다음 단계에서 수집해야 한다.
- 다음 단계:
  - 2단계 자동 리그 스크립트 작성.

### 2026-05-20 단계 2 완료 기록

- 상태: 완료
- 구현 요약:
  - `run_league.py`를 추가했다.
  - 기본적으로 `frozenTeams/frozen_*.py`를 자동 발견한다.
  - `--roles both|red|blue`로 red/blue 양방향 실행을 지원한다.
  - `--games`, `--time`, `--layouts`로 상대별 반복 수, 게임 길이, layout 목록을 제어한다.
  - 결과를 JSONL과 CSV로 저장한다.
  - 실행 후 상대별 win/loss/tie, win rate, tie rate, 평균 점수, worst segment summary를 출력한다.
  - `capture.py`가 생성하는 replay 파일은 기본적으로 실행 후 자동 삭제하고, 필요하면 `--keep-replays`로 보존할 수 있다.
  - 프로젝트의 `RANDOMn` layout 생성 경로가 Python 3에서 실패하는 문제를 피하기 위해, `run_league.py`가 `RANDOMn`을 임시 capture layout 파일로 materialize해서 실행한다.
- 수정 파일:
  - `run_league.py`
  - `ADAPTIVEAGENTPLAN.md`
- 검증 명령:
  - `python3 -m py_compile run_league.py`
  - `python3 run_league.py --opponents frozenTeams/frozen_baseline,frozenTeams/frozen_balanced --games 1 --time 40 --layouts defaultCapture --jsonl /tmp/project3_league_test.jsonl --csv /tmp/project3_league_test.csv`
  - `python3 run_league.py --opponents frozenTeams/frozen_baseline --games 1 --time 40 --layouts RANDOM1 --roles red --jsonl /tmp/project3_league_random_test.jsonl --csv /tmp/project3_league_random_test.csv`
  - `python3 run_league.py --games 1 --time 40 --layouts defaultCapture --roles red --jsonl /tmp/project3_league_all_test.jsonl --csv /tmp/project3_league_all_test.csv`
- 결과:
  - 문법 검사 통과.
  - JSONL/CSV 생성 확인.
  - red/blue 양방향 실행 확인.
  - `RANDOM1` layout 실행 확인.
  - frozen opponent pool 전체 자동 발견 및 실행 확인.
- baseline 영향:
  - `myTeam.py`는 수정하지 않았으므로 baseline 성능 영향 없음.
- 남은 문제:
  - 아직 replay/event analyzer가 없으므로 패배 원인 자동 분류는 하지 못한다.
  - 현재 리그 스크립트는 capture.py 출력 기반으로 승패/점수만 집계한다.
- 다음 단계:
  - 3단계 replay/event analyzer 작성.

### 2026-05-20 단계 3 완료 기록

- 상태: 완료
- 구현 요약:
  - `analyze_replays.py`를 추가했다.
  - `capture.py` replay pickle을 다시 재생해 event summary를 생성한다.
  - `--team`으로 지정한 팀 관점에서 win/loss/tie와 주요 실패 원인 label을 출력한다.
  - 집계 이벤트: food, capsule, Pacman death, carrying death, carrying lost, dead-end entry/death, enemy return ghost conversion death, late death, border loop tick, STOP, kill score event, defense food lost, defense response time, unresolved defense event, capsule follow-up food/kill/death.
  - 결과를 터미널 표, JSONL, CSV로 출력한다.
- 수정 파일:
  - `analyze_replays.py`
  - `ADAPTIVEAGENTPLAN.md`
- 검증 명령:
  - `python3 -m py_compile analyze_replays.py`
  - `python3 capture.py -r myTeam -b frozenTeams/frozen_baseline --red-name myTeam --blue-name frozen_baseline -q -i 80`
  - `python3 analyze_replays.py 'replay/*.replay' --team myTeam --jsonl /tmp/project3_replay_analysis.jsonl --csv /tmp/project3_replay_analysis.csv`
  - `python3 capture.py -r frozenTeams/frozen_food_rush -b myTeam --red-name frozen_food_rush --blue-name myTeam -q -i 300`
  - `python3 capture.py -r frozenTeams/frozen_pressure -b myTeam --red-name frozen_pressure --blue-name myTeam -q -i 300`
  - `python3 analyze_replays.py 'replay/*.replay' --team myTeam --jsonl /tmp/project3_replay_analysis_many.jsonl --csv /tmp/project3_replay_analysis_many.csv`
  - `python3 analyze_replays.py 'replay/frozen_food_rush_vs_myTeam_*.replay' --team frozen_food_rush --jsonl /tmp/project3_replay_loss_analysis.jsonl --csv /tmp/project3_replay_loss_analysis.csv`
- 결과:
  - 문법 검사 통과.
  - replay 재생 및 event summary 생성 확인.
  - win/tie/loss 관점 분석 확인.
  - loss cause label 예시 출력 확인: `failed_defense_tracking|low_food_pressure|border_loop`.
  - JSONL/CSV 생성 확인.
- baseline 영향:
  - `myTeam.py`는 수정하지 않았으므로 baseline 성능 영향 없음.
- 남은 문제:
  - 분석기는 replay 사후 분석 도구다. 아직 agent 내부에서 상대 profile을 실시간으로 만들지는 않는다.
  - defense response time은 food가 먹힌 위치 주변에 ghost가 도달하는 근사치다.
- 다음 단계:
  - 4단계 `OpponentProfile` 구조 추가.

### 2026-05-20 단계 4~6 완료 기록

- 상태: 완료
- 구현 요약:
  - `myTeam.py`에 `OpponentProfile` 공유 메모리를 추가했다.
  - 상대별 visible/Pacman/ghost/deep invade/capsule 접근/경계 대기/ambush/death/kill event를 누적한다.
  - 방어 food와 capsule이 사라진 이벤트를 최근 window로 저장한다.
  - 상대 스타일을 `DOUBLE_ATTACK`, `HARD_DEFENSE`, `CAPSULE_RUSH`, `FOOD_RUSH`, `AMBUSH`, `PASSIVE`, `UNKNOWN`으로 점수화해 분류한다.
  - `AdaptiveAgent._shouldDefend()`가 스타일을 읽어 공격형 상대에게는 수비 담당을 유지하고, 방어/소극형 상대에게는 두 번째 agent의 공격 가담을 허용한다.
  - `FOOD_RUSH`/`DOUBLE_ATTACK` 수비 중에는 capsule 고정 대신 방어 food cluster와 분산 invader 추격을 사용한다.
- 수정 파일:
  - `myTeam.py`
  - `ADAPTIVEAGENTPLAN.md`
- 검증 명령:
  - `python3 -m py_compile myTeam.py`
  - `python3 autograder.py -q`
  - `python3 run_league.py --games 1 --time 700 --layouts defaultCapture --roles both --jsonl /tmp/stage456_final_league.jsonl --csv /tmp/stage456_final_league.csv --fix-seed`
  - `python3 analyze_replays.py replay/frozen_food_rush_vs_myTeam_20260520_232301_093.replay --team myTeam --jsonl /tmp/stage456_food_loss_analysis2.jsonl --csv /tmp/stage456_food_loss_analysis2.csv`
- 결과:
  - 문법 검사 통과.
  - baseline autograder 20/20, 최종 승률 100% 유지.
  - frozen baseline은 red/blue 모두 승리.
  - frozen ambush defender, hard defense, passive stall은 red/blue 모두 승리.
  - fixed-seed 단판 기준 frozen adaptive/balanced/capsule rush/pressure 일부 role에서 -1점 또는 동점 약점이 남았다.
  - frozen food rush blue 패배 원인은 death가 아니라 `low_food_pressure|border_loop`였고, 최종 상태에서는 fixed-seed 단판 동점까지 회복했다.
- baseline 영향:
  - 공격적인 실험 조건을 되돌린 뒤 baseline 100%를 유지했다.
- 남은 문제:
  - blue side에서 입구를 막는 상대 ghost를 우회해 1점 이상을 만드는 공격 weight modifier가 아직 없다.
  - frozen pressure처럼 lane 분산 공격을 강하게 하는 상대에게 style별 offense modifier와 endgame 정책이 필요하다.
  - 현재 분류는 관측 기반 카운터이며 noisy distance 기반 hidden invader 추론은 아직 없다.
- 다음 단계:
  - 7단계 style별 공격 weight modifier 추가.
  - 이후 tactical safety check와 noisy invader tracking을 별도 단계로 진행한다.

### 2026-05-20 단계 7 완료 기록

- 상태: 완료
- 구현 요약:
  - `myTeam.py`에 `STYLE_OFFENSE_MULTIPLIERS`를 추가했다.
  - `OFFENSE_ADAPTIVE`를 직접 수정하지 않고, 공격 평가 시 복사본에 style별 배율을 적용한다.
  - `BalancedOffense`, `PressureNorth`, `PressureSouth` 같은 실험용 profile에는 보정을 적용하지 않는다.
  - `_styleModifierActive()` gate를 추가해 style 분류만으로는 공격 weight가 바뀌지 않게 했다.
  - 실제 방어 food/capsule 손실, 우리 death, border linger, 점수/시간 조건 등 강한 증거가 있을 때만 modifier가 켜진다.
  - `DOUBLE_ATTACK`, `FOOD_RUSH`, `CAPSULE_RUSH`, `HARD_DEFENSE`, `AMBUSH`, `PASSIVE`별로 food/capsule/home/dead-end/depth/stop/reverse weight를 작게 조정한다.
  - 배율로 표현하기 어려운 상황은 `_styleOffenseAdjustment()`에서 작은 보상/벌점으로 처리한다.
- 수정 파일:
  - `myTeam.py`
  - `ADAPTIVEAGENTPLAN.md`
- 검증 명령:
  - `python3 -m py_compile myTeam.py`
  - `python3 autograder.py -q`
  - `python3 run_league.py --games 1 --time 700 --layouts defaultCapture --roles both --jsonl /tmp/stage7_final_league.jsonl --csv /tmp/stage7_final_league.csv --fix-seed`
  - `python3 capture.py -r myTeam -b frozenTeams/frozen_pressure --red-name myTeam --blue-name frozen_pressure -q -i 700 -f`
  - `python3 analyze_replays.py replay/myTeam_vs_frozen_pressure_20260520_233411_671.replay --team myTeam --jsonl /tmp/stage7_pressure_loss_analysis.jsonl --csv /tmp/stage7_pressure_loss_analysis.csv`
- 결과:
  - 문법 검사 통과.
  - baseline autograder 20/20, 최종 승률 100% 유지.
  - frozen baseline은 red/blue 모두 승리.
  - frozen food rush는 red/blue 모두 승리해 이전 blue 동점/패배 문제가 개선됐다.
  - frozen ambush defender, hard defense, passive stall은 red/blue 모두 승리.
  - frozen pressure red는 -7로 패배, blue는 동점이었다.
  - pressure 패배 분석 결과: 우리 food 7, capsule 1, death 0이지만 defense food lost 14, defense unresolved 10으로 `failed_defense_tracking|border_loop`가 핵심 원인이다.
- baseline 영향:
  - 초기에는 style modifier가 오분류로 baseline을 흔들어 18/20, 13/20까지 떨어졌으나, evidence gate를 추가한 뒤 20/20으로 복구했다.
- 남은 문제:
  - frozen pressure류 double-lane 공격은 offense weight보다 hidden invader tracking과 수비 목표 추론이 병목이다.
  - hard defense 입구 봉쇄를 안정적으로 뚫는 route 다양화는 아직 제한적이다.
- 다음 단계:
  - 8단계 tactical safety check 또는 9단계 noisy invader tracking 중 하나를 선택해 진행한다.
  - 현재 pressure 패배 원인만 보면 9단계 noisy invader tracking 우선순위가 높다.

### 2026-05-20 단계 9 완료 기록

- 상태: 완료
- 구현 요약:
  - `myTeam.py`의 `OpponentProfile`에 `possiblePositions`, `recentInferenceEvents`, `lastInferenceTimeleft`를 추가했다.
  - 상대별 possible position set을 유지하고, 보이는 상대는 정확한 위치로 collapse한다.
  - 보이지 않는 상대는 이전 후보 위치를 1-step 확장한 뒤 `gameState.getAgentDistances()`와 `getDistanceProb()`로 noisy distance 필터링한다.
  - 우리 방어 food/capsule이 사라지면 해당 위치 주변 후보를 강하게 좁히고 최근 inference event로 저장한다.
  - `_inferredInvaderTarget()`을 추가해 최근 사건, 후보 spread, food/capsule 위협도, 내 위치를 함께 보고 수비 target을 고른다.
  - `_defenseTarget()`이 `lastEaten` 다음 우선순위로 inferred invader target을 사용한다.
- 수정 파일:
  - `myTeam.py`
  - `ADAPTIVEAGENTPLAN.md`
- 검증 명령:
  - `python3 -m py_compile myTeam.py`
  - `python3 autograder.py -q`
  - `python3 run_league.py --opponents frozenTeams/frozen_pressure --games 2 --time 700 --layouts defaultCapture --roles both --jsonl /tmp/stage9_pressure.jsonl --csv /tmp/stage9_pressure.csv --fix-seed`
  - `python3 run_league.py --games 1 --time 700 --layouts defaultCapture --roles both --jsonl /tmp/stage9_league.jsonl --csv /tmp/stage9_league.csv --fix-seed`
- 결과:
  - 문법 검사 통과.
  - baseline autograder 20/20, 평균 step time 약 0.001초로 통과.
  - frozen pressure 전용 4판에서 blue role은 1승 1패로 개선됐고, red role은 여전히 약했다.
  - 전체 fixed-seed 단판 리그에서 frozen food rush는 red/blue 모두 승리 유지.
- baseline 영향:
  - noisy tracking 추가 후 baseline 100% 유지.
- 남은 문제:
  - pressure red 패배는 여전히 남아 있다.
  - 일부 blue role에서 low food pressure가 남아 있어 단순 수비 추론만으로는 해결이 부족하다.
- 다음 단계:
  - 요청 순서에 따라 8단계 tactical safety check를 구현한다.

### 2026-05-20 단계 8 완료 기록

- 상태: 완료
- 구현 요약:
  - `_tacticalSafetyValue()`를 추가했다.
  - 모든 행동에 깊은 탐색을 넣지 않고, visible dangerous ghost가 있는 Pacman 상태에서만 발동한다.
  - ghost 거리, safe escape route 수, dead-end depth, capsule 거리, carrying food, home distance를 근사적으로 반영한다.
  - 기존 `_adaptiveDeadEndTrapValue()`와 `_adaptiveEnemyReturnThreatValue()` 뒤에 추가 safety value로 연결했다.
  - 너무 약한 safety 조건은 baseline을 18/20까지 흔들어, baseline 20/20이 나온 보수적 조건으로 되돌렸다.
- 수정 파일:
  - `myTeam.py`
  - `ADAPTIVEAGENTPLAN.md`
- 검증 명령:
  - `python3 -m py_compile myTeam.py`
  - `python3 autograder.py -q`
  - `python3 run_league.py --games 1 --time 700 --layouts defaultCapture --roles both --jsonl /tmp/stage98_final_league2.jsonl --csv /tmp/stage98_final_league2.csv --fix-seed`
  - `python3 capture.py -r frozenTeams/frozen_balanced -b myTeam --red-name frozen_balanced --blue-name myTeam -q -i 700 -f`
  - `python3 analyze_replays.py replay/frozen_balanced_vs_myTeam_20260520_234245_014.replay --team myTeam --jsonl /tmp/stage98_balanced_loss.jsonl --csv /tmp/stage98_balanced_loss.csv`
- 결과:
  - 문법 검사 통과.
  - 최종 baseline autograder 20/20, 승률 100% 유지.
  - frozen baseline, food rush, hard defense, passive stall은 fixed-seed red/blue 모두 승리.
  - frozen pressure는 blue role 승리, red role -7 패배가 남았다.
  - frozen balanced blue loss 분석: death는 없고 `failed_defense_tracking|low_food_pressure|border_loop`가 원인이다.
- baseline 영향:
  - 최종 보수적 safety 조건에서 baseline 100% 유지.
- 남은 문제:
  - pressure/balanced류에 대해 수비 추론만으로는 점수 압박이 부족하다.
  - blue side에서 1~5점 차로 지는 frozen adaptive/balanced/capsule rush 계열은 후반 risk-on/endgame 정책 보강이 필요하다.
- 다음 단계:
  - 10단계 endgame policy 강화.
  - 특히 timeleft < 500, score <= 0, foodLeft > 2일 때 두 번째 agent 공격 가담과 carrying return policy를 더 명시적으로 조정한다.

### 2026-05-20 단계 10 완료 기록

- 상태: 완료
- 구현 요약:
  - `AdaptiveAgent` 공격 평가에 `_endgameOffenseValue()`를 추가했다.
  - 후반에는 score, carrying food, timeleft, foodLeft를 보고 귀환/food 압박/capsule 압박을 명시적으로 보정한다.
  - 이기고 있는 후반에는 carrying food 귀환과 위험 ghost 회피를 더 강하게 본다.
  - 지고 있는 후반에는 food cluster와 capsule 접근을 더 보지만, 공격형 상대가 우리 food를 빠르게 압박하는 상황에서는 수비 담당을 과하게 빼지 않도록 조건을 좁혔다.
  - `_shouldDefend()`에 후반 score 기반 역할 전환을 추가하되, `DOUBLE_ATTACK`, `FOOD_RUSH`, `CAPSULE_RUSH` 계열 상대로는 기존 수비 유지 정책을 우선시한다.
- 수정 파일:
  - `myTeam.py`
  - `ADAPTIVEAGENTPLAN.md`
- 검증 명령:
  - `python3 -m py_compile myTeam.py`
  - `python3 autograder.py -q`
  - `python3 run_league.py --games 1 --time 700 --layouts defaultCapture --roles both --jsonl /tmp/stage10_final_confirm.jsonl --csv /tmp/stage10_final_confirm.csv --fix-seed`
  - `python3 run_league.py --games 1 --time 700 --layouts defaultCapture,RANDOM1,RANDOM2 --roles both --jsonl /tmp/stage10_multilayout_sample.jsonl --csv /tmp/stage10_multilayout_sample.csv --fix-seed`
  - `python3 analyze_replays.py replay/myTeam_vs_frozen_pressure_20260520_235415_963.replay replay/frozen_adaptive_vs_myTeam_20260520_235415_882.replay replay/frozen_balanced_vs_myTeam_20260520_235415_857.replay --team myTeam --jsonl /tmp/stage10_loss_analysis.jsonl --csv /tmp/stage10_loss_analysis.csv`
- 결과:
  - 문법 검사 통과.
  - baseline autograder 20/20, 최종 승률 100%, 평균 step time 약 0.001초 유지.
  - defaultCapture fixed-seed frozen 리그:
    - frozen baseline, hard defense, passive stall은 red/blue 모두 승리.
    - frozen food rush는 red 승리, blue 동점.
    - frozen pressure는 blue 승리, red -7 패배.
    - frozen adaptive/balanced/capsule rush는 red 승리, blue 패배.
  - defaultCapture/RANDOM1/RANDOM2 샘플 리그:
    - hard defense에는 6/6 승리.
    - baseline에는 5/6 승리, RANDOM2 blue에서 -2 패배.
    - capsule rush 1/6, food rush 2/6, pressure 2/6으로 layout 변화에 취약했다.
  - 대표 패배 replay 분석:
    - frozen adaptive blue loss: `failed_defense_tracking|low_food_pressure|border_loop`, food 2, death 0.
    - frozen balanced blue loss: `failed_defense_tracking|low_food_pressure|border_loop`, food 2, death 0.
    - frozen pressure red loss: `failed_defense_tracking|border_loop`, food 7, capsule 1, death 0.
- baseline 영향:
  - 최종 10단계 조건에서는 baseline autograder 100%를 유지했다.
  - 다만 generated RANDOM2 샘플에서는 baseline blue -2 패배가 있어 전체 layout 일반화는 아직 충분하지 않다.
- 남은 문제:
  - 패배가 death 때문이 아니라 낮은 food 압박과 border loop에서 나온다.
  - blue side 공격 전환, 입구 선택 다양화, capsule rush 대응은 아직 1등권이라고 단정하기 어렵다.
  - noisy tracking은 도움을 주지만 pressure red처럼 양쪽 lane을 계속 압박하는 상대를 완전히 막지는 못한다.
- 다음 단계:
  - 10단계까지 계획은 완료했다.
  - 1등을 더 현실적으로 노리려면 다음 사이클에서 `layout-aware entry selection`, `blue-side attack opening`, `capsule rush counter`, `multi-layout weight tuning`을 별도 계획으로 진행해야 한다.

## 다음 작업 시작 시 체크리스트

- `ADAPTIVEAGENTPLAN.md`를 먼저 읽는다.
- `myTeam.py`의 현재 baseline 성능을 확인한다.
- 새 기능은 한 번에 하나만 넣는다.
- 변경 전후로 event 분석을 비교한다.
- baseline 100%가 깨지면 원인을 확인하고 조건부 적용으로 좁힌다.
- frozen opponent에 대한 개선이 실제로 독립 상대에게 적용되는지 확인한다.
