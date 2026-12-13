#!/usr/bin/env python3
"""デモ用のダミーデータ(明細・カテゴリ別予算・全体予算)を、空の DB ファイルに入れる。

    python scripts/seed_demo.py /tmp/xxxx/demo.db [--today YYYY-MM-DD]

- 投入先は引数で必ず指定する(既定のパスはない)。
- 投入先は「まだない」「0 バイト」「テーブルだけで、明細・予算が 0 件」のどれかに限る。
  明細か予算が1件でも入っていれば、何も書き込まずにエラーで止まる(誤って本物の DB に入れないため)。
- このリポジトリの data/ の下と ~/dev/backup/ の下は、ファイルを開く前に断る。
- 明細は today を含む直近3か月(約40件・全カテゴリ)。同じ today なら毎回同じ内容になる。
- メモは一般的な言葉だけ(実在の店名・個人名は使わない)。
"""
from __future__ import annotations

import argparse
import re
import sqlite3
import sys
from datetime import date
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from kakeibo import db_session  # noqa: E402
from kakeibo.errors import KakeiboError  # noqa: E402
from kakeibo.schemas import BudgetIn, ExpenseIn, YearMonth  # noqa: E402
from kakeibo.services import budgets, categories, expenses  # noqa: E402

SQLITE_HEADER = b"SQLite format 3\x00"
_ISO_DATE = re.compile(r"\d{4}-\d{2}-\d{2}")

# (何か月前, 日, カテゴリ名, 金額, メモ)。今月の日は today の日を超えないように詰める
EXPENSES: tuple[tuple[int, int, str, int, str], ...] = (
    # 2か月前
    (2, 1, "住居", 85000, "家賃"),
    (2, 4, "食費", 5400, "スーパー"),
    (2, 5, "通信費", 3300, "スマホ代"),
    (2, 9, "食費", 650, "お弁当"),
    (2, 10, "光熱費", 7200, "電気代"),
    (2, 11, "医療", 1280, "薬"),
    (2, 12, "光熱費", 3800, "ガス代"),
    (2, 15, "食費", 580, "カフェ"),
    (2, 19, "交通費", 440, "バス"),
    (2, 21, "衣服", 7800, "靴"),
    (2, 24, "娯楽", 1500, "本"),
    (2, 25, "通信費", 4400, "インターネット"),
    (2, 27, "交通費", 1800, "タクシー"),
    (2, 28, "その他", 4500, "美容院"),
    (2, 28, "その他", 3000, "プレゼント"),
    # 1か月前
    (1, 1, "住居", 85000, "家賃"),
    (1, 3, "食費", 6200, "スーパー"),
    (1, 5, "通信費", 3300, "スマホ代"),
    (1, 8, "交通費", 2800, "電車"),
    (1, 10, "光熱費", 6800, "電気代"),
    (1, 12, "光熱費", 4200, "ガス代"),
    (1, 14, "食費", 5800, "スーパー"),
    (1, 16, "娯楽", 1900, "映画"),
    (1, 17, "食費", 900, "パン屋"),
    (1, 18, "医療", 2400, "病院"),
    (1, 20, "光熱費", 3600, "水道代"),
    (1, 22, "食費", 4500, "外食"),
    (1, 23, "衣服", 3900, "シャツ"),
    (1, 25, "通信費", 4400, "インターネット"),
    # 今月(予算の「余裕」「注意」「超過」が見えるようにする)
    (0, 1, "住居", 85000, "家賃"),
    (0, 2, "食費", 4200, "スーパー"),
    (0, 3, "日用品", 2300, "洗剤"),
    (0, 4, "食費", 680, "コンビニ"),
    (0, 5, "娯楽", 1900, "映画"),
    (0, 5, "通信費", 3300, "スマホ代"),
    (0, 6, "食費", 1100, "ランチ"),
    (0, 7, "娯楽", 6800, "ゲーム"),
    (0, 8, "交通費", 3200, "電車"),
    (0, 9, "食費", 5300, "スーパー"),
    (0, 10, "日用品", 1800, "ティッシュ"),
    (0, 11, "食費", 3800, "外食"),
    (0, 12, "娯楽", 1600, "本"),
)

TOTAL_BUDGET = 180000
CATEGORY_BUDGETS = {"食費": 40000, "日用品": 5000, "交通費": 10000, "娯楽": 8000}


class SeedError(Exception):
    """投入を始める前に止める理由。"""


