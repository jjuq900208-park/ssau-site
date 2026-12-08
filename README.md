# 싸유(SSAU) 자동 상품 사이트

쿠팡 파트너스 **Open API**로 상품을 자동으로 가져와 사이트를 만듭니다. HTML을 손으로 붙여넣을 필요가 없어요.

- **🔥 인기 TOP**: 카테고리마다 판매 순위 1위, 2위… 순서로 번갈아 뽑아요. (`bestcategories` API)
- **💸 할인 특가**: 쿠팡 골드박스 상품을 할인율 높은 순으로 보여줘요. (`goldbox` API)
- **카테고리별 상품**: 판매순, 할인율순, 가격순으로 정렬할 수 있어요. 냉장고·에어컨·노트북·데스크탑은 키워드 검색으로 가져와요.
- 상품을 누르면 파트너스 링크로 쿠팡 구매 페이지가 새 창에서 열려요.
- 상품 검색, 모바일 화면, 파트너스 수수료 고지 문구가 들어 있어요.

## 1. API 키 받기
쿠팡 파트너스 → **추가기능 → 파트너스 API**에서 Access Key와 Secret Key를 발급받으세요.
(API는 파트너스 최종 승인 후 쓸 수 있고, 계정 상태에 따라 실적 조건이 붙을 수 있어요.)

## 2. 내 컴퓨터에서 실행
```bash
export COUPANG_ACCESS_KEY=발급받은키
export COUPANG_SECRET_KEY=발급받은시크릿
python3 -m ssau.build          # 결과: dist/index.html, dist/products.json, dist/cafe24-snippet.html
```
Windows PowerShell에서는 `$env:COUPANG_ACCESS_KEY="..."` 형식으로 설정해요. 설치할 외부 패키지는 없어요(Python 3.9 이상).

API 키 없이 화면만 보고 싶으면, 지금 ssau.store에 올라가 있는 상품으로 만들 수 있어요.
```bash
python3 -m ssau.build --from-html https://ssau.store
```

## 3. 매일 자동 갱신 + 게시 (추천)
1. 이 폴더를 GitHub 저장소로 올려요.
2. 저장소 **Settings → Secrets and variables → Actions**에 `COUPANG_ACCESS_KEY`, `COUPANG_SECRET_KEY`를 등록해요.
3. **Settings → Pages → Source**를 `GitHub Actions`로 바꿔요.
4. **Actions → update-products → Run workflow**로 한 번 실행해요. 이후에는 매일 한국시간 오전 7시 47분에 자동으로 갱신돼요.

### 카페24(ssau.store)에 적용하는 방법
- **A. 카페24를 그대로 쓰는 경우**: `dist/cafe24-snippet.html` 내용을 카페24 메인 디자인의 기존 `#ssau-home` 영역 자리에 **한 번만** 붙여넣어요.
  이 코드는 GitHub Pages의 `products.json`을 불러오기 때문에, 그 뒤로는 상품이 매일 자동으로 바뀌어요.
- **B. 도메인을 GitHub Pages로 옮기는 경우**: Pages 설정에서 Custom domain을 `ssau.store`로 지정하고, 도메인 DNS를 GitHub Pages로 연결해요. 카페24 없이도 사이트가 돌아가요.

## 카테고리 바꾸기
`config.json`의 `categories`를 수정해요.
- `{"best": 1016}`: 쿠팡 카테고리 베스트 (판매순)
- `{"search": "에어프라이어"}`: 키워드 검색 (최대 10개, 시간당 호출 제한이 있으니 너무 많이 넣지 마세요)

| ID | 카테고리 | ID | 카테고리 |
|---|---|---|---|
| 1001 | 여성패션 | 1015 | 홈인테리어 |
| 1002 | 남성패션 | 1016 | 가전디지털 |
| 1010 | 뷰티 | 1017 | 스포츠/레저 |
| 1011 | 출산/유아동 | 1018 | 자동차용품 |
| 1012 | 식품 | 1019 | 도서/음반/DVD |
| 1013 | 주방용품 | 1020 | 완구/취미 |
| 1014 | 생활용품 | 1021 | 문구/오피스 |
| 1024 | 헬스/건강식품 | 1029 | 반려동물용품 |
| 1030 | 유아동패션 | 1025/1026 | 국내/해외여행 |
