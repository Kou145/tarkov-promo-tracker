GitHub Pages: index.html と codes.json を公開してください。接続設定に公開 codes.json の HTTPS URL を入力してください。modes: EFT, PvE, PvP, PvPs, Arena。EFTは本編の3モードに表示し、Arena対応は明示的に Arena を指定してください。
Tarkov Promo Tracker V3

1. HTMLとcodes.jsonを静的HTTPSホスティングに配置してください。
2. アプリの接続設定にcodes.jsonの公開HTTPS URLを入力してください。別オリジンの場合はCORS許可が必要です。
3. 公開JSONを更新すると、起動時および起動中60秒ごとに取得します。
4. X監視からJSONへの書き込みは未接続です。公開データの更新には管理者の認証を使い、秘密鍵をHTMLに入れないでください。

JSONの各codes要素: code (文字列), modes (EFT/PvE/PvP/PvPsの配列), reward, limited (真偽値), issued (ISO 8601発行日時), expiry (YYYY-MM-DD), valid (有効/無効/未確認), updated, source.
数量限定は発行から72時間で除外。使用済み状態は端末ごとに保持。通常コードの配信停止は自動削除せず、無効として配信してください。
