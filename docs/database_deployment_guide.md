# RNAi Database 閮ㄧ讲鏂囨。

## 1. 鐩爣

鏈枃妗ｈ鏄庡綋鍓?RNAi 鏁版嵁搴撶郴缁熺殑鍦ㄧ嚎鏋舵瀯鍜岄儴缃叉祦绋嬶紝瑕嗙洊锛?
- 鏁版嵁搴撶粨鏋?- 鍚庣鏈嶅姟渚濊禆
- 瀹瑰櫒鍖栭儴缃叉柟寮?- 鍚姩鍚庣殑鏍￠獙姝ラ
- 甯歌缁存姢寤鸿

鍦ㄧ嚎杩愯鏃剁殑涓诲簱鏄?PostgreSQL銆?
## 2. 褰撳墠鏁版嵁搴撴灦鏋?
### 2.1 鏋舵瀯姒傝

绯荤粺閲囩敤涓夊眰缁撴瀯锛?
- 鍓嶇锛歈uasar/Vue
- 鍚庣锛欶lask API
- 鏁版嵁灞傦細PostgreSQL

鍓嶇璐熻矗妫€绱€佺瓫閫夈€佽鎯呴〉銆佷笅杞姐€佺粺璁″浘琛ㄥ拰 AI 浜や簰鍏ュ彛銆傚悗绔礋璐ｆ暟鎹闂€佹悳绱㈢储寮曘€佺粺璁¤仛鍚堛€佸簭鍒楁瘮瀵广€佸鍑恒€丄I 浠诲姟鍜屽悗鍙?worker銆?
### 2.2 鍦ㄧ嚎鏁版嵁搴?
鏁版嵁搴撶敱 `backend/docker-compose.yml` 绠＄悊锛?
- PostgreSQL 鐗堟湰锛歚16`
- 瀹瑰櫒鍚嶏細`rnai-postgres`
- 榛樿鏁版嵁搴撳悕锛歚rnai_prod`
- 榛樿鐢ㄦ埛锛歚rnai_app`
- 鏁版嵁鍗凤細`postgres_data`

鍚庣瀹瑰櫒鍚嶄负 `rnai-backend`锛岄€氳繃鍚屼竴浠?`.env` 璇诲彇鏁版嵁搴撹繛鎺ュ弬鏁般€?
### 2.3 涓氬姟琛?
涓氬姟鏁版嵁鎸変簲涓瓙搴撶粍缁囷細

- `sigs`
- `higs`
- `migs`
- `vigs`
- `others`

杩欎簺琛ㄩ兘鏄琛ㄧ粨鏋勩€傚墠绔細鎸夎〃 schema 鍔ㄦ€佺敓鎴愬垪琛ㄥ垪銆佽鎯呭尯鍧楀拰绛涢€夐」銆?
### 2.4 甯歌瀛楁

甯歌瀛楁鍖呮嫭锛?
- `row_id`
- `ID`
- `Target Pest`
- `Pest Taxonomy ID`
- `Pest Order`
- `Pest Developmental Stage`
- `RNA Type`
- `RNA Production Method`
- `RNA Length`
- `GC Content`
- `RNA Pesticide sequence`
- `mRNA Sequence`
- `MFE Secondary Structure`
- `Centroid Secondary Structure`
- `Target Gene`
- `Accession`
- `Gene Type`
- `Gene Function`
- `Experimental Environment`
- `Application Method`
- `Delivery Material`
- `Feeding Material`
- `Dosage`
- `Duration`
- `Knockdown Efficiency`
- `Relative mRNA Level`
- `Phenotype`
- `RNAi Efficiency on Phenotype`
- `Phenotypic Result`
- `Notes`
- `Reference`

涓嶅悓琛ㄨ繕鏈夊悇鑷墿灞曞瓧娈碉紝渚嬪锛?
- `sigs`: `Delivery Material`, `Feeding Material`, `Dosage`, `LC50`
- `higs`: `Transgenic Plant`, `Transformation Method`, `Expression System`, `Vector`, `Transgenic Site`
- `migs`: `Microbe`, `Microbe Category`, `Vector`, `Yield`
- `vigs`: `Virus`, `Vector`
- `others`: 浠ラ€氱敤瀛楁涓轰富锛屽苟鍖呭惈閮ㄥ垎瀹為獙鏉′欢瀛楁

### 2.5 杩愯鏃舵淳鐢熻〃

PostgreSQL 涓繕浼氳嚜鍔ㄤ娇鐢ㄨ繖浜涙淳鐢熺粨鏋勶細

- `search_index`
- `entity_normalization_latest`
- `entity_normalization_hits`
- `entity_normalization_hits_default`

鍏朵腑锛?
- `search_index` 鐢ㄤ簬妫€绱㈠姞閫燂紝棣栨鏌ヨ鏃朵細鑷姩寤鸿〃骞跺洖濉?- `entity_normalization_*` 鐢ㄤ簬瀹炰綋褰掍竴鍖栫殑鏈€鏂版€佷笌鍘嗗彶鍛戒腑璁板綍

## 3. 閮ㄧ讲鍓嶅噯澶?
### 3.1 涓绘満瑕佹眰

- Docker Desktop 鎴?Docker Engine
- 鍙敤绔彛锛?  - `5432`锛歅ostgreSQL
  - `5000`锛氬悗绔?API
- 闇€瑕侀鐣欒冻澶熺鐩樼┖闂寸粰 PostgreSQL 鏁版嵁鍗枫€佷笂浼犳枃浠跺拰瀵煎嚭鏂囦欢

### 3.2 閰嶇疆鏂囦欢

涓昏閰嶇疆鏂囦欢鏄?`backend/.env`銆傚缓璁嚦灏戦厤缃互涓嬪彉閲忥細

```env
POSTGRES_DB=rnai_prod
POSTGRES_USER=rnai_app
POSTGRES_PASSWORD=your_strong_password
POSTGRES_HOST=postgres
POSTGRES_PORT=5432

