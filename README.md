# ShortPulse ⚡ — 단축 URL & 실시간 트래픽 분석 대시보드

> 링크를 짧게 줄이고, 그 링크로 들어오는 트래픽을 **실시간으로** 분석하는 풀스택 SaaS 프로젝트입니다.
> 단순 CRUD를 넘어 **캐시 · 레이트 리밋 · 비동기 처리 · 실시간 스트리밍 · 보안**을 직접 구현하는 데 초점을 맞췄습니다.

![대시보드](docs/screenshots/dashboard.png)

| 로그인 (데모 1초 체험) | 링크 관리 | 링크 상세 + 실시간 토스트 | 모바일 |
|---|---|---|---|
| ![](docs/screenshots/login.png) | ![](docs/screenshots/links.png) | ![](docs/screenshots/detail-live.png) | ![](docs/screenshots/mobile-links.png) |

---

## ✨ 핵심 기능

### Backend (FastAPI)
| 기능 | 구현 포인트 |
|---|---|
| **URL 단축** | 7자리 랜덤 **Base62** 코드(62⁷ ≈ 3.5조) + DB Unique 제약 기반 **충돌 시 재시도**, 커스텀 별칭 · 예약어 차단 |
| **SSRF / 입력 검증** | `http(s)`만 허용, `localhost`·`*.local`·사설/루프백/링크로컬 IP, `169.254.169.254`(클라우드 메타데이터), `2130706433`·`0x7f000001` 같은 우회 표기, `user:pass@` URL 차단 |
| **분산 캐시 (Redis + LRU)** | Cache-Aside, `shortpulse:link:{code}` JSON + TTL로 **모든 인스턴스가 공유**. `REDIS_URL`이 없으면 `OrderedDict` + `threading.Lock` 기반 O(1) TTL LRU 사용. 수정·비활성화·삭제 시 **즉시 무효화**(10초 삭제 표시 + `SET NX`로 옛 값 재저장 차단), hit/miss/hit_rate 메트릭 |
| **Graceful Fallback** | Redis 장애 시 500 없이 **인메모리로 자동 전환**, 30초 뒤 자동 재연결, 복구 시 오염 가능 캐시 flush. `/health`는 `degraded`로 표시 |
| **분산 Rate Limiter** | IP 기반 **Sliding Window Log** — Redis Sorted Set 파이프라인(`ZREMRANGEBYSCORE`·`ZADD`·`ZCARD`·`EXPIRE`) 또는 인메모리, `429` + `X-RateLimit-Limit/Remaining`, `Retry-After` 헤더 |
| **비동기 클릭 수집** | 리다이렉트는 캐시 조회 후 **즉시 302 응답**, 로그 기록은 `BackgroundTasks`가 응답 이후 처리 |
| **클릭 분석** | User-Agent → 기기(Desktop/Mobile/Tablet/Bot)·브라우저·OS, Referer → 도메인, IP는 **HMAC-SHA256 해시**로만 저장 |
| **실시간 SSE** | 클릭 발생 시 **해당 링크 소유자**의 대시보드에만 이벤트 브로드캐스트 |
| **인증** | JWT(HS256) + PBKDF2-SHA256(31만 회, salt) 비밀번호 해싱, 계정 존재 여부를 노출하지 않는 로그인 에러 |
| **데모 시딩** | 데모 계정 + 링크 6개 + 최근 14일 클릭 260건을 **멱등하게** 자동 생성 |
| **문서화** | 모든 엔드포인트에 tag · summary · description · response model · 에러 예시 (`/docs`) |

### Frontend (React + TypeScript)
| 기능 | 구현 포인트 |
|---|---|
| **데모 1초 체험** | 로그인 화면의 원클릭 데모 로그인 버튼 |
| **URL 컴포저** | 실시간 URL/별칭 검증(백엔드 규칙 미러링), 제목·만료일, 생성 즉시 복사 · **QR 코드(PNG 다운로드)** |
| **링크 관리** | `useDebounce` 검색, 상태 필터(전체/활성/비활성/만료), 정렬(최신/클릭), 수정 · 삭제 확인 모달 · 리다이렉트 테스트 |
| **Optimistic UI** | 활성/비활성 토글을 즉시 반영 → 서버 응답으로 정합성 맞춤 → **실패 시 롤백 + 에러 토스트** |
| **분석 대시보드** | KPI(총 클릭·활성 링크·평균 클릭·**캐시 히트율 + 활성 엔진 배지 `Redis`/`In-Memory`/`Fallback`**), 시계열(24h/7d/30d), 기기 도넛, 유입경로·브라우저 막대, 링크별 드릴다운 |
| **Live 연동** | SSE 연결 상태 배지, 클릭 시 새로고침 없이 **토스트 + KPI·차트·최근 로그 즉시 갱신** |
| **UX 디테일** | 스켈레톤 로딩, Empty State, 토스트, 반응형, 라우트 단위 코드 스플리팅(로그인 화면은 Recharts 미포함) |

