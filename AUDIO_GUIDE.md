# 列車音效、車站廣播與事件系統

## 0.4.2.1 音效工坊

遊戲不含外接音樂包。原有的行車合成、車門提示、鳴笛、保安警音與系統語音均可獨立使用。原版曲調設定移至 `static/audio/default_themes.js`，行車合成參數仍在 `static/audio/profiles.json`。事件由原有的班次日誌提供，`sound_packs.py` 僅處理本機音源檔案，`static/sound_packs.js` 在瀏覽器比對規則與預載，行車計算不等待音樂下載。

1. 將獨立包解壓到本體同一上層資料夾。核對 `OpenDenshaGO/app.py` 及 `OpenDenshaGO/soundpacks/套件代號/pack.json`。無須另安裝套件或變更路線 JSON。
2. 在「列車音效與車站廣播 → 音效工坊」按「重新掃描」。預設使用按資料夾名稱排序的第一個有效包，也可明確指定套件或選「僅用內建合成」。偏好存在該瀏覽器。更新、移走或刪除整個包後再次掃描，免重開伺服器。
3. 點「啟用聲音」，展開「營運音樂」。七項各有開關與試聽。開門與抵達同時觸發時，先聽開門，再接抵達或終點。車站發車和廣播前奏依序播放，之後才是口頭播報。過站略過即將到站曲。關閉「語音廣播」不會關閉旋律。無聲時檢查主音量、營運音樂、靜音鍵和分項開關。
4. 「自動跟隨車型」會比對當前車站及行車方向。試聽終點站取當班終點，其他試聽以目標站為參考。手選車型可略過路線、任務和車站規則，單獨聽該車型。更換音源後請等載入完成。載入期間缺少的聲音由內建合成補上。
5. 本頁替換音檔優先。其餘依車站 → 路線或任務 → 車型 → 營運公司 → 通用 → 既有設定與合成比對。同層優先採用條件較多的規則，條件數相同時方向優先，再依清單順序。缺檔或解碼失敗只影響該檔。介面會顯示掃描時缺檔數及目前使用範圍內的解碼失敗數。

### 自訂獨立包

在 `soundpacks` 新增資料夾，例如 `MyRail`，放入 `pack.json` 及音檔。代號以英數字開頭，限英數字、底線、連字號，最多 64 字元。音檔使用包內相對路徑，各層資料夾及檔名用英數字、底線、連字號，以 / 分隔。支援 WAV、MP3、OGG，每檔不超過 20 MiB。營運音樂每次最多播放 8 秒。套件不執行腳本，不可使用外部連結或上層路徑。

```json
{
  "format": 1,
  "name": "自用短曲",
  "version": "1.0",
  "source": "自行創作",
  "operators": {"metro": "臺北捷運", "c341": "臺北捷運"},
  "common": {"music_broadcast": "bell.wav"},
  "trains": {"metro": {"music_open": "c381/open.wav", "doors_close": "c381/motor.wav"}},
  "rules": [
    {"when": {"operator": "臺北捷運"}, "clips": {"music_close": "close.wav"}},
    {"when": {"route": "示範線", "mission": "local"}, "clips": {"music_departure": "local.wav"}},
    {"when": {"route": "示範線", "station": "北站", "direction": "backward"}, "clips": {"music_terminal": "north.wav"}}
  ]
}
```

`when` 內全部欄位都須符合。route、station 使用路線 JSON 的完整名稱，mission 使用任務 id，direction 為 forward 或 backward，train 為 trains/<車型代碼>.json 車型鍵，operator 取自 operators 對照表。音樂欄位為 music_open、music_close、music_departure、music_broadcast、music_approach、music_arrival、music_terminal。其他音效支援 traction、brake、rolling、horn、notch、doors_open、doors_close、emergency、safety_warning。循環音效宜使用車型或公司層級。自備音樂請保留來源與授權紀錄。

## 0.4.2 內建營運音樂（現為備援）