APP_ENV=production
FLASK_ENV=production
REQUIRE_RUNTIME_SECRETS=true

DEEPSEEK_API_KEY=your_api_key
DEEPSEEK_MODEL=deepseek-v4-flash
DEEPSEEK_API_BASE=https://api.deepseek.com/v1

CORS_ALLOWED_ORIGINS=https://your-frontend-domain.example
BACKEND_HOST=0.0.0.0
BACKEND_PORT=5000
```

璇存槑锛?
- `POSTGRES_*` 鍙橀噺蹇呴』瀛樺湪锛屽洜涓哄悗绔惎鍔ㄦ椂浼氬仛鐜鏍￠獙
- 鐢熶骇鐜濡傛灉鍚敤 AI 鍔熻兘锛宍DEEPSEEK_API_KEY` 鍜?`DEEPSEEK_MODEL` 涔熷繀椤婚厤缃?
## 4. 閮ㄧ讲姝ラ

### 4.1 鍚姩鏁版嵁搴撲笌鍚庣

鍦?`backend/` 鐩綍涓嬪惎鍔細

```powershell
docker compose up -d --build
```

鍚姩鍚庝細寰楀埌涓や釜鏍稿績瀹瑰櫒锛?
- `rnai-postgres`
- `rnai-backend`

鍚庣瀹瑰櫒鍐呴儴鐢?`supervisord` 绠＄悊涓や釜杩涚▼锛?
- `gunicorn`
- `AI-article-search-worker`

### 4.2 鍓嶇鏋勫缓

鍓嶇鏄?Quasar SPA锛屾瀯寤哄懡浠わ細

```powershell
npm install
npm run build
```

鏋勫缓浜х墿鍦?`dist/`銆?
## 5. 鍚姩鍚庢牎楠?
### 5.1 瀹瑰櫒鐘舵€?
```powershell
docker ps
```

搴旇嚦灏戠湅鍒帮細

- `rnai-postgres`
- `rnai-backend`

### 5.2 鏁版嵁搴撹繛閫氭€?
鍚庣鏃ュ織涓簲鍑虹幇 PostgreSQL 杩炴帴鎴愬姛淇℃伅銆?
濡傛灉鍚姩澶辫触锛屼紭鍏堟鏌ワ細

