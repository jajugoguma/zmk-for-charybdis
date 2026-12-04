# Charybdis MINI36-RGB-EC11 — DYA Studio 적용 안내

## 상태와 범위

- 원본: https://github.com/Vzhao-L/zmk-for-charybdis/tree/charybdis-MINI36-RGB-EC11
- 원본 커밋: `8a66e81ff6bd62fdf546ed249681af3bea4be9e2`
- 작업 브랜치: `feature/dya-studio`
- 오른쪽 = BLE central / USB 호스트 연결 / PMW3610. 왼쪽 = BLE peripheral.
- 원본 `config/charybdis.keymap`은 바이트 단위로 변경하지 않았습니다. GPIO/매트릭스/LED 배선도 유지했습니다.
- **좌/우/설정 초기화 UF2 실제 빌드 성공. 실제 키보드 플래시, USB/BLE Studio 연결, 센서 이동, 전원 소비, 재부팅 후 저장 유지 실기 검증은 하지 않았습니다.**
- GitHub 저장소 생성·업로드·PR·실제 키보드 플래시는 하지 않았습니다.

## 추가한 기능

### 콤보 추가 timeout 수정본

이 수정본은 기존 배포의 Studio RPC 스택을 **4096 → 8192 bytes**로 늘렸습니다.
16개 슬롯의 `ListCombosResponse`를 읽는 동기 호출 경로를 같은 ARM 컴파일러의
`-fstack-usage`와 생성 어셈블리로 확인한 결과, 콤보가 하나 이상 있을 때
중첩 프레임 합계만 최소 **4192 bytes**였습니다. 더 깊은 함수 호출을 제외해도
기존 한도를 초과하므로, 빈 목록 조회는 되다가 추가 직후 목록을 다시 읽을 때
Studio 응답이 끊길 수 있는 구성입니다.

또한 콤보 RPC가 custom settings를 수정할 때 발생하는 중복 알림을 억제합니다.
동일한 USB CDC 통로에서 이 알림이 진행 중인 RPC 응답과 경합/기아를 일으킬 수
있다는 점이 pinned custom-settings 소스에 명시되어 있지만, 콤보 RPC 어댑터에는
해당 guard가 빠져 있었습니다. `firmware-fixes/`의 로컬 Zephyr 모듈은 원본의
콤보 core/프로토콜은 그대로 쓰고, RPC 어댑터만 guard가 있는 버전으로 교체합니다.
워크스페이스 의존성을 수동 수정하는 방식이 아니므로 새 checkout에서도 재현됩니다.

**이전 DYA 통합본을 이미 양쪽에 설치한 경우 이번에는 오른쪽 UF2만 업데이트하면 됩니다.**
컴파일된 설정을 이전 배포와 비교하여 RPC stack size와 로컬 수정 모듈의 활성 표시만 바뀐 것을 확인했습니다.
추가 코드 변경은 위 RPC 알림 guard입니다.
키맵, upstream 모듈 버전, GPIO, 설정 저장 위치/형식은 바꾸지 않았습니다.
`settings_reset.uf2`를 설치하거나 기존 설정을 초기화할 필요가 없습니다.
오른쪽을 다시 연결한 후 콤보 추가 → Save → 앱 재연결 → 전원 재시작 후
유지 여부를 확인하세요. 실기에서 timeout이 사라지는지는 아직 사용자 검증이 필요합니다.

1. DYA Studio에서 실시간 편집하는 런타임 콤보 **16개 슬롯**. 초기 슬롯은 비어 있습니다.
2. 트랙볼 `pointer` 프로세서: 감도 배율, 회전, 축 설정, 임시 마우스 레이어 등.
3. 트랙볼 `scroll` 프로세서: 스크롤 배율, 적용 레이어, 축 스냅, 관성 등.
4. PMW3610 센서 설정: CPI, 축 교환/반전, 보고 간격, 절전/스마트 알고리즘. 센서 ID는 `ball`; 예: `cpi@ball`.
5. 변경값 저장을 위한 custom settings / Studio RPC.

