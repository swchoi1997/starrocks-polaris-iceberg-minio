import requests
import json
import time
import tomllib

def get_config():
    """
    polaris.toml 파일로부터 구성 정보를 로드합니다.
    """
    with open("polaris.toml", "rb") as f:
        return tomllib.load(f)


def get_authentication_token():
    """
    Polaris의 OAuth2 client credentials flow를 사용하여 인증 토큰을 발급받습니다.
    """
    print("\n[단계 1] 인증 토큰 생성 중...")
    config = get_config()
    payload = {
        "grant_type": "client_credentials",
        "client_id": config["polaris"]["admin_client_id"],
        "client_secret": config["polaris"]["admin_client_secret"],
        "scope": "PRINCIPAL_ROLE:ALL"
    }

    try:
        base_url = config["polaris"]["url"]
        auth_api = config["polaris"]["api"]["auth"]
        r = requests.post(f"{base_url}{auth_api}", data=payload)

        r.raise_for_status()

        if r.status_code == 200:
            polaris_token = r.json()["access_token"]
            print(f"  [✓] 인증 성공! 토큰 정보 발급 완료.")
            return polaris_token

    except Exception as e:
        import traceback
        print(f"  [✗] 인증 실패: {str(e)}")
        # traceback.print_exc() # 상세 오류가 필요한 경우 주석 해제
        raise e


def create_catalogs(catalogs: list[str], _token: str):
    """
    지정된 이름의 카탈로그들을 생성합니다. 
    MinIO(S3 호환 저장소)와 연결 정보를 설정합니다.
    """
    print("\n[단계 2] 카탈로그 생성 작업 시작...")
    headers = {"Authorization": f"Bearer {_token}", "Content-Type": "application/json"}
    config = get_config()

    result = []
    for name in catalogs:
        base_url = config["polaris"]["url"]
        catalogs_api = config["polaris"]["api"]["catalogs"]

        # 이미 존재하는지 확인
        resp = requests.get(
            url=f"{base_url}{catalogs_api}/{name}",
            headers=headers
        )

        if resp.status_code == 200:
            print(f"  [-] 카탈로그 '{name}' (이미 존재함)")
            result.append(name)
            continue

        # 신규 생성 정보 설정 (MinIO S3 설정 포함)
        body = {
            "catalog": {
                "name": name,
                "type": "INTERNAL",
                "properties": {"default-base-location": f"s3://{name}"},
                "storageConfigInfo": {
                    "storageType": "S3",
                    "allowedLocations": [f"s3://{name}/*"],
                    "region": "us-east-1",
                    "endpoint": "http://minio:9000",
                    "pathStyleAccess": True,
                    "stsUnavailable": True
                }
            }
        }

        r = requests.post(
            url=f"{base_url}{catalogs_api}",
            headers=headers,
            data=json.dumps(body)
        )
        
        if r.status_code in [200, 201]:
            print(f"  [✓] 카탈로그 '{name}' 생성 완료")
            result.append(name)
        elif r.status_code == 409:
            print(f"  [-] 카탈로그 '{name}' (이미 존재함 - 409)")
            result.append(name)
        else:
            print(f"  [✗] 카탈로그 '{name}' 생성 실패: {r.text}")

    return result

def create_principal(name: str, _token: str):
    """
    Spark 등에서 사용할 Principal(사용자)을 생성합니다.
    생성 시 반환되는 Client ID와 Secret은 나중에 접근 시 필요합니다.
    """
    print(f"\n[단계 3] Principal('{name}') 생성 중...")
    config = get_config()
    headers = {"Authorization": f"Bearer {_token}", "Content-Type": "application/json"}

    base_url = config["polaris"]["url"]
    principals_api = config["polaris"]["api"]["principals"]

    # 이미 존재하는지 확인
    resp = requests.get(f"{base_url}{principals_api}/{name}", headers=headers)
    if resp.status_code == 200:
        print(f"  [-] Principal '{name}' (이미 존재함)")
        return None

    body = {
        "principal": {"name": name, "properties": {"purpose": "demo"}},
        "credentialRotationRequired": False
    }
    r = requests.post(f"{base_url}{principals_api}", headers=headers, data=json.dumps(body))

    if r.status_code == 201:
        data = r.json()
        creds = data["credentials"]
        print(f"  [✓] Principal '{name}' 생성 성공")
        print(f"      - Client ID: {creds['clientId']}")
        print(f"      - Client Secret: {creds['clientSecret']}")
        return creds
    elif r.status_code == 409:
        print(f"  [-] Principal '{name}' (이미 존재함 - 409)")
        return None
    else:
        print(f"  [✗] Principal 생성 실패: {r.text}")
        raise Exception(f"Failed to create principal: {r.text}")