def is_protected(path: Path) -> bool:
    """本物のデータの場所(このリポジトリの data/ と ~/dev/backup/ の下)なら True。ファイルには触れない。"""
    target = Path.cwd() / path if not path.is_absolute() else path
    # 文字の上で畳んだパスと、シンボリックリンクをたどったパスの両方で判定する(どちらもファイルは開かない)
    targets = {Path(*_normalize(target.parts)), target.resolve()}
    protected = (ROOT / "data", Path.home() / "dev" / "backup")
    for base in protected:
        for candidate in {base, base.resolve()}:
            for t in targets:
                if t == candidate or candidate in t.parents:
                    return True
    return False


def _normalize(parts: tuple[str, ...]) -> list[str]:
    """「..」「.」を文字の上だけで畳む(シンボリックリンクはたどらない。ファイルに触れないため)。"""
    out: list[str] = []
    for part in parts:
        if part == "..":
            if len(out) > 1:
                out.pop()
        elif part != ".":
            out.append(part)
    return out


def check_empty(path: Path) -> None:
    """書き込んでよい空の DB か確かめる(読み取り専用で開く)。だめなら SeedError。"""
    if not path.parent.is_dir():
        raise SeedError(f"フォルダがありません: {path.parent}")
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise SeedError(f"通常のファイルではありません: {path}")
    if not path.exists() or path.stat().st_size == 0:
        return
    with path.open("rb") as f:
        if f.read(len(SQLITE_HEADER)) != SQLITE_HEADER:
            raise SeedError(f"SQLite のファイルではありません: {path}")

    uri = f"file:{quote(str(path.resolve()))}?mode=ro"
    conn = sqlite3.connect(uri, uri=True)
    try:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        counts = {
            "expenses": "SELECT COUNT(*) FROM expenses",
            "total_budget": "SELECT COUNT(*) FROM total_budget",
            "category_budgets": "SELECT COUNT(*) FROM category_budgets",
        }
        for table, sql in counts.items():
            if table in tables and conn.execute(sql).fetchone()[0] > 0:
                raise SeedError(f"データが入っているため、書き込みません({table} が 0 件ではない): {path}")
    except sqlite3.Error as e:
        raise SeedError(f"DB を読めません: {path}({e})") from e
    finally:
        conn.close()


def expense_inputs(today: date, category_ids: dict[str, int]) -> list[ExpenseIn]:
    """投入する明細(古い順)。"""
    this_month = YearMonth.from_date(today)
    items = []
    for months_ago, day, category, amount, memo in EXPENSES:
        month = this_month.shift(-months_ago)
        day = min(day, month.last_day.day, today.day if months_ago == 0 else 31)
        items.append(ExpenseIn(date(month.year, month.month, day), amount, category_ids[category], memo))
    return items


def seed(path: Path, today: date) -> int:
    """テーブルを用意し、明細と予算を入れる。入れた明細の件数を返す。"""
    db_session.initialize(path)
    with db_session.session(path) as conn:
        ids = {c.name: c.id for c in categories.list_categories(conn)}
        missing = {name for *_, name, _, _ in EXPENSES} - ids.keys()
        if missing:
            raise SeedError(f"カテゴリがありません: {', '.join(sorted(missing))}")
        items = expense_inputs(today, ids)
        for item in items:
            expenses.create_expense(conn, item)
        budgets.save_budgets(
            conn,
            BudgetIn(total=TOTAL_BUDGET,
                     categories={ids[name]: amount for name, amount in CATEGORY_BUDGETS.items()}),
            YearMonth.from_date(today),
        )
    return len(items)


def parse_today(text: str) -> date:
    if not _ISO_DATE.fullmatch(text):
        raise argparse.ArgumentTypeError(f"YYYY-MM-DD で指定してください: {text!r}")
    try:
        return date.fromisoformat(text)
    except ValueError as e:
        raise argparse.ArgumentTypeError(f"日付が正しくありません: {text!r}") from e


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="デモ用のダミーデータを、空の DB ファイルに入れる")
    parser.add_argument("path", help="投入先の DB ファイル(まだないか、空のもの)")
    parser.add_argument("--today", type=parse_today, default=date.today(),
                        help="基準の日(既定は今日)。この日を含む直近3か月の明細を作る")
    args = parser.parse_args(argv)
    path = Path(args.path)

    if is_protected(path):
        print(f"投入を中止しました: 本物のデータの場所には書き込みません: {path}", file=sys.stderr)
        return 1
    try:
        check_empty(path)
        count = seed(path, args.today)
    except (SeedError, KakeiboError) as e:
        print(f"投入を中止しました: {e}", file=sys.stderr)
        return 1

    print(f"デモ用データを入れました: {path}")
    print(f"明細: {count}件 / 全体予算: 1件 / カテゴリ予算: {len(CATEGORY_BUDGETS)}件"
          f"(基準日 {args.today.isoformat()})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
