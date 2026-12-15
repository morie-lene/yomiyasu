#!/usr/bin/env python3
"""Add optional rereading prompts to one unrecorded yomiyasu check."""
from __future__ import annotations

from argparse import Namespace
from collections import Counter, defaultdict
from contextlib import redirect_stdout
from io import StringIO
import json
import re
import sys
from typing import Iterator, NamedTuple


# Each prompt points at one full-diff hunk. No prompt decides what to change.
_LIMIT = re.compile(
    r"のみ(?!込|こ[まみむめもん])|だけ(?!ど|れど)|に限(?:る|り|って)"
    r"|しか(?!し|も|た|に)(?=[^、。！？\n]{0,16}(?:ない|ません))"
)
_DUTY = re.compile(r"必須|任意|省略可|義務|不要|強制")
_VOICE = re.compile(
    r"(?:^|(?<=[。！？、，「『（はがをもにとへでの\s]))(わたくし|わたし|私|あたし|アタシ|ぼく|ボク|僕|おれ|オレ|俺)"
    r"(たち|達|ら)?(?=[はがをもにとへでの、。！？\s]|$)"
)
_VOICE_SPELLINGS = {"わたし": "私", "アタシ": "あたし", "ぼく": "僕", "ボク": "僕", "おれ": "俺", "オレ": "俺"}
_STOP = re.compile(
    r"[をはも](?:(?:お?控え|見合わせ|避け|止め)(?=て|る|た|ます|ました|ください)|行わない|(?:禁止|中止|停止|中断)[しすで]|禁じ)"
    r"|(?:を控え|[をはも](?:見合わせ|避け|止め))(?=[、，])|[をはも]?しないで"
)
_BARE_NOUN = re.compile(r"[一-龯々ァ-ヶーA-Za-z0-9]+")
_TASK = re.compile(_BARE_NOUN.pattern + r"(?:[ぁ-ん]{1,6}こと|[ぁ-ん]{1,3})?$")
_REQUEST = re.compile(r"(?:^|(?<=[。！？、，\n]))[ 　]*([一-龯々ァ-ヶーA-Za-z0-9]+)を?してください")
_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")
_ORDINALS = str.maketrans("一二三四五六七八九", "123456789")
_QUOTE = re.compile(
    r"(?:^|(?<=[。！？\n]))[ 　]*([\w・]{1,20})[はが]、?「([^「」\n]{1,120})」"
    r"と(?:答え|述べ|話し|説明し|書い|記し|報告し)(?:た|ました)(?=[。！？\n]|$)"
)
_CORRECTION = re.compile(
    r"(?<![0-9十百千万])([1-9](?:つ|件|点|番)目の(?:説明|記述|発言|引用|提案))[をは][、，]?[ 　\t]*(訂正|撤回)"
)


def signatures(pattern: re.Pattern[str], text: str) -> Counter:
    """Keep repeated occurrences and ignore a simple reordering of sentences."""
    text = re.sub(r"(?:について|に関して)は", "は", text)
    found = Counter()
    for match in pattern.finditer(text):
        context = text[max(0, match.start() - 12):match.start()]
        phrase = re.split(r"[。！？、\n]", context)[-1].strip()
        word = "限定" if match[0] in ("のみ", "だけ") else match[0]
        found[phrase, word] += 1
    return found


def restrictions(text: str) -> tuple[set[str], dict[str, bool]]:
    """Read short, explicitly restrained actions, independent of list order."""
    targets = set()
    order = {}
    requests = {m[1]: m.start() for m in _REQUEST.finditer(text)}
    for stop in _STOP.finditer(text):
        prefix = text[max(0, stop.start() - 64):stop.start()]
        phrase = re.split(r"[。！？\nは]", prefix)[-1]
        if not stop[0].startswith("も"):
            phrase = phrase.rsplit("も", 1)[-1]
        # A comma can join bare nouns, or close an entire condition.
        parts = re.split(r"[、，]", phrase)
        if any(not _BARE_NOUN.fullmatch(p) or p.endswith(("時", "中", "前", "後", "際", "場合")) for p in parts[:-1]):
            phrase = parts[-1]
        for part in re.split(r"(?:および|及び|ならびに|並びに|[ともや・、，])(?=[一-龯々ァ-ヶA-Za-z0-9])", phrase):
            task = _TASK.search(part.removesuffix("すること"))
            if task:
                targets.add(task[0])
                # Only compare the order of an explicit request for the same
                # action. Splitting another instruction into two is harmless.
                request = requests.get(task[0])
                if request is not None and (request < stop.start() or text[request - 1] in "。！？\n"):
                    order[task[0]] = request < stop.start()
    return targets, order


