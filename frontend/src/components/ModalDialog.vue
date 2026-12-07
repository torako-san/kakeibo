<script setup lang="ts">
// HTML の <dialog> を showModal() で開くダイアログの共通部品。
// - Esc で閉じる(cancel イベント。保存中・削除中は閉じない)
// - 開いている間は、背景を操作できない(showModal で背景が inert になる)
// - 閉じたら、開く前にフォーカスがあった要素へフォーカスを戻す
import { onMounted, ref, useId, watch } from 'vue'

const props = defineProps<{ open: boolean; title: string; busy?: boolean }>()
const emit = defineEmits<{ close: [] }>()

const el = ref<HTMLDialogElement | null>(null)
const titleId = useId()
let returnFocus: HTMLElement | null = null

function show() {
  const dialog = el.value
  if (!dialog || dialog.hasAttribute('open')) return
  returnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  // jsdom(テスト)には showModal がないので、open 属性で代用する
  if (typeof dialog.showModal === 'function') dialog.showModal()
  else dialog.setAttribute('open', '')
}

function hide() {
  const dialog = el.value
  if (!dialog) return
  if (typeof dialog.close === 'function') dialog.close()
  else dialog.removeAttribute('open')
  const target = returnFocus
  returnFocus = null
  if (target && target.isConnected && !(target as HTMLButtonElement).disabled) target.focus()
}

watch(() => props.open, (open) => (open ? show() : hide()))
onMounted(() => { if (props.open) show() })

function onCancel(event: Event) {
  event.preventDefault() // 閉じるかどうかは親(open)が決める
  if (!props.busy) emit('close')
}
function onClose() {
  if (props.open) emit('close')
}
</script>

<template>
  <dialog ref="el" class="modal" :aria-labelledby="titleId" @cancel="onCancel" @close="onClose">
    <div class="modal-body">
      <h2 :id="titleId" class="modal-title">{{ title }}</h2>
      <slot />
    </div>
  </dialog>
</template>
