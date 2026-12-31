# 營運班表與本車選班 ｜ 0.5.0.3

## 查找共線區間

「行駛區間」中的數量以所選方向及班表計。車種與關鍵字會再縮小結果。只想看短程車，請選「部分區間」。所有站均停的路線仍可依不同起訖區間選車。「全程」以遊戲地圖為準，列車可能在地圖外繼續營運。

| 路線 | 核對與調整 |
|---|---|
| 東海道・山陽 | 逐站對照兩日的六系列列車。のぞみ、ひかり、こだま、さくら、みずほ、つばめ共 888 筆。保留原編號、始發時分、停站和 N700S 校準。博多南線只相交於博多，沒有可駕駛的共用站間。 |
| 東北・北海道 | 東京至大宮加入北陸的かがやき、はくたか、あさま和上越的とき、たにがわ。つばさ至福島，こまち至盛岡。部分つばさ單獨運轉。 |
| 大阪環狀 | 天王寺至大阪西側區間列入はるか、くろしお、らくラクやまと及各種快速。西九條分岔的夢咲線列車僅行駛重疊部分。地下月台與相鄰專用線使用地圖現有軌道近似。 |
| 京都・琵琶湖・湖西 | 琵琶湖方向在山科截短，湖西方向納入堅田、近江舞子、近江今津、永原等區間。列車中途改種別時，選單按主服務類別歸類。 |
| 京成 | 京成本線在京成高砂分流，僅於機場再次共線者拆為兩個選項，不會穿越北總線。另列青砥匯入、北總線、通勤特急和早晚 Liner。 |
| 京濱東北・根岸 | 橫濱線各停與快速在東神奈川匯入，行駛到櫻木町、磯子或大船。另列南浦和、蒲田等中途始發。 |
| 富士回遊 | 加入大月、高尾、立川與中野等站的匯入列車，包含青梅、東西線直通與むさしの号。跨大月繼續往河口湖的直通車保留實際路徑。 |
| 都營淺草 | 納入京急在泉岳寺匯入及折返的車次，含通勤特急及機場快特。 |
| 山手、銀座、丸之內、御堂筋 | 保留各停，分列中途始發與折返。方南町方向在中野坂上截短，北大阪急行方向在江坂截短。山手線與京濱東北線的平行專用軌不互相複製。 |
| 北捷板南、淡水信義 | 增補亞東醫院、昆陽、北投、大安等中途始發。北投至新北投只共用一站，不列入。 |
| 台灣高鐵、高捷紅線 | 高鐵保留七種星期表和直達／少停、跳站、各站停靠分類。高捷保留既有四張普通車表。 |

## 資料範圍

2026 年 12 月 31 日更新。合計包含新舊兩套高鐵選項。時間為當地時間。下表只計代表平日和例假日。數字表示遊戲內可選行程，包含共線片段、併結車名、環線跨地圖接縫的不同區段及擇日運行選項。它不等於每日實際開行的獨立列車數。

