# v5 조립 가이드

게시: https://zzskm.github.io/keyboard-46es/ (`/v4/`는 과거 기록, 현행 생성 대상 아님). 이 페이지만 보고 한 사람이 조립할 수 있어야 한다.

| 입력 | 내용 |
|---|---|
| `guide_v5.json` | 조립 단계(할 일·확인·안 되면·주의·도구·그림·보는 방향), 정비, 부품표, 주문 1 시험, 도면 모음 |
| `assembly_v5.json` | 3D 부품과 붙는 상대(`attach`), 전체 과정 7묶음·9레이어, 부품 목록 |
| `model/46es_assembly_review_v5.sc` | 모든 형상·치수·수량 |
| `diagrams.py` | 생성기 상수·CAD·펌웨어에서 그리는 SVG |
| `trial_figs.py` | 주문 1 시험편과 끼운 모습(SVG). `tools/coupon_v5.py`·`mate_v5.py`의 입체를 `check_fits`와 같은 자리에 놓고 그린다 |

## 화면

- **조립 단계(기본)**: 시작 전에 + 16단계. 단계마다 그 시점에 있는 부품만 3D로 보이고, 새로 다루는 부품은 재질을 그대로 둔 채 주황색 테두리로 표시한다(가려진 작은 부품은 비쳐 보인다). 완료 표시는 브라우저에 저장된다.
  - 주소: `#step-<id>` 또는 `#step-<번호>`, `#start`, `#overview`. 주소로 열기, 새로고침, 뒤로·앞으로, 링크, 버튼이 모두 같은 자리에서 열린다(`steps.js`의 `place()`).
  - 단축키: `←` `→` 단계 이동, `D` 완료 표시, `Space` 움직임 다시 보기.
  - 스크립트 파일이 오지 않으면 한 번 다시 받아 보고, 그래도 안 되면 정지 그림과 「다시 불러오기」 버튼을 보인다. 단계 이동과 글은 그대로 된다. 이 처리는 페이지 안에 들어가는 `assets/start.js`가 맡는다.
  - WebGL이 없거나 인쇄할 때는 3D 대신 단계별 정지 그림(`img/st-<id>.jpg`)이 나온다. 자바스크립트가 꺼져 있으면 모든 단계를 펼쳐 보인다.
- **전체 과정 36초**: 같은 순서를 7묶음으로 줄인 모션이다. 모듈을 꺼내는 묶음은 `assembly_v5.json`의 `lift_out`으로 표시한다. 펼친 모습, 나사 체결, 투시 검사, 키 안착, 부품 목록, CAD 검사 결과가 이어진다. 레이어 켜고 끄기, 보는 방향, 배속은 아래 조작줄에 있다.

치수·경사각·수량·부피는 화면 코드에 적지 않고 `assembly.json`과 3D 형상에서 계산한다. `guide_v5.json`의 문장은 `{{p:매개변수}}`, `{{d:바디}}`, `{{s:단계 id}}` 같은 표시로 값과 단계 번호를 가져온다(목록은 `build_guide.py` 머리말).

## 조립 순서와 검사

`work_steps.py`가 순서 규칙을 한곳에 둔다. 단계의 `adds`(처음 쓰는 부품), `moves`(다시 옮기는 부품), `away`(치워 둔 부품), `lift_out`(케이스에서 한 번에 꺼내는 부품)을 `attach`와 대조해 아래를 확인한다. 어긋나면 빌드와 `check_repository.py`가 멈춘다. `smoke_test.py`는 잘못된 순서들을 넣어 거부하는지 본다.

- 붙을 상대가 먼저 있어야 한다.
- plate는 케이스에 두 번 고정한다. 빈 plate를 M3로 고정하고(임시) 스위치를 모두 끼운 뒤, 모듈을 꺼내어(`lift_out`) 배선하고 다시 고정한다(마지막).
- 이음 나사 3개는 임시 고정보다 먼저다. 브래킷·다이오드·배선은 모듈을 꺼낸 뒤, 마지막 고정 전에만 한다. 꺼낼 때는 plate에 달린 것이 모두 함께 나온다.
- 이음은 케이스에 고정된 채 눌러 보고, 접착할지는 배선 전에 정한다. 전기 시험은 배선 뒤, 마지막 고정 전이다.
- 케이스 나사는 plate 아래에 숨으므로, 빈 plate로 자리를 맞춘 뒤 plate를 들어내고 조인다.
- 부품은 한 번씩만 더해지고 합계는 192개다(배선은 세지 않음).

