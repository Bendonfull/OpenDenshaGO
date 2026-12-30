# 車型參數

## 0.4.3 自訂車型

每份 `trains/<車型代碼>.json` 只含一個車型物件。內建共 25 種。可在選班介面建立，或直接複製一份至 `trains/custom/my_train.json` 後修改並重新啟動。代碼以小寫英文字母開頭，後續可用小寫英文字母、數字、短橫線或底線，最長 48 字元。須避開系統保留名及已有代碼。表單儲存後立即可選，現有檔案不會被覆寫。檔案為 UTF-8，限 1 MiB。無效自訂檔會略過並於啟動選班時提示。分享路線時請另附使用的車型檔。要移除自訂車型，先確認既有進度與路線不再引用，再關閉程式移走檔案。

- 先選接近目標的範本，再調整車名、節數、全列長度、營運速度、加減速、車重、容量、門數、人流和 P 檔。1～8 個檔位的速度需遞增，末檔即理論極速，不能低於營運上限。變更編組節數時記得同步修改總長、全列門數、車重與容量。
- 在「進階參數」可編輯整份 JSON，按「套用 JSON 至表單」確認後再儲存。保安、車體傾斜、黏著、事故門檻和音效等也從範本繼承。複製 N700S 但不沿用同類曲線校正時，請刪除 curve_profile。載客、牽引與制動的全域設定仍可被路線覆寫。
- appearance 中的 body、roof、stripe 是 #RRGGBB 色碼。width_m、height_m、nose_m 使用公尺。doors 是單節單側的顯示門數，doors_per_side 是供上下車計算的全列單側門數。滑鼠拖曳預覽可旋轉。參數車體可顯示車門動畫。
- OBJ 僅需一節車體，Y 朝上、+Z 朝車頭，長、寬、高會依車型縮放。支援 v、f、負索引、斜線索引、usemtl，建議先將凹面轉為三角面。單節最多 2,500 個頂點與 3,000 個三角面。材質名稱依序為 body、stripe、roof、glass、wheel、light，分別對應索引 0～5。未指定使用車身色。不讀 MTL、貼圖或骨架動畫。
- OBJ 轉成 appearance.mesh，vertices 為 [x,y,z]，X、Z 在 −0.5 到 0.5，Y 在 0 到 1。faces 為 [a,b,c,材質索引]，頂點從 0 起算。模型內嵌在車型檔，預覽與沿線 AI 逐節使用同一模型，超過 300 面時遠景切回參數車體。按「使用參數模型」可移除匯入模型。本車仍以駕駛室視角行駛。

## 軌道超高估值

所有內建路線的超高皆為遊戲估值，沒有逐段實測。正負曲率均以正的外軌高差表示，逆向會反轉曲率。直線忽略超高。工坊可輸入 0～220 mm，舊路線未指定時沿用原先設定。軌距可輸入 600～2,000 mm，留白預設 1,435 mm。

製作內建 JSON 時，依建議車型與路線設定，以較低的營運、路線與區段上限換成 m/s 作為 v，取 `round(0.72 × gauge_mm × v² / (9.81 × abs(R)))`。高鐵類上限 200 mm、窄軌 105 mm、低速捷運 120 mm、其他 150 mm。東海道・山陽的 N700S 估值使用全線設計參考速度，區段上限仍獨立生效。cant_source 記錄初始估值來源及上限。調整速限不會自動重寫已設定的軌道高差。

一般曲線的超高補償為 `9.81 × cant_mm / gauge_mm`。東海道・山陽搭配 N700S 的既有校正改為按超高比例換算，200 mm、軌距 1,435 mm、R2500 時保持 270 km/h，不重複套用舊補償。區段限速、同組連續曲線最低限速與車尾出清仍有效。僅模擬區段高差與曲線速度，未模擬緩和曲線的連續超高變化。

## 0.3.3.2 新增的代表編組