| 路線 | 平日順向 | 平日逆向 | 例假日順向 | 例假日逆向 | 收錄類別 |
|---|---:|---:|---:|---:|---|
| JR大阪環狀線_一圈 | 453 | 482 | 468 | 489 | 普通、くろしお、直通快速、区間快速、はるか、らくラクやまと、関空・紀州路快速、大和路快速、関空快速、紀州路快速、快速 |
| JR東日本山手線（東京起終點・一圈） | 267 | 255 | 260 | 255 | 各駅停車 |
| JR西日本 京都・琵琶湖・湖西線（新大阪→近江塩津） | 444 | 442 | 416 | 420 | 普通、快速、サンダーバード、新快速、らくラクはりま、はるか、ひだ、くろしお、らくラクびわこ、スーパーはくと、ＷＥＳＴ　ＥＸＰＲＥＳＳ　銀河 |
| 京成 Skyliner（京成上野→成田空港） | 496 | 490 | 457 | 453 | 普通、Skyliner、アクセス特急、快速、特急、快速特急、特急イブニングライナー、通勤特急、特急モーニングライナー、臨時ライナー |
| 京濱東北・根岸線（大宮→大船） | 343 | 343 | 290 | 287 | 各駅停車、快速 |
| 台北捷運_板南線_頂埔至南港展覽館 | 287 | 285 | 258 | 256 | 普通、區間 |
| 台北捷運淡水信義線_含廣慈奉天宮 | 263 | 260 | 235 | 235 | 普通、區間 |
| 台灣高鐵西部走廊（2027年3月15日起） | 77 | 78 | 92 | 100 | 各站停靠、直達／少停、跳站 |
| 台灣高鐵西部走廊（2027年3月14日終止） | 74 | 75 | 85 | 97 | 各站停靠、直達／少停、跳站 |
| 大阪Metro御堂筋線_江坂至中百舌鳥 | 317 | 318 | 283 | 284 | 普通 |
| 富士回遊（新宿→河口湖） | 719 | 710 | 617 | 611 | 各駅停車、快速、普通、中央特快、あずさ、富士回遊、かいじ、むさしの号、フジサン特急、ふじやま、青梅特快、富士山ビュー特急、通勤快速、通勤特別快速、特別快速 |
| 東京地下鐵丸之內線 | 353 | 329 | 255 | 244 | 各駅停車 |
| 東京地下鐵銀座線 | 364 | 363 | 309 | 308 | 各駅停車 |
| 東北・北海道新幹線（東京→新函館北斗） | 203 | 202 | 194 | 194 | やまびこ、とき、つばさ、かがやき、はくたか、はやぶさ、こまち、はやて、たにがわ、あさま、なすの |
| 東海道・山陽新幹線（東京→博多） | 234 | 237 | 210 | 207 | のぞみ、ひかり、みずほ、こだま、さくら、つばめ |
| 都營淺草線 | 328 | 322 | 305 | 305 | 普通、アクセス特急、快速、快特、エアポート快特、特急、通勤特急、急行 |
| 高雄捷運_紅線_小港至岡山 | 161 | 160 | 153 | 153 | 普通 |
| 合計 | 5,383 | 5,351 | 4,887 | 4,898 | 平日 10,734，例假日 9,785 |

其中平日有 6,811 筆部分區間，例假日有 6,194 筆。只有單一共同車站，或僅平行而未在地圖中共用路段的車次，不另列成可行駛區間。