---

## 🏗 시스템 아키텍처

```mermaid
flowchart LR
    subgraph Client
        B[Browser<br/>React SPA]
        V[Visitor<br/>단축 URL 클릭]
    end

    subgraph Edge["nginx (frontend 컨테이너)"]
        N[Static files<br/>+ Reverse proxy]
    end

    subgraph API["FastAPI (backend 컨테이너)"]
        R["/r/{code}<br/>Redirect"]
        A["/api/v1/*<br/>REST"]
        S["/api/v1/analytics/stream<br/>SSE"]
        C[(FallbackCache<br/>Redis → LRU)]
        RL[Sliding Window<br/>Rate Limiter<br/>Redis → In-memory]
        BT[[BackgroundTasks<br/>클릭 기록]]
        EB{{EventBroadcaster<br/>사용자별 asyncio.Queue}}
    end

    DB[(PostgreSQL / SQLite)]
    RD[(Redis<br/>link cache · rate-limit ZSET)]

    V -->|GET /r/code| N --> R
    B -->|REST + JWT| N --> A
    B -. EventSource .-> N -.-> S
    R <-->|cache-aside| C
    R -->|miss| DB
    R -->|302 즉시 응답 후| BT --> DB
    BT --> EB --> S
    A --> RL
    A --> DB
    A -->|수정/삭제 시 invalidate| C
    C <-->|"GET/SET NX EX<br/>장애 시 인메모리 폴백"| RD
    RL <-->|MULTI: ZREMRANGEBYSCORE·ZADD·ZCARD·EXPIRE| RD
```

### 리다이렉트 → 실시간 반영 시퀀스

```mermaid
sequenceDiagram
    participant V as Visitor
    participant API as FastAPI /r/{code}
    participant C as Cache (Redis / LRU)
    participant DB as Database
    participant BG as BackgroundTask
    participant SSE as SSE Stream
    participant D as Dashboard

    V->>API: GET /r/github
    API->>C: get("github")
    alt cache hit
        C-->>API: CachedLink
    else cache miss
        API->>DB: SELECT link
        API->>C: set("github", snapshot)
    end
    API-->>V: 302 Location (즉시 응답)
    API->>BG: record_click() — 응답 후 실행
    BG->>DB: INSERT click (UA/Referer 파싱, IP HMAC)
    BG->>SSE: publish(owner_id, event)
    SSE-->>D: event: click
    D->>D: 토스트 + KPI/차트/로그 refetch
```

---

## 🤔 기술적 의사결정 & 트레이드오프

### 1. 왜 인메모리 LRU + TTL 캐시인가?
- 단축 URL 서비스는 **읽기(리다이렉트)가 쓰기보다 압도적으로 많고**, 인기 링크에 트래픽이 몰리는(power-law) 패턴이라 LRU 적중률이 높습니다.
- 외부 의존성 없이 `docker compose up` 또는 `uvicorn` 한 줄로 실행되도록 인메모리로 시작했습니다.
- **캐시에는 ORM 객체가 아닌 불변 스냅샷(`CachedLink`)만 저장**해 세션 경계 문제를 피했습니다.
- **만료는 캐시 TTL이 아니라 요청 시점에 판단**합니다. 캐시에 있는 링크라도 만료 시각이 지나면 즉시 `410`을 반환합니다(테스트로 검증).
- **트레이드오프**: 프로세스별 캐시라 여러 인스턴스로 확장하면 무효화가 전파되지 않습니다. → 그래서 같은 `CacheBackend` 인터페이스로 Redis 구현을 추가했습니다(5번). 호출부(리다이렉트·링크 API)는 한 줄도 바뀌지 않았습니다.