| 新增車型 | 編組 | 全長 m | 營運／理論上限 km/h | 代表路線 |
|---|---:|---:|---:|---|
| JR 東日本 E353 富士回遊 | 3 | 63.36 | 130／130 | 富士回遊 |
| 京成 AE 形 Skyliner | 8 | 160 | 160／160 | Skyliner |
| JR 東日本 E233-1000 京濱東北・根岸線 | 10 | 200 | 120／120 | 京濱東北・根岸線 |
| JR 西日本 223-2000 新快速 | 8 | 160 | 130／130 | 京都・琵琶湖・湖西線 |
| JR 西日本 225-100 新快速 | 8 | 160 | 130／130 | 京都・琵琶湖・湖西線 |
| JR 西日本 323 大阪環狀線 | 8 | 160 | 100／100 | 大阪環狀線 |
| 都營淺草線 5500 形 | 8 | 144 | 120／130 | 都營淺草線 |
| 東京 Metro 銀座線 1000 系 | 6 | 96 | 65／80 | 東京銀座線 |
| 東京 Metro 丸之內線 2000 系 | 6 | 108 | 75／80 | 東京丸之內線 |
| JR 東日本 E5 新幹線 | 10 | 253 | 320／360 | 東北・北海道新幹線 |
| JR 北海道 H5 新幹線 | 10 | 253 | 320／360 | 東北・北海道新幹線 |
| 臺北捷運 C341 板南線 | 6 | 141 | 80／90 | 台北捷運板南線 |

長度採遊戲使用的連結面間或名目編組長，依車型規格推算。規格資料所列最大加減速度用於建立簡化曲線，乘客、重量、P 檔分段與事故門檻為遊戲參數。E5／H5 10 輛為 8M2T，既有 `shinkansen` 16 輛仍可選擇。富士回遊使用可單獨行駛富士急行線的 3 輛編組，遊戲全程採固定編組；新宿至大月的實車可與 9 輛編組連掛。淺草線、京濱東北線等實際路線上限由載入的 JSON 決定。

