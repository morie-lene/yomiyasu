"""The optional Codex display must preserve the upstream check and its exit status."""
from pathlib import Path
import json
import os
import subprocess
import runpy
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "yomiyasu-codex" / "scripts"
sys.path.insert(0, str(Path(__file__).resolve().parent))
from portable import run_text  # noqa: E402

REVIEW = SCRIPTS / "review.py"
CHECK = SCRIPTS / "yomiyasu_check.py"
review_points = runpy.run_path(str(REVIEW))["review_points"]

# Each expected list contains only the supplementary prompts, never a verdict.
CASES = [
    ("責任者が受付を止め、書記が時刻を控える。", "受付を止めるのは責任者で、時刻を控えるのは書記だ。", []),
    ("点検中は積込みを止めてください。", "点検中は積込みと検品を止めてください。", ["制止の範囲"]),
    ("点検中は積込みと検品を停止する。", "点検中は検品と積込みを停止する。", []),
    ("降雪なら運転を中止する。", "大雪なら運転を中止する。", ["制止の条件・例外"]),
    ("検品が終わるまでは、箱を動かさないで。", "検品が終わったら、箱を動かさないで。", ["制止の条件・例外"]),
    ("許可が出るまでは、運搬を控える。", "許可が出るまで運搬を控える。", []),
    ("強風なら外出を控える。濃霧なら運転を控える。", "濃霧なら運転を控える。強風なら外出を控える。", []),
    ("強風なら外出を控える。濃霧なら運転を控える。", "濃霧なら外出を控える。強風なら運転を控える。", ["制止の条件・例外"]),
    ("立ち入らないこと。ただし、係員は入ってよい。", "立ち入らないこと。ただし、係員と助手は入ってよい。", ["制止の条件・例外"]),
    ("提出を止める。ただし別紙は提出を続ける。", "提出をすべて止める。", ["制止の条件・例外"]),
    ("立ち入らないこと。ただし、係員は入ってよい。", "係員以外は立ち入らないこと。", []),
    ("発表者が資料を開き、司会が説明する。", "司会が資料を開き、発表者が説明する。", ["動作と担当の対応"]),
    ("司会が説明する。書記が記録する。", "書記が記録する。司会が説明する。", []),
    ("風なら旗が揺れる。", "強い風なら旗が揺れる。", []),
    ("机の上に控えを残す。", "控えを机に残す。", []),
    ("購読者のみが閲覧できる。", "購読者が閲覧できる。", ["限定の対象"]),
    ("購読者だけが資料を閲覧できる。", "購読者が資料だけを閲覧できる。", ["限定の対象"]),
    ("会員番号の記載は任意です。", "会員番号の記載は必須です。", ["任意・義務"]),
    ("封入試験で4件が成功した。", "封入試験は４件とも成功した。", ["結果の件数と総数"]),
    ("採寸検査は7件成功した。", "採寸検査は7件とも合格した。", ["結果の件数と総数", "成功と合格の基準"]),
    ("試走テストは11件中7件が成功した。", "試走テストは7件とも成功した。", ["結果の件数と総数"]),
    ("予備試験は全４件。\n封入試験では4件が成功した。", "予備試験は全４件。\n封入試験は4件とも成功した。", ["結果の件数と総数"]),
    ("第1回の封入試験は全4件。\n第2回の封入試験は4件が成功した。", "第1回の封入試験は全4件。\n第2回の封入試験は4件とも成功した。", ["結果の件数と総数"]),
    ("封入試験は4件が合格した。", "封入試験は全件合格した。", ["結果の件数と総数"]),
    ("採寸検査は7件中7件が成功した。", "採寸検査は7件とも合格した。", ["成功と合格の基準"]),
    ("梱包試験は4件とも成功したわけではない。", "梱包試験は4件とも成功しなかった。", ["結果の肯否と否定の範囲"]),
    ("添付試験では全件成功したとは言えない。", "添付試験では全件成功した。", ["結果の肯否と否定の範囲"]),
    ("画像テストでは2件失敗しなかった。", "画像テストでは2件成功した。", ["結果の肯否と否定の範囲"]),
    ("第1回の組版試験で3件が成功した。", "第2回の組版試験で3件が成功した。", ["試験名・実施回と件数の対応"]),
    ("押印試験は3件成功した。配達試験は4件成功した。", "配達試験は3件成功した。押印試験は4件成功した。", ["試験名・実施回と件数の対応"]),
    ("編集部は「欠番」と答えた。", "印刷所は「欠番」と答えた。", ["引用と発言者の対応"]),
    ("編集部は「欠番」と答えた。印刷所は「増刷」と答えた。", "編集部は「増刷」と答えた。印刷所は「欠番」と答えた。", ["引用と発言者の対応"]),
    ("一つ目の説明を撤回した。", "二つ目の説明を撤回した。", ["訂正・撤回の対象と内容"]),
    ("二つ目の引用を訂正した。", "二つ目の引用を撤回した。", ["訂正・撤回の対象と内容"]),
    ("購読者だけが閲覧できる。", "購読者のみが閲覧できる。", []),
    ("しかし、封を開けなかった。", "封を開けなかった。", []),
    ("会員番号の記載は任意です。", "会員番号の記載は任意だ。", []),
    ("会員番号の記載は任意です。冊子の返却は必須です。", "冊子の返却は必須です。会員番号の記載は任意です。", []),
    ("封入試験は全４件。\n封入試験では4件が成功した。", "封入試験は全４件。\n封入試験は4件とも成功した。", []),
    ("封入試験は全4件。封入試験では4件が成功した。", "封入試験は4件とも成功した。", []),
    ("押印試験は全7件中7件が成功した。", "押印試験は7件とも成功した。", []),
    ("押印試験は全7件。押印試験では6件が成功した。", "押印試験は7件中6件が成功した。", []),
    ("封入試験は4件とも成功したわけではない。", "封入試験は４件すべて成功したわけではない。", []),
    ("封入試験は全件成功した。", "封入試験ではすべて成功した。", []),
    ("押印試験は3件成功した。配達試験は4件成功した。", "配達試験は4件成功した。押印試験は3件成功した。", []),
    ("照合前には、発送を控えてください。", "照合前は、発送を控えてください。", []),
    ("編集部は「欠番」と答えた。", "編集部が「欠番」と答えた。", []),
    ("編集部は「欠番」と答えた。印刷所は「増刷」と答えた。", "印刷所は「増刷」と答えた。編集部は「欠番」と答えた。", []),
    ("一つ目の説明を撤回した。", "１つ目の説明を撤回した。", []),
    ("二つ目の引用を訂正した。", "二つ目の引用を訂正しました。", []),
    ("撮影試験は4件が成功した。", "撮影試験は4件中4件が成功した。", ["結果の件数と総数"]),
    ("採取試験では8件中5件失敗した。", "採取試験では5件とも失敗した。", ["結果の件数と総数"]),
    ("採取試験では8件中8件失敗した。", "採取試験では8件とも失敗した。", []),
    ("葉をのみ込む。", "葉を飲み込む。", []),
    ("仕分け試験では6件が成功した。", "仕分け試験では、6件が成功した。", []),
    ("仕分け試験では、6件が成功した。", "仕分け試験では6件が成功した。", []),
    ("仕分け試験では、6件が成功した。", "仕分け試験では6件とも合格した。", ["結果の件数と総数", "成功と合格の基準"]),
    ("仕分け試験では6件が成功した。", "仕分け試験では、6件とも合格した。", ["結果の件数と総数", "成功と合格の基準"]),
    ("仕分け試験では、6件が成功した。", "計量試験では、6件が成功した。", ["試験名・実施回と件数の対応"]),
    ("計量試験は、全６件。\n計量試験は、6件が成功した。", "計量試験は、全６件。\n計量試験は6件とも成功した。", []),
    ("撮影テストで、全件成功した、とは言えない。", "撮影テストでは全件成功した。", ["結果の肯否と否定の範囲"]),
    ("計量試験は、2件成功したが、出庫試験は、3件成功した。", "計量試験は2件成功したが、出庫試験は3件成功した。", []),
    ("計量試験は、2件成功したが、出庫試験は、3件成功した。", "計量試験は3件成功したが、出庫試験は2件成功した。", ["試験名・実施回と件数の対応"]),
    ("たしかに追記はない。", "確かに追記はない。", []),
    ("購読者しか参加できない。", "購読者は参加できない。", ["限定の対象"]),
    ("三つ目の提案を撤回する。", "三つ目の提案を維持する。", ["訂正・撤回の対象と内容"]),
    ("三つ目の提案を維持する。", "三つ目の提案を撤回する。", ["訂正・撤回の対象と内容"]),
    ("二件目の記述を訂正した。", "二件目の記述を確認した。", ["訂正・撤回の対象と内容"]),
    ("三つ目の提案を撤回した。", "３つ目の提案は、撤回しました。", []),
    ("二件目の記述を訂正した。", "２件目の記述を、訂正した。", []),
    ("公演中は録音を控えてください。", "公演中は撮影を控えてください。", ["制止の範囲"]),
    ("試運転中は印刷を見合わせる。", "試運転中は複写と印刷を見合わせる。", ["制止の範囲"]),
    ("休業日は発送も配達も行わない。", "休業日は発送を行わない。", ["制止の範囲"]),
    ("受付は避け、案内してください。", "案内は避け、受付してください。", ["制止の範囲"]),
    ("紙を折り、封入する。点検中は封入を見合わせる。", "点検中は紙を折ることと封入を見合わせる。", ["制止の範囲"]),
    ("選考中は掲示しないでください。", "選考中は印刷も掲示もしないでください。", ["制止の範囲"]),
    ("券を取り、着席してください。ただし点検中は着席を控えてください。", "券を取ってください。ただし点検中は着席を控えてください。着席してください。", ["制止の範囲"]),
    ("私が窓口に立つ。", "僕が窓口に立つ。", ["一人称"]),
    ("「あたしも読む」と言った。", "「わたしも読む」と言った。", ["一人称"]),
    ("撮影は控えてください。", "撮影をお控えください。", []),
    ("受付が済むまでは、入場を見合わせてください。", "受付が済むまで入場は控えてください。", []),
    ("搬出と運搬を控える。", "運搬も搬出も控える。", []),
    ("原本を提出し、控えは保管する。", "原本を提出する。控えは保管する。", []),
    ("番号の控えと領収書を渡す。", "領収書と番号の控えを渡す。", []),
    ("電話を控え、入場は避ける。", "入場は避け、電話を控える。", []),
    ("券を取り、着席してください。ただし点検中は着席を控えてください。", "券を取ってください。着席してください。ただし点検中は着席を控えてください。", []),
    ("点検中は着席を控えてください。終了後は着席してください。", "終了後は着席してください。点検中は着席を控えてください。", []),
    ("僕が用意する。私は待つ。", "私は待つ。僕が用意する。", []),
    ("ぼくたちは待つ。", "僕達は待つ。", []),
    ("私が片付ける。私は戻る。", "私が片付けて戻る。", []),
    ("手わたしで届ける。", "手渡しで届ける。", []),
    ("私立の施設を僕が使う。", "僕が私立の施設を使う。", []),
    ("投函、発送を控えてください。", "投函と発送を控えてください。", []),
    ("採寸や撮影は控えてください。", "採寸と撮影は控えてください。", []),
    ("点検中は、着席を控えてください。終了後は、着席してください。", "終了後は、着席してください。点検中は、着席を控えてください。", []),
    ("私の荷物を僕が運ぶ。", "僕が私の荷物を運ぶ。", []),
    ("受取票は控え、申込票は原本だ。", "受取票が控え、申込票が原本だ。", []),
    ("搬出と運搬を控える。", "搬出を控える。運搬も控える。", []),
    ("展示中は販売と交換を禁止します。", "展示中は交換を禁止します。", ["制止の範囲"]),
]