### 2. 왜 BackgroundTasks인가? (vs. 메시지 큐)
- 리다이렉트 응답 경로에서 DB 쓰기를 빼서 **사용자 체감 지연을 최소화**합니다(로컬 측정 기준 캐시 히트 리다이렉트 약 8ms).
- DB 쓰기는 스레드풀(`run_in_threadpool`), SSE 발행은 이벤트 루프에서 처리해 루프를 블로킹하지 않습니다.
- **트레이드오프**: 프로세스가 죽으면 처리 중인 클릭 로그가 유실될 수 있습니다(at-most-once). 정확한 과금 등이 필요해지면 Redis Streams / Kafka 같은 큐로 옮기고 배치 INSERT하는 것이 다음 단계입니다.

### 3. 왜 WebSocket이 아니라 SSE인가?
- 대시보드는 **서버 → 클라이언트 단방향** 알림만 필요합니다. SSE는 HTTP 위에서 동작하고, 브라우저 `EventSource`가 **자동 재연결**(`retry: 3000`)을 기본 제공합니다.
- 15초마다 `: ping` 코멘트로 프록시의 유휴 연결 종료를 막고, nginx에서는 해당 경로만 `proxy_buffering off`로 설정했습니다.
- 느린 소비자 때문에 리다이렉트 파이프라인이 막히지 않도록 큐가 가득 차면 **이벤트를 버리는(backpressure)** 전략을 택했습니다.
- **트레이드오프**: `EventSource`는 헤더를 보낼 수 없어 JWT를 쿼리스트링으로 전달합니다(액세스 로그 노출 위험). 운영 환경에서는 짧은 수명의 1회용 스트림 티켓을 발급하는 방식이 더 안전합니다. 다중 인스턴스에서는 `EventBroadcaster`를 Redis Pub/Sub로 교체합니다.

### 4. Sliding Window Log Rate Limiter
- Fixed Window는 경계 시점에 한도의 2배까지 허용되는 버스트 문제가 있어, **최근 N초의 타임스탬프를 정확히 세는** Sliding Window Log를 택했습니다.
- 키별 메모리는 O(limit)이고, 1000회 호출마다 오래된 키를 정리해 메모리 누수를 막습니다.
- 실패한 로그인도 카운트되므로 **브루트포스 방어**가 됩니다.
- 같은 알고리즘을 Redis Sorted Set으로도 구현했습니다(5번).

### 5. 왜 Redis 캐시 & 분산 Rate Limiter인가? + Graceful Fallback 전략
- **문제**: 인메모리 캐시·리미터는 프로세스마다 따로 존재합니다. 워커를 4개로 늘리면 로그인 한도가 사실상 4배가 되고, 한 인스턴스에서 링크를 비활성화해도 다른 인스턴스 캐시에는 TTL 동안 활성 상태로 남습니다.
- **해결**: 상태를 Redis로 옮겨 **모든 인스턴스가 하나의 캐시와 한도를 공유**합니다. 리미터는 `MULTI/EXEC` 파이프라인 한 번(왕복 1회)에 오래된 기록 삭제 → 추가 → 개수 확인 → `EXPIRE`를 원자적으로 처리하고, 거절된 요청은 다시 `ZREM`해 한도를 소모하지 않게 했습니다(인메모리 구현과 동일한 의미).
- **코드가 동기(sync)라 `redis`(동기 클라이언트)를 선택**: 엔드포인트가 스레드풀에서 도는 구조라 `redis.asyncio`를 섞으면 오히려 이벤트 루프 경계가 복잡해집니다.
- **Graceful Fallback**: Redis는 *성능·정확도를 높이는 부가 요소*이지 *가용성의 전제*가 아니라고 판단했습니다.
  - `RedisConnection.run(redis_op, fallback)` 한 곳에서 `RedisError`를 잡아 **인메모리 구현으로 대신 처리**합니다. 요청은 절대 500으로 실패하지 않습니다.
  - 연결·읽기 타임아웃 0.5초 + **실패 후 30초간 Redis를 건너뛰는 서킷 브레이커**로, 장애 중에도 요청마다 타임아웃을 기다리지 않습니다. 경고 로그도 30초에 한 번만 남깁니다.
  - **복구 시 정합성**: 장애 중에 비활성화된 링크는 Redis 무효화가 실패했으므로 Redis에 *활성 상태로 남아 있을 수* 있습니다. 그래서 Redis가 돌아오면 **실제 요청을 처리하기 전에** 링크 캐시 네임스페이스를 비우고(인메모리 캐시도 함께), 그 뒤에 요청을 처리합니다. 이 순서는 테스트로 고정했습니다(먼저 flush하지 않으면 비활성 링크가 302로 열리는 버그를 테스트가 실제로 잡아냈습니다).
  - **flush가 실패하면 복구도 실패로 처리**합니다. 비운 것이 확인되기 전에는 Redis를 다시 쓰지 않으므로, 불안정한 Redis(flapping)에서도 오래된 데이터를 내보내지 않습니다.
  - **무효화는 서킷이 열려 있어도 항상 시도**합니다. 이 인스턴스만 일시적으로 Redis를 못 쓰는 동안에도 다른 인스턴스는 Redis를 읽고 있으므로, 이를 건너뛰면 그쪽에서 TTL 동안 옛 링크가 열립니다. 드문 쓰기 경로라 타임아웃 비용을 감수합니다.
  - **조회와 무효화의 경쟁 조건**: 캐시 미스 요청이 DB를 읽고 캐시에 쓰기 전에 링크가 비활성화되면, 키를 지우기만 해서는 옛 값이 다시 저장됩니다. 그래서 삭제 대신 **10초짜리 삭제 표시**를 남기고 저장은 `SET NX`로 해 옛 값을 거절합니다. 그 10초 동안 해당 링크는 DB에서 읽습니다. DB 읽기부터 캐시 저장까지 10초를 넘거나 그 사이 Redis 복구 flush가 겹치는 드문 경우에는 TTL까지 옛 값이 남을 수 있습니다.
  - `/health`는 Redis 장애 시에도 `200`과 `{"status":"degraded"}`를 반환합니다. 헬스 체크를 실패시키면 오케스트레이터가 *정상 동작 중인* API 컨테이너까지 재시작하기 때문입니다.