- 新幹線取 2026 年 12 月 22 日週二與 12 月 20 日週日。東海道・山陽逐站核對出發站與發車時分，東北・北海道以各線車次表及併結主車時分整合。相同分鐘到發以 30 秒站停模擬。
- 日本在來線與地鐵依 Yahoo! 路線情報平日與日祝站表及逐車停站資料整理。用車次識別碼連接各站並截取圖內區間，分岔後再匯入的不同區間可分別選駕。部分特急通過邊界站，使用圖內第一個可辨識發車站或邊界站作為遊戲起訖。首末站、夜間出入庫、特定日臨時車、併結與環線跨界處均可能與實際運轉不同。
- 舊版台灣高鐵採 2026 年 2 月 2 日起適用的一般時刻表，週二和週日作為主表。北捷採 TDX／YUCTS 站表，缺少車次編號時，將端點班次與中途站發車表按目的地與時間差配對，推定剩餘區間車的起站。高捷採官網站表。未列到發及通過時分由遊戲推算。這些表不會線上同步臨時改點或特別疏運。
- 另可比對 [JR 東日本大宮站](https://timetables.jreast.co.jp/timetable/list0350.html)、[JR 東海新幹線](https://railway.jr-central.co.jp/pwd/_pdf/N700S-every.pdf)、[京成 Skyliner](https://www.keisei.co.jp/keisei/tetudou/skyliner/jp/traffic/skyliner_timetable.php) 與 [臺北捷運](https://www.metro.taipei/cp.aspx?n=EAD981369A065968&s=1CC297E1D0B4C7B1)。
- 資料存放在 traffic.weekday 和 traffic.alternate_days。keys 識別同方向同分鐘的不同班次。defaults.section 依正向站序保存兩端車站代碼。shared 記錄路線或服務名稱。coupled 為併結車號，variants 為同一班位的擇日運轉名稱。兩者均以次車鍵指向主車鍵，玩家任選一個車名就占用該班位。遊戲未模擬車廂分離、連掛動畫或圖外續行。

## 0.4.3.1 閉塞與待避判讀

以東海道・山陽新幹線為例，實體號誌之間可相隔 7,250 m，中間另有補充閉塞。前車占用仍亮紅燈，顯示在上游實體號誌的黃、雙黃、黃綠預告按實際相隔的閉塞數分級。若相隔過多閉塞，前車占用不再直接把遠端號誌改為黃燈。實際停止目標仍在占用閉塞入口。另行設定的號誌、熄燈、聯鎖及臨時事件仍獨立生效。

高速跟車在時速 40 km 以上採接近預告。計算方式以本車制動參考距離、坡度、黏著、目前閉塞及與前車的正速差估算餘裕。尚有約 75 秒或更少就接近制動範圍時預告，縮短至約 25 秒或危及停車餘裕時再加強制動。這是模擬用的時間窗，沒有固定 10 公里門檻，也不會保證突發障礙或真實超速前一定有提示。低速收尾繼續使用原本的閉塞終點保護。

顯示下一次追越和待避各一筆，採當班時刻表同站的停留與通過時段重疊、同方向且不同股道判斷，已進入讓行的班次優先。相同股道、對向交會及不在共同運轉區間的班次不列入。延誤或更改進路可能改變實際結果。車站附近的位置按編組長度及站距推算。

## 東海道・山陽新幹線的時間基準

- 只對新版路線與 N700S 的對應組合啟用曲線校正。用 R2500、270 km/h 校準曲線半徑公式的有效側向加速度 2.25 m/s²，含既有 1° 車體傾斜。這是遊戲近似，新版依逐段超高估值換算，未取得逐段實測資料。原區段速限、車種上限、號誌及車尾解限仍有效。
- 以內建線形、坡度、ATC、簡單模式、標準載客預測與晴天，透過 automatic_schedule 在雙向各做 10 組停靠計算。路線 running_times.legs 的鍵值為正向站序的起點與終點編號，數列依行駛順序存各中間里程點間的模擬最短秒數，含加減速、不含停站。工坊變更主要線形、站位、區段限速或號誌導致 line_key 不符時，停止使用內建時分，請重新排時。
- 平日及例假日共 888 班，涵蓋 130 種起訖組合、8,209 個停靠區間。玩家與 AI 以相同行駛時間比例估算通過站，始發不變。若公開時分不足，於當分鐘內補秒，目標保留約 1.5% 操作餘裕，上限 15 秒，途中停靠至少 30 秒。原始到發資料不變。前車、月台、臨時事件、客流及天候仍可造成額外延誤。
- 自訂時間的預設站序與停留時間不變，站間採收錄班次的行駛時間中位數。東京至博多預設由 6 小時 16 分 04 秒改為 4 小時 53 分。自行修改停靠或重新演算時依工坊設定為準。
- 對照資料可見 [JR 東日本 のぞみ15号](https://timetables.jreast.co.jp/2701/train/005/005251.html)、[JR 東海 新幹線の歩み](https://recommend.jr-central.co.jp/gooddayexpress/history/)、[N700 系曲線通過資料](https://trafficnews.jp/post/38243/2) 與 [JR 西日本車輛資料](https://www.westjr.co.jp/company/info/issue/data/pdf/data2025.pdf)。


## 代表站表

路線 JSON 的 sources 含更多來源。

### JR大阪環狀線_一圈

- 平日　453 / 482 筆　[來源 1](https://transit.yahoo.co.jp/timetable/25853/7201?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/26064/7201?kind=1)
- 例假日（日祝）　468 / 489 筆　[來源 1](https://transit.yahoo.co.jp/timetable/25853/7201?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/26064/7201?kind=4)

### JR東日本山手線（東京起終點・一圈）

- 平日　267 / 255 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22828/7181?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/23036/7181?kind=1)
- 例假日（日祝）　260 / 255 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22828/7181?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/23036/7181?kind=4)

### JR西日本 京都・琵琶湖・湖西線（新大阪→近江塩津）

- 平日　444 / 442 筆　[來源 1](https://transit.yahoo.co.jp/timetable/25978/1770?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/26149/1770?kind=1)
- 例假日（日祝）　416 / 420 筆　[來源 1](https://transit.yahoo.co.jp/timetable/25978/1770?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/26149/1770?kind=4)

### 京成 Skyliner（京成上野→成田空港）

- 平日　496 / 490 筆　[來源 1](https://www.keisei.co.jp/keisei/tetudou/skyliner/jp/traffic/skyliner_timetable.php)　[來源 2](https://transit.yahoo.co.jp/timetable/22661/2951?kind=1)
- 例假日（日祝）　457 / 453 筆　[來源 1](https://www.keisei.co.jp/keisei/tetudou/skyliner/jp/traffic/skyliner_timetable.php)　[來源 2](https://transit.yahoo.co.jp/timetable/22661/2951?kind=4)

### 京濱東北・根岸線（大宮→大船）

- 平日　343 / 343 筆　[來源 1](https://transit.yahoo.co.jp/timetable/21987/1151?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/29315/1151?kind=1)
- 例假日（日祝）　290 / 287 筆　[來源 1](https://transit.yahoo.co.jp/timetable/21987/1151?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/29315/1151?kind=4)

### 台北捷運_板南線_頂埔至南港展覽館

- 平日　287 / 285 筆　[來源 1](https://transit.yucts.com/tw/stations/TRTC/BL01/timetable?date=2026-12-28&lang=tw)　[來源 2](https://transit.yucts.com/tw/stations/TRTC/BL23/timetable?date=2026-12-28&lang=tw)
- 例假日（週日）　258 / 256 筆　[來源 1](https://transit.yucts.com/tw/stations/TRTC/BL01/timetable?date=2026-12-27&lang=tw)　[來源 2](https://transit.yucts.com/tw/stations/TRTC/BL23/timetable?date=2026-12-27&lang=tw)
- 週六　258 / 256 筆　[來源 1](https://transit.yucts.com/tw/stations/TRTC/BL01/timetable?date=2027-01-02&lang=tw)　[來源 2](https://transit.yucts.com/tw/stations/TRTC/BL23/timetable?date=2027-01-02&lang=tw)

### 台北捷運淡水信義線_含廣慈奉天宮

- 平日　263 / 260 筆　[來源 1](https://transit.yucts.com/tw/stations/TRTC/R28/timetable?date=2026-12-28&lang=tw)　[來源 2](https://transit.yucts.com/tw/stations/TRTC/R01/timetable?date=2026-12-28&lang=tw)
- 例假日（週日）　235 / 235 筆　[來源 1](https://transit.yucts.com/tw/stations/TRTC/R28/timetable?date=2026-12-27&lang=tw)　[來源 2](https://transit.yucts.com/tw/stations/TRTC/R01/timetable?date=2026-12-27&lang=tw)
- 週六　249 / 251 筆　[來源 1](https://transit.yucts.com/tw/stations/TRTC/R28/timetable?date=2027-01-02&lang=tw)　[來源 2](https://transit.yucts.com/tw/stations/TRTC/R01/timetable?date=2027-01-02&lang=tw)

### 台灣高鐵西部走廊（2027年3月15日起）

依[台灣高鐵改點公告](https://www.thsrc.com.tw/ArticleContent/26a618f7-b24f-4c58-a259-f4a826147c19)與[第一階段預告班表](https://www.thsrc.com.tw/event/thsr20/timetable/search.html)整理。2027 年 3 月 15 日起至 6 月適用，後續階段尚未收錄。以預售前正式公告為準。官方列星號的班次歸入「直達／少停」，區間車依實際起訖點列入。首站與中途站使用發車時刻，終點使用到達時刻，跨夜班次保留隔日時間。未公布的到站秒數和通過時間由遊戲推算。

| 方向 | 一 | 二 | 三 | 四 | 五 | 六 | 日 | 每週 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 南下 | 80 | 77 | 77 | 80 | 94 | 86 | 92 | 586 |
| 北上 | 81 | 78 | 78 | 82 | 90 | 80 | 100 | 589 |
| 合計 | 161 | 155 | 155 | 162 | 184 | 166 | 192 | 1,175 |

### 台灣高鐵西部走廊（2027年3月14日終止）

- 平日（週二）　74 / 75 筆　[來源 1](https://www.thsrc.com.tw/Attachment/Download?id=b5e78f70-fa6d-4f75-8f31-a13387d7ea88&pageID=a3b630bb-1066-4352-a1ef-58c7b4e8ef7c)
- 例假日（週日）　85 / 97 筆　[來源 1](https://www.thsrc.com.tw/Attachment/Download?id=b5e78f70-fa6d-4f75-8f31-a13387d7ea88&pageID=a3b630bb-1066-4352-a1ef-58c7b4e8ef7c)
- 週六　85 / 76 筆　[來源 1](https://www.thsrc.com.tw/Attachment/Download?id=b5e78f70-fa6d-4f75-8f31-a13387d7ea88&pageID=a3b630bb-1066-4352-a1ef-58c7b4e8ef7c)
- 週一　78 / 78 筆　[來源 1](https://www.thsrc.com.tw/Attachment/Download?id=b5e78f70-fa6d-4f75-8f31-a13387d7ea88&pageID=a3b630bb-1066-4352-a1ef-58c7b4e8ef7c)
- 週三　74 / 75 筆　[來源 1](https://www.thsrc.com.tw/Attachment/Download?id=b5e78f70-fa6d-4f75-8f31-a13387d7ea88&pageID=a3b630bb-1066-4352-a1ef-58c7b4e8ef7c)
- 週四　78 / 79 筆　[來源 1](https://www.thsrc.com.tw/Attachment/Download?id=b5e78f70-fa6d-4f75-8f31-a13387d7ea88&pageID=a3b630bb-1066-4352-a1ef-58c7b4e8ef7c)
- 週五　90 / 88 筆　[來源 1](https://www.thsrc.com.tw/Attachment/Download?id=b5e78f70-fa6d-4f75-8f31-a13387d7ea88&pageID=a3b630bb-1066-4352-a1ef-58c7b4e8ef7c)

### 大阪Metro御堂筋線_江坂至中百舌鳥

- 平日　317 / 318 筆　[來源 1](https://transit.yahoo.co.jp/timetable/25850/4271?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/25978/4271?kind=1)
- 例假日（日祝）　283 / 284 筆　[來源 1](https://transit.yahoo.co.jp/timetable/25850/4271?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/25978/4271?kind=4)

### 富士回遊（新宿→河口湖）

- 平日　719 / 710 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22741/1091?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/22849/1091?kind=1)
- 例假日（日祝）　617 / 611 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22741/1091?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/22849/1091?kind=4)

### 東京地下鐵丸之內線

- 平日　353 / 329 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22573/3280?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/22850/3280?kind=1)
- 例假日（日祝）　255 / 244 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22573/3280?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/22850/3280?kind=4)

### 東京地下鐵銀座線

- 平日　364 / 363 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22495/3271?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/22528/3271?kind=1)
- 例假日（日祝）　309 / 308 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22495/3271?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/22528/3271?kind=4)

### 東北・北海道新幹線（東京→新函館北斗）

- 平日　203 / 202 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22828/231?ym=202612&d=22&hh=6)　[來源 2](https://transit.yahoo.co.jp/timetable/22528/231?ym=202612&d=22&hh=6)
- 例假日（日曜）　194 / 194 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22828/231?ym=202612&d=20&hh=6)　[來源 2](https://transit.yahoo.co.jp/timetable/22528/231?ym=202612&d=20&hh=6)

### 東海道・山陽新幹線（東京→博多）

- 平日　234 / 237 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22828/1341?ym=202612&d=22&hh=6)　[來源 2](https://transit.yahoo.co.jp/timetable/22709/1341?ym=202612&d=22&hh=6)
- 例假日（日曜）　210 / 207 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22828/1341?ym=202612&d=20&hh=6)　[來源 2](https://transit.yahoo.co.jp/timetable/22709/1341?ym=202612&d=20&hh=6)

### 都營淺草線

- 平日　328 / 322 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22882/3381?kind=1)　[來源 2](https://transit.yahoo.co.jp/timetable/22975/3381?kind=1)
- 例假日（日祝）　305 / 305 筆　[來源 1](https://transit.yahoo.co.jp/timetable/22882/3381?kind=4)　[來源 2](https://transit.yahoo.co.jp/timetable/22975/3381?kind=4)

### 高雄捷運_紅線_小港至岡山

- 平日　161 / 160 筆　[來源 1](https://www.krtc.com.tw/Guide/train_times?KRTCSLLine=R&n=R3)　[來源 2](https://www.krtc.com.tw/Guide/train_times?n=RK1)
- 例假日（週日）　153 / 153 筆　[來源 1](https://www.krtc.com.tw/Guide/train_times_sunday?n=R3)　[來源 2](https://www.krtc.com.tw/Guide/train_times_sunday?n=RK1)
- 週六　169 / 169 筆　[來源 1](https://www.krtc.com.tw/Guide/train_times_holiday?n=R3)　[來源 2](https://www.krtc.com.tw/Guide/train_times_holiday?n=RK1)
- 假日前一日　174 / 174 筆　[來源 1](https://www.krtc.com.tw/Guide/train_times_before_holiday?n=R3)　[來源 2](https://www.krtc.com.tw/Guide/train_times_before_holiday?n=RK1)