# Compare the same explicit instruction under different conditions. A moved
# sentence keeps its own condition. No inference about an omitted participant.
_CONDITION = re.compile(
    r"(?:^|[。！？\n])\s*([^。！？、，\n]{1,40}?(?:まで|なら|たら|場合|とき|際))"
    r"(?:には|は|に)?[、，\t 　]*([^。！？\n]{1,64})(?=[。！？\n]|$)"
)
_EXCEPTION = re.compile(
    r"(?:ただし|但し)[、， 　]*([^、，。！？\n]{1,32}?)は"
    r"([^、，。！？\n]{0,32}?(?:てよい|てもよい|認める|続ける|可能))(?=[。！？\n]|$)"
)
_ACTOR = re.compile(r"(?:^|[、，。！？\n])\s*([一-龯々ァ-ヶA-Za-z0-9]{1,20})が([^、，。！？\n]{1,48})(?=[、，。！？\n]|$)")


def conditions(text: str) -> Counter:
    return Counter((condition, action) for condition, action in _CONDITION.findall(text)
                   if _STOP.search(action) or re.search(r"ないで|ないこと|てはならない", action))


def changed_attachment(a: Counter, b: Counter) -> bool:
    """The same action loses one modifier and gains another."""
    return bool({action for _, action in a - b} & {action for _, action in b - a})


def scope_hints(old: str, new: str) -> Iterator[str]:
    c, d = conditions(old), conditions(new)
    a, b = (Counter(_EXCEPTION.findall(t)) for t in (old, new))
    # A disappearing exception is especially relevant if the draft now
    # explicitly stops everything. Do not treat a moved proviso as deleted.
    broadened = bool(a and not b and re.search(r"(?:すべて|全て|一律に)(?:止め|中止|停止|禁止)", new))
    if broadened or changed_attachment(c, d) or changed_attachment(a, b):
        yield "制止の条件・例外"
    # Require a permutation of both sets, including repeated occurrences.
    before, after = (Counter(_ACTOR.findall(t)) for t in (old, new))
    if before != after and len(before) > 1:
        if all(Counter(pair[i] for pair in before.elements()) == Counter(pair[i] for pair in after.elements())
               for i in (0, 1)):
            yield "動作と担当の対応"


def instruction_hints(old: str, new: str) -> Iterator[str]:
    before, first = restrictions(old)
    after, second = restrictions(new)
    if (before and after and before != after) or any(first[k] != second[k] for k in first.keys() & second.keys()):
        yield "制止の範囲"
    # A repeated subject may disappear during editing. Look for a replacement.
    a, b = ({(_VOICE_SPELLINGS.get(word, word), suffix.replace("達", "たち"))
             for word, suffix in _VOICE.findall(text)} for text in (old, new))
    if a - b and b - a:
        yield "一人称"


def attribution_hints(old: str, new: str) -> Iterator[str]:
    # Compare explicit attributions of the *same* quotation. Do not resolve
    # pronouns or decide which of several identical occurrences was meant.
    before, after = (Counter(_QUOTE.findall(text)) for text in (old, new))
    if {quote for _, quote in before - after} & {quote for _, quote in after - before}:
        yield "引用と発言者の対応"
    original, revised = (Counter(_CORRECTION.findall(text.translate(_DIGITS).translate(_ORDINALS)))
                         for text in (old, new))
    if original != revised:
        yield "訂正・撤回の対象と内容"


_TEST = r"(?:試験|検査|テスト)(?:[A-Za-zＡ-Ｚａ-ｚ0-9_-]{1,16})?"
_TOPIC_COMMA = re.compile(
    r"(" + _TEST + r"(?:では|は|で))[ 　\t]*[、，][ 　\t]*(?=全?[0-9]+件|全件|すべて|全て|全部|いずれも)"
)
_QUALIFIER = (
    r"わけ(?:では|で|じゃ)(?:ない|ありません)|とは(?:言え|いえ|断言でき)(?:ない|ません)"
    r"|とは限(?:らない|りません)|ことは(?:ない|ありません)"
)
_RESULT = re.compile(
    r"(?P<topic>[^0-9]{0,48}?|.{0,48}?" + _TEST + r")(?:では|は|で)?"
    r"(?:(?:全)?(?P<total>[0-9]+)件(?:中|のうち))?"
    r"(?:(?P<all>全)?(?P<count>[0-9]+)件[はがに]?(?P<each>すべて|全て|とも|全部|いずれも)?"
    r"|(?P<bare>全件|すべて|全て|全部|いずれも))[がに]?"
    r"(?P<result>成功|合格|失敗|不合格)"
    r"(?:(?P<negative>しなかった|しませんでした|しない|しません)"
    r"|(?:した|しました|だった|でした)?(?P<qualified>" + _QUALIFIER + r")?)"
)
_TOTAL = re.compile(r"([^、，。]{1,48}?)(?:では|は)全([0-9]+)件(?:です|だ|でした|だった)?。")