DYA Studio: https://studio.dya.cormoran.works

### 기본 동작과 원본과의 차이

- CPI 3000, 포인터 배율 `1/4`로 원본의 명목 감도를 유지했습니다.
- 원본 `ORIENTATION_90 + INVERT_X`의 출력 `(-raw_y, -raw_x)`를 새 드라이버의 `SWAP_XY + INVERT_X + INVERT_Y`로 옮겼습니다.
- 1번 레이어에서 `scroll`이 XY를 휠로 바꾼 뒤 `pointer`를 거칩니다. 휠 이벤트는 포인터 배율로 다시 나뉘지 않습니다.
- 스크롤 배율 기본값은 `1/70`, 세로 부호는 기존 드라이버 기본값에 맞췄습니다.
- 이전 드라이버는 정수 나눗셈/스크롤 임계값 및 축 우선순위를 사용했습니다. 새 프로세서는 소수 잔여량 추적/대각선 스크롤이 가능하므로 **체감이 완전히 같다고 보장하지 않습니다.** DYA에서 조정하세요.
- 이전의 소프트웨어 polling 구현 대신 최소 보고 간격 8ms를 설정했습니다. 인터럽트 처리/전력 특성이 동일하지는 않습니다.
- 이전 드라이버는 가장 높은 레이어가 1일 때 스크롤했습니다. 런타임 프로세서는 선택한 레이어가 활성화되어 있는지 확인하므로, 레이어를 겹쳐 활성화하는 사용자 설정에서는 차이가 있을 수 있습니다.
- 원본의 두 EC11 DT 노드는 이미 `disabled`였습니다. 배선/바인딩/비활성 상태를 그대로 보존했습니다. 이 작업으로 인코더를 새로 활성화하지 않았습니다. 해당 노드를 추후 활성화하면 드라이버가 자동 선택되고 global-thread trigger가 기본값으로 적용됩니다.

## 펌웨어 파일

- `firmware/charybdis_left.uf2`: 왼쪽에만 설치.
- `firmware/charybdis_right.uf2`: 오른쪽 트랙볼 쪽에만 설치.
- `recovery/settings_reset.uf2`: **복구 전용. 평상시 설치하지 마세요. 페어링/Studio 키맵/설정을 삭제합니다.**
- `SHA256SUMS`: 배포 UF2 세 파일의 SHA-256. 배포 루트에서 `sha256sum -c SHA256SUMS`를 사용하세요.
- 소스 저장소에서 직접 빌드하면 위 파일은 모두 `dist/`에 생성됩니다.

## 설치 전 백업

1. 현재 사용하던 원본 UF2와 키맵 소스를 별도로 보관하세요.
2. 기존 Studio에서 키맵을 수정했다면 가능한 방식으로 내보내거나 화면/설정을 백업하세요. 소스 기본 키맵과 장치에 저장된 키맵은 다를 수 있습니다.
3. `CURRENT.UF2`를 제공하는 부트로더라면 그 파일도 복사해 보관할 수 있습니다.
4. 이 버전은 공식 v0.3에서 custom RPC 대응 ZMK + Zephyr 4.1로 옮긴 버전입니다. 양쪽을 같은 버전으로 업데이트해야 합니다.

## 설치 및 연결

