Windows 로컬 빌드 시 이 폴더에 포터블 버전의 `SumatraPDF.exe`를 넣어주세요.
다운로드: https://www.sumatrapdfreader.org/download-free-pdf-viewer

GitHub Actions(`.github/workflows/build.yml`)를 사용하면 Windows 빌드 시 자동으로 SumatraPDF 포터블 버전을 내려받아 패키징합니다.
macOS 빌드에서는 시스템 기본 CUPS(`lp`)를 사용하므로 이 파일이 필요하지 않습니다.