在「列車音效與車站廣播」按「啟用聲音」，再展開「營運音樂」。25 組短曲由 Web Audio 即時合成，無需下載，沒有使用鐵路公司原曲或錄音。車種設定會改變音程、調高、節奏與泛音，發車後下一站為通過站時節奏略快。車型選擇、分項開關及音量保存在目前瀏覽器。

| 時機 | 行為 |
|---|---|
| 開門 | 開門動作時播放短音。關閉音樂項目仍保留原本的門機提示音。 |
| 關門 | 關門提示後接廣播。 |
| 即將到站 | 只在預定停靠時播放，臨時通過保留通過廣播。 |
| 車站發車 | 起步後播放發車曲。 |
| 廣播前奏 | 發車曲之後、播報下一站之前播放。 |
| 抵達車站 | 停妥開門後接到站旋律。 |
| 終點站 | 最後一站使用獨立的終點旋律。 |

試聽時請留意主音量及營運音樂音量。「替換音效」下拉選單的七個音樂項目可載入 WAV、MP3 或 OGG，單檔上限 20 MiB，每次播放前 8 秒以內，本頁有效。語音沿用路線錄音或系統語音。暫停、靜音、切換班次、頁面隱藏或緊急制動時會中止播放。


## 開始使用

1. 解壓至新資料夾，執行 `start_windows.bat`，瀏覽器按 Ctrl+F5。
2. 右側「列車音效與車站廣播」按 **啟用聲音**；瀏覽器需一次使用者點擊允許播放。
3. 可分別調整主音量、列車音效、行駛環境音及廣播。主音量與分類音量相乘。
4. 以 P 開始，W/S 換檔，H 鳴笛。牽引、制動及行駛循環會隨速度／檔位改變；隧道會改變行駛音色。開／關門、換檔及緊急制動有獨立提示音。
5. 「試聽」可於準備／暫停狀態測試鳴笛和廣播。廣播需系統已安裝對應語言的語音，或指定自備錄音；無語音仍會顯示文字。

0.3.3.2 提供 25 款內建車型，10 輛 E5 與 H5 共用一套牽引音色，其餘各有專用合成設定。變頻器在低速區使用固定載波，進入同步區後依馬達轉速切換脈波階數；齒輪嚙合音依輪徑、齒輪比及車速計算。電制動有獨立切換曲線，低速時逐步混入摩擦與氣流音，文湖線使用膠輪滾動音。遊戲離線即時合成，音效與廣播音量可分開調整。

### 本版新增音色

| 車型 | 合成特徵 |
|---|---|
| E353 | 三菱 IGBT，電制動音上疊加可聽見的斬波器音 |
| 京成 AE | 較低的非同步載波，4.89 減速比帶出較慢的音高變化 |
| E233-1000 | 以固定中心載波起步，進入同步三脈波、一脈波 |
| 223-2000／225-100 | 分別設定非同步帶、齒輪音量與同步段，代表所選 IGBT 車次 |
| 323 | 全閉式馬達與全 SiC 的較低高頻音量 |
| 都營 5500 | 三菱全 SiC，起步非同步音有升調 |
| 銀座 1000／丸之內 2000 | 東芝 PMSM，銀座線兩段起步聲，丸之內線以較輕的 All-SiC 高頻聲呈現 |
| 10 輛 E5／H5 | 共用牽引設備特徵，採 82／31 齒比，保留高速惰行聲 |
| C341 | 西門子 IGBT，使用板南線參考聲型 |

