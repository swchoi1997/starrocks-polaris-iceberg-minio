# StarRocks + Polaris + Iceberg + MinIO 데이터 스택 구축 가이드

이 프로젝트는 **StarRocks**(OLAP 엔진), **Apache Polaris**(Iceberg REST Catalog), **Apache Iceberg**(테이블 포맷), 그리고 **MinIO**(S3 호환 저장소)를 연동하여 현대적인 데이터 레이크하우스 인프라를 구축하는 예제입니다.

---

## 🚀 시작하기 전에

모든 구성 요소는 Docker를 통해 컨테이너 환경에서 실행됩니다. 아래 순서에 따라 설정을 진행해 주세요.

### 1단계: 인프라 실행 (Docker Compose)

먼저 Docker Compose를 사용하여 필요한 모든 컨테이너 서비스를 백그라운드에서 실행합니다.

```bash
docker compose up -d
```

> [!NOTE]
> 모든 컨테이너가 정상적으로 시작될 때까지 1~2분 정도 기다려 주세요. 특히 StarRocks와 Polaris가 완전히 로드되는 데 시간이 조금 소요될 수 있습니다.

---

### 2단계: Polaris 초기화 설정

Polaris에 카탈로그를 생성하고 권한을 설정하기 위해 초기화 스크립트를 실행해야 합니다.

1.  **구성 파일 수정**: `_init/polaris.toml` 파일을 열고 프로젝트에 맞는 설정을 입력합니다.
    *   `admin_client_id` / `admin_client_secret`: Docker Compose 설정과 일치해야 합니다.
    *   `catalogs`: 생성할 카탈로그 이름 리스트 (예: `iceberg_polaris_prod_catalog`)
    *   `principal_name`: 사용할 서비스 계정 이름

2.  **초기화 스크립트 실행**:
    ```bash
    python _init/polaris_init.py
    ```
    *   이 스크립트는 **인증 토큰 발급**, **카탈로그 생성**, **사용자(Principal) 생성**, **RBAC 권한 할당** 과정을 자동으로 수행합니다.
    *   **중요**: 스크립트 실행 후 출력되는 `Client ID`와 `Client Secret` 정보를 잘 메모해 두세요. 다음 단계에서 필요합니다.

---

### 3단계: StarRocks External Catalog 생성

이제 StarRocks 비정형/정형 데이터 쿼리를 위해 Polaris를 카탈로그로 등록합니다. StarRocks 클라이언트(예: MySQL Client 또는 DBeaver)로 접속하여 아래 SQL을 순서대로 실행하세요.

#### 1) 외부 카탈로그 생성
`{client_id}`와 `{client_secret}` 부분에 이전 단계에서 생성된 Principal 정보를 입력해 주세요.

```sql
CREATE EXTERNAL CATALOG iceberg_polaris_prod_catalog
PROPERTIES (
    "type" = "iceberg",
    "iceberg.catalog.uri" = "http://polaris:8181/api/catalog",
    "iceberg.catalog.type" = "rest",
    "iceberg.catalog.rest.nested-namespace-enabled"="true",
    "iceberg.catalog.security" = "oauth2",
    "iceberg.catalog.warehouse" = "iceberg_polaris_prod_catalog",
    "iceberg.catalog.oauth2.credential" = "{client_id}:{client_secret}", 
    "iceberg.catalog.oauth2.scope"='PRINCIPAL_ROLE:ALL',
    "aws.s3.region" = "us-west-2",
    "aws.s3.endpoint" = "http://minio:9000",
    "aws.s3.access_key" = "admin",
    "aws.s3.secret_key" = "StarRocksDemo1!_minio",
    "aws.s3.enable_path_style_access" = "true"
);
```

#### 2) 카탈로그 선택
생성한 카탈로그를 현재 세션의 기본 카탈로그로 설정합니다.

```sql
SET CATALOG iceberg_polaris_prod_catalog;
```

#### 3) 데모 데이터베이스 생성
Iceberg 테이블을 담을 논리적인 데이터베이스를 생성합니다.

```sql
CREATE DATABASE iceberg_demo;
```

---

## 🛠️ 주요 구성 요소 정보

| 컴포넌트 | 역할 | 접속 정보 (기본값) |
| :--- | :--- | :--- |
| **StarRocks** | 분산 OLAP 쿼리 엔진 | `9030` (MySQL), `8030` (FE HTTP) |
| **Polaris** | Iceberg REST Catalog 관리 | `8181` |
| **MinIO** | S3 호환 Object Storage | `9000` (API), `9001` (Console) |
| **Iceberg** | 데이터 테이블 포맷 | - |

이제 구축된 환경을 통해 고성능의 데이터 레이크하우스 분석을 시작할 수 있습니다! 🚀
