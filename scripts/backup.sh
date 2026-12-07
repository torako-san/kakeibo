#!/usr/bin/env bash
# kakeibo の DB を、整合したコピーとしてバックアップする。
#
# 使い方:
#   scripts/backup.sh [ラベル]          # ラベルを省略すると auto
#   scripts/backup.sh before-upgrade    # 手動のバックアップ(prune_backups.sh では消さない)
#
# 保存先: $KAKEIBO_BACKUP_DIR(未指定なら ~/dev/backup)
# ファイル名: kakeibo-YYYYMMDD-HHMMSS-<ラベル>.db
#
# DB の取り方(KAKEIBO_BACKUP_MODE で指定。既定は auto):
#   auto   … Docker の kakeibo-web が動いていれば docker、そうでなければ file
#   docker … docker compose exec で、コンテナの中から SQLite の backup API でコピーする
#   file   … ${KAKEIBO_DATA_DIR:-./data}/kakeibo.db を、sqlite3 の .backup で読み取り専用で開いてコピーする
#            (ファイルの単純なコピーと違い、他のプロセスが書き込み中でも壊れたコピーにならない)
#
# 保存後に PRAGMA integrity_check と、明細・予算の件数を表示する。
# 失敗したら、作りかけのファイルだけを消して、0 以外で終了する(既存のバックアップには触れない)。
# macOS 標準の bash 3.2 で動くように書いている。

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
SERVICE="kakeibo-web"

fail() {
    echo "バックアップに失敗しました: $*" >&2
    exit 1
}

# ---- 引数 ----
if [ "$#" -gt 1 ]; then
    fail "引数はラベル1つだけです(例: scripts/backup.sh before-upgrade)"
fi
LABEL="${1-auto}"
# 英数字で始まり、英数字・ハイフン・アンダースコア・ドットだけ(/ や空白を含めない)
if ! printf '%s' "$LABEL" | grep -Eq '^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$'; then
    fail "ラベルは英数字で始まり、英数字と - _ . だけを使えます(64文字まで): '$LABEL'"
fi

MODE="${KAKEIBO_BACKUP_MODE:-auto}"
case "$MODE" in
    auto|docker|file) ;;
    *) fail "KAKEIBO_BACKUP_MODE は auto・docker・file のどれかです: '$MODE'" ;;
esac

command -v sqlite3 >/dev/null 2>&1 || fail "sqlite3 コマンドが見つかりません"

BACKUP_DIR="${KAKEIBO_BACKUP_DIR:-$HOME/dev/backup}"
DATA_DIR="${KAKEIBO_DATA_DIR:-$REPO_DIR/data}"
SOURCE="$DATA_DIR/kakeibo.db"

# ---- どちらの方法で取るか ----
web_is_running() {
    command -v docker >/dev/null 2>&1 || return 1
    (cd "$REPO_DIR" && docker compose ps --status running --services 2>/dev/null) \
        | grep -qx "$SERVICE"
}

if [ "$MODE" = "auto" ]; then
    if web_is_running; then
        MODE=docker
    else
        echo "Docker の $SERVICE は動いていない(または Docker に接続できない)ため、ファイルからコピーします"
        MODE=file
    fi
elif [ "$MODE" = "docker" ] && ! web_is_running; then
    fail "Docker の $SERVICE が動いていません(止まっているときは KAKEIBO_BACKUP_MODE=file か auto を使います)"
fi

# ---- 保存先と、作業用のファイル ----
mkdir -p "$BACKUP_DIR" || fail "保存先を作れません: $BACKUP_DIR"
BACKUP_DIR="$(cd "$BACKUP_DIR" && pwd)"
STAMP="$(date +%Y%m%d-%H%M%S)"
DEST="$BACKUP_DIR/kakeibo-$STAMP-$LABEL.db"
[ -e "$DEST" ] && fail "同じ名前のファイルがあります(1秒待ってからやり直してください): $DEST"

# 作りかけは隠しファイルにしておき、確認が済んでから本来の名前にする(prune の対象にもならない)
PARTIAL="$(mktemp "$BACKUP_DIR/.kakeibo-partial.XXXXXX")" || fail "作業用のファイルを作れません: $BACKUP_DIR"
cleanup() { rm -f -- "$PARTIAL"; }
trap cleanup EXIT

# ---- コピーを取る ----
if [ "$MODE" = "docker" ]; then
    echo "方法: Docker($SERVICE のコンテナの中で、SQLite の backup API を使う)"
    # コンテナの中で /tmp(tmpfs)にコピーを作り、その中身を標準出力で受け取る
    PY_BACKUP='
import os, shutil, sqlite3, sys, tempfile
src = os.environ.get("KAKEIBO_DB", "data/kakeibo.db")
if not os.path.isfile(src):
    sys.exit(f"DB がありません: {src}")
fd, tmp = tempfile.mkstemp(suffix=".db")
os.close(fd)
try:
    s = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    d = sqlite3.connect(tmp)
    s.backup(d)
    d.close()
    s.close()
    with open(tmp, "rb") as f:
        shutil.copyfileobj(f, sys.stdout.buffer)
finally:
    os.remove(tmp)
'
    (cd "$REPO_DIR" && docker compose exec -T "$SERVICE" python -c "$PY_BACKUP") > "$PARTIAL" \
        || fail "コンテナの中でのコピーに失敗しました"
else
    echo "方法: ファイル($SOURCE を sqlite3 の .backup でコピー)"
    [ -f "$SOURCE" ] || fail "DB がありません: $SOURCE"
    case "$PARTIAL" in
        *"'"*) fail "保存先のパスに ' を含められません: $BACKUP_DIR" ;;
    esac
    # -readonly: 元の DB には書き込まない(無いときに空の DB を作ることもない)
    sqlite3 -readonly "$SOURCE" ".backup '$PARTIAL'" || fail "コピーに失敗しました: $SOURCE"
fi

[ -s "$PARTIAL" ] || fail "コピーが空です"

# ---- 確認 ----
CHECK="$(sqlite3 -readonly "$PARTIAL" 'PRAGMA integrity_check;' 2>&1)" \
    || fail "integrity_check を実行できません: $CHECK"
[ "$CHECK" = "ok" ] || fail "integrity_check の結果が ok ではありません: $CHECK"

count() {
    sqlite3 -readonly "$PARTIAL" "SELECT COUNT(*) FROM $1;" 2>/dev/null \
        || fail "件数を数えられません($1 テーブル)"
}
EXPENSES="$(count expenses)"
TOTAL_BUDGET="$(count total_budget)"
CATEGORY_BUDGETS="$(count category_budgets)"

# ---- 本来の名前にする(同じ名前があれば上書きしない) ----
[ -e "$DEST" ] && fail "同じ名前のファイルがあります: $DEST"
mv -n -- "$PARTIAL" "$DEST"
[ -e "$PARTIAL" ] && fail "保存できませんでした: $DEST"
trap - EXIT
chmod 600 "$DEST"

echo "保存しました: $DEST"
echo "integrity_check: $CHECK"
echo "明細: ${EXPENSES}件 / 全体予算: ${TOTAL_BUDGET}件 / カテゴリ予算: ${CATEGORY_BUDGETS}件"
