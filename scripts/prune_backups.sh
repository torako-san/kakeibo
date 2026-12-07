#!/usr/bin/env bash
# 古い自動バックアップ(ラベル auto)を整理する。直近 N 個だけを残す。
#
# 使い方:
#   scripts/prune_backups.sh                     # 既定は dry-run(消す候補を表示するだけ)
#   scripts/prune_backups.sh --dry-run --keep 7  # 同じく表示だけ
#   scripts/prune_backups.sh --apply             # 実際に消す(直近 14 個を残す)
#   scripts/prune_backups.sh --apply --keep 30
#
# 対象: $KAKEIBO_BACKUP_DIR(未指定なら ~/dev/backup)の直下にある、
#       名前がちょうど kakeibo-YYYYMMDD-HHMMSS-auto.db の通常のファイルだけ。
#       手動のラベル(before-... など)・その他のファイル・シンボリックリンク・ディレクトリは、絶対に消さない。
# 新しさは、ファイル名の日時で決める(更新日時は使わない)。
# macOS 標準の bash 3.2 で動くように書いている。

set -euo pipefail

fail() {
    echo "整理を中止しました: $*" >&2
    exit 1
}

KEEP=14
APPLY=""   # 未指定なら dry-run

while [ "$#" -gt 0 ]; do
    case "$1" in
        --dry-run)
            [ "$APPLY" = "yes" ] && fail "--dry-run と --apply は同時に指定できません"
            APPLY="no" ;;
        --apply)
            [ "$APPLY" = "no" ] && fail "--dry-run と --apply は同時に指定できません"
            APPLY="yes" ;;
        --keep)
            [ "$#" -ge 2 ] || fail "--keep には残す個数を指定してください(例: --keep 14)"
            KEEP="$2"
            shift ;;
        -h|--help)
            sed -n '2,14p' "$0"
            exit 0 ;;
        *)
            fail "不明な引数です: '$1'" ;;
    esac
    shift
done
[ -z "$APPLY" ] && APPLY="no"

# 1 以上の整数だけ(0 を許すと、自動バックアップがすべて消える)
if ! printf '%s' "$KEEP" | grep -Eq '^[1-9][0-9]{0,4}$'; then
    fail "--keep は 1 以上の整数です: '$KEEP'"
fi

BACKUP_DIR="${KAKEIBO_BACKUP_DIR:-$HOME/dev/backup}"
[ -d "$BACKUP_DIR" ] || fail "バックアップのフォルダがありません: $BACKUP_DIR"
BACKUP_DIR="$(cd "$BACKUP_DIR" && pwd)"

# 対象のファイル名を、新しい順に並べる(名前の日時は固定長なので、文字列の順 = 日時の順)
LIST="$(mktemp)"
trap 'rm -f -- "$LIST"' EXIT
for path in "$BACKUP_DIR"/kakeibo-*-auto.db; do
    [ -e "$path" ] || [ -L "$path" ] || continue
    name="$(basename "$path")"
    printf '%s' "$name" | grep -Eq '^kakeibo-[0-9]{8}-[0-9]{6}-auto\.db$' || continue
    if [ -L "$path" ] || [ ! -f "$path" ]; then
        echo "対象外(通常のファイルではない): $name"
        continue
    fi
    echo "$name" >> "$LIST"
done
sort -r -o "$LIST" "$LIST"

TOTAL="$(wc -l < "$LIST" | tr -d ' ')"
if [ "$APPLY" = "yes" ]; then MODE_TEXT="削除する"; else MODE_TEXT="dry-run(表示だけ。消すには --apply)"; fi
echo "フォルダ: $BACKUP_DIR"
echo "自動バックアップ(auto): ${TOTAL}個 / 残す: 直近 ${KEEP}個 / モード: $MODE_TEXT"

if [ "$TOTAL" -le "$KEEP" ]; then
    echo "消すものはありません"
    exit 0
fi

# 新しい順の KEEP+1 個目以降が、消す候補
tail -n "+$((KEEP + 1))" "$LIST" | while IFS= read -r name; do
    if [ "$APPLY" = "yes" ]; then
        rm -- "$BACKUP_DIR/$name"
        echo "削除しました: $name"
    else
        echo "削除の候補: $name"
    fi
done
COUNT=$((TOTAL - KEEP))
if [ "$APPLY" = "yes" ]; then
    echo "${COUNT}個を削除しました"
else
    echo "${COUNT}個が削除の候補です(dry-run のため、何も消していません)"
fi