- **트레이드오프**: 장애 중에는 한도가 인스턴스별로 적용되고(일시적으로 느슨해짐), 리미터 타임스탬프는 각 서버 시계를 쓰므로 NTP 동기화가 전제입니다. hit/miss 카운터는 프로세스별입니다. SSE 브로드캐스터는 아직 프로세스 내부라, **다중 워커 운영 전에 Redis Pub/Sub 전환이 필요**합니다(그래서 컨테이너는 아직 워커 1개).

### 6. 보안 설계
- **SSRF / 오픈 리다이렉트 방지**: 이 서비스는 URL을 직접 fetch하지 않지만, 내부망 주소로의 리다이렉트를 막기 위해 호스트를 검증합니다. `inet_aton`으로 `127.1`, `0x7f000001` 같은 레거시 IP 표기까지 정규화해 검사합니다. *(DNS 리바인딩은 범위 밖이며, 서버가 URL을 fetch하게 되면 resolve 후 IP 고정이 필요합니다.)*
- **IP 개인정보 보호**: IPv4 주소는 2³²개뿐이라 단순 SHA-256은 무차별 대입으로 역산됩니다. 그래서 서버 비밀키를 섞은 **HMAC-SHA256**으로 저장합니다.
- 다른 사용자의 링크에 접근하면 `403`이 아닌 `404`를 반환해 **존재 여부를 노출하지 않습니다**.

### 7. SQLite ↔ PostgreSQL 이식성
- `DATABASE_URL` 하나로 전환됩니다(`docker-compose.yml`은 PostgreSQL 사용).
- `UTCDateTime` TypeDecorator로 두 DB 모두에서 **항상 timezone-aware UTC**를 반환하도록 통일했습니다.
- 시계열 버킷팅은 DB 방언(`date_trunc` vs `strftime`)에 의존하지 않도록 애플리케이션에서 처리합니다. 대규모 데이터에서는 `date_trunc` + `GROUP BY` 또는 사전 집계 테이블(롤업)로 옮겨야 하며, 코드에 `shortcut:` 주석으로 표시해 두었습니다.

### 8. Frontend: Optimistic UI & 데이터 갱신 전략
- 토글은 **먼저 UI를 바꾸고** 서버 응답으로 덮어쓰며, 실패하면 **이전 스냅샷으로 롤백**합니다. 요청 중에는 같은 항목의 중복 토글을 막습니다.
- 실시간 갱신은 이벤트로 로컬 상태를 직접 패치하지 않고, **이벤트 수신 → 해당 쿼리 refetch** 방식을 택했습니다. 집계 값(차트, KPI)의 정합성을 서버 하나로 유지하기 위해서입니다. 상세 페이지는 **자기 링크의 이벤트일 때만** refetch합니다.
- `useQuery` 훅은 오래된(superseded) 응답을 버려 **경쟁 상태(race condition)를 방지**하고, refetch 중에는 이전 데이터를 유지해 스켈레톤이 깜빡이지 않습니다.
- 차트 색상은 **엔티티 고정 색상**(예: Mobile은 어떤 필터에서도 같은 색)과 색약 대비가 검증된 팔레트를 사용했습니다.