def execute(folder, command, *args, draft=None):
    options = ["run", "--no-record", "--json"] if command == CHECK else []
    return run_text(
        [sys.executable, "-B", str(command), *options, "--no-words", *args],
        cwd=folder, input=draft, capture_output=True, encoding="utf-8", timeout=60,
    )


class CodexReviewTests(unittest.TestCase):
    def test_prompts_and_natural_rewrites(self):
        for old, new, wanted in CASES:
            with self.subTest(old=old, new=new):
                before, after = old.split("\n"), new.split("\n")
                # The unchanged first line is absent from the hunk.
                offset = int(before[0] == after[0])
                hunk = {
                    "index": 2, "old_start": offset + 1, "old_end": len(before), "old_blocks": ["paragraph"],
                    "old_lines": before[offset:], "new_lines": after[offset:],
                }
                expected = [{"hunk": 2, "check": wanted}] if wanted else []
                self.assertEqual(review_points([hunk], old), expected)

    def test_same_name_and_count_with_different_totals(self):
        complete = "納品検査は全4件。納品検査で4件成功した。"
        compressed = "納品検査は4件とも成功した。"
        partial = "納品検査は全6件。納品検査で4件成功した。"
        for second, expected in [
            (partial, ["結果の件数と総数"]),
            (partial.replace("納品", "受入"), []),
            (complete, []),
        ]:
            with self.subTest(second=second):
                old = complete + second
                hunk = {"index": 1, "old_start": 1, "old_lines": [old], "new_lines": [compressed + second]}
                wanted = [{"hunk": 1, "check": expected}] if expected else []
                self.assertEqual(review_points([hunk], old), wanted)

    def test_unchanged_totals_are_local_and_aligned(self):
        line = "押印試験で4件成功した。"
        hunk = {
            "index": 1, "old_start": 2, "old_end": 2, "old_blocks": ["paragraph"],
            "old_lines": [line], "new_lines": ["押印試験は4件とも成功した。"],
        }
        for source in ("押印試験は全4件。\n異なる行", "押印試験は全4件の予定。\n" + line, "\n" + line):
            with self.subTest(source=source):
                self.assertEqual(review_points([hunk], source), [{"hunk": 1, "check": ["結果の件数と総数"]}])

    def test_one_run_keeps_all_diagnostics_and_exit_status(self):
        with tempfile.TemporaryDirectory() as folder:
            for expected_code, old, new in (
                (0, "購読者のみが閲覧できる。", "購読者が閲覧できる。"),
                (1, "購読者のみが2冊借りられる。", "購読者が3冊借りられる。"),
            ):
                with self.subTest(code=expected_code):
                    draft = f"<<<yomiyasu:original>>>\n{old}\n<<<yomiyasu:final>>>\n{new}\n"
                    args = ["--stdin", "--fail-on", "meaning-risk"]
                    original = execute(folder, CHECK, *args, draft=draft)
                    reviewed = execute(folder, REVIEW, *args, draft=draft)
                    self.assertEqual(original.returncode, expected_code, original.stderr)
                    self.assertEqual(reviewed.returncode, original.returncode, reviewed.stderr)
                    self.assertEqual(reviewed.stderr, original.stderr)
                    result = json.loads(reviewed.stdout)
                    self.assertEqual(result["check"], json.loads(original.stdout))
                    self.assertEqual(result["review"], [{"hunk": 1, "check": ["限定の対象"]}])
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_two_file_hunks_only_one_needs_a_prompt(self):
        with tempfile.TemporaryDirectory() as folder:
            before = "押印試験は全４件。\r\n押印試験で4件成功した。\r\n別紙を参照。\r\n組版試験で4件成功した。\r\n"
            after = before.replace("で4件成功", "は4件とも成功")
            for name, text in (("before.md", before), ("after.md", after)):
                (Path(folder) / name).write_bytes(text.encode("utf-8-sig"))
            result = execute(folder, REVIEW, "--source", "before.md", "--final", "after.md")
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = json.loads(result.stdout)
            self.assertEqual(payload["review"], [{"hunk": 2, "check": ["結果の件数と総数"]}])
            self.assertEqual(len(payload["check"]["diff"]["full_diff"]["hunks"]), 2)
            self.assertEqual(sorted(p.name for p in Path(folder).iterdir()), ["after.md", "before.md"])

    def test_withdrawal_line_added_removed_or_moved(self):
        line = "三つ目の提案を撤回した。"
        plain = "別紙を確認した。"
        with_line = line + "\n" + plain
        prompt = [{"hunk": 1, "check": ["訂正・撤回の対象と内容"]}]
        with tempfile.TemporaryDirectory() as folder:
            for old, new, expected in (
                (with_line, plain, prompt),
                (plain, with_line, prompt),
                (with_line, plain + "\n" + line, []),
            ):
                with self.subTest(old=old, new=new):
                    draft = f"<<<yomiyasu:original>>>\n{old}\n<<<yomiyasu:final>>>\n{new}\n"
                    result = execute(folder, REVIEW, "--stdin", draft=draft)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(json.loads(result.stdout)["review"], expected)

    def test_help_uses_utf8_independently_of_console_encoding(self):
        child = subprocess.run([sys.executable, "-B", str(REVIEW), "--help"], capture_output=True,
                               env=dict(os.environ, PYTHONIOENCODING="cp1252"), timeout=30)
        self.assertEqual(child.returncode, 0, child.stderr)
        self.assertIn("検査本体", child.stdout.decode("utf-8"))

    def test_closed_output_is_incomplete_even_without_a_fail_on_option(self):
        with tempfile.TemporaryDirectory() as folder:
            with subprocess.Popen(
                [sys.executable, "-B", str(REVIEW), "--stdin", "--no-words"],
                cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            ) as child:
                # Input has not yet arrived. Close the reader before the check can finish.
                child.stdout.close()
                child.stdout = None
                draft = "<<<yomiyasu:original>>>\n録音を控える。\n<<<yomiyasu:final>>>\n録音と撮影を控える。\n"
                _, error = child.communicate(draft.encode("utf-8"), timeout=60)
                self.assertEqual(child.returncode, 3, error)
                self.assertIn("出力先", error.decode("utf-8"))
                self.assertNotIn(b"Traceback", error)
            self.assertEqual(list(Path(folder).iterdir()), [])

    def test_invalid_input_and_incomplete_checks(self):
        with tempfile.TemporaryDirectory() as folder:
            invalid = execute(folder, REVIEW, "--stdin", draft="区切りなし")
            self.assertEqual(invalid.returncode, 2, invalid.stderr)
            self.assertFalse(invalid.stdout)
            self.assertTrue(invalid.stderr)
            extra = "<<<yomiyasu:original>>>\n原文\n<<<yomiyasu:material>>>\n資料\n<<<yomiyasu:final>>>\n最終稿\n"
            rejected = execute(folder, REVIEW, "--stdin", draft=extra)
            self.assertEqual(rejected.returncode, 2)
            self.assertIn("原文と最終稿の組", rejected.stderr)
            self.assertFalse(rejected.stdout)
            draft = "<<<yomiyasu:original>>>\n試験を行う。\n<<<yomiyasu:final>>>\n試験する。\n"
            partial = execute(folder, REVIEW, "--stdin", "--timeout", "0.00000001", draft=draft)
            self.assertEqual(partial.returncode, 3, partial.stderr)
            result = json.loads(partial.stdout)
            self.assertIsNone(result["review"])
            self.assertEqual(result["check"]["status"], "partial")
            self.assertIsNone(result["check"]["meaning_risk_count"])
            self.assertTrue(partial.stderr)
            self.assertEqual(list(Path(folder).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