1. 키보드 왼쪽을 원래 쓰던 방법으로 부트로더 모드로 전환합니다. 보통 리셋 버튼 더블클릭이며, 보드/부트로더에 따라 다를 수 있습니다.
2. 나타난 UF2 드라이브에 `charybdis_left.uf2`만 복사합니다.
3. 오른쪽도 같은 방법으로 `charybdis_right.uf2`만 복사합니다. **초기화 UF2는 복사하지 않습니다.**
4. 양쪽을 켜고 오른쪽을 데이터 통신 가능한 USB 케이블로 컴퓨터에 연결합니다.
5. 데스크톱 Chrome/Edge에서 DYA Studio를 열고 USB/Web Serial 연결을 선택합니다. 오른쪽 키보드의 시리얼 포트를 선택합니다. 첫 검증은 BLE보다 USB를 권장합니다.
6. 키맵/레이어/왼쪽 키 입력/마우스 버튼/트랙볼 방향부터 확인합니다.
7. `Keymap` 페이지의 `Combos`에서 테스트용 콤보 하나를 설정하고 적용/저장한 뒤 동작을 확인합니다. 기본 입력을 방해하지 않는 조합을 고르세요.
8. `Trackball`에서 `pointer`와 `scroll`이 보이는지 확인하고 각각 조정합니다. 스크롤 기본 적용 레이어는 1입니다.
9. 같은 페이지의 PMW3610 driver 설정에서 CPI 등 `ball` 센서 값을 조정합니다. 센서 변경은 custom settings의 저장/취소 상태를 확인하세요.
10. 설정을 저장하고 전원을 다시 켠 후 다시 읽어 실제 저장 유지를 확인합니다. 입력 프로세서 쓰기와 센서 custom settings의 저장 방식은 UI별로 다릅니다. 화면 값이 바뀐 것만으로 영구 저장을 확정하지 마세요.

### 보안 정책

원본과 동일하게 `CONFIG_ZMK_STUDIO_LOCKING=n`, `CONFIG_ZMK_STUDIO_LOCK_ON_DISCONNECT=n`을 유지했습니다. 즉, Studio 연결에서 물리 키 잠금 해제를 요구하지 않는 구성입니다. 신뢰하는 컴퓨터/사이트에서만 연결하세요. 잠금을 활성화하려면 먼저 키맵에 `&studio_unlock`을 넣고 빌드해야 합니다. 현재 원본 키맵에는 그 바인딩이 없습니다. 앱에서 수동으로 잠갔다면 재부팅으로 초기 unlocked 상태로 돌아갑니다.

센서의 **raw register write / frame capture RPC는 비활성화**했습니다. 요청한 CPI/절전/축 설정은 generic custom-settings RPC로 바꿀 수 있습니다. 따라서 sensor diagnostics/frame 화면이 없더라도 트랙볼 설정 실패를 뜻하지 않습니다.

## 문제 발생 시

- DYA에서 트랙볼/콤보 페이지가 비어 있으면 오른쪽 펌웨어와 연결 포트가 맞는지 먼저 확인하세요. 일반 ZMK Studio용 펌웨어나 왼쪽 USB가 아닙니다.
- 움직임 방향이 다르면 PMW3610의 swap/invert와 프로세서의 rotation/invert를 구분하여 하나씩 바꾸세요. 두 곳에서 중복 반전하면 헷갈릴 수 있습니다.
- 포인터 배율만 바꿔도 스크롤은 별도 `scroll` 배율을 사용합니다.
- 업데이트 뒤 좌우 또는 PC BLE 연결이 안 되면 양쪽이 같은 버전인지 확인하고 전원을 껐다 켜세요. 버전 이동으로 재페어링이 필요할 수 있습니다.
- **정말 저장 설정/본드 문제라고 판단될 때만** `settings_reset.uf2`를 각 반쪽에 설치한 뒤, 다시 각각 정상 left/right UF2를 설치하세요. PC의 기존 Bluetooth 장치도 제거하고 다시 페어링해야 할 수 있습니다. 이 절차는 키맵·콤보·센서 설정·본드를 지웁니다.
- 원래 동작으로 돌아가려면 백업한 **좌/우 원본 UF2**를 다시 설치하세요. 저장 형식이 충돌하면 위의 파괴적 초기화가 필요할 수 있습니다.

## 재빌드

Docker만 필요합니다. 호스트에 Zephyr SDK/Python 라이브러리를 설치하지 않습니다. 컨테이너 이미지는 digest로, ZMK 및 네 DYA 모듈은 커밋으로 고정했습니다. Zephyr 등의 실제 전이 의존성 스냅샷은 배포의 `verification/west-frozen.yml`에 별도 기록합니다. 기본 manifest에 들어 있는 전이 branch/tag가 미래에 바뀔 가능성은 남아 있습니다.

