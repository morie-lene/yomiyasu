# yomiyasu-codex

既存の日本語原稿を、意味・条件・専門語・文体を保って推敲する Codex 用スキル。
[nanaism/yomiyasu](https://github.com/nanaism/yomiyasu) v3.1.0 を基にした非公式派生版である。
このフォークでは、原版を `skills/yomiyasu/`、派生版を `skills/yomiyasu-codex/` に分けている。

## 導入

Codex で次のように頼む。

```text
$skill-installer https://github.com/morie-lene/yomiyasu/tree/main/skills/yomiyasu-codex
```

手動で導入する場合は、`skills/yomiyasu-codex/` フォルダ全体を
`~/.agents/skills/yomiyasu-codex/` へ置く。`SKILL.md` だけを複写すると検査器や参照資料が欠ける。
同名スキルが既にある場合は、置換前に内容と置き場所を確認する。
読み込まれない場合は Codex を再起動する。[OpenAI Docs のスキル案内](https://developers.openai.com/codex/skills/)も参照できる。

## 使い方

対象のファイルや原稿を指定する。

```text
$yomiyasu-codex draft.md を推敲して。意味・条件・専門語・文体を保って。
```

通常の会話や新規執筆には適用しない。原文と候補の全文差分を読み、意味が動いた案は戻す。
専門語や比喩を印象だけで置き換えず、警告・条件・検索の目印などの働きを残す。

Python を使える環境では同梱の検査器を呼ぶ。既定では永続の検査記録を残さないが、
検査中に OS の一時フォルダへ原稿の写しを作る。
入力方法・終了コード・一時保存の扱いは[検査の呼び方](skills/yomiyasu-codex/references/tools.md)を参照する。
検査終了や候補数は、意味保持や読みやすさの合格を示さない。

試験報告なら「成功数を総数に読み替えていないか、差分ごとに確かめて」と頼める。
たとえば「採寸検査は7件成功した。」を「採寸検査は7件とも合格した。」に直すと、
試した総数と合格基準の両方を確かめる必要がある。
派生版の [review.py](skills/yomiyasu-codex/scripts/review.py) は、既存の検査を一度呼び、
こうした読み直しの目印を差分番号ごとに添える。[使用例と限界](skills/yomiyasu-codex/references/tools.md#差分番号ごとの目印を付ける)。

## 原版との違いと来歴

原版の意味保持と検査器を使い、入口を既存原稿の推敲に絞った。
固定の多数の報告欄、Claude 専用の呼出方法、フック登録を前提にしない。
原版より高品質・高速・安価であるという一般的な主張はしていない。

固定コミット、再利用ファイル、変更範囲は[来歴](skills/yomiyasu-codex/UPSTREAM.md)に記録する。
MIT と Unicode の許諾は、[LICENSE](skills/yomiyasu-codex/LICENSE) と
[UNICODE-LICENSE.txt](skills/yomiyasu-codex/UNICODE-LICENSE.txt) を参照する。
