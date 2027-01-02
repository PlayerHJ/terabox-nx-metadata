# 게임 메타데이터

닌텐도 스위치 게임과 DLC의 이름, 출시일, 버전별 최초 확인일, 사용자 평점과 평균 클리어 시간을 제공합니다.

게임 파일이나 게임 다운로드 링크, 티켓, 키, 계정 정보는 포함하지 않습니다. 설치된 타이틀 ID와 앱 사용 기록도 수집하지 않습니다.

<details>
<summary>Read in English</summary>

## Nintendo Switch game metadata

This repository provides DLC names, game and update dates, a compact catalog, user ratings and completion times for Nintendo Switch titles. Names prefer Korean, then English, then Japanese, then another available source name. Untranslated Japanese text in a Korean-region record does not displace an available English name. Unnamed records stay unnamed. This is metadata only, without game files, game download links, tickets, keys, account information, or app user telemetry.

The [TitleDB source](https://github.com/borntohonk/titledb) is pinned to a single revision. Each regional file is discovered from that tree, preferring Zstandard and accepting the older plain JSON format. The builder verifies blob size and ID before bounded decompression. Unsupported or corrupt input keeps the last verified feed. A missing source is checked again next UTC hour or on a manual run. Temporary network errors retain the shorter retry schedule. The Switch continues to read the same compact gzip feeds. The source MIT license is retained in LICENSE.

`data/dlc-names.json.gz` preserves the original five-field schema 1 name-only feed for the distributed app. `data/game-metadata.json.gz` adds `dates`, `releases`, and `games` to schema 1. New apps receive this one combined feed instead of downloading both feeds and keep it in RAM. The combined gzip is bounded to 1 MiB and the decoded JSON to 4 MiB. There is no separate date-only file or endpoint.

`dates` maps exact title IDs to `[numeric version, YYYYMMDD]`. These are **earliest observed dates in the source database**, not guaranteed official release dates. Standard update histories stored under a base ID are mapped only to that base's update ID, and only for the exact latest version in the same source revision. A missing version date stays absent; an older date is never attached to a newer version.

`releases` contains the DLC's own product release date, where supplied. Apps label this separately as a release date for version 0 only. It is not the date of a later DLC update, and never comes from the base game's release date. Unknown dates are omitted. No individual installed title IDs are sent to the metadata server.

`games` maps application title IDs to their own product release date (`YYYYMMDD`). A valid Korean-region date is preferred, then English, Japanese, and default source data from the same upstream commit. When multiple regional records share an ID, the canonical product's NSU ID is preferred within that region. Records without an ID are linked only through an exact canonical NSU ID. Patches, DLC, similarly named games, and version observation dates never supply a missing game's release date. Dates are shown as supplied by the source, including scheduled future releases; unavailable dates are omitted.

### Compact Switch catalog

Game icons are matched by exact title ID against the Korean, US English, UK English, Japanese, Hong Kong Chinese, and worldwide TitleDB catalogs, in that order. The catalog includes Nintendo `iconUrl` entries only. Missing images use the application's generic icon. The worldwide index also supplies edition regions and product identities. An additional ID in a bundle gets a separate card only when it has retail product metadata or represents a release of its own.

[shop-catalog.jsonl.gz](data/shop-catalog.jsonl.gz) contains the catalog title IDs, Korean-first text with English fallback, genres, image URLs, release metadata, offer statistics, and exact TitleDB versions for listed games. It uses data from [TitleDB](https://github.com/borntohonk/titledb), [the Switch catalog](https://github.com/Langegen/switch-game-collection), and [its statistics](https://github.com/Langegen/switch-games). Each input repository is read at a pinned revision. The file contains no image binaries or download links.

The existing hourly workflow also checks this catalog. [shop-refresh-status.json](data/shop-refresh-status.json) records the check time, source revisions, size, and hash. Identical content keeps the same bytes. Failed refreshes keep the previous catalog and can retry within the same hour. The original DLC endpoints keep their existing format and independent status.

### Game ratings and completion times

The separate `data/shop-metrics.json.gz` feed combines [IGDB](https://www.igdb.com/) user ratings and average completion times with Nintendo Switch application IDs. GitHub Actions checks at minute 3 of every hour and retries at minutes 13, 23, 33, 43, and 53 until that hour has a successful refresh. `data/shop-metrics-status.json` records the last successful UTC hour and the feed hash. The job uses the `IGDB_CLIENT_ID` and `IGDB_CLIENT_SECRET` repository secrets. It matches Nintendo product identifiers first and uses exact localized names with Switch release evidence when product identifiers have no match. It omits ambiguous matches and retains the last published feed when a refresh fails. The hourly relay also dispatches this job. Each feed has its own successful-hour guard.

### Automatic refresh

GitHub Actions aims for one successful upstream check per UTC hour. **Hourly metadata relay** requests both guarded refreshes, then checks for missed or failed runs at ten-minute intervals on a GitHub-hosted runner until minute **03** of the next UTC hour and explicitly starts its successor. This continues across hours even when GitHub omits cron events. One relay runs at a time, with a 75-minute job limit. It uses the repository's temporary token with Actions write permission to dispatch only these metadata workflows.

The existing recovery wake-ups at **03, 13, 23, 33, 43, and 53** and a relay recovery schedule at **07** remain as backups. Every refresh also restarts the relay if none is active or queued. A disabled relay workflow is respected. Duplicate scheduled or relay checks in an already successful UTC hour are skipped; ordinary manual runs always check immediately. Each refresh reads the latest `main` after acquiring the shared concurrency lock. Missing output files are rebuilt even within an already checked hour. Transient failures get three attempts, and a failed check preserves the previous valid feed pair and remains eligible for retry.

**Last check:** [refresh-status.json](data/refresh-status.json) records the last attempt, last successful check, source revision, result, and Actions run link. It is updated even when upstream names have not changed. `changed` and `metadata_changed` separately report changes to the name-only and combined feeds. The Actions summary also shows the actual last successful check. The modification time of either gzip indicates a content change, not the last check.

GitHub schedules and hosted runners can still be delayed or unavailable. The relay reduces dependence on cron delivery and cannot guarantee an exact start or success time during a platform outage. One hosted relay normally waits between hourly checks. The owner PC and Switch do not need to stay on. To stop all automatic checks, disable all three workflows in Actions.

Older clients keep their original endpoint and name-only format. New clients use the combined endpoint for dates and names. Both files come from the same source commit. If source data has not changed, neither gzip is rewritten; only the check status changes.

### Storage and diagnostics

The Actions summary compares compressed sizes with the previous successful check and reports decoded usage. Warnings start at 80% and 90% of the client budgets. Oversized, corrupt or mismatched files fail validation before publication. The status JSON records feed sizes, repository size when available and consecutive failures. The second consecutive failure raises an Actions error annotation. Inspect the latest successful UTC window for freshness.

One job shares upstream commit IDs between builders. API rate limits use the server retry time, with long waits deferred to a later check. Raw downloads do not receive the API token. Names and catalog updates share one commit. The ratings job publishes independently. The main branch contains a single verified snapshot. Each publisher reads the latest tree, changes only its own feed and status paths, verifies all four file digests and replaces the branch with a parentless commit. The push requires the exact remote commit seen during validation. Concurrent updates to other feeds are preserved. A conflict on the same feed or on the publishing code stops publication until a fresh run.

Clients should use the stable `main/data/` URLs. Commit IDs change on publication. For local development, start with a fresh shallow checkout and preserve local edits separately. The metadata repository has no historical rollback branch. A failed build keeps the previous valid files in the current snapshot. Check times and size comparisons refer to the previous successful state and the current Actions summary.

### Manual refresh

Open **Actions → Refresh DLC names → Run workflow**. A successful run publishes a new check timestamp, including when the name list is unchanged.

To regenerate locally, install Python 3.12+ and the official `zstd` CLI, then run:

```sh
python tools/build_game_metadata.py --output data/dlc-names.json.gz --metadata-output data/game-metadata.json.gz
```

To also record status and retry transient failures:

```sh
python tools/refresh_dlc_names.py --metadata-output data/game-metadata.json.gz
```

Do not grant this repository access to private files or add personal tokens. The repository-scoped temporary `GITHUB_TOKEN` commits public metadata and checks public GitHub API revisions and dispatches the metadata workflows. The relay's checkout does not persist Git credentials.

</details>

## 데이터 파일

- [게임 및 DLC 정보](data/game-metadata.json.gz)에는 DLC 이름과 날짜 정보가 함께 들어 있습니다. 최신 앱은 이 파일 하나만 메모리에 불러옵니다.
- [DLC 이름 목록](data/dlc-names.json.gz)은 구버전 앱을 위해 기존 5개 필드와 파일 경로를 유지합니다.
- [게임 카탈로그](data/shop-catalog.jsonl.gz)에는 타이틀 ID, 이름과 설명, 장르, 이미지 주소, 출시 정보, 상품 통계와 버전이 들어 있습니다. 이미지 파일 자체는 포함하지 않습니다.
- [평점과 클리어 시간](data/shop-metrics.json.gz)은 [IGDB](https://www.igdb.com/)의 사용자 평점과 평균 클리어 시간을 게임별로 제공합니다.

항상 최신 파일을 받으려면 커밋 ID 대신 `main/data/` 경로를 사용하세요. 이 저장소는 검증을 마친 최신본 하나만 유지하므로 게시할 때마다 커밋 ID가 바뀝니다.

## 이름과 날짜를 읽는 법

DLC 이름은 한국어, 영어, 일본어, 그 밖의 언어 순으로 선택합니다. 한국 지역에 일본어 이름만 등록된 경우에는 영어 이름이 있으면 영어를 우선합니다. 확인할 수 없는 이름과 날짜는 비워 둡니다.

**버전별 최초 확인일과 공식 출시일은 다를 수 있습니다.** 날짜는 모두 `YYYYMMDD` 형식입니다.

- `dates`는 해당 타이틀 ID와 버전을 원본 데이터베이스에서 처음 확인한 날입니다. 값은 `[버전 번호, 날짜]`입니다. 본편 ID에 기록된 업데이트 이력은 같은 원본의 최신 버전과 정확히 일치할 때만 해당 업데이트 ID에 연결합니다. 새 버전의 날짜가 없으면 이전 버전 날짜를 가져오지 않습니다.
- `releases`는 DLC 자체의 출시일입니다. 버전 0에만 출시일로 표시하며, 본편 출시일이나 이후 DLC 업데이트 날짜와 구분합니다.
- `games`는 본편의 출시일입니다. 같은 원본에서 한국 지역, 영어권, 일본, 기본 데이터 순으로 유효한 날짜를 찾습니다. 출시 예정일도 원본 그대로 표시합니다. 패치, DLC, 이름이 비슷한 게임의 날짜로 빈칸을 채우지 않습니다.

한 지역에 같은 타이틀 ID가 여러 번 나오면 대표 상품의 닌텐도 상품 번호(NSU ID)와 일치하는 항목을 우선합니다. 타이틀 ID가 없는 항목은 대표 상품의 NSU ID가 정확히 일치할 때만 연결합니다.

## 카탈로그와 평점의 출처

카탈로그는 [TitleDB](https://github.com/borntohonk/titledb), [스위치 게임 목록](https://github.com/Langegen/switch-game-collection), [상품 통계](https://github.com/Langegen/switch-games)를 사용합니다. 각 저장소에서 기준 커밋을 정한 뒤 그 안의 자료만 읽습니다. 한국어 설명이 없으면 영어를 사용합니다.

아이콘은 한국, 미국, 영국, 일본, 홍콩, 전 세계 목록 순으로 타이틀 ID를 대조합니다. 닌텐도의 `iconUrl`만 사용하며 이미지가 없으면 기본 아이콘을 표시합니다. 전 세계 목록에서 판본별 지역과 상품 정보를 확인합니다. 묶음 상품의 추가 ID는 별도 판매 정보나 독립된 출시 기록이 있을 때만 따로 표시합니다.

평점과 클리어 시간은 닌텐도 상품 번호로 먼저 연결합니다. 번호로 찾지 못하면 해당 언어의 이름이 정확히 일치하고 스위치 출시 기록이 있는 경우만 연결합니다. 어느 게임인지 확정할 수 없는 항목은 제외합니다.

## 자동 갱신과 상태 확인

GitHub Actions가 매시간 원본을 확인합니다. PC나 스위치를 켜 둘 필요는 없습니다. **마지막으로 확인한 시각은 아래 상태 파일에서 확인하세요.** 압축 파일은 내용이 바뀔 때만 교체됩니다.

- [DLC 이름과 게임 정보](data/refresh-status.json)에서 마지막 시도와 성공 시각, 원본 커밋, 실행 결과와 Actions 링크를 확인할 수 있습니다. `changed`와 `metadata_changed`는 각각 이름 목록과 통합 파일의 변경 여부입니다.
- [카탈로그 상태](data/shop-refresh-status.json)에는 확인 시각, 원본 커밋, 파일 크기와 해시가 기록됩니다.
- [평점과 클리어 시간 상태](data/shop-metrics-status.json)에는 마지막으로 성공한 UTC 시간대와 파일 해시가 기록됩니다.

**Hourly metadata relay**가 두 갱신 작업을 요청하고 10분 간격으로 누락이나 실패를 확인합니다. 다음 UTC 시간대의 03분에 다음 실행을 요청합니다. 한 번에 하나만 실행되며 제한 시간은 75분입니다.

예약 실행 시각은 매시 03분, 13분, 23분, 33분, 43분, 53분입니다. 중계 작업에는 매시 07분 복구 일정도 있습니다. 갱신 작업은 실행 중이거나 대기 중인 중계 작업이 없으면 다시 시작합니다. 사용자가 중계 작업을 비활성화한 경우에는 다시 시작하지 않습니다. 자동 확인을 모두 중지하려면 Actions에서 세 워크플로를 모두 비활성화하세요.

각 데이터의 성공 여부는 UTC 기준으로 따로 기록합니다. 같은 시간대에 성공한 자동 확인은 건너뛰되, 결과 파일이 없으면 다시 만듭니다. 일시적인 오류는 최대 세 번 시도하고 실패하면 직전 정상본을 유지합니다. GitHub 서비스 상황에 따라 실행이 늦어질 수 있습니다.

## 검증과 게시

TitleDB의 지역별 파일은 Zstandard로 압축한 JSON을 우선 사용하며 기존 JSON도 지원합니다. 파일 크기와 Git 객체 ID를 확인한 뒤 정해진 한도 안에서 압축을 풉니다. 원본이 손상됐거나 지원하지 않는 형식이면 기존 데이터를 유지합니다. 누락된 원본은 다음 UTC 시간대나 수동 실행 때 다시 확인합니다. 원본의 MIT 라이선스는 [LICENSE](LICENSE)에 있습니다.

통합 파일의 크기 한도는 gzip 압축 상태에서 1 MiB, 압축을 풀면 4 MiB입니다. Actions 실행 요약에서 직전 성공본과의 크기 차이와 압축 해제 후 사용량을 확인할 수 있습니다. 한도의 80%와 90%에서 경고하고, 한도를 넘거나 검증에 실패하면 게시를 중단합니다. 두 번 연속 실패하면 Actions에 오류를 표시합니다.

이름 목록과 통합 파일은 같은 원본 커밋에서 만듭니다. 카탈로그까지 한 번에 게시하고 평점은 별도로 게시합니다. 각 작업은 공통 잠금을 얻은 뒤 최신 `main`을 읽고 담당 파일만 바꿉니다. 데이터 네 개의 해시를 상태 파일과 대조한 뒤 원격 커밋이 그대로일 때만 이전 이력 없이 최신본 하나를 게시합니다. 다른 데이터의 갱신은 보존하고, 같은 데이터나 게시 코드가 바뀌면 중단합니다. 별도 복구 브랜치가 없으므로 로컬 수정은 따로 보관하세요.

## 수동 갱신

GitHub에서 **Actions → Refresh DLC names → Run workflow**를 선택하세요. 수동 실행은 같은 시간대에 이미 성공했어도 즉시 확인합니다. 목록이 그대로여도 확인에 성공하면 상태 파일의 시각이 갱신됩니다.

로컬에서 이름 목록과 통합 파일을 만들려면 Python 3.12 이상과 공식 `zstd` 명령줄 도구를 설치하세요. 저장소의 최신본을 내려받고 최상위 폴더에서 아래 명령을 실행하세요.

```sh
python tools/build_game_metadata.py --output data/dlc-names.json.gz --metadata-output data/game-metadata.json.gz
```

상태 기록과 일시 오류 재시도까지 포함하려면 다음 명령을 사용하세요.

```sh
python tools/refresh_dlc_names.py --metadata-output data/game-metadata.json.gz
```

개인 토큰을 추가하거나 비공개 파일에 대한 접근 권한을 부여하지 마세요. GitHub Actions는 저장소 전용 임시 토큰인 `GITHUB_TOKEN`으로 원본 커밋을 확인하고 갱신 작업을 요청하며 공개 데이터를 게시합니다. 원본 파일을 내려받을 때는 토큰을 보내지 않습니다. 평점 작업은 저장소의 Actions 비밀 변수 `IGDB_CLIENT_ID`와 `IGDB_CLIENT_SECRET`을 사용합니다.