순서를 바꿀 때는 두 JSON을 같이 고치고, 새 제약이 생기면 `work_steps.py`의 `ORDER`나 `GATES`에 이유와 함께 넣는다.

## 실행 (저장소 루트)

SolidCraft CLI와 `46es/requirements.txt`의 Python 패키지가 필요하다(`SOLIDCRAFT_CLI` 또는 기본 `C:/Program Files/SolidCraft/solidcraft-cli.exe`, `--cli`로 변경).

```sh
python 46es/guide/build_guide.py --clean-img      # 전체 빌드: guide/out
python 46es/guide/build_guide.py --assembly-only  # 렌더 없이 화면만: guide/out_assembly_review
python -m http.server 8766 --bind 127.0.0.1 --directory 46es/guide/out
```

`http://127.0.0.1:8766/`에서 본다. 원본 CAD·측정 JSON·생성기·검토 CAD의 해시가 다르면 멈춘다. `.cache/`, `out/`, `out_*/`는 생성물이다(Git 제외).

`models/assembly.glb`는 화면용으로 따로 내보낸 메시다. 곡면 오차 0.015 mm로 성기게 나누고(`assembly.py`의 `MESH`) `glb.py`로 압축한다. 제작 STL과는 별개다. 3D 라이브러리는 `assets/vendor/`의 Three.js 0.180.0을 쓴다.

## 3D 화면

형상·치수·위치는 CAD 메시 그대로이고, 재질과 빛만 코드로 만든다. 외부 텍스처·HDR·모델은 쓰지 않는다.

| 파일(`assets/motion/`) | 하는 일 |
|---|---|
| `materials.js` | 부품별 재질과 색, 단계별 강조. **실물에 맞춰 바꿀 색(케이스·키캡)은 `OWNED` 한 곳**에 있다 |
| `finish.js` | 재질 표(나일론·도장·투명 레진·금속 등)와 셰이더 |
| `surface.js` | 모서리 하이라이트용 자료 계산, 작은 부품 합쳐 그리기 |
| `studio.js` | 조명, 접촉 그늘, 윤곽선, 톤, 등급별 설정(`LEVELS`) |
| `quality.js` | 등급 자동 선택 |

등급은 고급·중급·저급이다. 기기와 처음 몇 프레임의 시간으로 고르고, 움직임이 계속 느리면 한 단계 내린다. `?quality=high`, `medium`, `low`로 고정하고 `&debug=1`이면 셰이더 오류를 콘솔에 적는다. 화면이 멈추면 다시 그리지 않는다.

## 게시

```sh
python 46es/guide/publish_guide.py            # origin/main에 있는 깨끗한 커밋에서
python 46es/guide/publish_guide.py --dry-run  # 빌드·브라우저 검사만
```

빌드(`out_publish/`) → 브라우저 검사(`check_browser.py`) → Pages clone(`D:/work/zzskm.github.io/keyboard-46es`, `v4/` 유지) 복사 → 커밋·push → 라이브 `build.json`·`index.html` 대조까지 한 번에 한다.

## 시각 검토

```sh
python -B 46es/tools/check_repository.py
python 46es/guide/check_browser.py --site 46es/guide/out   # 약 4분. --part로 다섯 부분을 나눠 동시에 돌릴 수 있다
python -B 46es/guide/review_guide.py              # 전체 단계, 일부만은 --steps insert module
```

- `review_guide.py`는 임시 폴더에 빌드해 모든 단계를 데스크톱(1440)과 휴대폰(390) 폭으로, 36초 모션의 핵심 시점 11장과 아랫면 1장을 `guide/.cache/visual-review/<실행>/`에 찍고 `review.json`을 남긴다. 임시 빌드는 끝나면 지우고, 실패한 실행은 폴더를 남기지 않는다. `pipeline.py --status`의 `review` 단계가 이 기록의 해시로 판정한다. 판정은 캡처를 보고 사람이 적는다.
- `check_browser.py`는 단계마다 3D에 보이는 부품이 그 단계의 부품과 같은지, 그림이 열리는지, 3D 이름표가 겹치거나 잘리지 않는지 본다. 이동·단축키·주소·저장, 단계가 열리는 위치, 6개 화면 크기, 36초 모션과 레이어·카메라, 품질 등급(그림이 나오는지, 멈추면 그리지 않는지), 스크립트 파일이 오지 않을 때, 3D가 없을 때·인쇄·자바스크립트가 꺼진 때도 검사한다.
- SolidCraft 없이 화면 코드만 볼 때: `python 46es/guide/preview_from_published.py --published <게시 자산 폴더>`. 게시본의 문장과 형상에 현재 화면 코드를 입힌다.
