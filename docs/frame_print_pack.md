# SO-101 フレーム印刷データパック (#208)

`print=yes` の follower フレーム 10 部品の印刷前データと記録表。**データ準備のみで、まだ何も印刷していない。**
印刷はオーナー承認後。順序とゲートは [so101_print_checklist.md](so101_print_checklist.md#step-25-print-order-print-package)、
設定の出典は [assembly_sprint.md](assembly_sprint.md) Section 2。

## 共通設定(全部品)

| 項目 | 値 |
|---|---|
| Printer | FLASHFORGE Adventurer 3 (150 × 150 × 150 mm、作業上限 140 mm、0.4 mm nozzle) |
| Material | 1.75 mm PLA+(手持ちは natural PLA 500 g。spool の温度範囲を現物で確認) |
| Nozzle / Bed | 210 °C / 55 °C |
| Layer height | 0.20 mm |
| Shells | 3 perimeters、top / bottom 4 / 4 layers |
| Infill | 20% grid |
| Speed | 50 mm/s(outer 40 mm/s、first layer 20 mm/s) |
| Brim / Raft | brim 5 mm、raft なし(`Upper_arm` は brim なし) |
| Scale | 100%(拡大縮小しない) |

## 部品一覧

BBox は STL 保存姿勢、体積は STL の mesh 体積。filament は**本体のみの概算**(support・brim・purge を含まない)で、
min(体積, 表面積 × 1.0 mm) + 残り × 20%、密度 1.24 g/cm³ で計算した。実値は FlashPrint preview を使う。

| Order | Part | BBox X × Y × Z [mm] | Mesh 体積 [cm³] | Filament 概算 [g] |
|---|---|---|---|---|
| 1 | `Motor_holder_SO101_Base` | 28.0 × 38.1 × 55.1 | 13.31 | 13 |
| 2 | `Motor_holder_SO101_Wrist` | 28.0 × 36.9 × 56.4 | 13.87 | 14 |
| 3 | `Base_SO101` | 110.9 × 72.0 × 87.0 | 122.69 | 79 |
| 3 | `WaveShare_Mounting_Plate_SO101` | 51.0 × 42.0 × 7.6 | 9.09 | 8 |
| 4 | `Rotation_Pitch_SO101` | 59.8 × 84.2 × 46.0 | 68.79 | 35 |
| 4 | `Under_arm_SO101` | 130.7 × 24.0 × 64.4 | 92.90 | 46 |
| 4 | `Upper_arm_SO101` | 142.1 × 24.5 × 67.3 | 117.33 | 57 |
| 5 | `Wrist_Roll_Pitch_SO101` | 62.3 × 35.7 × 77.8 | 32.30 | 26 |
| 5 | `Wrist_Roll_Follower_SO101` | 65.2 × 52.0 × 105.4 | 56.62 | 33 |
| 6 | `Moving_Jaw_SO101` | 22.3 × 92.0 × 48.0 | 20.69 | 14 |

本体合計は約 **323 g**。support・brim・再印刷の分は別に必要で、500 g で足りるかは preview の合計で確認する。
参考: `Motor_holder_SO101_Base` は support 込みで約 16–20 g / 1.1–2.0 h([so101_test_print.md](so101_test_print.md))。

## 部品別の向き

接地面は、BBox の端にある平面の面積を STL から測って選んだ**候補**。スライサーでは未確認
(`Motor_holder_SO101_Base` の向きは既存の手順書に記載済み)。どの部品も温度などは共通設定のとおり。

| Part | 接地面(STL 軸) | 回転 | 平面接地 [cm²] | 注意 |
|---|---|---|---|---|
| `Motor_holder_SO101_Base` | +Y | X −90° | 9.1 | テストプリント兼ゲート。`so101_test_print.md` の向き(−90° about X)。ポケット内に sparse support。 |
| `Motor_holder_SO101_Wrist` | +Y | X −90° | 9.1 | Base 側ホルダーと同じ向き。ポケット内の support を確認。 |
| `Base_SO101` | −Y | X +90° | 20.6 | support 位置とねじ穴を preview で確認。 |
| `WaveShare_Mounting_Plate_SO101` | −Z | 回転なし | 20.2 | 保存姿勢のまま平置き。support はおそらく不要(preview で確認)。 |
| `Rotation_Pitch_SO101` | −X | Y −90° | 22.7 | サーボ座と穴の support を preview で確認。 |
| `Under_arm_SO101` | +Y | X −90° | 23.0 | 長手 130.7 mm。brim 込みで 150 mm 内か確認。 |
| `Upper_arm_SO101` | −Y | X +90° | 34.6 | 長手 142.1 mm。ベッド対角に配置し brim なし。反りに注意。 |
| `Wrist_Roll_Pitch_SO101` | −X | Y −90° | 5.5 | 接地面が小さめ。安定性と support を確認。 |
| `Wrist_Roll_Follower_SO101` | −X | Y −90° | 7.9 | 接地面と support を preview で確認。 |
| `Moving_Jaw_SO101` | +Z | X 180° | 1.6 | 平面の接地面が小さい(約1.6 cm²)。向きは preview で要確定。最後に印刷。 |

## 印刷記録

1 回の印刷ごとに 1 行。再印刷は行を追加する。Motor holder 2 点のはめ合いは実物の STS3215 で確認する(未入手)。

| Part | Date | Result (pass / reprint) | Actual time | Actual filament [g] | Fit note |
|---|---|---|---|---|---|
| `Motor_holder_SO101_Base` | | | | | |
| `Motor_holder_SO101_Wrist` | | | | | |
| `Base_SO101` | | | | | |
| `WaveShare_Mounting_Plate_SO101` | | | | | |
| `Rotation_Pitch_SO101` | | | | | |
| `Under_arm_SO101` | | | | | |
| `Upper_arm_SO101` | | | | | |
| `Wrist_Roll_Pitch_SO101` | | | | | |
| `Wrist_Roll_Follower_SO101` | | | | | |
| `Moving_Jaw_SO101` | | | | | |