- E353 與 E233 編組及用途。[JR 東日本 E353](https://www.jreast.co.jp/train/express/azusa_kaiji.html) · [JR 東日本 E233](https://www.jreast.co.jp/train/local/e233.html) · [E353 車體與齒比資料](https://train.mi-ktt.ne.jp/jre/e353/)
- Skyliner AE 規格。[京成電鐵車型介紹](https://www.keisei.co.jp/keisei/tetudou/accessj/sharyou.php) · [AE 電機與齒比技術概要](https://jglobal.jst.go.jp/detail?JGLOBAL_ID=201002239410865306)
- 223、225 及 323。[JR 西日本車輛資料](https://www.westjr.co.jp/company/info/issue/data/pdf/data2023.pdf) · [JR 西日本 323 系公告](https://www.westjr.co.jp/press/article/items/160229_00_323.pdf)
- 都營與東京 Metro 編組與加減速。[日本地下鐵協會都營車輛指南](https://www.jametro.or.jp/subway/japan/tokyo/guide.html) · [東京 Metro 車輛諸元](https://www.tokyometro.jp/corporate/business/procurement/pdf/overview_rolling_stock_fleet_jp.pdf) · [銀座線 1000 系規格](https://www.tokyometro.jp/corporate/enterprise/passenger_rail/cars/working/ginza_1000/pdf/specifications.pdf)
- 10 輛新幹線與共同基本規格。[JR 東日本 E5](https://www.jreast.co.jp/train/shinkan/e5.html) · [JR 北海道 H5](https://www.jrhokkaido.co.jp/train/shinkansen.html) · [E5 平衡速度及起動性能](https://www.jorsa.or.jp/en/activities/publicity/pdf/jriSample.pdf)
- C341。[臺北捷運局 C341 車輛技術資料](https://ebook.dorts.gov.taipei/JRTST/ebook/no48/files/basic-html/page138.html) · [C341 運行及電機資料](https://2427junction.com/taiwantaipeic341.html)

## 0.3.3.1b 牽引檔位與理論最高速度

最高 P 檔的牽引上限採車型理論最高速度。速度表色帶與車型性能頁會顯示此數值。一般班次的超速判定、保安與自動排時採營運上限及當前路線限速。自 0.5.0.2 起，夜間無速限測試改採車型理論上限，保留曲線與號誌限制。坡度、載重和黏著狀況會影響實際可達車速。

| 車型 | 營運上限 km/h | 理論上限 km/h | P 檔依序上限 km/h |
|---|---:|---:|---|
| 淡海輕軌 行武者 | 70 | 80 | 22、45、80 |
| 文湖線 INNOVIA APM 256 | 70 | 80 | 18、40、80 |
| 高雄捷運 Siemens Modular Metro | 80 | 90 | 20、38、58、90 |
| 大阪地鐵 30000 系 | 70 | 80 | 18、36、53、80 |
| 捷運 C381 | 80 | 90 | 18、34、50、65、90 |
| 台鐵 EMU900 | 130 | 140 | 24、50、76、102、140 |
| JR 東日本 E235 | 120 | 120 | 23、48、73、96、120 |
| JR 東日本 E259 | 130 | 130 | 25、48、70、92、111、130 |
| 台鐵 普悠瑪 TEMU2000 | 140 | 150 | 25、50、75、100、120、150 |
| 台鐵 EMU3000 | 130 | 150 | 24、47、69、91、112、150 |
| 高鐵 700T | 300 | 315 | 40、85、130、175、220、265、315 |
| JR 東海 N700S | 300 | 360 | 38、81、125、170、215、260、360 |
| 新幹線 E5 | 320 | 360 | 40、80、120、160、200、240、280、360 |

設計速度有公開資料時優先採用。N700S 採確認試驗車達到的 360 km/h。E5 的 360 km/h 參考公開的平衡速度資料。大阪地鐵御堂筋線 30000 系的 80 km/h 採二手車型資料作為遊戲設定。

- 淡海輕軌、新北市捷運工程局[汐止東湖線路線規劃](https://www.dorts.ntpc.gov.tw/cdn/file/20230712/c8b7fbcb-3ad4-461e-adcd-853359ce7f9e.pdf)
- 文湖線與 C381、臺北捷運[車型統計](https://www-ws.gov.taipei/001/Upload/405/relfile/18288/7592/8c6c8811-f50a-402a-b961-c23067fba50c.pdf)
- 高雄捷運、高雄市捷運工程局[紅橘線相容電聯車規格](https://mtbu.kcg.gov.tw/FileContent/GetDownloadFile?fileCaption=%E7%B5%B1%E5%8C%85%E6%A8%99%E5%BB%A0%E5%95%86%E8%AA%AA%E6%98%8E%E6%9C%83%E7%B0%A1%E5%A0%B1&fileDictionary=Activities&fileFormat=.pdf&fileName=20210810141840986.pdf)
- 大阪地鐵[30000 系車型資料](https://zh.wikipedia.org/wiki/%E5%A4%A7%E9%98%AA%E5%B8%82%E4%BA%A4%E9%80%9A%E5%B1%8030000%E7%B3%BB%E9%9B%BB%E8%81%AF%E8%BB%8A)
- 臺鐵[EMU900](https://www.twarchitect.org.tw/works/%E9%80%9A%E5%8B%A4%E5%88%97%E8%BB%8A-emu900/)、[EMU3000](https://www.twarchitect.org.tw/works/%E8%87%BA%E9%90%B5%E5%88%97%E8%BB%8A%E5%AE%B6%E6%97%8F%E2%88%A3%E5%9F%8E%E9%9A%9B%E5%88%97%E8%BB%8A-emu3000/) 及日本車輛[普悠瑪](https://www.n-sharyo.co.jp/business/tetsudo/pages/ztaiw_temu2000.htm)
- JR 東日本[E235](https://www.jreast.co.jp/train/local/e235.html) 與 [E259](https://www.jreast.co.jp/train/express/nex.html)
- 運安會[700T 車輛設計速度](https://www.ttsb.gov.tw/media/4931/109%E5%B9%B4%E9%90%B5%E9%81%93%E7%B4%80%E9%8C%84%E8%A3%9D%E7%BD%AE%E6%99%AE%E6%9F%A5%E5%A0%B1%E5%91%8A-r1.pdf?mediaDL=true)
- JR 東海[N700S 速度試驗](https://jr-central.co.jp/news/release/_pdf/000039570.pdf)
- JORSA [E5 性能資料](https://www.jorsa.or.jp/en/activities/publicity/pdf/jriSample.pdf)

溫度從 25°C 起算，80°C 提示溫度偏高，95°C 起逐步降載。暫停時模擬溫度停止變化。折返或續圈沿用同一組列車的溫度，並計入終點停留期間的冷卻。

## 車輛基礎性能

編輯 `trains/<車型代碼>.json` 後重啟程式。下列為遊戲採用值，依整列長度排序；各車輛全長共用於月台、停車線、限速解限及排時。

| 車型 | 輛／節 | 全長 m | 營運上限 km/h | 起動 m/s² | 常用煞車 m/s² | 緊急煞車 m/s² |
|---|---:|---:|---:|---:|---:|---:|
| 淡海輕軌 行武者 | 5 | 34.45 | 70 | 1.000 | 1.000 | 1.300 |
| 文湖線 龐巴迪 INNOVIA APM 256 | 4 | 55.12 | 70 | 1.000 | 1.000 | 1.300 |
| JR 東日本 E259 | 6 | 124.86 | 130 | 0.700 | 0.900 | 1.200 |
| 捷運 C381 | 6 | 141 | 80 | 1.000 | 1.000 | 1.300 |
| 台鐵 普悠瑪 TEMU2000 | 8 | 168.39 | 140 | 0.700 | 0.850 | 1.200 |
| 大阪地鐵 30000 系（御堂筋線） | 10 | 187.4 | 70 | 0.850 | 1.000 | 1.300 |
| 台鐵 EMU900 | 10 | 205.56 | 130 | 0.700 | 0.700 | 1.200 |
| JR 東日本 E235（山手線） | 11 | 220 | 120 | 0.833 | 1.167 | 1.300 |
| 台鐵 EMU3000 | 12 | 245.7 | 130 | 0.700 | 0.850 | 1.200 |
| 高鐵 700T | 12 | 304 | 300 | 0.556 | 0.750 | 1.050 |
| JR 東海 N700S | 16 | 404.7 | 300 | 0.722 | 0.800 | 1.100 |
| 新幹線 E5 | 16 | 405 | 320 | 0.500 | 0.800 | 1.100 |

## 本版數值依據與限制

- 淡海行武者為一列五節連接車，並非五列車重聯；34.45 m 依台灣車輛／新北捷運規格。
- 文湖線龐巴迪為四輛，55.12 m 依臺北市政府工程問答。
- 普悠瑪八輛 168.39 m 依運安會／臺鐵事故調查列車基本尺寸表；EMU900 十輛 205.56 m 依鐵道局調查報告。使用整列總長，沒有誤用僅車體長。
- EMU3000 改十二輛，245.7 m 採公開參考值；本次沒有取得原廠完整尺寸表，加減速沿用模擬設定。
- E259 採六輛，124.86 m 為包含車端連結部分的模擬參考值，未取得完整原廠總長表；近畿車輛公開表僅列車體長，不能直接當整列總長。速度上限 130 km/h 依 JR 東日本。
- E235 採山手線十一輛、每輛 20 m，合計 220 m；J-TREC 技報提供 120 km/h、起動 3.0 km/h/s、減速度 4.2 km/h/s。這裡將單一加減速度套入簡化模型，並非實車完整牽引曲線。
- 大阪 30000 系採御堂筋線十輛（先頭 18.9 m×2＋中間 18.7 m×8＝187.4 m）、70 km/h；不採谷町線六輛或 30000A。
- N700S 採十六輛（27.35 m×2＋25 m×14＝404.7 m）。車型上限採山陽區間 300 km/h；模擬東海道需另設路線上限 285 km/h。
- 既有 E5 仍保留原版十六輛／405 m 遊戲自訂編組，不宣稱為現實 E5 編組。
- 未特別註明核實的加減速度、傾斜補償上限、橫向加速度和事故門檻均為遊戲參數。普悠瑪／N700S 新增傾斜補償，角度採 2°／1°模擬設定；未模擬啟用速度、延遲和輪軌受力。

## 本版參考來源

- 臺北市政府車廂尺寸：https://dahr.gov.taipei/News_Content.aspx?n=D037A6FEDF678C70&s=64BA8365B018394B&sms=87415A8B9CE81B16
- 淡海輕軌：https://www.trsc.com.tw/train/tran-58ad2b69be798
- 普悠瑪總長表：https://www.railway.gov.tw/tra-tip-web/tip/file/d2a8e89f-1ab8-4355-9f5f-bf04c0a4f9af
- 普悠瑪製造商：https://www.n-sharyo.co.jp/business/tetsudo/pages/ztaiw_temu2000.htm
- EMU900：鐵道局《1110606 臺鐵第1247次桃園站電車故障事件》表 3.4-1；《1120620 宏仁女中平交道調查報告》2.2.1：https://www.rb.gov.tw/public/upimgs/E01/1120620宏仁女中平交道調查報告.pdf
- EMU3000 編組：https://www.railway.gov.tw/tra-tip-web/tip/tip005/tip511/detail/4710704014659
- E259：https://www.jreast.co.jp/train/express/nex.html 、https://www.kinkisharyo.co.jp/ourproducts/?cat=1
- E235：https://www.j-trec.co.jp/company/070/04/jtr04_094-099.pdf 、https://www.j-trec.co.jp/company/070/07/jtr07_026-031.pdf
- 大阪御堂筋線 30000 系編組運用：https://subway.osakametro.co.jp/news/news_release/20250120_sougochokutsu_55th_anniversary.php（尺寸為本版採用參考值）
- N700S：https://www.n-sharyo.co.jp/business/tetsudo/pages/jrcn700s.htm

## 設定欄位

- `operating_max_kmh`：營運最高速度，用於營運限速、保安及排時。
- `theoretical_max_kmh`：理論最高速度，須等於 `power_notch_limits_kmh` 最後一檔的上限。舊版自訂車型缺少此欄位時沿用既有營運上限。
- `acceleration_mps2`：起動牽引加速度基準。
- `service_brake_mps2`：B8 常用全煞車減速度；B1–B7 按比例。
- `emergency_brake_mps2`：緊急煞車減速度，獨立於常用煞車。
- `curve.tilt_enabled`／`max_tilt_deg`：是否提供車體傾斜補償及最大角度。
- `curve.comfort_lateral_mps2`：乘坐舒適度橫向加速度，皆為模擬值。
- `curve.max_unbalanced_mps2`：未平衡橫向加速度的獨立上限，皆為模擬值。
- `length`：月台長度預設、列車尾端限速、停車線及排時起點共用。

## 計算與限制

曲線等效加速度 `a = min(未平衡上限, 舒適度 + 9.81 × tan(啟用的傾斜角))`。
曲線速度 `3.6 × sqrt((a + 超高補償) × abs(R))`；直線不套此項。最後取營運速度、整體限速、區段手動限速（非空）、曲線速度的最小值，向下取至 5 km/h 倍數。

E5 傾斜關閉時只使用舒適度值。此模型不含完整輪軌受力、傾斜啟動速度／延遲、緩和曲線或實際鐵路核准限速，不能視為真實行車安全模型。車體傾斜僅參與限速，未新增畫面傾斜動畫。工坊與 Python 共用相同公式，測試覆蓋正負曲率及各速度上限。

牽引沿用隨速度衰減的遊戲模型：`a0 × max(0.28, 1-(v/營運上限)²)`。駕駛與排時使用同一函式；另扣阻力與坡度影響。煞車為簡化定減速度，不含實車速度分段曲線。營運上限仍是警示與扣分門檻，沒有新增 ATP 自動制動。

## 官方參考

- 台北高運量編組、尺寸、加速度及速度：https://ebook.dorts.gov.taipei/ebook/no21/files/basic-html/page22.html
- 台北高運量制動參考：https://ebook.dorts.gov.taipei/ebook/no21/files/basic-html/page23.html
- 鐵道局 EMU3000 編組與速度、700T 長度與加速度：https://www.rb.gov.tw/zh-TW/main/main_71/main_80/main_87/main_89/
- E5 320 km/h 與傾斜系統：https://www.jreast.co.jp/train/shinkan/e5.html
- E5 最大傾斜 1.5°：https://www.jreast.co.jp/development/tech/pdf_65/tech-65-05-15.pdf


## 0.1.4 事故規則
新增 derailment.limit_ratio、minimum_excess_kmh、absolute_speed_ratio。這些都是遊戲設定，非實車脫軌極限；公式與預設值見 README。超過門檻或撞到止擋會結束遊戲。


## 0.3.1 天氣與載重

工坊 09 可啟用並設定天氣、載客模式、各站需求及每車型載重／制動力；原路線檢查器改為 10。未啟用時維持原物理。參數、相容性及範圍見 [WEATHER_LOAD_GUIDE.md](WEATHER_LOAD_GUIDE.md)。