class Outcome(NamedTuple):
    topic: str
    count: str | None
    result: str
    universal: bool
    total: str | None
    polarity: str

    @property
    def asserted(self) -> bool:
        return self.polarity.endswith("肯定")

    @property
    def all_cases(self) -> bool:
        return self.universal or (self.count is not None and self.count == self.total)


def named(topic: str) -> bool:
    return (bool(re.search(_TEST + r"$", topic)) and topic not in ("試験", "検査", "テスト")
            and not topic.startswith(("この", "その", "あの", "同試験", "同検査", "同テスト")))


def result_text(text: str) -> str:
    # Keep the subject in 「試験では、4件…」. Other commas still split
    # clauses, including qualifications such as 「成功した、とは言えない」.
    return _TOPIC_COMMA.sub(r"\1", text.translate(_DIGITS))


def outcomes(text: str, previous: str = "") -> Iterator[Outcome]:
    # Only an immediately preceding explicit total for the same named test
    # can supply a missing denominator. A blank line ends that context.
    prior = _TOTAL.fullmatch(result_text(previous).strip())
    for line in result_text(text).split("\n"):
        if not line.strip():
            prior = None
            continue
        for part in re.finditer(r"([^。！？?!]*)([。！？?!]|$)", line.strip()):
            sentence, stop = part[1].strip(), part[2]
            if not sentence and not stop:
                break
            previous_total, prior = prior, _TOTAL.fullmatch(sentence + stop)
            if stop in ("？", "?") or not re.search("成功|合格|失敗", sentence):
                continue
            clauses = re.split(r"[、，]", sentence)
            for i, clause in enumerate(clauses):
                phrase = clause.strip()
                if i + 1 < len(clauses) and phrase.endswith(("したが", "しましたが")):
                    phrase = phrase[:-1]
                m = _RESULT.fullmatch(phrase)
                if not m:
                    continue
                polarity = "直接否定" if m["negative"] else "留保" if m["qualified"] else "肯定"
                if i + 1 < len(clauses):
                    tail = clauses[i + 1].strip()
                    if re.fullmatch(_QUALIFIER, tail):
                        polarity = "留保"
                    elif tail.startswith(("とは言え", "とはいえな", "とは限ら", "わけでは", "わけでな", "とは断言できな")):
                        continue
                if m["result"] in ("失敗", "不合格"):
                    # Negating failure does not prove success.
                    polarity = m["result"] + "の" + polarity
                topic, total = m["topic"].strip(), m["total"]
                if not total and not i and previous_total and named(topic) and previous_total[1] == topic:
                    total = previous_total[2]
                universal = bool(m["all"] or m["each"] or m["bare"])
                yield Outcome(topic, m["count"], m["result"], universal, total, polarity)


def result_hints(old: str, new: str, previous: str) -> Iterator[str]:
    if not all(re.search("成功|合格|失敗", s) for s in (old, new)):
        return
    before, after = list(outcomes(old, previous)), list(outcomes(new))
    # Match by subject and count, not by order. Never carry a result to
    # another test just because the number of successes is the same.
    a, b = (Counter((x.count, x.topic) for x in rows if named(x.topic)) for rows in (before, after))
    omitted = (len(before) == len(after) == 1 and named(before[0].topic)
               and not after[0].topic and before[0].count == after[0].count)
    if omitted or {n for n, _ in a - b} & {n for n, _ in b - a}:
        yield "試験名・実施回と件数の対応"

    prior = defaultdict(set)
    partial = set()
    totals = defaultdict(set)
    for x in before:
        # A bare 全件 in the revision can replace a numbered count.
        for key in {(x.topic, x.count), (x.topic, None)}:
            prior[key].add((x.result, x.polarity))
            if x.asserted and x.total:
                totals[key].add(x.total)
            if x.asserted and not x.all_cases:
                partial.add(key)
    old_all, new_all = (Counter((x.topic, x.count) for x in rows if x.asserted and x.all_cases)
                        for rows in (before, after))
    conflicts = any(x.asserted and x.universal and x.count and x.total
                    and x.count != x.total and (x.topic, x.count) in prior for x in after)
    # A matching numerator may describe more than one run. Replacing one
    # explicit denominator with “all” can leave the number of full runs intact.
    old_bare, new_bare = (Counter((x.topic, x.count) for x in rows
                                 if x.asserted and x.universal and not x.total)
                          for rows in (before, after))
    ambiguous = any(len(totals[key]) > 1 for key in new_bare - old_bare)
    if partial.intersection(new_all - old_all) or conflicts or ambiguous:
        yield "結果の件数と総数"

    old_results, new_results = (Counter((x.topic, x.count, x.result, x.polarity) for x in rows)
                                for rows in (before, after))
    check_negation = check_result = False
    for topic, count, result, polarity in new_results - old_results:
        for old_result, old_polarity in prior[topic, count]:
            if polarity != old_polarity:
                check_negation = True
            elif polarity == "肯定" and result != old_result:
                check_result = True
    if check_result:
        yield "成功と合格の基準"
    if check_negation:
        yield "結果の肯否と否定の範囲"


