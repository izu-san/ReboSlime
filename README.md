<!-- markdownlint-disable MD033 MD041 -->
<p align="center">
  <img src="./assets/round_reboslime.png" style="border-radius: 100px;" width="200" height="200" alt="ReboSlime">
</p>

<div align="center">

# ReboSlime (Linux fork)

Rebocap のトラッカーを Linux の SlimeVR Server で使うためのブリッジ<br>
Use Rebocap trackers with SlimeVR Server on Linux

</div>

<p align="center">
  <a href="./LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="license"></a>
  <img src="https://img.shields.io/badge/python-3.6--3.14-blue?logo=python&logoColor=edb641" alt="python">
  <img src="https://img.shields.io/badge/platform-Linux%20x86__64-lightgrey?logo=linux" alt="platform">
</p>

[colasama/ReboSlime](https://github.com/colasama/ReboSlime) を Linux 向けに移植したフォークです。
Rebocap 公式の Linux 版アプリ（Linux Preview）と公式の Linux 版 Python SDK を使います。

**このフォークは Linux 専用です。** Windows では上流の ReboSlime を使ってください。

> **English summary** — A Linux port of ReboSlime. It reads the 24 solved joint rotations
> from the official Rebocap Linux app through the official WebSocket SDK (port 7690) and
> sends them to SlimeVR Server as IMU trackers over UDP (port 6969). Quick start:
> `./fetch-sdk.sh && python3 reboslime.py -n 8`, with Rebocap in **PC mode** and SlimeVR
> trackers' mounting fixed to **Front**. See the sections below for details.

## 仕組み

```
Rebocap トラッカー ─▶ Rebocap (Linux Preview) ─WS :7690─▶ ReboSlime ─UDP :6969─▶ SlimeVR Server ─▶ VR ランタイム
```

- Rebocap が計算した各関節の**回転**だけを受け取り、SlimeVR に IMU として送ります。
- **位置**は SlimeVR が自分の骨格モデルで計算します。座ったり寝転んだりしたときの姿勢は、Rebocap の VR モードより SlimeVR 経由のほうが安定することがあります。
- SlimeVR からは、1台のデバイスに複数のセンサーがつながっているように見えます（ファームウェア名 `ReboSlime`、MAC `52:42:53:4C:4D:31`）。

## 動作環境

- Linux x86_64
- [Rebocap Linux Preview](https://doc.rebocap.com/) 0.1 以降
  - Linux Preview はトラッカーのファームウェア V16/V17、レシーバーの V6〜V8 にだけ対応しています。V18 以降に上げると Linux 版で使えなくなります。
- [SlimeVR Server](https://github.com/SlimeVR/SlimeVR-Server) v21 で動作を確認しています。
- Python 3.6〜3.14（標準ライブラリだけで動きます。pip で入れるものはありません）
- VR に送る場合は、SlimeVR に対応した OpenXR ランタイムが必要です（例: [WiVRn](https://github.com/WiVRn/WiVRn)）。

## インストール

```bash
git clone -b linux https://github.com/izu-san/ReboSlime.git
cd ReboSlime
./fetch-sdk.sh   # 公式の Linux 版 Python SDK を vendor/ にダウンロードします
```

SDK は Rebocap 公式の配布物なので、このリポジトリには含めていません。
`fetch-sdk.sh` は `https://doc.rebocap.com/img/files/Rebocap_Linux_x86_64_Python.tar.gz` から取得します。

## 使い方

1. **SlimeVR Server を起動します。**
2. **Rebocap を起動し、PC モードでキャリブレーションします。**
   VR モードは HMD の位置を受け取る前提の動作なので使いません。
3. **ReboSlime を起動します。**

   ```bash
   python3 reboslime.py -n 8
   ```

   SlimeVR と Rebocap のどちらが先に起動していても、どちらかが再起動しても、自動で再接続します。
4. **SlimeVR でトラッカーを承認します**（初回のみ）。
   SlimeVR v21 は、知らない UDP デバイスを GUI で承認するまで受け付けません。
   GUI を使わない場合は、`vrconfig.yml` の `knownDevices` に MAC `52:42:53:4C:4D:31` を追加しておきます。
5. **SlimeVR 側を設定します**（初回のみ）。下の「推奨設定」を参照してください。
6. 実際に動かす前に、SlimeVR で**フルリセット**します。

ログに `受信 NN fps` と出ていれば、Rebocap からデータが届いています（通常は 60fps 前後です）。

### オプション

| オプション | 既定値 | 内容 |
| --- | --- | --- |
| `-n`, `--points` | `8` | 装着点数。`6` / `8` / `10` / `12` / `15` から選びます |
| `--axis` | `blender-mx` | 座標変換の方式（下の「座標変換」を参照） |
| `--no-virtual` | なし | Rebocap が補間しただけの関節（Spine1＝腰の中間点）を送りません |
| `--rebocap-host` / `--rebocap-port` | `127.0.0.1` / `7690` | Rebocap の WebSocket SDK の接続先 |
| `--slime-host` / `--slime-port` | `127.0.0.1` / `6969` | SlimeVR Server の接続先（`config.json` で変更できます） |

### 装着点数と送る関節

SlimeVR の装着部位は自動で割り当てます。Spine1（腰）は実際のトラッカーではなく、Rebocap が補間した関節です。

| 点数 | 送る関節 |
| --- | --- |
| 6 | 骨盤、胸、腰（Spine1）、両太もも、両すね |
| 8 | 6点 ＋ 両足 |
| 10 | 8点 ＋ 両上腕 |
| 12 | 10点 ＋ 両前腕 |
| 15 | 12点 ＋ 両手 |

## 推奨設定

### Rebocap

- **PC モード**で使います。
- **IK、足滑り防止、地面 IK、VR 自動リセットは OFF** にします。SlimeVR 側でも同じ補正をするので、二重補正になるのを防ぐためです。
- 上腿補償はそのままで構いません。

### SlimeVR

- **すべてのトラッカーの装着方向を手動で「前」に固定し、マウントキャリブレーションは使いません。**
  Rebocap の回転は、最初から骨の向きに合わせてあります（T ポーズで回転なし）。マウントを自動で判定させると、一部のトラッカーだけ向きを誤ることがあります。
- リセットは**フルリセット**と**向き（yaw）リセット**だけを使います。
- 部位がすべて「未割り当て」になる場合: `vrconfig.yml` に `designation: null` のエントリーが残っていると、ReboSlime が送る部位よりそちらが優先されます。GUI で割り当てるか、該当するエントリーを消してください。

## 座標変換（`--axis`）

Rebocap のデータは、左右が鏡像になった座標系で届きます。既定の `blender-mx` は、SDK に Blender 座標（Z が上）で出力させてから、鏡像を補正して送ります。
実機で、ひねり・脚の前後・左右がすべて正しく動くことを確認しています（SlimeVR の装着方向を「前」に固定した場合）。

| 値 | 変換 | 備考 |
| --- | --- | --- |
| `blender-mx` | `(x, -y, -z, w)` | **既定** |
| `blender-raw` | `(x, y, z, w)` | 変換なし。ひねりと脚の前後が逆になります |
| `blender` | `(-x, -y, -z, w)` | 共役 |
| `blender-my` | `(-x, y, -z, w)` | 比較用 |
| `legacy` | Unity 座標から `(x, -z, -y, w)` | 上流の ReboSlime と同じ変換 |

`tools/probe.py` を使うと、胸と左太ももが世界座標のどの軸まわりに回ったかを表示できます。変換を調べ直すときに使ってください。

## 注意事項

- Rebocap の WebSocket SDK は、クライアント名が公式アプリと同じ `reborn_app` でないと認証に失敗します（エラー 3）。そのため ReboSlime もこの名前で接続しています。
- Linux Preview はまだプレビュー版です。Rebocap 側の更新で動かなくなることがあります。

## 上流からの主な変更点

- 公式の Linux 版 SDK を使うようにしました。Windows 用の `.pyd`、`run.bat`、PyInstaller 関連は削除しています。
- コマンドライン引数を追加し、Rebocap と SlimeVR の両方に自動で再接続するようにしました。SlimeVR の ping と heartbeat にも応答します。
- プロトコルビルドを 19 にし、センサー情報のパケットで装着部位を送って、SlimeVR の部位が自動で割り当てられるようにしました。上流では、使わない 0 番センサーが作られていました。
- 10/12/15 点モードで、足先の関節が腕として送られていたのを直しました。
- 座標変換を、実機で確認した `blender-mx` に変えました。

## ライセンス・謝辞

- MIT License（[LICENSE](./LICENSE)）。オリジナルは [colasama/ReboSlime](https://github.com/colasama/ReboSlime)（© 2023 Colanns）です。
- SlimeVR との通信部分は [lmore377/moslime](https://github.com/lmore377/moslime) を参考にしています（上流と同じ）。
- Rebocap SDK の著作権は Rebocap にあります。このリポジトリには含まれていません。