---

## 📚 API 요약

전체 명세는 서버 실행 후 **Swagger UI `/docs`** 에서 확인할 수 있습니다.

| Method | Path | 설명 | 인증 | Rate Limit |
|---|---|---|---|---|
| `POST` | `/api/v1/auth/register` | 회원가입 (+토큰 발급) | – | 5/분 |
| `POST` | `/api/v1/auth/login` | 로그인 → JWT | – | 10/분 |
| `GET` | `/api/v1/auth/me` | 내 정보 | ✅ | – |
| `POST` | `/api/v1/links` | 단축 URL 생성 | ✅ | 30/분 |
| `GET` | `/api/v1/links?q=&status=&sort=` | 목록 (검색·필터·정렬) | ✅ | – |
| `GET` · `PATCH` · `DELETE` | `/api/v1/links/{id}` | 조회 · 부분 수정 · 삭제 (캐시 무효화) | ✅ | – |
| `GET` | `/api/v1/analytics/overview?period=24h\|7d\|30d` | 전체 개요 통계 | ✅ | – |
| `GET` | `/api/v1/analytics/links/{id}?period=` | 링크별 상세 분석 | ✅ | – |
| `GET` | `/api/v1/analytics/stream?token=` | **SSE** 실시간 클릭 스트림 | ✅ (query) | – |
| `GET` | `/api/v1/system/metrics` | 캐시 hit/miss/hit_rate, `cache_backend`(`redis`/`memory`/`memory_fallback`), `redis_connected`, SSE 연결 수 | – | – |
| `GET` | `/r/{short_code}` | 리다이렉트 (`302` / 비활성 `404` / 만료 `410`) | – | – |
| `GET` | `/health` | 헬스 체크 — Redis 장애 시에도 `200` + `degraded` | – | – |

---

## 🚀 실행 방법

### 방법 1. Docker Compose (PostgreSQL + Redis 포함)
```bash
docker compose up --build
```
- 앱: http://localhost:8080 → **"데모 계정으로 1초 체험"** 클릭
- API 문서: http://localhost:8080/docs
- 데모 계정: `demo@shortpulse.dev` / `Demo1234!`

### 방법 2. 로컬 개발 (별도 DB 설치 불필요 — SQLite)
**Backend** (Python 3.11+)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

**Frontend** (Node 20+)
```bash
cd frontend
npm install
npm run dev      # http://localhost:5173 (/api, /r 는 8000번으로 프록시)
```

### 환경 변수 (backend)
| 변수 | 기본값 | 설명 |
|---|---|---|
| `DATABASE_URL` | `sqlite:///./shortpulse.db` | 예: `postgresql+psycopg://user:pw@host:5432/db` |
| `SECRET_KEY` | *(비어 있음 → 실행할 때마다 무작위 생성)* | JWT 서명 및 IP HMAC 키. 고정 기본값이 없어 공개 저장소에서 키가 노출되지 않습니다. 재시작 후에도 로그인을 유지하거나 여러 인스턴스를 띄우려면 반드시 설정하세요 |
| `PUBLIC_BASE_URL` | `http://localhost:8000` | 단축 URL 생성에 쓰는 도메인 |
| `CORS_ORIGINS` | `http://localhost:5173` | 쉼표로 구분 |
| `SEED_DEMO` | `true` | 데모 데이터 시딩 여부 |
| `CACHE_MAX_SIZE` / `CACHE_TTL_SECONDS` | `1024` / `300` | 리다이렉트 캐시 설정 (TTL은 Redis에도 적용) |
| `REDIS_URL` | *(비어 있음)* | 예: `redis://localhost:6379/0`. 비우면 인메모리 캐시·리미터만 사용 (`backend/.env.example` 참고) |

---

## 🧪 테스트

```bash
# Backend — 99개 (pytest, Redis는 fakeredis로 대체해 실제 서버 없이 실행)
cd backend && python -m pytest -q

# Frontend — 53개 (Vitest) + 타입 체크 + 프로덕션 빌드
cd frontend && npm test && npm run build
```