def rbac(_created_catalogs, _principal, _token):
    """
    Polaris의 RBAC(역할 기반 접근 제어)를 설정합니다.
    Polaris 구조: Principal → Principal Role → Catalog Role → Catalog
    위 계층 구조를 순서대로 연결하여 권한을 부여합니다.
    """
    print("\n[단계 4] RBAC 및 권한 설정 시작...")
    config = get_config()

    base_url = config["polaris"]["url"]
    catalogs_api = config["polaris"]["api"]["catalogs"]
    principals_api = config["polaris"]["api"]["principals"]
    principals_roles_api = config["polaris"]["api"]["principals-roles"]

    catalogs = f"{base_url}{catalogs_api}"
    principals = f"{base_url}{principals_api}"
    principals_roles = f"{base_url}{principals_roles_api}"

    headers = {"Authorization": f"Bearer {_token}", "Content-Type": "application/json"}

    # 4.1 Principal Role 생성 및 Principal에 할당
    role_name = f"{_principal}_role"
    role_body = {"principalRole": {"name": role_name}}
    
    # 역할 생성
    requests.post(f"{principals_roles}", headers=headers, data=json.dumps(role_body))
    
    # 사용자(Principal)에게 역할 부여
    put = requests.put(f"{principals}/{_principal}/principal-roles", headers=headers, data=json.dumps(role_body))
    put.raise_for_status()
    print(f"  [✓] Principal Role '{role_name}' 생성 및 '{_principal}'에 할당 완료")

    for cat in _created_catalogs:
        # 4.2 Catalog Role 생성
        cat_role = f"{cat}_role"
        cat_role_body = {"catalogRole": {"name": cat_role}}
        requests_post = requests.post(f"{catalogs}/{cat}/catalog-roles", headers=headers,
                                      data=json.dumps(cat_role_body))

        # 4.3 Principal Role과 Catalog Role 연결 (이미 연결되어 있지 않은 경우)
        if requests_post.status_code != 409:
            requests_put = requests.put(f"{principals_roles}/{role_name}/catalog-roles/{cat}", headers=headers,
                                        data=json.dumps(cat_role_body))
            requests_put.raise_for_status()

        # 4.4 카탈로그에 실제 권한(Grant) 부여 (CATALOG_MANAGE_CONTENT: 모든 콘텐츠 관리 권한)
        grant_body = {
            "grant": {"type": "catalog", "privilege": "CATALOG_MANAGE_CONTENT"}
        }
        r = requests.put(f"{catalogs}/{cat}/catalog-roles/{cat_role}/grants", headers=headers,
                         data=json.dumps(grant_body))

        r.raise_for_status()
        print(f"  [✓] 카탈로그 '{cat}'에 대한 모든 관리 권한 부여 완료")

    print("\n✨ Polaris 초기화 작업이 모두 완료되었습니다. ✨\n")


if __name__ == '__main__':
    print("==========================================")
    print("    Polaris 초기화 스크립트 실행 중")
    print("==========================================")
    
    config = get_config()

    try:
        # 1. 인증 토큰 획득
        token = get_authentication_token()

        # 2. 카탈로그 생성
        created_catalogs = create_catalogs(config["polaris"]["catalogs"], token)

        # 3. Principal(사용자) 생성
        principal_name = config["polaris"]["principal_name"]
        principal = create_principal(principal_name, token)
        
        if principal is None:
            print(f"\n[!] 중복 Principal 존재: '{principal_name}'에 대한 기존 설정을 유지합니다.")
        else:
            print(f"\n[!] 새 Principal이 생성되었습니다. 위 자격증명 정보를 안전하게 보관하세요.")

        # 4. 권한 설정 (RBAC)
        # Polaris의 권한 모델은 다음과 같은 순서로 연결됩니다:
        # [Principal] → [Principal Role] → [Catalog Role] → [Catalog]
        rbac(created_catalogs, principal_name, token)

    except Exception as e:
        print(f"\n[!] 오류 발생으로 인해 작업이 중단되었습니다.")
        print(f"    오류 내용: {str(e)}")
        exit(1)

    print("==========================================")