```bash
# source/ 디렉터리에서 실행
./scripts/build-docker.sh all

# 개별 타깃
./scripts/build-docker.sh right
./scripts/build-docker.sh left
./scripts/build-docker.sh settings_reset

# 의존성 갱신을 생략한 재빌드
UPDATE=0 ./scripts/build-docker.sh all

# 빌드 후 통합 검사 (기본 workspace)
python3 scripts/verify-build.py --workspace .build-workspace --dist dist
```

`WORKSPACE=/절대/경로`로 다운로드/빌드 디렉터리를 별도 지정할 수 있습니다. `BUILD_JOBS=2`가 기본입니다. 소스의 GitHub Actions도 새 보드명과 고정된 reusable workflow를 사용하도록 수정했지만, **GitHub에서 실제 실행하지는 않았습니다.**

## 검증 내용과 남은 제한

- 소스/디스패처 회귀 검사 10개 통과(콤보 RPC 스택 및 알림 guard 검사 포함).
- guard 검사는 실제 RPC 디스패처 함수 본문을 C 컴파일러로 실행하여 성공/오류/알 수 없는 요청/디코드 실패 경로의 진입·해제 균형을 확인합니다. 테스트용 핸들러를 사용하므로 실제 USB/센서/플래시 검증은 아닙니다. 원본 어댑터에서는 실패하고 수정 어댑터에서는 통과하는 것을 확인했습니다.
- `nice_nano@2.0.0//zmk`용 좌/우/설정 초기화 UF2 빌드 성공.
- 컴파일된 `.config`에서 central 역할, Studio, combo, input processor, sensor settings 및 peripheral 기능 분리를 확인.
- 생성된 devicetree에서 센서/CPI/프로세서 순서/스크롤 레이어 확인.
- UF2의 블록 순서, magic, nRF52840 family, flash 주소 범위 검증.
- 원본 키맵 SHA-256: `827d86dfa50b22da02ade2b97c9c57892c1e54cd06b51e9c48959be086f2367c`.
- 오른쪽: Flash 342240 / 811008 bytes, RAM 129136 / 262144 bytes.
- 왼쪽: Flash 198424 / 811008 bytes, RAM 39208 / 262144 bytes.
- **빌드 경고가 없는 것은 아닙니다.** 원본 키맵의 매크로 재정의/옛 DT label, deprecated KSCAN, 외부 모듈의 pointer-arithmetic/미사용 선언/형 변환 경고 등이 남아 있습니다. 경고를 강제로 숨기거나 전역 오류 검사를 꺼서 통과시키지 않았습니다. 초기화 전용 이미지에도 upstream 일반 키맵의 배열 경고가 있습니다.
- 실기 검증, 안정성/배터리 소모 테스트, 웹 앱과의 실제 RPC 읽기·쓰기·재부팅 유지 검증은 사용자 장치에서 필요합니다.
- 상류 DYA Studio의 DYA2/Renode 에뮬레이터 테스트에는 콤보 생성 시 간헐적인 `-19`/timeout으로 건너뛰는 round-trip 테스트가 있습니다(`e2e/renode/tests/dya2/macro-combo.spec.ts`). 이것이 이 키보드에서도 재현된다는 뜻은 아니지만, 빌드 성공을 전체 런타임 안정성의 증거로 볼 수는 없습니다.

## 참고 upstream

- https://github.com/cormoran/dya-studio
- https://github.com/cormoran/zmk/tree/main%2Bcustom-studio-protocol
- https://github.com/cormoran/zmk-feature-runtime-combo
- https://github.com/cormoran/zmk-module-runtime-input-processor
- https://github.com/cormoran/zmk-driver-pmw3610-with-custom-studio-rpc
- https://github.com/cormoran/zmk-feature-custom-settings