- `POSTGRES_HOST`
- `POSTGRES_PORT`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`

### 5.3 鎺ュ彛鍐掔儫娴嬭瘯

寤鸿渚濇妫€鏌ワ細

- `GET /api/sigs?per_page=1`
- `GET /api/others?per_page=1`
- `GET /api/sigs/schema`
- `GET /api/search?q=RNA`
- `GET /api/stats/home`

## 6. 杩愯鏈熻涓鸿鏄?
### 6.1 鎼滅储绱㈠紩

`search_index` 鏄寜闇€鑷姩鍒涘缓鍜屽洖濉殑銆傞娆℃煡璇㈡煇浜涙帴鍙ｆ椂锛屽悗绔細妫€鏌ョ储寮?schema 骞跺湪蹇呰鏃堕噸寤恒€?
杩欐剰鍛崇潃锛?
- 绗竴娆″惎鍔ㄥ悗鐨勯娆℃绱㈠彲鑳借緝鎱?- 鍚庣画鏌ヨ浼氭槑鏄炬洿蹇?
濡傛灉闇€瑕佸噺灏戝喎鍚姩褰卞搷锛屽彲浠ュ湪閮ㄧ讲瀹屾垚鍚庢墜鍔ㄥ仛涓€娆℃绱㈤鐑€?
### 6.2 缂撳瓨

鍚庣鍦ㄨ繘绋嬪唴浣跨敤浜嗛儴鍒嗙紦瀛橈細

- 鎼滅储鎻愮ず缂撳瓨
- facet 缂撳瓨
- 棣栭〉缁熻缂撳瓨

鍥犳锛?
- 鍗曡繘绋嬪唴鍛戒腑浼氭洿蹇?- 澶氳繘绋嬫垨澶氬疄渚嬩箣闂寸紦瀛樹笉鍏变韩
- 鏁版嵁鍙樻洿鍚庯紝蹇呰鏃跺簲閲嶅惎鏈嶅姟鎴栬Е鍙戠浉鍏崇紦瀛橀噸寤?
## 7. 杩愮淮涓庡浠?
### 7.1 澶囦唤

寤鸿鍦ㄤ换浣曟壒閲忓彉鏇村墠鍏堝仛閫昏緫澶囦唤锛?
```powershell
docker exec rnai-postgres pg_dump -U postgres rnai_prod > rnai_prod_backup.sql
```

濡傞渶鍘嬬缉鏍煎紡锛?
```powershell
docker exec rnai-postgres pg_dump -U postgres -Fc rnai_prod > rnai_prod_backup.dump
```

### 7.2 甯歌缁存姢

濡傛灉鍙槸鍋氭暟鎹慨姝ｏ紝浼樺厛璧?PostgreSQL 缁存姢娴佺▼锛?
- 鍏堝浠?- 鍦ㄤ簨鍔￠噷鎵ц reviewed SQL
- 鍐嶈窇楠岃瘉鑴氭湰鍜屾帴鍙ｅ啋鐑熸祴璇?
鏇磋缁嗙殑缁存姢娴佺▼鍙弬鑰?`docs/data_maintenance.md`銆?
## 8. 甯歌闂

### 8.1 鍚庣鍚姩鏃舵姤缂哄皯鐜鍙橀噺

璇存槑 `.env` 閰嶇疆涓嶅畬鏁达紝鑷冲皯琛ラ綈锛?
- `POSTGRES_HOST`
- `POSTGRES_PORT`
- `POSTGRES_DB`
- `POSTGRES_USER`
- `POSTGRES_PASSWORD`

鐢熶骇鐜濡傛灉鍚敤 AI锛岃繕瑕佽ˉ榻愶細

- `DEEPSEEK_API_KEY`
- `DEEPSEEK_MODEL`

### 8.2 鏁版嵁搴撹繛涓嶄笂

浼樺厛妫€鏌ワ細

- PostgreSQL 瀹瑰櫒鏄惁鍋ュ悍
- `POSTGRES_HOST` 鏄惁涓?`postgres`
- `POSTGRES_PORT` 鏄惁涓?`5432`
- `POSTGRES_PASSWORD` 鏄惁鍜屽鍣ㄤ竴鑷?
### 8.3 棣栨鎼滅储寰堟參

杩欓€氬父鏄?`search_index` 棣栨寤鸿〃鎴栧洖濉鑷寸殑锛屽睘浜庨鏈熻涓恒€傜瓑寰呯储寮曞畬鎴愬悗浼氭仮澶嶆甯搞€?
### 8.4 鍓嶇璺ㄥ煙澶辫触

妫€鏌ワ細

- `CORS_ALLOWED_ORIGINS`
- 鍓嶇鏄惁閫氳繃鍚屽煙鍙嶅悜浠ｇ悊璁块棶 `/api`

## 9. 涓婄嚎妫€鏌ユ竻鍗?
- [ ] `backend/.env` 宸插畬鏁撮厤缃?- [ ] `docker compose up -d --build` 鎴愬姛
- [ ] `rnai-postgres` 鍋ュ悍妫€鏌ラ€氳繃
- [ ] `rnai-backend` 姝ｅ父鍚姩
- [ ] 鑷冲皯涓€涓〃鐨?`GET /api/<table>?per_page=1` 杩斿洖姝ｅ父
- [ ] `GET /api/search?q=...` 杩斿洖姝ｅ父
- [ ] `GET /api/stats/home` 杩斿洖姝ｅ父
- [ ] 宸插畬鎴愪竴娆℃暟鎹簱澶囦唤