def review_points(hunks: list[dict], source: str) -> list[dict]:
    lines = source.split("\n")
    result = []
    for h in hunks:
        if h.get("old_blocks") == h.get("new_blocks") == ["code"]:
            continue
        old, new = ("\n".join(h[key]) for key in ("old_lines", "new_lines"))
        kinds = []
        for label, pattern in (("限定の対象", _LIMIT), ("任意・義務", _DUTY)):
            if signatures(pattern, old) != signatures(pattern, new):
                kinds.append(label)
        kinds.extend(instruction_hints(old, new))
        kinds.extend(scope_hints(old, new))
        # A single unchanged line moved elsewhere appears as two hunks.
        moved = h.get("moved_from") or h.get("moved_to")
        if not moved or len(h["old_lines"]) + len(h["new_lines"]) != 1:
            kinds.extend(attribution_hints(old, new))
        start = h["old_start"] - 1
        previous = ""
        if (start > 0 and h["old_lines"] and lines[start:h["old_end"]] == h["old_lines"]
                and h.get("old_blocks") == ["paragraph"]):
            previous = lines[start - 1]
        kinds.extend(result_hints(old, new, previous))
        if kinds:
            result.append({"hunk": h["index"], "check": kinds})
    return result


def render(raw: str, code: int, source: str) -> bytes:
    result = json.loads(raw)
    points = None
    if code in (0, 1) and result["status"] == "unrecorded" and result["mode"] == "rewrite":
        points = review_points(result["diff"]["full_diff"]["hunks"], source)
    # Keep the checker's JSON intact, including nulls, limits and warnings.
    header = json.dumps(points, ensure_ascii=False, separators=(",", ":"))
    return ('{"review":' + header + ',\n"check":' + raw.rstrip() + '}\n').encode("utf-8")


def emit(output: bytes, code: int) -> int:
    if not output:
        return code
    try:
        stream = sys.stdout.buffer
        if stream.write(output) != len(output):
            raise OSError("incomplete write")
        # Detect closed pipes now, before interpreter shutdown can change the exit code.
        stream.flush()
    except (OSError, ValueError, AttributeError):
        from yomiyasu_check import _error, _silence_stdout

        _silence_stdout()
        _error("review.py: 出力先に結果を最後まで書けませんでした。")
        return 3
    return code


def main() -> int:
    sys.dont_write_bytecode = True
    if "--help" in sys.argv or "-h" in sys.argv:
        help_text = ("review.py --stdin | --source ORIGINAL --final FINAL  [run options]\n"
                     "固定 --no-record --json。review は差分ごとの補足、check は検査本体の結果。\n"
                     "終了値は本体と同じ。表示失敗は 3。詳細は yomiyasu_check.py run --help。\n")
        return emit(help_text.encode("utf-8"), 0)
    import yomiyasu_check

    # v3.1.0 does not expose the previous line of an unchanged paragraph.
    # In this one-shot CLI, use only the source already decoded and checked by
    # that pinned reader. Never open a path again or echo the previous line.
    source = ""
    read_inputs = yomiyasu_check._read_inputs

    def capture(args: Namespace) -> tuple:
        nonlocal source
        only_drafts = "review.py は原文と最終稿の組を受け取ります。資料の照合には yomiyasu_check.py run を使ってください。"
        if args.materials:
            return None, only_drafts
        loaded, problem = read_inputs(args)
        if not problem and loaded:
            if loaded[0] is None or loaded[1]:
                return None, only_drafts
            source = loaded[0].text
        return loaded, problem

    try:
        yomiyasu_check._read_inputs = capture
        with redirect_stdout(StringIO()) as stdout:
            code = yomiyasu_check.main(["run", "--no-record", "--json", *sys.argv[1:]])
    finally:
        yomiyasu_check._read_inputs = read_inputs
    raw = stdout.getvalue()
    if code not in (0, 1, 3) or (code == 3 and not raw):
        return emit(raw.encode("utf-8"), code)
    try:
        output = render(raw, code, source)
    except (ValueError, TypeError, LookupError, RecursionError, AttributeError):
        yomiyasu_check._error("review.py: 補足を表示できません。標準出力は検査本体の結果です。")
        return emit(raw.encode("utf-8"), 3)
    return emit(output, code)


if __name__ == "__main__":
    raise SystemExit(main())
