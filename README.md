# Auto Print

특정 폴더의 PDF·이미지·텍스트/HTML 파일 변화를 감시해 자동으로 무음 인쇄하고, 출력이 완료된 파일의 이름 앞에 사용자 지정 말머리를 붙여주는 macOS · Windows 데스크톱 앱입니다.

## 주요 기능

- **크로스플랫폼 다중 포맷 무음 인쇄**
  - **PDF (`.pdf`)**: macOS CUPS(`lp`) / Windows 번들 `SumatraPDF.exe`
  - **이미지 (`.png`, `.jpg`, `.jpeg`, `.bmp`, `.webp`, `.tif`, `.tiff`, `.gif`)**: EXIF 회전·가로/세로 자동 맞춤·멀티페이지 TIFF 지원 (Qt 무음 렌더링)
  - **텍스트·HTML (`.txt`, `.csv`, `.log`, `.md`, `.html`, `.htm`)**: UTF-8 / CP949 자동 인코딩 감지 및 HTML·Markdown 서식 렌더링
  - UI 체크박스로 감시할 확장자 그룹 선택 가능 (`PDF`, `이미지`, `텍스트·HTML`)
- **프린터 및 고정 인쇄 옵션 지정**: 프린터 선택, 용지 크기(기본값/A4/A3/Letter/Legal/B5), 양면(단면/긴 쪽/짧은 쪽), 색상(흑백/컬러)
- **안전한 폴더 감시 & 말머리 변경**
  - 파일 복사·다운로드 완료(크기 안정화 + 잠금 해제) 후 인쇄
  - OS 인쇄 스풀러 전달 완료 직후 지정 말머리(예: `[출력완료]_`)로 이름 변경
  - 지정 말머리로 시작하는 파일 자동 건너뛰기(재귀 루프 방지)
  - 동일 파일명 충돌 시 `[출력완료]_문서 (1).pdf` 형태로 자동 넘버링
  - 감시 시작 시 **신규 파일만 출력** / **말머리 없는 기존 파일 포함 출력** 선택 가능
- **항상 표시되는 오늘의 출력 요약 + 사용 팁 카드**
- **오토곰 공개 API 연동** (`https://www.autogom.me`)
  - 최초 설치 시 1회 익명 사용자 통계 전송 (개인정보 미수집, 전송 완료 후 재호출 안 함)
  - 자동/수동 최신 버전 확인 및 원클릭 자동 업데이트 (다운로드·압축 해제·교체·재시작)
  - 어필리에이트 추천 배너 (오프라인/`null` 시 오토곰 안내 배너로 자동 대체)

## 로컬 실행 방법

```bash
python3 -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

## 테스트 실행

```bash
python3 -m unittest discover -s tests -v
```

## 실행파일 빌드

- **macOS**: `python build_app.py` → `dist/AutoPrint.app`
- **Windows**: `resources/bin/SumatraPDF.exe` 배치 후 `python build_app.py` → `dist/AutoPrint.exe`
- **자동 크로스 빌드**: GitHub Actions(`.github/workflows/build.yml`)로 macOS / Windows 패키지를 동시에 빌드할 수 있습니다.
