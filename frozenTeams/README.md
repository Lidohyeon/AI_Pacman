# Frozen Opponent Pool

이 디렉터리는 `myTeam.py` 변경에 영향을 받지 않는 독립 상대 팀 모음이다.

`_frozen_core.py`는 이 시점의 `myTeam.py`를 복사한 frozen core이며, wrapper 팀들은 `myTeam.py`가 아니라 `_frozen_core.py`만 import한다.

## 팀 목록

- `frozen_baseline.py`: Berkeley baseline copy
- `frozen_adaptive.py`: 현재 AdaptiveAgent frozen copy
- `frozen_balanced.py`: BalancedOffense + BalancedDefense
- `frozen_pressure.py`: PressureNorth + PressureSouth
- `frozen_hard_defense.py`: 수비 유지가 강한 팀
- `frozen_capsule_rush.py`: capsule 접근 가중치가 높은 팀
- `frozen_food_rush.py`: food 압박과 깊은 침투를 선호하는 팀
- `frozen_passive_stall.py`: 리드/동점에서 방어적으로 버티는 팀
- `frozen_ambush_defender.py`: 중앙 경계 ambush 수비를 유지하는 팀

## 실행 예시

```bash
python3 capture.py -r myTeam -b frozenTeams/frozen_balanced -q -n 5
python3 capture.py -r frozenTeams/frozen_pressure -b myTeam -q -n 5
```
