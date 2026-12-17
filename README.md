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
- `voices`: 장면별 음성 파일과 시작 시각(`start`, 초). `pitch`(음높이)·`speed`(속도)·`volume`(볼륨) 배율을 선택으로 줄 수 있습니다.
- `thumbnail`: 뽑을 시각(`at`)과 얹을 문구(`text`).
- `upload`: 제목·설명·태그를 담은 업로드 패킷 파일을 함께 만듭니다.
- `width`/`height`/`fps`: 기본값 720×1280, 24fps.

## 로드맵

- [x] 클립 이어붙이기 + 9:16 변환
- [x] 자막 입히기 (화자 이름 표시)
- [x] 장면별 음성 합치기
- [x] 썸네일 프레임 추출 + 문구
- [x] 업로드 패킷 생성
- [ ] 간단한 웹 화면
- [ ] 배경음악 덕킹
- [x] 대사 목록에서 자막(SRT/ASS) 자동 생성
- [ ] 자막 스타일 프리셋

## 라이선스

MIT
