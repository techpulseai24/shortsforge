# ShortsForge

클립·음성·자막을 넣으면 세로 쇼츠 영상을 자동으로 완성해주는 오픈소스 편집 도구입니다.
짧은 애니메이션·시트콤 영상을 만들 때 반복되는 편집(클립 이어붙이기, 세로 변환, 자막, 음성 합치기)을 설정 파일 하나로 끝내는 게 목표입니다.

## 필요한 것

- Python 3.10 이상
- FFmpeg (자막 필터 포함 빌드)

## 사용법

프로젝트 폴더에 클립과 음성 파일을 넣고, 설정 JSON을 만든 뒤 실행합니다.

```bash
python3 shortsforge.py examples/remote-control.json
```

설정 예시는 `examples/remote-control.json`을 보세요.

촬영 파일 없이 먼저 시험해 보려면 합성 데모를 만들 수 있습니다.

```bash
bash scripts/make_demo_media.sh
python3 shortsforge.py examples/demo.json
```

- `clips`: 순서대로 이어붙일 클립. `start`와 `duration`(초)으로 구간을 자릅니다.
- `subtitles`: `start`, `end`, `speaker`(선택), `text`. ASS 자막으로 입혀지고 SRT 파일도 함께 만들어집니다.
- `dialogue`: `"화자: 대사"` 문자열 목록. 시각을 안 적으면 대사 길이에 맞춰 자막 구간을 자동으로 잡습니다.
- 자막 편집: 글자와 싱크를 설정에서 바로 고칠 수 있습니다.
  - 자막별: `text`를 바꾸고, `start`/`end`(절대 시각, 초), `duration`(표시 길이), `offset`(구간 전체 이동, 양수면 늦게), `start_offset`/`end_offset`(시작·끝만 이동), `hidden`(숨기기, 자동 배치 간격은 유지)을 줄 수 있습니다. 자동 구간에 `offset`을 줘도 다음 자막의 자동 시작은 밀리지 않습니다.
  - 전체 싱크: `"subtitle_offset": 0.3`이면 모든 자막이 0.3초 늦게 나옵니다(음수면 일찍, 0초 이전 시작은 0으로 맞춥니다).
  - 번호로 고치기: 자동 생성된 `dialogue`도 `subtitle_edits`로 고칠 수 있습니다. `index`는 1번부터 세며, 같은 번호를 여러 번 적으면 순서대로 적용됩니다. 여기서 준 `start`/`end`는 전체 오프셋까지 반영된 최종 절대 시각입니다.

    ```json
    "subtitle_offset": 0.3,
    "subtitle_edits": [
      {"index": 1, "text": "고친 글자예요", "offset": 0.2},
      {"index": 2, "start": 4.0, "duration": 1.5},
      {"index": 3, "hidden": true}
    ]
    ```
- `voices`: 장면별 음성 파일과 시작 시각(`start`, 초). `pitch`(음높이)·`speed`(속도)·`volume`(볼륨) 배율을 선택으로 줄 수 있습니다.
- 자막 시간 자동 계산: `voices`가 있으면 자막을 순서대로 음성에 맞춰, 음성 시작 시각부터 실제 음성 길이(`speed` 반영)까지 표시합니다. 자막에 `start`/`end`/`duration`을 직접 적으면 그 값이 우선하고, 음성보다 많은 자막은 대사 길이 추정으로 이어 붙입니다. 음성 길이를 직접 아는 경우 음성 항목에 `duration`(초)을 적어 둘 수 있습니다. 추정만 쓰려면 `"subtitle_timing": "estimate"`로 끕니다.
- `bgm`: 배경음악. 대사(자막) 구간에서는 볼륨이 자동으로 낮아졌다가 끝나면 다시 올라옵니다.
  - 파일 경로 문자열만 써도 됩니다: `"bgm": "bgm.mp3"` (기본 볼륨 0.35, 대사 구간 25%로 덕킹, 0.25초 페이드, 반복 재생)
  - 세부 조절: `"bgm": {"file": "bgm.mp3", "volume": 0.4, "duck": 0.25, "fade": 0.25, "loop": true, "start": 0}`
    - `volume`: 평소 볼륨 배율 (0~3.0, 기본 0.35)
    - `duck`: 대사 구간에서 평소 볼륨에 곱할 비율 (0~1.0, 기본 0.25)
    - `fade`: 대사 시작 전·종료 후 볼륨이 오르내리는 시간(초, 0~2.0, 기본 0.25)
    - `loop`: 영상이 끝날 때까지 반복할지 여부 (기본 `true`)
    - `start`: 배경음악 파일에서 시작할 위치(초, 기본 0)
- `thumbnail`: 뽑을 시각(`at`)과 얹을 문구(`text`).
- `upload`: 제목·설명·태그를 업로드 화면에 그대로 복사할 수 있는 패킷 파일로 만듭니다. 설명 끝 해시태그는 `hashtags`로 직접 정하거나 태그에서 자동 생성하고, `pinned_comment`(고정 댓글)와 업로드 체크리스트도 함께 넣을 수 있습니다. 영상 없이 패킷만 뽑으려면 `--packet-only`를 붙입니다.

    ```bash
    python3 shortsforge.py examples/demo.json --packet-only
    ```
- `width`/`height`/`fps`: 기본값 720×1280, 24fps.

## 로드맵

- [x] 클립 이어붙이기 + 9:16 변환
- [x] 자막 입히기 (화자 이름 표시)
- [x] 장면별 음성 합치기
- [x] 썸네일 프레임 추출 + 문구
- [x] 업로드 패킷 생성
- [ ] 간단한 웹 화면
- [x] 배경음악 덕킹
- [x] 대사 목록에서 자막(SRT/ASS) 자동 생성
- [x] 자막 글자·시간/싱크 편집 (`subtitle_offset`, `subtitle_edits`)
- [x] 음성 길이에 맞춘 자막 시간 자동 계산 (`subtitle_timing`)
- [ ] 자막 스타일 프리셋

## 라이선스

MIT