- JR 東日本在來車公開行駛音，及 E353 電制動斬波器聲。[E233 SC85 分析](https://vvvfdb.stars.ne.jp/vvvf_data/jre.html) · [E353 富士回遊／中央線走行音](https://www.youtube.com/watch?v=Zsq1RxLkNM4)
- 京成 AE 的低非同步載波與較慢的變調。[京成 VVVF 分析](https://vvvfdb.stars.ne.jp/vvvf_data/keisei.html) · [Skyliner 全區間走行音](https://www.youtube.com/watch?v=61kkTUEPcVg)
- JR 西日本列車的代表性錄音與控制器差別。[223](https://vvvf.jp/rail/jr-west_223.html) · [225](https://vvvf.jp/rail/jr-west_225.html) · [323](https://vvvf.jp/rail/jr-west_local.html)
- 都營及東京 Metro 載波特徵與 PMSM 動力資料。[都營 5500 走行音](https://www.tetsuyukan.com/soukouon/koei3seku/tokyos/toei.html) · [銀座線走行音](https://www.tetsuyukan.com/soukouon/ote/TokyoMetro/TokyoMetro.html) · [東芝丸之內線設備資料](https://www.global.toshiba/jp/news/infrastructure/2018/10/news-20181011-01.html)
- 高速車齒比及高運量 C341的牽引聲參考。[E5／H5 車型諸元](https://train.mi-ktt.ne.jp/jre/e5/) · [板南線 C341 走行音](https://2427junction.com/taiwantaipeic341.html)

### 聲音依據

- 牽引合成使用研究中的非同步與同步頻帶、電氣頻率的六次諧波，以及齒輪嚙合階次。公開實測頻譜提供了建模依據。[Boucher 與 Stegemann，DAGA 2007](https://pub.dega-akustik.de/DAGA_1999-2008/data/articles/003063.pdf)
- C381 採新輪直徑 850 mm、齒輪比 6.31。E259 依原廠電機品資料使用 96／17 齒比，700T 採 2.79 變速比。[C381 車輛資料](https://www.trsc.com.tw/train/tran-58acf37b4bd8a) · [E259 電機品](https://dl.ndl.go.jp/view/prepareDownload?contentNo=1&itemId=info%3Andljp%2Fpid%2F10385925) · [700T 資料](https://tip.railway.gov.tw/tra-tip-web/tip/file/47676649-0d64-435a-aae0-5ec00b35fee1)
- 音色另參考御堂筋線 30000 系的非同步起步特徵、山手線 E235 的 SiC 變頻器、文湖線膠輪系統及臺鐵車款的加減速特性。[御堂筋線走行音紀錄](https://tetsuyukan.com/soukouon/koei3seku/osakas/osakas.html) · [JR 東日本 E235 資料](https://www.jreast.co.jp/press/2016/20160606.pdf) · [文湖線車輛資料](https://docs.rhsu.cc/zh/cool-stuff/taipei-metro/medium/bt370) · [臺鐵各型電車聲音紀錄](https://www.youtube.com/watch?v=kcL3gDP3Vdw)

`static/audio/profiles.json` 中，`power_stages` 與 `brake_stages` 分別列出牽引與制動的切換點。每列依序是起始速度（km/h）、初始載波（Hz）及同步脈波倍數。第四欄可指定非同步段每增加 1 km/h 的載波升幅（Hz）。載波填 0 時，由倍數乘上電氣頻率。切換點、音量比例及缺乏公開量測的參數均為遊戲調音值。套件提供合成聲音，未逐車校準實車錄音。

兩種遊戲模式均可使用音效、廣播與事件紀錄；智慧煞車輔助仍只在簡單模式顯示。音量、語音開關與語言偏好儲存在本機瀏覽器；重新開啟頁面仍需點啟用聲音。暫停、背景、失去連線時停止播報，恢復後不補播；重開、換車、換線、切換方向、折返及續圈會建立新事件範圍。

## 廣播內容與觸發

| 事件 | 行為 |
|---|---|
| 發車 | 實際開始移動時播報下一個「停靠站」，過站不當作下一停靠站 |
| 接近站點 | 距停車線達到觸發距離時播報一次；停站帶入開門側，過站明示不停車 |
| 到站 | 停妥、全車入月台且成功開門結算時觸發；未開門只停車不算到站 |
| 過站 | 通過設定為過站的停車線時一次觸發 |
| 漏停 | 超過既有漏停判定範圍時觸發，沿用原計分規則 |
| 關門 | 停站時間結束、成功關門時觸發；拒絕關門不播放 |
| 完成／中止 | 終點成功開門或原有事故判定結束班次時一次觸發 |

預設接近距離為 `max(300, min(2500, 速度(m/s) × 25))` m，可在工坊指定 50～5000 m。倒車微調不會重新觸發發車／接近廣播。順逆方向、起終點及隨機月台均使用該班次實際開門側。

廣播有最多 8 筆佇列，不同通知不會同時說話；緊急／事故通知可中斷一般廣播。同站到站、過站或漏停後，取消尚未播出的接近通知。播放期間降低其他音量。超過 15 模擬秒的過時廣播不再播出，跳過停站時間也不補播。沒有匹配語音、素材遺失或解碼失敗會保留字幕並使用可用的預設語音／合成音。

## 工坊編輯與路線 JSON

展開「05 / 車站廣播設定」，設定路線語言、廣播開關與接近距離；可選整條路線或任一站（含起站），編輯特定事件的文字和錄音路徑。每個狀態會顯示實際台詞與來源，修改後切換狀態或對象即自動存入草稿；也可按「儲存此狀態台詞」。按「儲存全部台詞並下載 JSON」會保存整條路線與全部台詞，下一次匯入此 JSON 即可還原，無須逐項另存。僅存入草稿不會跨重新整理保留。支援既有復原與重做。「還原此狀態預設／此狀態沿用整條路線」只會移除目前狀態的文字與錄音覆寫；其他狀態保留。清空台詞並儲存會使用預設／沿用整線。錄音優先於系統語音。站點設定隨站點保留，順逆向會動態替換方向文字。

變數為 `{station}` 本站、`{next_station}` 下一實際停靠站、`{terminal_station}` 本班次終點站、`{door_side}` 該班次開門方向、`{message}` 中止原因。發車廣播請使用 `{next_station}`。自訂文字不會隨選擇的語言自動翻譯。

0.2.4.1a 新增的 `{terminal_station}` 取本班次行進方向最後一個停靠站；尾端連續過站不當作終點，反向／折返自動改用相反方向的終點，中間站起跑也使用該班次實際終點。例如：`本列車開往 {terminal_station}，下一站 {next_station}。`。此變數可用於全部 10 種廣播狀態，下載路線 JSON 時保存原始變數而非固定站名。

```json
{
  "announcements": {
    "enabled": true,
    "language": "zh-TW",
    "approach_distance_m": 600,
    "messages": {
      "departed": {"text": "下一站，{next_station}。"},
      "approaching": {"text": "即將抵達，{station}。{door_side}開門。"}
    }
  }
}
```

每站可選填 `announcements.messages`，格式相同，僅包含該站的覆寫。例如站點原有 name/center/arrival 等欄位旁增加：

```json
"announcements": {
  "messages": {
    "arrived": {"text":"{station}到了。{door_side}開門。", "audio":"audio/station_arrival.wav"}
  }
}
```

固定錄音不會依月台方向或行車方向變聲，錄音內容請自行保持通用。廣播事件鍵為 `departed`（發車）、`approaching`（即將到站）、`approaching_pass`（即將通過）、`arrived`（抵達）、`passed`（過站）、`missed`（漏停）、`closed`（關門）、`completed`（完成）、`failed`（中止）、`emergency`（緊急制動）。0.2.4 的 approaching 台詞仍保留，現在只用於即將到站；即將通過使用獨立台詞，未自訂時使用過站預設。舊 JSON 未包含此設定時直接採預設，不需轉檔。

## 自訂列車音效

臨時試聽：啟用聲音後，選右側「替換音效」項目及 WAV／MP3／OGG。每個項目可放不同檔案；單檔上限 20 MiB。這些替換僅存在本頁記憶體，重新整理後恢復預設；不會把檔案上傳或寫入路線。切換車型仍保留本頁替換，可按恢復預設。

永久使用：將可合法使用的素材放到 `static/audio/`，編輯 `static/audio/profiles.json`。例如在 metro 物件加上：

```json
{
  "metro": {
    "base": 90,
    "harmonic": 2.02,
    "traction": "audio/metro_traction.ogg",
    "brake": "audio/metro_brake.wav",
    "rolling": "audio/metro_rolling.ogg",
    "horn": "audio/metro_horn.wav",
    "notch": "audio/notch.wav",
    "emergency": "audio/emergency.wav",
    "doors_open": "audio/doors_open.wav",
    "doors_close": "audio/doors_close.wav"
  }
}
```

JSON 每個物件最後一項不加逗號。既有 emu、highspeed 可以保留；也可新增自訂 profile，並在 `trains/<車型代碼>.json` 相應車型設 `"sound_profile":"自訂名稱"`。沒有設定或名稱找不到時使用 metro。缺少個別音效時改為合成音，不中斷駕駛。

traction、brake、rolling 為循環音，適合剪成首尾平順的穩定音段；以速度調整播放速度會連帶改變音高。其他項目為單次音。支援瀏覽器可解碼的 WAV／MP3／OGG，請自行確認編碼；檔案路徑須以 audio/ 開頭，允許中文，不接受外部網址或上層路徑。伺服器供應素材時不會掃描電腦其他資料夾。

## 開發者事件 API

`/api/state` 新增 `session_id`、`event_seq`、`announcements`，原有欄位保留。以 `/api/events?session_id=<同班次ID>&after=<上次序號>` 取得增量事件：

```json
{"session_id":"...", "seq":3, "reset":false, "dropped":false,
 "events":[{"session_id":"...","seq":3,"type":"train.horn","elapsed":12.5,"s":590,"direction":"forward"}]}
```

每班保留最新 256 筆，不消費其他客戶端的游標。班次不同、游標超前或緩衝已溢出時只回目前游標並標記 reset/dropped，避免補播舊音效。前端另保留最近 40 筆文字紀錄。新頁面從 state 當前 event_seq 訂閱，因此重新整理不重播已有事件。

事件種類：`train.departed`、`train.notch_changed`、`train.horn`、`train.emergency_brake`、`station.approaching`、`station.arrived`、`station.passed`、`station.missed`、`doors.opened`、`doors.closed`、`service.completed`、`service.failed`。本版事件用於通知與擴充掛接，尚不包含隨機故障／乘客事件、ATS／ATC／ATP、AI 列車、道岔或完整 3D 空間音效。

## 驗證限制

本版已用 Chromium 驗證舊版富士回遊路線匯入、E353 選車、實際啟用 Web Audio 和起步。使用瀏覽器離線音訊渲染檢查 E353 煞車的斬波器頻帶。各車型的聽感受裝置與音量設定影響。

## 0.2.6 黑底字幕時間

右側「列車音效與車站廣播」新增「黑底字幕顯示 秒」（0～600，預設 15）及「淡出 秒」（0～60，預設 1），可使用小數秒。字幕立即出現，不淡入；停留期結束才淡出，淡出完成後清空。新字幕會中止上一則淡出並重新計時。設定保存於瀏覽器，與聲音音量獨立；使用實際秒數計時，暫停模擬時仍會淡出。語音播放長度不延長此顯示時間。臨時營運事件開始／解除也使用此字幕層。

## 0.2.6.1 臨時事件發布

發車前及尚未到達觸發／預告條件的事件不進入播報與字幕清單。通知慢行會帶入站間或站前後區間與 K+ 里程；延長停留會告知目標站名。號誌事件以通過位置解除，不倒數持續秒數。多任務僅公布目前一件，不預告後續類型。異物碰撞位置續行會清除中止字幕，保留事件紀錄與扣分。