| 영역 | 검증 내용 |
|---|---|
| 인증 | 회원가입/로그인/`me`, 중복 이메일 409, 계정 열거 방지, 비밀번호 해시 저장, 보호 라우트 401 |
| 링크 | Base62 형식·왕복 변환, **코드 충돌 시 재시도**, 커스텀 별칭/중복 409, **예약어 차단**, 별칭 형식 |
| SSRF | 18가지 우회 케이스(사설 IP, IPv6 루프백, IPv4-mapped, 10진수/16진수 IP, 메타데이터 엔드포인트, 크리덴셜 URL 등) |
| 리다이렉트 & 캐시 | 302 + 클릭 로그(UA/Referer 파싱), IP 해시, **hit/miss/hit_rate 카운트**, 비활성화·URL 변경·삭제 시 **캐시 무효화**, **조회 중 비활성화 경쟁 조건**, 캐시된 링크의 만료 410, SSE 이벤트가 **소유자에게만** 전달 |
| Rate Limit | 429 + `X-RateLimit-*`·`Retry-After` 헤더, 실패한 로그인도 카운트, 슬라이딩 윈도우 경계 동작(가짜 시계) |
| 분석 | 기간별(24h/7d/30d) 집계·버킷 수, 기기/유입경로 분포, Top 링크, 링크 단위 스코프, 시딩 멱등성 |
| Redis | `RedisLinkCache` hit/miss/TTL/네임스페이스/무효화, **Redis 장애 시 500 없이 폴백 → 복구 시 오염 캐시 flush**, 장애 중 Redis 재시도는 윈도우당 1회, 분산 리미터 429·헤더, **두 인스턴스 간 한도 공유**, 리미터 폴백 |
| 단위 | LRU 축출·TTL 만료·**멀티스레드 안전성**, UA 파서 9종, 브로드캐스터 backpressure |
| Frontend | 검증 유틸, 포맷터, API 클라이언트(401 처리·에러 파싱), `useDebounce`, `useLiveAnalytics`(가짜 EventSource), **LinksPage 낙관적 업데이트 & 롤백**, 디바운스 검색, LinkComposer 검증·생성 |

---

## 📁 프로젝트 구조

```
shortpulse/
├── backend/
│   ├── app/
│   │   ├── main.py            # 앱 생성, lifespan(테이블 생성 + 시딩), CORS
│   │   ├── config.py          # 환경 변수 설정
│   │   ├── database.py        # 엔진/세션 (SQLite ↔ PostgreSQL)
│   │   ├── models.py          # User, Link, Click + UTCDateTime
│   │   ├── schemas.py         # Pydantic v2 입출력 모델
│   │   ├── security.py        # PBKDF2, JWT, current_user
│   │   ├── base62.py          # Base62 인코딩 / 랜덤 코드
│   │   ├── validators.py      # 별칭 · 예약어 · SSRF 검증
│   │   ├── redis_conn.py      # 공유 Redis 클라이언트 + 장애 감지/폴백(서킷 브레이커)
│   │   ├── cache.py           # CacheBackend(ABC) + TTLLRUCache + RedisLinkCache + FallbackCache
│   │   ├── rate_limit.py      # Sliding Window Rate Limiter (인메모리 / Redis ZSET / Fallback)
│   │   ├── events.py          # SSE 브로드캐스터
│   │   ├── ua.py              # UA/Referer 파서, IP HMAC
│   │   ├── seed.py            # 멱등 데모 데이터
│   │   └── routers/           # auth, links, redirect, analytics, system
│   └── tests/                 # pytest 99개
├── frontend/
│   ├── src/
│   │   ├── lib/               # api 클라이언트, 타입, 검증, 포맷
│   │   ├── hooks/             # useAuth, useQuery, useDebounce, useLiveAnalytics
│   │   ├── components/        # Charts, LinkComposer, QrModal, Toast, Modal, ...
│   │   └── pages/             # Login, Dashboard, Links, LinkDetail
│   └── nginx.conf             # SPA + API/SSE 리버스 프록시
├── docker-compose.yml
└── docs/screenshots/
```

## 🔭 다음 단계 (확장 아이디어)
- SSE 브로드캐스터를 Redis Pub/Sub로 전환해 다중 워커/인스턴스 운영 (캐시·리미터는 Redis 전환 완료)
- 클릭 로그 큐잉(Redis Streams) + 배치 INSERT, 시간 단위 롤업 테이블
- Alembic 마이그레이션, 리프레시 토큰, SSE 1회용 티켓
- 사용자 타임존 기준 일별 버킷 (현재는 UTC 기준)
