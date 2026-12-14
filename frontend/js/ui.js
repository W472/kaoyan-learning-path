/* 轻量 UI 组件：Toast 与模态框 */
export function toast(message) {
  const node = document.getElementById("toast");
  if (!node) return;
  node.textContent = message;
  node.classList.add("on");
  clearTimeout(node._timer);
  node._timer = setTimeout(() => node.classList.remove("on"), 2200);
}

export function openModal(title, body, footer = "") {
  document.getElementById("layer").innerHTML = `
    <div class="modal-mask" onclick="if(event.target===this)closeModal()">
      <div class="modal">
        <div class="modal-h"><h3>${title}</h3><button class="x" onclick="closeModal()">×</button></div>
        <div class="modal-b">${body}</div>
        ${footer ? `<div class="modal-f">${footer}</div>` : ""}
      </div>
    </div>`;
}

export function closeModal() {
  document.getElementById("layer").innerHTML = "";
}

window.closeModal = closeModal;
